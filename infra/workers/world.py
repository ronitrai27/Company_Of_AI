"""For the tests and load.py: a throwaway database, a throwaway Temporal, and workers that can be killed."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row
from temporalio.testing import WorkflowEnvironment

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "db"))
load_dotenv(ROOT / ".env")

from migrate import migrate

TEAM = [("rox", "Manager"), ("riya", "Product manager"), ("sara", "GTM"), ("karan", "Researcher")]


class Company:
    """One tenant with four agents."""

    def __init__(self, world: World, name: str) -> None:
        self.world = world
        self.id = world.owner.execute("INSERT INTO tenants (name) VALUES (%s) RETURNING id", (name,)).fetchone()["id"]
        user = "INSERT INTO users (tenant_id, name) VALUES (%s, 'Founder') RETURNING id"
        self.user = world.owner.execute(user, (self.id,)).fetchone()["id"]
        self.agents = {}
        for slug, role in TEAM:
            add = "INSERT INTO agents (tenant_id, slug, name, role) VALUES (%s, %s, %s, %s) RETURNING id"
            self.agents[slug] = world.owner.execute(add, (self.id, slug, slug, role)).fetchone()["id"]

    def chat(self, slug: str) -> Any:
        add = "INSERT INTO sessions (tenant_id, agent_id, user_id) VALUES (%s, %s, %s) RETURNING id"
        return self.world.owner.execute(add, (self.id, self.agents[slug], self.user)).fetchone()["id"]

    def give(self, slug: str, rounds: int, session: Any = None) -> Any:
        kind = "chat" if session else "background"
        add = """INSERT INTO runs (tenant_id, agent_id, session_id, kind, title, task, idempotency_key)
                 VALUES (%s, %s, %s, %s, 'Practice', %s, %s) RETURNING id"""
        values = (self.id, self.agents[slug], session, kind, f"{rounds} rounds", str(uuid.uuid4()))
        return self.world.owner.execute(add, values).fetchone()["id"]


class World:
    def __init__(self, owner_url: str, app_url: str, temporal: str) -> None:
        self.owner = psycopg.connect(owner_url, autocommit=True, row_factory=dict_row)
        self.env = {**os.environ, "APP_DATABASE_URL": app_url, "TEMPORAL_ADDRESS": temporal, "TEMPORAL_NAMESPACE": "",
                    "TEMPORAL_API_KEY": ""}  # fmt: skip
        self.workers: list[subprocess.Popen[bytes]] = []

    def worker(self, *queues: str, pace: float = 0.3) -> subprocess.Popen[bytes]:
        env = {**self.env, "PRACTICE_PACE": str(pace)}
        process = subprocess.Popen([sys.executable, "worker.py", *queues], cwd=HERE, env=env)
        self.workers.append(process)
        return process

    def stop_workers(self) -> None:
        for process in self.workers:
            process.kill()
            process.wait()
        self.workers.clear()

    def run(self, id: Any) -> dict[str, Any]:
        return self.owner.execute("SELECT * FROM runs WHERE id = %s", (id,)).fetchone()

    def steps(self, id: Any) -> list[dict[str, Any]]:
        return self.owner.execute("SELECT * FROM run_steps WHERE run_id = %s ORDER BY turn, place", (id,)).fetchall()

    def ask_to_stop(self, id: Any) -> None:
        self.owner.execute("UPDATE runs SET stop_requested_at = clock_timestamp() WHERE id = %s", (id,))


def wait(until: Callable[[], Any], seconds: float = 40) -> Any:
    end = time.monotonic() + seconds
    while not (found := until()):
        if time.monotonic() > end:
            raise TimeoutError("it did not happen in time")
        time.sleep(0.05)
    return found


@contextmanager
def new_world() -> Iterator[World]:
    owner, app = os.environ["DATABASE_URL"], os.environ["APP_DATABASE_URL"]
    if conninfo_to_dict(owner).get("host") not in ("localhost", "127.0.0.1"):
        sys.exit("These tests create and drop databases: DATABASE_URL must be local.")
    name = f"ai_company_workers_{uuid.uuid4().hex[:8]}"
    database = sql.Identifier(name)
    loop = asyncio.new_event_loop()
    temporal = loop.run_until_complete(  # downloads Temporal when it is not installed
        WorkflowEnvironment.start_local(dev_server_existing_path=shutil.which("temporal"), dev_server_log_level="error")
    )
    with psycopg.connect(owner, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(database))
        try:
            app = make_conninfo(app, dbname=name)
            owner = make_conninfo(owner, dbname=name)
            migrate(owner, app)
            world = World(owner, app, temporal.client.service_client.config.target_host)
            try:
                yield world
            finally:
                world.stop_workers()
                world.owner.close()
        finally:
            db.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(database))
            loop.run_until_complete(temporal.shutdown())
            loop.close()
