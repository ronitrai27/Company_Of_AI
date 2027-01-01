"""An action that has to wait for the founder.

server/policy decides that it waits, and keeps exactly what would be sent. The tool then calls LangGraph's `interrupt`
(tools/app.py), which stops it in the middle, and `run` hands that to the worker as `Waits`. The worker saves it and
sleeps. After the founder's answer the same tool starts again from its beginning, as LangGraph does after an interrupt,
and policy lets the same call through or says why not.

There is no LangGraph checkpointer: the steps in our own database are the memory, so a chat is never kept twice, and
stays behind the walls between companies.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import TypedDict

from langchain_core.tools import BaseTool
from langgraph.graph import START, StateGraph

from .run import PastStep, Waits
from .tools.policy import NoAnswer

MOST_ABOUT = 5_000  # characters

# Some actions name only an id, and nobody can say yes to an id. The argument of the tool -> what to open for the founder,
# and how the card calls it
OPEN = {
    "draft_id": ("gmail_read_draft", "Draft"),
    "email_id": ("gmail_read", "Email"),
    "email_ids": ("gmail_read", "Email"),
    "thread_id": ("gmail_read_thread", "Conversation"),
    "document_id": ("googledocs_about", "Document"),
    "row_id": ("notion_read_row", "Row"),
    "page_id": ("notion_read_row", "Page"),
    "to_page_id": ("notion_read_row", "Goes under"),
    "parent_id": ("notion_read_row", "Goes under"),
    "parent_page_id": ("notion_read_row", "Goes under"),
    "database_id": ("notion_read_database", "Database"),
}
MOST_OPENED = 5  # of a list of ids
NOT_NEEDED = {"id", "unread", "shared", "createdTime", "displayName"}


class Said(TypedDict, total=False):
    text: str


async def run(tool: Callable[[], Awaitable[str]], look: Callable[[], Awaitable[str]]) -> str:
    """The answer of the tool. Raises Waits when the founder has to accept it first."""

    async def act(_: Said) -> Said:
        return {"text": await tool()}

    graph = StateGraph(Said).add_node("act", act).add_edge(START, "act").compile()
    done = await graph.ainvoke({}, version="v2")
    if done.interrupts:
        asked = done.interrupts[0].value  # what App.ask gave to `interrupt`
        about = "\n\n".join(filter(None, [asked["about"], await look()]))
        raise Waits(asked["seconds"], about[:MOST_ABOUT])
    return str(done.value["text"])


async def look(tools: Mapping[str, BaseTool], args: Mapping[str, object], call_id: str, steps: Sequence[PastStep] = ()) -> str:
    """What is behind the ids, read by our code from the app itself. Never the words of the model. What can't be read is
    left out: the founder still sees the action."""
    found = []
    if block := block_before(steps, args.get("block_id")):
        found.append("Is there now\n" + "\n".join(lines(block[0])))
        args = {**args, "page_id": block[1]}
    for name, (opens, title) in OPEN.items():
        ids = args.get(name) or []
        if opens not in tools:
            continue
        for id in (ids if isinstance(ids, list) else [ids])[:MOST_OPENED]:
            # the name of its id argument is the same as ours, except for lists and for places in Notion
            argument = {"gmail_read": "email_id", "notion_read_row": "row_id"}.get(opens, name)
            call = {"type": "tool_call", "id": f"{call_id}:about:{id}", "name": opens, "args": {argument: id}}
            try:
                text = str((await tools[opens].ainvoke(call)).content)
            except (ValueError, NoAnswer):
                continue
            if not text.startswith("FAILED"):
                found.append(f"{title}\n{readable(text.split('\n', 1)[-1])}")  # without our warning for models
    return "\n\n".join(found)


def block_before(steps: Sequence[PastStep], id: object) -> tuple[object, object] | None:
    """A block of a Notion page as it is now, and its page. No tool opens one block, but the agent only knows its id
    from the list of blocks it has just read, and that answer is saved."""
    for step in reversed(steps):
        if id and step.tool == "notion_list_blocks" and step.status == "done":
            start = (step.output or "").find(f'{{"block_id": {json.dumps(id)}')
            try:
                if start >= 0:
                    return json.JSONDecoder().raw_decode(step.output or "", start)[0], (step.input or {}).get("page_id")
            except ValueError:  # the list was too long and is cut off inside this block
                continue
    return None


def readable(text: str) -> str:
    """The answer of a tool as lines a person reads: "from: Asha". Ids and empty fields are left out."""
    try:
        return "\n".join(lines(json.loads(text)))
    except ValueError:
        return text


def lines(value: object, name: str = "") -> list[str]:
    if isinstance(value, dict):
        return [line for key, inside in value.items() if key not in NOT_NEEDED and not key.endswith("_id") for line in lines(inside, key)]
    if isinstance(value, list):
        return [line for inside in value for line in lines(inside, name)]
    return [f"{name}: {value}" if name else str(value)] if value not in (None, "", False) else []
