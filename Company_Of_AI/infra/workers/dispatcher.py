"""Carries work, Stop and the founder's decisions from Postgres to Temporal. The web app only writes a row, so it never has to reach Temporal, and
nothing is lost while Temporal is down: the row waits. Doing something twice is harmless, so many can run at once.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any

import psycopg
from temporalio.client import Client
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from database import Pool, as_dispatcher, as_tenant
from steps import End, RunRef, end_run
from workflow import RunWorkflow

LOOK_AGAIN = 5  # seconds. Postgres wakes us at once; this is for when that message got lost
BATCH = 200

# In one chat, the next message waits until the one before it is answered, or waits for the founder itself.
NEW_RUNS = """
SELECT r.tenant_id, r.id, r.kind FROM runs r
 WHERE r.status = 'queued' AND r.dispatched_at IS NULL AND r.stop_requested_at IS NULL
   AND (r.kind = 'background' OR NOT EXISTS (
     SELECT 1 FROM runs earlier WHERE earlier.tenant_id = r.tenant_id AND earlier.session_id = r.session_id
        AND earlier.kind = 'chat' AND earlier.status <> 'waiting'
        AND (earlier.created_at, earlier.id) < (r.created_at, r.id)))
 ORDER BY r.created_at LIMIT %s"""
STOPS = "SELECT tenant_id, id FROM runs WHERE stop_requested_at IS NOT NULL ORDER BY stop_requested_at LIMIT %s"
DECISIONS = """
SELECT tenant_id, id, run_id FROM approvals WHERE decided_by IS NOT NULL AND told_at IS NULL ORDER BY decided_at LIMIT %s"""

log = logging.getLogger("dispatcher")
Row = dict[str, Any]


def workflow_id(run: Any) -> str:
    return f"run-{run}"


class Dispatcher:
    def __init__(self, client: Client, pool: Pool, database_url: str, queues: dict[str, str]) -> None:
        self.client, self.pool, self.url, self.queues = client, pool, database_url, queues

    async def run(self) -> None:
        while True:
            try:
                async with await psycopg.AsyncConnection.connect(self.url, autocommit=True) as listener:
                    await listener.execute("LISTEN dispatch")
                    while True:
                        while await self.start_new() == BATCH:
                            pass
                        await self.pass_on_stops()
                        await self.pass_on_decisions()
                        async for _ in listener.notifies(timeout=LOOK_AGAIN, stop_after=1):
                            pass
            except (psycopg.Error, RPCError, OSError) as error:
                log.warning("waiting, trying again: %s: %s", type(error).__name__, str(error)[:200])
                await asyncio.sleep(2)

    async def start_new(self) -> int:
        async with as_dispatcher(self.pool) as db:
            rows = await (await db.execute(NEW_RUNS, (BATCH,))).fetchall()
        started = await asyncio.gather(*(self.start(row) for row in rows), return_exceptions=True)
        by_tenant: dict[Any, list[Any]] = defaultdict(list)
        for row, problem in zip(rows, started, strict=True):
            if problem is None:
                by_tenant[row["tenant_id"]].append(row["id"])
        for tenant, ids in by_tenant.items():
            async with as_tenant(self.pool, tenant) as db:
                await db.execute("UPDATE runs SET dispatched_at = clock_timestamp() WHERE id = ANY(%s)", (ids,))
        for problem in started:
            if problem is not None:
                raise problem  # the rows that did not start stay, and are tried again
        return len(rows)

    async def start(self, row: Row) -> None:
        try:
            await self.client.start_workflow(
                RunWorkflow.run,
                RunRef(str(row["tenant_id"]), str(row["id"])),
                id=workflow_id(row["id"]),
                task_queue=self.queues[row["kind"]],
                id_reuse_policy=WorkflowIDReusePolicy.REJECT_DUPLICATE,
                request_eager_start=True,  # the worker in this process may begin at once, without asking Temporal for work first
            )
        except WorkflowAlreadyStartedError:
            pass  # we crashed before we could note it

    async def pass_on_stops(self) -> None:
        async with as_dispatcher(self.pool) as db:
            rows = await (await db.execute(STOPS, (BATCH,))).fetchall()
        await asyncio.gather(*(self.stop(row) for row in rows))

    async def stop(self, row: Row) -> None:
        try:
            await self.client.get_workflow_handle(workflow_id(row["id"])).cancel()
        except RPCError as error:
            if error.status != RPCStatusCode.NOT_FOUND:
                raise
            # never started, or Temporal no longer knows it: nobody else will end this run
            async with as_tenant(self.pool, row["tenant_id"]) as db:
                await end_run(db, End(RunRef(str(row["tenant_id"]), str(row["id"])), "stopped"))

    async def pass_on_decisions(self) -> None:
        async with as_dispatcher(self.pool) as db:
            rows = await (await db.execute(DECISIONS, (BATCH,))).fetchall()
        await asyncio.gather(*(self.wake(row) for row in rows))

    async def wake(self, row: Row) -> None:
        try:
            await self.client.get_workflow_handle(workflow_id(row["run_id"])).signal(RunWorkflow.decided)
        except RPCError as error:
            if error.status != RPCStatusCode.NOT_FOUND:  # not found: the run has ended, nobody waits for this any more
                raise
        async with as_tenant(self.pool, row["tenant_id"]) as db:
            await db.execute("UPDATE approvals SET told_at = clock_timestamp() WHERE id = %s", (row["id"],))
