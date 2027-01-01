"""What a call reads and writes in Postgres: the open chat between one person and one agent, the same one the side panel shows.

    work     a run that waits for the worker, exactly like a written message (client/src/modules/activity/server.ts)
    talk     a run that is over already: what the person said, what they heard back, and the steps in between (traces.py)

Always as one company: row-level security hides all the others.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from agent import Wish
from traces import Step

Connection = AsyncConnection[dict[str, Any]]
Pool = AsyncConnectionPool[Connection]

EARLIER, EARLIER_TEXT = 12, 600  # messages, and characters of each
TITLE, LONGEST = 80, 20_000  # characters

SESSION = """
INSERT INTO sessions (tenant_id, agent_id, user_id) VALUES (%s, %s, %s)
ON CONFLICT (tenant_id, agent_id, user_id) WHERE closed_at IS NULL DO NOTHING"""
NAMED = """
UPDATE sessions SET title = CASE WHEN title = 'New chat' THEN %s ELSE title END
 WHERE agent_id = %s AND user_id = %s AND closed_at IS NULL RETURNING id"""
RUN = """
INSERT INTO runs (tenant_id, agent_id, session_id, kind, title, task, idempotency_key, status, result, created_at, started_at, ended_at,
                  tokens_in, tokens_out)
VALUES (%s, %s, %s, 'chat', %s, %s, %s, %s, %s, coalesce(%s, now()), %s, %s, %s, %s) RETURNING id"""
STEP = """
INSERT INTO run_steps (tenant_id, run_id, turn, place, kind, title, tool, status, input, output, tries, tokens_in, tokens_out,
                       started_at, ended_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1, %s, %s, %s, coalesce(%s, now()))"""
SAID = """
INSERT INTO messages (tenant_id, from_user_id, to_agent_id, session_id, run_id, text, idempotency_key, created_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, coalesce(%s, now()))"""
ANSWERED = """
INSERT INTO messages (tenant_id, from_agent_id, session_id, run_id, text, idempotency_key) VALUES (%s, %s, %s, %s, %s, %s)"""
HEARD_BEFORE = """
SELECT m.from_user_id IS NOT NULL AS person, left(m.text, %s) AS text FROM messages m
  JOIN sessions s ON s.tenant_id = m.tenant_id AND s.id = m.session_id
 WHERE s.agent_id = %s AND s.user_id = %s AND s.closed_at IS NULL ORDER BY m.created_at DESC, m.id DESC LIMIT %s"""
# The work of this chat: what goes on now, and what was asked since the call began
WORK = """
SELECT r.id, r.task, r.status, r.result, r.created_at, r.ended_at,
       coalesce((SELECT jsonb_agg(jsonb_build_object('title', s.title, 'kind', s.kind, 'status', s.status, 'why', left(s.output, 300),
                                 'began', extract(epoch FROM s.started_at)) ORDER BY s.turn, s.place)
                   FROM run_steps s WHERE s.run_id = r.id), '[]') AS steps,
       coalesce((SELECT jsonb_agg(jsonb_build_object('id', p.id, 'title', s.title, 'about', p.about, 'args', left(p.args::text, 600)))
                   FROM approvals p JOIN run_steps s ON s.run_id = p.run_id AND s.turn = p.turn AND s.place = p.place
                  WHERE p.run_id = r.id AND p.status = 'waiting'), '[]') AS asks
  FROM runs r JOIN sessions c ON c.tenant_id = r.tenant_id AND c.id = r.session_id
 WHERE r.agent_id = %s AND c.user_id = %s AND r.kind = 'chat' AND r.idempotency_key NOT LIKE 'talk:%%'
   AND (r.ended_at IS NULL OR r.created_at >= %s)
 ORDER BY r.created_at LIMIT 30"""
# The whiteboard of the whole company, the newest cards first
CARDS = """
SELECT c.title, c.status, c.status_reason AS why, c.for_role AS role, a.name AS owner, c.deadline,
       coalesce(c.status <> 'done' AND c.deadline < now(), false) AS late, jsonb_array_length(c.done_when) AS points,
       (SELECT count(*) FROM jsonb_array_elements(c.done_when) d WHERE d ->> 'done' = 'true') AS checked
  FROM cards c LEFT JOIN agents a ON a.tenant_id = c.tenant_id AND a.id = c.owner_id
 WHERE c.status <> 'cancelled' ORDER BY c.created_at DESC LIMIT 30"""
STOP = """
UPDATE runs SET stop_requested_at = coalesce(stop_requested_at, clock_timestamp())
 WHERE id = ANY(%s) AND agent_id = %s AND ended_at IS NULL"""


class Chat:
    def __init__(self, pool: Pool, wish: Wish) -> None:
        self.pool, self.tenant, self.user, self.agent = pool, wish.tenant, wish.user, wish.agent.id

    @asynccontextmanager
    async def db(self) -> AsyncIterator[Connection]:
        async with self.pool.connection() as db:
            # `true` = only for this transaction, so the next user of this connection starts clean
            await db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(self.tenant),))
            yield db

    async def earlier(self) -> list[dict[str, str]]:
        async with self.db() as db:
            rows = await (await db.execute(HEARD_BEFORE, (EARLIER_TEXT, self.agent, self.user, EARLIER))).fetchall()
        return [{"role": "user" if row["person"] else "assistant", "content": row["text"]} for row in reversed(rows)]

    async def work(self, since: datetime) -> list[dict[str, Any]]:
        async with self.db() as db:
            return await (await db.execute(WORK, (self.agent, self.user, since))).fetchall()

    async def cards(self) -> list[dict[str, Any]]:
        async with self.db() as db:
            return await (await db.execute(CARDS)).fetchall()

    async def give(self, text: str) -> None:
        """The worker takes it from here (infra/workers/dispatcher.py)."""
        await self._save(f"message:{uuid4()}", text, "queued", "", None)

    async def talked(self, said: str, answer: str, at: datetime, steps: list[Step]) -> None:
        await self._save(f"talk:{uuid4()}", said, "done" if answer else "stopped", answer, at, steps)

    async def stop(self, runs: list[UUID]) -> None:
        async with self.db() as db:
            await db.execute(STOP, (runs, self.agent))

    async def _save(self, key: str, text: str, status: str, answer: str, at: datetime | None, steps: list[Step] | None = None) -> None:
        steps = steps or []
        text = text.replace("\0", "")[:LONGEST]
        title = " ".join(text.split())[:TITLE]
        ended = datetime.now(at.tzinfo) if at else None
        async with self.db() as db:
            await db.execute(SESSION, (self.tenant, self.agent, self.user))
            row = await (await db.execute(NAMED, (title, self.agent, self.user))).fetchone()
            session = row["id"] if row else None
            tokens = (sum(step.tokens_in for step in steps), sum(step.tokens_out for step in steps))
            run = (self.tenant, self.agent, session, title, text, key, status, answer, at, at, ended, *tokens)
            row = await (await db.execute(RUN, run)).fetchone()
            id = row["id"] if row else None
            await db.execute(SAID, (self.tenant, self.user, self.agent, session, id, text, key, at))
            if answer:
                await db.execute(ANSWERED, (self.tenant, self.agent, session, id, answer, f"reply:{id}"))
            for step in steps:
                await db.execute(STEP, self._row(id, step))

    def _row(self, run: UUID | None, step: Step) -> tuple[Any, ...]:
        kind, status = "tool" if step.tool else "progress", step.status or "stopped"
        said = Jsonb(step.input) if step.input else None
        output = step.output.replace("\0", "")[:LONGEST] or None
        line = (self.tenant, run, step.turn, step.place, kind, step.title[:300], step.tool, status, said, output)
        return (*line, step.tokens_in, step.tokens_out, step.began, step.ended)


def make_pool(url: str) -> Pool:
    return AsyncConnectionPool(url, min_size=1, max_size=5, open=False, timeout=10, kwargs={"row_factory": dict_row})
