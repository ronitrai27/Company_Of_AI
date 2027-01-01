"""Working with tools: what an agent has seen so far as messages for the model, and one tool call.

The conversation with the model is not kept anywhere. It is built again from the saved steps, always in the same way,
so the model provider can still use its cache and a crash loses nothing.
"""

from __future__ import annotations

import json
import re

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from . import approval
from .run import PastStep, Place, Run, ToolCall, ToolFailed, ToolResult
from .tools import LIST, Caller, Policy, tools_for

LISTED = {t["name"]: t for t in json.loads(LIST.read_text(encoding="utf-8"))["tools"]}
WEB = {"search": "Search the web", "read_pages": "Read web pages"}  # these two call several tools of the list


def app_of(tool: str) -> str:
    return "web" if tool in WEB else LISTED[tool].get("app", "web")


def only_reads(tool: str) -> bool:
    return tool in WEB or tool in LISTED and LISTED[tool]["kind"] == "read"


def title_of(tool: str, args: dict[str, object]) -> str:
    """The line in the side panel: "Find emails: from Asha"."""
    if tool in WEB:
        return WEB[tool]
    what = args.get("query") or args.get("subject") or args.get("title") or args.get("name")
    return LISTED[tool]["about"] + (f": {what}" if isinstance(what, str) and what else "") if tool in LISTED else tool


def turn_of(run: Run) -> int:
    return max((s.turn for s in run.steps), default=1)


def notes_of(run: Run) -> dict[str, object]:
    """What the decision before this one wrote down."""
    before = [s for s in run.steps if s.place == 0 and s.turn < turn_of(run)]
    return dict(before[-1].input or {}) if before else {}


def tools_used(run: Run) -> list[PastStep]:
    return [s for s in run.steps if s.place > 0]


def messages(run: Run, instructions: str) -> list[AnyMessage]:
    talk: list[AnyMessage] = [SystemMessage(instructions), HumanMessage(run.task)]
    used = tools_used(run)
    for turn in sorted({s.turn for s in used}):
        steps = [s for s in used if s.turn == turn]
        ids = [f"call_{turn}_{s.place}" for s in steps]
        calls = [{"id": id, "name": s.tool or "", "args": s.input or {}} for id, s in zip(ids, steps, strict=True)]
        talk.append(AIMessage("", tool_calls=calls))  # type: ignore[arg-type]
        talk += [ToolMessage(s.output or "", tool_call_id=id) for id, s in zip(ids, steps, strict=True)]
    return talk


def tools_of(policy: Policy, run: Run, at: Caller) -> dict[str, BaseTool]:
    return {t.name: t for t in tools_for(policy, at, run.role, run.apps)}


def calls_in(reply: AIMessage) -> list[ToolCall]:
    return [ToolCall(title_of(c["name"], c["args"]), c["name"], c["args"]) for c in reply.tool_calls]


async def use(policy: Policy, run: Run, name: str, args: dict[str, object], at: Place) -> ToolResult:
    tools = tools_of(policy, run, Caller(run.tenant_id, run.id, at.turn, at.place))
    tool = tools.get(name)
    if not tool:
        raise ToolFailed("FAILED: you don't have this tool")

    async def call() -> str:
        # the id is the same when the step is done again, so policy sees that it is the same call
        message = await tool.ainvoke({"type": "tool_call", "id": str(at.call_id), "name": name, "args": args})
        return str(message.content)

    try:
        text = await approval.run(call, lambda: approval.look(tools, args, str(at.call_id), run.steps))
    except ValueError as error:  # arguments that don't fit: the model may try again
        raise ToolFailed(f"FAILED: {str(error)[:400]}") from error
    if text.startswith("FAILED"):
        raise ToolFailed(text)
    return ToolResult(text, links_in(text) if name in WEB else [])


def links_in(text: str) -> list[dict[str, str]]:
    """The pages in the answer of `search` and `read_pages`: a title, and its address on the next line."""
    found = re.findall(r"^(?:- |## )(.+)\n\s*(https?://\S+)$", text, re.MULTILINE)
    return [{"title": title, "url": url} for url, title in {url: title for title, url in found}.items()]
