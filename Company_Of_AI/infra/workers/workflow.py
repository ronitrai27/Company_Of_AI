"""One run: decide, use the tools, decide again, until there is an answer.

Temporal replays this code after a crash, so nothing in here may touch the network, the clock or the database.
That all happens in steps.py. Only ids go through here: Temporal's history holds no messages and no results.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, ApplicationError, is_cancelled_exception

with workflow.unsafe.imports_passed_through():
    from steps import MAX_TRIES, MAY_NOT, End, RunRef, StepRef, Steps

MAX_TURNS = 200  # a run that never ends is stopped here. Real budgets come with the Manager

QUICK: dict[str, Any] = {  # only the database: tried again until it is back
    "start_to_close_timeout": timedelta(seconds=30),
    "retry_policy": RetryPolicy(maximum_interval=timedelta(seconds=10)),
}
WORK: dict[str, Any] = {
    "start_to_close_timeout": timedelta(minutes=30),
    "heartbeat_timeout": timedelta(seconds=10),  # this long after a crash, another worker takes the step
    "retry_policy": RetryPolicy(maximum_interval=timedelta(seconds=10), maximum_attempts=MAX_TRIES),
    "cancellation_type": workflow.ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
}


@workflow.defn(name="run")
class RunWorkflow:
    def __init__(self) -> None:
        self.decisions = 0

    @workflow.signal
    def decided(self) -> None:
        """The founder accepted or rejected something. What it was is in the database (`approvals`)."""
        self.decisions += 1

    @workflow.run
    async def run(self, ref: RunRef, turn: int = 1) -> None:
        try:
            if turn == 1 and not await self.begin(ref):
                return
            end = await self.work(ref, turn)
        except (asyncio.CancelledError, ActivityError) as error:
            if is_cancelled_exception(error):
                end = End(ref, "stopped")
            elif isinstance(error.__cause__, ApplicationError) and error.__cause__.type == MAY_NOT:
                end = End(ref, "failed", f"Stopped: {error.__cause__.message}.")
            else:
                end = End(ref, "failed", "A step failed too many times. The worker's log says why.")
        await workflow.execute_activity_method(Steps.finish, end, **QUICK)

    async def begin(self, ref: RunRef) -> bool:
        """A local activity: it only writes one row, so it runs in this process and saves two trips to Temporal while the
        founder is waiting. `patched`: runs that started before this change replay the old way."""
        if workflow.patched("begin-here"):
            return await workflow.execute_local_activity_method(Steps.begin, ref, **QUICK)
        return await workflow.execute_activity_method(Steps.begin, ref, **QUICK)

    async def work(self, ref: RunRef, turn: int) -> End:
        while turn <= MAX_TURNS:
            tools = await workflow.execute_activity_method(Steps.decide, StepRef(ref, turn, 0), **WORK)
            if tools == 0:
                return End(ref, "done")
            await asyncio.gather(*(self.use_tool(StepRef(ref, turn, place)) for place in range(1, tools + 1)))
            turn += 1
            if workflow.info().is_continue_as_new_suggested():  # a long history gets slow: go on with an empty one
                workflow.continue_as_new(args=[ref, turn])
        return End(ref, "failed", f"Stopped after {MAX_TURNS} rounds without an answer.")

    async def use_tool(self, step: StepRef) -> None:
        """Waiting for the founder costs nothing: no worker is busy, and it survives a restart. Afterwards the step is
        done again. If they did not answer in time, policy then cancels it."""
        while True:
            seen = self.decisions
            seconds = await workflow.execute_activity_method(Steps.use_tool, step, **WORK)
            if not seconds:
                return
            try:
                await workflow.wait_condition(lambda seen=seen: self.decisions > seen, timeout=timedelta(seconds=seconds))
            except TimeoutError:
                pass
