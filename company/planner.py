"""The plan: a goal from the founder becomes one to three cards, each with a role.

Same shape the Manager writes through add_card (agent/agents/manager/card.py), decided here
by the engine's model so the company can run without the policy server.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime

from .board import Card
from .personas import DEFAULT_ROLE, ORDER

MOST_CARDS = 3

SYSTEM = """You plan the work of a small AI company (Aikya). The founder gives a goal.
Break it into at most three cards, each one task one agent can finish alone. For each card:
for_role (one of the roles below, the one whose work it is), title (max 120 chars), goal
(what exactly to do), done_when (1 to 6 concrete, checkable conditions), deadline ("" when none).
Answer with JSON only: {"cards": [{"for_role": "...", "title": "...", "goal": "...", "done_when": ["..."], "deadline": ""}]}
Roles: %s. No text outside the JSON.""" % ", ".join(ORDER)


def _json_of(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("the planner did not answer with JSON")
    return json.loads(match.group(0))


def cards_from(plan: dict, goal: str = "") -> list[Card]:
    cards = []
    for row in (plan.get("cards") or [])[:MOST_CARDS]:
        role = row.get("for_role") if row.get("for_role") in ORDER else DEFAULT_ROLE
        title = " ".join(str(row.get("title") or "").split())[:120] or "Work for the company"
        done_when = [str(d).strip() for d in (row.get("done_when") or []) if str(d).strip()][:6] or [title]
        cards.append(Card(title=title, for_role=role, goal=str(row.get("goal") or title),
                          done_when=done_when, deadline=str(row.get("deadline") or "")))
    if not cards and goal:  # nothing may get lost: the founder's own words are the card
        title = " ".join(goal.split())[:120]
        cards.append(Card(title=title, for_role=DEFAULT_ROLE, goal=goal, done_when=[title]))
    return cards


def plan(goal: str, chat) -> list[Card]:
    """One planner call. `chat` is a callable(system, user) -> text, so tests can stand in."""
    try:
        parsed = _json_of(chat(SYSTEM, f"Founder: {goal}"))
    except (ValueError, json.JSONDecodeError):  # a bad answer never loses the founder's words
        parsed = {}
    return cards_from(parsed, goal)
