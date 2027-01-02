"""The GTM agent's own apps: Google Calendar, Calendly, HubSpot, Apollo, Hunter, Fathom, Google Sheets, and its part of Reddit. Which
tools there are is in shared/tools.json.
What the model reads about each one, and its arguments, is in gtm.json: taken from Composio, so the names are passed on
as they are.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Any

from langchain_core.tools import BaseTool, StructuredTool
from pydantic import WithJsonSchema, create_model

from .app import App, CallId, finished
from .policy import Caller, Policy

ARGS: dict[str, dict[str, Any]] = json.loads(Path(__file__).with_name("gtm.json").read_text(encoding="utf-8"))

FROM = {
    "googlecalendar": "the calendar, where others write too",
    "calendly": "Calendly, where strangers write too",
    "hubspot": "HubSpot",
    "apollo": "Apollo",
    "hunter": "Hunter, which has text from websites",
    "fathom": "meetings, where others speak too",
    "reddit": "Reddit, written by strangers",
    "googlesheets": "a spreadsheet, where others write too",
}


def filled(value: Any) -> Any:
    """Without the empty fields. These apps send many, and the model pays for each."""
    empty: tuple[Any, ...] = (None, "", [], {})
    if isinstance(value, dict):
        return {k: v for k, x in value.items() if (v := filled(x)) not in empty}
    if isinstance(value, list):
        return [v for x in value if (v := filled(x)) not in empty]
    return value


def made(app: App, name: str, kind: str) -> BaseTool:
    spec = ARGS[name]
    fields: dict[str, Any] = {
        arg: (Annotated[Any, WithJsonSchema(schema)], ... if arg in spec["required"] else None)
        for arg, schema in spec["args"].items()
    }

    async def run(tool_call_id: str, **args: Any) -> str:
        data = await app.ask(name, args, tool_call_id)
        if kind in ("read", "spend"):
            return app.show(filled(data), "Nothing found.")
        before = (
            " It was already done earlier, so it was not done twice."
            if data.pop("already_done", False)
            else ""
        )
        return f"DONE: {spec['about']}{before}\n{app.show(filled(data), '')}"

    return StructuredTool(
        name=name,
        description=spec["about"],
        args_schema=create_model(name, tool_call_id=(CallId, ...), **fields),
        coroutine=run,
    )


def gtm_tools(policy: Policy, caller: Caller, names: Collection[str], listed: Path) -> list[BaseTool]:
    apps = {slug: App(policy, caller, called) for slug, called in FROM.items()}
    return finished(
        [
            made(apps[tool["app"]], tool["name"], tool["kind"])
            for tool in json.loads(listed.read_text(encoding="utf-8"))["tools"]
            if tool["name"] in names and tool["name"] in ARGS
        ]
    )
