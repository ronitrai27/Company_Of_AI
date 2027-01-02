"""Starts the worker. Kill it at any moment: the runs go on from their last finished step when a worker is back.

    uv run worker.py                 both queues, for your own computer
    uv run worker.py interactive     only chat, or only `background`: on a server, each has its own machines

The real agents need OPENAI_API_KEY, POLICY_TOKEN and the policy server (server/README.md). Without the keys the worker
still runs, and every answer says what is missing.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import Coroutine
from datetime import timedelta
from pathlib import Path
from typing import Any

from agent_runtime.gtm import Gtm
from agent_runtime.manager import Manager
from agent_runtime.researcher import Researcher
from agent_runtime.shared.brain import Brain
from agent_runtime.shared.providers import default_model
from agent_runtime.shared.live import SILENT, Live
from agent_runtime.shared.run import Agent, Decision, MayNotGoOn, Place, Run, ToolResult
from agent_runtime.shared.tools import Policy
from agent_runtime.team import Team
from dotenv import load_dotenv
from temporalio.client import Client
from temporalio.worker import Worker

from context import CaseFile, LeadFile, Whiteboard
from database import Pool, make_pool
from dispatcher import Dispatcher
from live import Words
from steps import Steps
from workflow import RunWorkflow

QUEUES = {"chat": "interactive", "background": "background"}  # kind of run -> queue
AT_ONCE = {"interactive": 100, "background": 500}  # steps, not runs: a waiting run takes no place


class NotSetUp:
    """Stands in for every agent while a key is missing. The founder reads why, instead of waiting for nothing."""

    def __init__(self, missing: list[str]) -> None:
        self.why = f"{' and '.join(missing)} {'are' if len(missing) > 1 else 'is'} not set in .env"

    async def decide(self, run: Run, live: Live = SILENT) -> Decision:
        raise MayNotGoOn(self.why)

    async def use(self, run: Run, tool: str, input: dict[str, Any], at: Place) -> ToolResult:
        raise MayNotGoOn(self.why)


def make_team(pool: Pool) -> tuple[Agent, list[Coroutine[Any, Any, None]]]:
    """Every agent we have, by role. A new one gets its line here. And what has to run beside them."""
    missing = [] if default_model() else ["OPENAI_API_KEY, ANTHROPIC_API_KEY or SARVAM_API_KEY"]
    if missing := missing + [name for name in ("POLICY_TOKEN",) if not os.environ.get(name)]:
        logging.warning("agents can't work: %s missing", ", ".join(missing))
        return NotSetUp(missing), []
    policy = Policy(os.environ.get("POLICY_URL") or "http://127.0.0.1:8090", os.environ["POLICY_TOKEN"])
    brain = Brain(policy, os.environ.get("OPENAI_API_KEY") or "")
    agents: dict[str, Agent] = {
        "Manager": Manager(policy, brain, Whiteboard(pool)),
        "Researcher": Researcher(policy, brain, CaseFile(pool)),
        "GTM": Gtm(policy, brain, LeadFile(pool)),
    }
    return Team(agents), [brain.keep_warm()]


async def connect() -> Client:
    key = os.environ.get("TEMPORAL_API_KEY") or None  # only Temporal Cloud has one
    return await Client.connect(
        os.environ.get("TEMPORAL_ADDRESS") or "127.0.0.1:7233",
        namespace=os.environ.get("TEMPORAL_NAMESPACE") or "default",
        api_key=key,
        tls=bool(key),
    )


def make_worker(client: Client, pool: Pool, agent: Agent, words: Words, queue: str) -> Worker:
    steps = Steps(pool, agent, words)
    return Worker(
        client,
        task_queue=queue,
        workflows=[RunWorkflow],
        activities=[steps.begin, steps.decide, steps.use_tool, steps.finish],
        max_concurrent_activities=AT_ONCE[queue],
        max_heartbeat_throttle_interval=timedelta(seconds=1),  # so Stop arrives within about a second
        default_heartbeat_throttle_interval=timedelta(seconds=1),
        graceful_shutdown_timeout=timedelta(seconds=5),
    )


async def main(names: list[str]) -> None:
    url = os.environ["WORKER_DATABASE_URL"]  # its own login, with few rights: db/0011_worker_role.sql
    client = await connect()
    queues = names or list(QUEUES.values())
    async with make_pool(url) as pool:
        agent, beside = make_team(pool)
        words = Words(pool)
        workers = [make_worker(client, pool, agent, words, queue) for queue in queues]
        logging.info("ready: %s", ", ".join(queues))
        dispatcher = Dispatcher(client, pool, url, QUEUES)
        await asyncio.gather(dispatcher.run(), words.run(), *beside, *(worker.run() for worker in workers))


def run(coroutine) -> None:
    # psycopg can't use the default event loop of Windows
    loop = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        asyncio.run(coroutine, loop_factory=loop)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parent / "../../.env")  # in Docker there is none
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
    if unknown := set(sys.argv[1:]) - set(AT_ONCE):
        sys.exit(f"no such queue: {', '.join(unknown)}")
    run(main(sys.argv[1:]))
