"""Which tools an agent gets: the ones shared/tools.json gives its role, and for apps only those the founder left on.

An agent also sees tools that wait for the founder's yes: then policy says no, and the agent can tell the founder.
This decides what the model is shown. server/policy checks again on every call, and that check is the one that counts.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from pathlib import Path

from langchain_core.tools import BaseTool

from .gmail import gmail_tools
from .googledocs import googledocs_tools
from .gtm import gtm_tools
from .notion import notion_tools
from .policy import Caller, Policy
from .research import research_tools
from .search import web_tools

LIST = Path(__file__).resolve().parents[4] / "shared" / "tools.json"

# What the tools of the Manager are good for. An app is only offered to a model when the company has it connected: `usable`.
GOOD_FOR = {
    "gmail": "emails people wrote to us, drafts, labels, invoices, and the email addresses of people",
    "notion": "the company's own boards and lists of leads, customers, tasks and research, and pages with plans and notes",
    "googledocs": "the company's written documents: specs, reports, proposals, contracts and meeting notes, and who can open them",
    "googlecalendar": "the calendar: meetings, free times, and who is invited",
    "calendly": "booking links, who booked a time, and cancelled meetings",
    "googlesheets": "spreadsheets: reading, adding and changing rows",
    "fathom": "notes, transcripts and action items of recorded meetings",
    "web": "the public web: weather, news, prices, other companies, papers, places",
}

__all__ = ["GOOD_FOR", "Caller", "Policy", "names_for", "tools_for", "usable"]


def usable(linked: Mapping[str, str] | None) -> list[str]:
    """The apps we have tools for that are connected, and the web. When nobody could look it up, all of them: a call to
    an app that is not connected fails and says so."""
    return [app for app in GOOD_FOR if app == "web" or linked is None or linked.get(app) == "connected"]


def names_for(role: str, apps: Mapping[str, Collection[str]]) -> set[str]:
    """Names from shared/tools.json. apps: app -> the tools that are on (agent_versions.apps). An app that is missing
    was never changed: then the Manager has everything but delete, an app for specialists only is on for reading,
    `free_for` tools are on, and everyone else has nothing."""
    names = set()
    for tool in json.loads(LIST.read_text(encoding="utf-8"))["tools"]:
        for_role = tool["roles"] == "all" or role.lower() in [r.lower() for r in tool["roles"]]
        for_app = "app" not in tool or (
            tool["name"] in apps[tool["app"]]
            if tool["app"] in apps
            else (role.lower() == "manager" and tool["kind"] != "delete")
            or role in tool.get("free_for", [])
            or (tool["roles"] != "all" and "Manager" not in tool["roles"] and tool["kind"] == "read")
        )
        if for_role and for_app:
            names.add(tool["name"])
    return names


def tools_for(policy: Policy, caller: Caller, role: str, apps: Mapping[str, Collection[str]]) -> list[BaseTool]:
    names = names_for(role, apps)
    return [
        *web_tools(policy, caller, names),
        *(t for make in (gmail_tools, notion_tools, googledocs_tools, research_tools) for t in make(policy, caller) if t.name in names),
        *gtm_tools(policy, caller, names, LIST),
    ]
