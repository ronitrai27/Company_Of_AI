"""Who does the work of which role. A new agent: its own folder next to manager/, and one line in infra/workers/worker.py."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .shared.live import SILENT, Live
from .shared.run import Agent, Decision, Place, Run, ToolFailed, ToolResult

NOBODY = "I don't take work directly yet. Tell the Manager what you need, and it goes on the whiteboard."


class Team:
    """The worker talks to this. It passes every step on to the agent with the role of the run."""

    def __init__(self, agents: Mapping[str, Agent]) -> None:
        self.agents = agents

    async def decide(self, run: Run, live: Live = SILENT) -> Decision:
        agent = self.agents.get(run.role)
        return await agent.decide(run, live) if agent else Decision("The Manager takes this", answer=NOBODY)

    async def use(self, run: Run, tool: str, input: dict[str, Any], at: Place) -> ToolResult:
        agent = self.agents.get(run.role)
        if not agent:
            raise ToolFailed("nobody has this role")
        return await agent.use(run, tool, input, at)
