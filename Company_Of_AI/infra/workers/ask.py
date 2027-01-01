"""Ask the Manager something from the terminal, in the company you log in to. The answer is also in the side panel, and a
card appears on the whiteboard.

    uv run ask.py "Draft an email to Joshan that I can't meet today"

Needs the policy server and `uv run worker.py`, see README.md. It uses the real model, a fraction of a cent for each question.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from uuid import uuid4

import psycopg
from dotenv import load_dotenv

from database import as_tenant, make_pool

SECONDS = 180


async def owner() -> tuple[str, str]:
    """The company and the person of the newest login."""
    async with await psycopg.AsyncConnection.connect(os.environ["AUTH_DATABASE_URL"]) as db:
        found = await db.execute(
            """SELECT "tenantId"::text, "memberId"::text FROM auth."user"
                ORDER BY "isOwner" DESC, "createdAt" DESC LIMIT 1"""
        )
        row = await found.fetchone()
    if not row:
        sys.exit("Open the app and log in once, then there is a company to work for.")
    return row[0], row[1]


async def ask(text: str) -> None:
    tenant, user = await owner()
    key = f"ask:{uuid4()}"
    async with make_pool(os.environ["APP_DATABASE_URL"]) as pool:
        async with as_tenant(pool, tenant) as db:  # the same as sendMessage in client/src/modules/activity/server.ts
            await db.execute(
                "INSERT INTO agents (tenant_id, slug, name, role) VALUES (%s, 'rox', 'ROX', 'Manager') ON CONFLICT DO NOTHING",
                (tenant,),
            )
            await db.execute(
                """INSERT INTO sessions (tenant_id, agent_id, user_id, title)
                   SELECT tenant_id, id, %s, %s FROM agents WHERE slug = 'rox' ON CONFLICT DO NOTHING""",
                (user, text[:80]),
            )
            added = await db.execute(
                """INSERT INTO runs (tenant_id, agent_id, session_id, kind, title, task, idempotency_key)
                   SELECT s.tenant_id, s.agent_id, s.id, 'chat', %s, %s, %s FROM sessions s JOIN agents a ON a.id = s.agent_id
                    WHERE a.slug = 'rox' AND s.user_id = %s AND s.closed_at IS NULL RETURNING id""",
                (text[:80], text, key, user),
            )
            run = (await added.fetchone() or {})["id"]
            await db.execute(
                """INSERT INTO messages (tenant_id, from_user_id, to_agent_id, session_id, run_id, text, idempotency_key)
                   SELECT tenant_id, %s, agent_id, session_id, id, %s, %s FROM runs WHERE id = %s""",
                (user, text, key, run),
            )
        shown: set[tuple[int, int]] = set()
        told = False
        for _ in range(SECONDS * 2):
            await asyncio.sleep(0.5)
            async with as_tenant(pool, tenant) as db:
                steps = await (
                    await db.execute(
                        """SELECT turn, place, title, status FROM run_steps
                            WHERE run_id = %s AND ended_at IS NOT NULL ORDER BY turn, place""",
                        (run,),
                    )
                ).fetchall()
                now = await (await db.execute("SELECT result, status, ended_at FROM runs WHERE id = %s", (run,))).fetchone()
            for step in steps:
                if (step["turn"], step["place"]) not in shown:
                    shown.add((step["turn"], step["place"]))
                    print("  " * (step["place"] > 0), "-", step["title"], "" if step["status"] == "done" else f"({step['status']})")
            if now and now["status"] == "waiting" and not told:
                told = True
                print("  - It waits for you: press Accept or Reject in the app")
            if now and now["ended_at"]:
                return print(f"\n{now['result']}")
    print("No answer yet. Is `uv run worker.py` running?")


if __name__ == "__main__":
    from worker import run as go

    if len(sys.argv) != 2 or not sys.argv[1].strip():
        sys.exit('Say what you want: uv run ask.py "What is on the whiteboard?"')
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    go(ask(sys.argv[1].strip()))
