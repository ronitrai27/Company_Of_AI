"""The GTM agent. It talks, works in the apps that are connected, and hunts for leads: several places at the same time,
then it saves what it found, fills the gaps and searches again (prompts.py says how, leads.py does the sorting).

One call of `decide` is one step. Tools that it asks for in one step run at the same time. What it needs to know about the
steps before is in `run`, never in here.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Protocol

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import ValidationError

from ..shared import loop
from ..shared.brain import LOW, Brain, MayNotThink
from ..shared.live import SILENT, Live
from ..shared.run import Decision, MayNotGoOn, Place, Run, ToolCall, ToolFailed, ToolResult
from ..shared.tools import Caller, Policy
from . import prompts
from .leads import SAVE_LEADS, Save, merged, table, told

MOST_CALLS = 30
ANSWER_TOKENS = 8_000  # a list of fifty leads is long
OLDER = 4_000  # characters kept of a tool's answer from an earlier turn. What mattered in it is in the saved list by then


class LeadFiles(Protocol):
    async def save(self, run: Run, title: str, rows: str) -> str | None:
        """Writes the run's list to the Vault and returns the file's name."""


class Gtm:
    def __init__(self, policy: Policy, brain: Brain, files: LeadFiles) -> None:
        self.policy, self.brain, self.files = policy, brain, files

    async def decide(self, run: Run, live: Live = SILENT) -> Decision:
        at = Caller(run.tenant_id, run.id, loop.turn_of(run), 0)
        notes = loop.notes_of(run)
        linked = notes["linked"] if "linked" in notes else await self.policy.linked(run.tenant_id)
        run = replace(run, linked=linked)  # type: ignore[arg-type]
        used = loop.tools_used(run)
        talk = loop.messages(run, prompts.system(run))
        shorten(talk, last=sum(s.turn == used[-1].turn for s in used) if used else 0)
        tools: list[BaseTool] = []
        if len(used) < MOST_CALLS:
            tools = [save_tool(), *(
                tool for name, tool in loop.tools_of(self.policy, run, at).items()
                if loop.app_of(name) == "web" or run.linked is None or run.linked.get(loop.app_of(name)) == "connected"
            )]  # fmt: skip
        else:
            talk.append(("user", prompts.ENOUGH))  # type: ignore[arg-type]
        try:
            reply = await self.brain.think(at, talk, tools, most_out=ANSWER_TOKENS, model=run.work_model, effort=LOW, live=live)
        except MayNotThink as why:
            raise MayNotGoOn(str(why)) from why
        calls = [titled(call) for call in loop.calls_in(reply)]
        said = reply.text.strip()
        line = (said or ("Looked at that, now the next part" if used else "Getting to work")) if calls else "Done"
        return Decision(line, calls, "" if calls else said, {"linked": run.linked},
                        at.spent.tokens_in, at.spent.tokens_out, at.spent.tokens_thinking, at.spent.usd)  # fmt: skip

    async def use(self, run: Run, tool: str, input: dict[str, Any], at: Place) -> ToolResult:
        if tool != SAVE_LEADS:
            return await loop.use(self.policy, run, tool, input, at)
        try:
            now = Save.model_validate(input)
        except ValidationError as error:
            raise ToolFailed(f"FAILED: {str(error)[:400]}") from error
        before = [saved(s.input) for s in loop.tools_used(run) if s.tool == SAVE_LEADS and s.status != "failed"]
        lists = [s for s in before if s] or [now]
        leads, doubles = merged([*(s.leads for s in lists), now.leads])
        name = await self.files.save(run, lists[0].title, table(leads))
        if not name:
            raise ToolFailed("FAILED: the list could not be saved in the Vault")
        return ToolResult(told(name, leads, doubles))


def saved(input: dict[str, Any] | None) -> Save | None:
    try:
        return Save.model_validate(input)
    except ValidationError:
        return None


def save_tool() -> BaseTool:
    """Only for the model to see: `use` does the work."""
    return StructuredTool(
        name=SAVE_LEADS,
        description="Save the leads you found to the list. It merges doubles and says who still has no contact.",
        args_schema=Save,
        func=lambda **_: "",
    )


def titled(call: ToolCall) -> ToolCall:
    if call.tool != SAVE_LEADS:
        return call
    return replace(call, title=f"Save {len(call.input.get('leads') or [])} leads")


def shorten(talk: list[Any], last: int) -> None:
    """Every answer is read again on every turn. The ones of the last turn stay whole, older ones are cut."""
    answers = [n for n, message in enumerate(talk) if isinstance(message, ToolMessage)]
    for n in answers[: len(answers) - last]:
        text = str(talk[n].content)
        if len(text) > OLDER:
            talk[n] = ToolMessage(text[:OLDER] + "\n[cut]", tool_call_id=talk[n].tool_call_id)
