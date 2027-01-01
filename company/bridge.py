"""The bridge: a worker of the company, run by the FireBull engine.

The engine's loop (vendor/firebull/loop.py) does the whole task in one go: it plans,
uses its tools, and answers. The Agent protocol of the runtime (agent/agents/shared/run.py)
still holds: one decide, one Decision. The tools the persona may use are enforced by the
engine itself (the `allow` list), not by trust.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]
_VENDOR = _REPO / "vendor"
for _p in (str(_REPO), str(_VENDOR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from firebull import loop as engine_loop  # noqa: E402

from agent.agents.shared.live import SILENT, Live  # noqa: E402
from agent.agents.shared.run import Decision, Place, Run, ToolFailed, ToolResult  # noqa: E402

from .board import LOG_DIR
from .personas import ORDER, by_role, brief_for


def run_card_text(role: str, task: str) -> str:
    return brief_for(role, task)


class FirebullWorker:
    """One worker. `decide` runs the whole card and comes back with its answer."""

    def __init__(self, role: str) -> None:
        self.role = role
        self.persona = by_role(role)

    async def decide(self, run: Run, live: Live = SILENT) -> Decision:
        text = run.task if run.task.strip().startswith("You are working as") else brief_for(self.role, run.task)
        allow = list(self.persona["tools"])
        name = self.persona["name"]
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = LOG_DIR / f"{name.lower()}-{run.id.hex[:8]}.log"

        def log(line: str) -> None:
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")

        def work() -> str:
            return engine_loop.run(text, max_steps=int(self.persona.get("max_steps") or 40), allow=allow,
                                   verbose=True, log=log, state_path=str(log_path.with_suffix(".state.json")))

        try:
            answer = await asyncio.to_thread(work)
        except Exception as error:  # the card must never hang the run: the state goes on the board
            answer = f"Blocked: yes. The engine could not finish the card: {error}"
        answer = (answer or "").strip() or "No answer came back. The log has the steps."
        return Decision(f"{name} worked on: {run.task[:80]}", [], answer,
                        {"worker": name, "role": self.role, "log": str(log_path)})

    async def use(self, run: Run, tool: str, input: dict[str, Any], at: Place) -> ToolResult:
        raise ToolFailed("the engine runs its tools inside the task; there are no separate tool calls")


def workers_by_role() -> dict[str, FirebullWorker]:
    return {role: FirebullWorker(role) for role in ORDER}
