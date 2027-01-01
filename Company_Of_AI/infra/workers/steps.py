"""What a run does, one step at a time. Each is saved when it starts and when it ends, and each can be repeated:
after a crash Temporal calls the same step again, which then finds what was already saved.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID, uuid5

from agent_runtime.shared.run import Agent, Decision, MayNotGoOn, Place, ToolFailed, ToolResult, Waits
from psycopg.types.json import Jsonb
from temporalio import activity
from temporalio.exceptions import ApplicationError

from context import load_run
from database import Connection, Pool, as_tenant
from live import StepLive, Words

MAX_TRIES = 10
MAY_NOT = "may_not_go_on"  # the kind of error that ends a run at once, with its reason
BEAT = 2  # seconds
log = logging.getLogger("steps")


@dataclass
class RunRef:
    tenant: str
    run: str


@dataclass
class StepRef:
    ref: RunRef
    turn: int
    place: int


@dataclass
class End:
    ref: RunRef
    status: str  # done, failed, stopped
    reason: str = ""


@asynccontextmanager
async def heartbeat() -> AsyncIterator[None]:
    """Tells Temporal we are alive. When it goes quiet another worker takes over, and Stop arrives the same way."""

    async def beat() -> None:
        while True:
            activity.heartbeat()
            await asyncio.sleep(BEAT)

    beating = asyncio.create_task(beat())
    try:
        yield
    finally:
        beating.cancel()


class Steps:
    def __init__(self, pool: Pool, agent: Agent, words: Words) -> None:
        self.pool, self.agent, self.words = pool, agent, words

    @activity.defn
    async def begin(self, ref: RunRef) -> bool:
        """False: there is nothing to do, because it was stopped before it began."""
        async with as_tenant(self.pool, ref.tenant) as db:
            row = await db.execute(
                """UPDATE runs SET status = 'running', started_at = coalesce(started_at, clock_timestamp())
                    WHERE id = %s AND ended_at IS NULL AND stop_requested_at IS NULL""",
                (ref.run,),
            )
            if row.rowcount == 0:
                await end_run(db, End(ref, "stopped"))
            return row.rowcount == 1

    @activity.defn
    async def decide(self, step: StepRef) -> int:
        """Asks the agent what is next. Returns how many tools it wants; 0 means it has answered."""
        key = (step.ref.run, step.turn)
        async with heartbeat():
            async with as_tenant(self.pool, step.ref.tenant) as db:
                before = await (
                    await db.execute(
                        "SELECT status FROM run_steps WHERE run_id = %s AND turn = %s AND place = 0", key
                    )
                ).fetchone()
                if before and before["status"] == "done":  # saved, but we crashed before Temporal heard of it
                    return await count_tools(db, step)
                await db.execute(
                    """INSERT INTO run_steps (tenant_id, run_id, turn, place, kind, title, status, tries, started_at)
                       VALUES (%s, %s, %s, 0, 'progress', 'Thinking', 'running', 1, clock_timestamp())
                       ON CONFLICT (tenant_id, run_id, turn, place) DO UPDATE
                          SET tries = run_steps.tries + 1, reasoning = '', draft = '', first_ms = NULL""",
                    (step.ref.tenant, *key),
                )
                run = await load_run(db, step.ref.run)
            live = StepLive(self.words, self.pool, step)
            async with live.saved():
                try:
                    decision = await self.agent.decide(run, live)
                except MayNotGoOn as why:
                    raise ApplicationError(str(why), type=MAY_NOT, non_retryable=True) from why
            async with as_tenant(self.pool, step.ref.tenant) as db:
                await save_decision(db, step, decision, live)
            return len(decision.tools)

    @activity.defn
    async def use_tool(self, step: StepRef) -> float | None:
        """A number: the founder has to accept this first, and has that many seconds. Then it is called again."""
        key = (step.ref.run, step.turn, step.place)
        async with heartbeat():
            async with as_tenant(self.pool, step.ref.tenant) as db:
                row = await (
                    await db.execute(
                        """UPDATE run_steps SET status = 'running', tries = tries + (status <> 'waiting')::int,
                                  started_at = CASE status WHEN 'waiting' THEN clock_timestamp()
                                                           ELSE coalesce(started_at, clock_timestamp()) END
                            WHERE run_id = %s AND turn = %s AND place = %s AND ended_at IS NULL
                        RETURNING tool, input""",
                        key,
                    )
                ).fetchone()
                if not row:  # already done, and saved
                    return None
                await show_waiting(db, step.ref)
                run = await load_run(db, step.ref.run)
            status = "done"
            try:
                call_id = uuid5(UUID(step.ref.run), f"{step.turn}:{step.place}")
                at = Place(call_id, step.turn, step.place)
                result = await self.agent.use(run, row["tool"], row["input"], at)
            except Waits as wait:
                async with as_tenant(self.pool, step.ref.tenant) as db:
                    await db.execute(
                        """UPDATE approvals SET about = %s
                            WHERE run_id = %s AND turn = %s AND place = %s AND status = 'waiting'""",
                        (wait.about.replace("\0", ""), *key),
                    )
                    await db.execute(
                        """UPDATE run_steps SET status = 'waiting'
                            WHERE run_id = %s AND turn = %s AND place = %s AND ended_at IS NULL""",
                        key,
                    )
                    await show_waiting(db, step.ref)
                return max(wait.seconds, 0) + 1  # just after it expired
            except ToolFailed as error:
                status, result = "failed", ToolResult(str(error))
            except Exception:
                if activity.info().attempt < MAX_TRIES:
                    raise  # Temporal tries again
                log.exception("tool %s failed for good", row["tool"])
                status, result = "failed", ToolResult("This tool is not working right now.")
            async with as_tenant(self.pool, step.ref.tenant) as db:
                await db.execute(
                    """UPDATE run_steps SET status = %s, output = %s, links = %s, ended_at = clock_timestamp()
                        WHERE run_id = %s AND turn = %s AND place = %s AND ended_at IS NULL""",
                    (status, result.output, Jsonb(result.links), *key),
                )
            return None

    @activity.defn
    async def finish(self, end: End) -> None:
        async with as_tenant(self.pool, end.ref.tenant) as db:
            await end_run(db, end)


async def show_waiting(db: Connection, ref: RunRef) -> None:
    """A run waits as long as one of its steps waits for the founder."""
    await db.execute(
        """UPDATE runs SET status = now.status
             FROM (SELECT CASE WHEN EXISTS (SELECT FROM run_steps WHERE run_id = %s AND status = 'waiting')
                               THEN 'waiting' ELSE 'running' END AS status) AS now
            WHERE id = %s AND ended_at IS NULL AND runs.status <> now.status""",
        (ref.run, ref.run),
    )


async def count_tools(db: Connection, step: StepRef) -> int:
    row = await (
        await db.execute(
            "SELECT count(*) AS n FROM run_steps WHERE run_id = %s AND turn = %s AND place > 0",
            (step.ref.run, step.turn),
        )
    ).fetchone()
    return row["n"] if row else 0


async def save_decision(db: Connection, step: StepRef, decision: Decision, live: StepLive) -> None:
    """All or nothing: the decision, its reasoning and its notes, the tools it asks for, its cost, and the answer if there is one."""
    ref = step.ref
    await db.execute(
        """UPDATE run_steps SET status = 'done', title = %s, input = %s, ended_at = clock_timestamp(),
                  reasoning = %s, draft = '', first_ms = %s, tokens_in = %s, tokens_out = %s, tokens_thinking = %s
            WHERE run_id = %s AND turn = %s AND place = 0""",
        (
            decision.summary[:300],
            Jsonb(decision.notes) if decision.notes else None,
            live.text["reasoning"],
            live.first_ms,
            decision.tokens_in,
            decision.tokens_out,
            decision.tokens_thinking,
            ref.run,
            step.turn,
        ),
    )
    for place, call in enumerate(decision.tools, 1):
        await db.execute(
            """INSERT INTO run_steps (tenant_id, run_id, turn, place, kind, title, tool, input)
               VALUES (%s, %s, %s, %s, 'tool', %s, %s, %s)""",
            (ref.tenant, ref.run, step.turn, place, call.title[:300], call.tool, Jsonb(call.input)),
        )
    await db.execute(
        """UPDATE runs SET tokens_in = tokens_in + %s, tokens_out = tokens_out + %s, usd = usd + %s, result = %s
            WHERE id = %s""",
        (decision.tokens_in, decision.tokens_out, decision.usd, decision.answer, ref.run),
    )


async def end_run(db: Connection, end: End) -> None:
    """Ends it once. A second call, or a Stop that comes too late, changes nothing. When someone asked to stop, policy
    may refuse the next thought before the Stop arrives here: that is not a failure either, so it says stopped."""
    run = await (
        await db.execute(
            """UPDATE runs SET status = CASE WHEN %s = 'failed' AND stop_requested_at IS NOT NULL THEN 'stopped' ELSE %s END,
                      result = coalesce(nullif(%s, ''), result), ended_at = clock_timestamp()
                WHERE id = %s AND ended_at IS NULL RETURNING agent_id, session_id, kind, result""",
            (end.status, end.status, end.reason, end.ref.run),
        )
    ).fetchone()
    if not run:
        return
    await db.execute(
        "UPDATE run_steps SET status = 'stopped', ended_at = clock_timestamp() WHERE run_id = %s AND ended_at IS NULL",
        (end.ref.run,),
    )
    if run["kind"] == "chat" and end.status == "done" and run["result"]:
        await db.execute(
            """INSERT INTO messages (tenant_id, from_agent_id, session_id, run_id, text, idempotency_key)
               VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (end.ref.tenant, run["agent_id"], run["session_id"], end.ref.run, run["result"], f"reply:{end.ref.run}"),
        )
