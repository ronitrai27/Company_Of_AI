"""The manager (ROX): after a round of work, reads the whiteboard and decides what is next.

The planner turns a goal into the first cards. The manager closes the loop: it reads every
card's state and result, retries blocked work when another approach could work, and hands
out follow-up cards when the goal needs more. It never reopens a done card.
"""

from __future__ import annotations

import json

from .board import Board
from .personas import ORDER
from .planner import _json_of, cards_from

MAX_NEW = 3

SYSTEM = """You are the manager of a small AI company (Aikya). Below is the whiteboard after
a round of work: every card with its state and what came back.
Decide what happens next. Rules:
- A done card never reopens.
- A blocked card gets a retry card only when a different approach could work; the goal says what to change.
- A done card gets a follow-up card only when the goal clearly needs more work.
- At most %d new cards this round. If nothing needs doing, return an empty list.
Answer with JSON only: {"new_cards": [{"for_role": "...", "title": "...", "goal": "...", "done_when": ["..."], "deadline": ""}], "notes": "one line why"}
Roles: %s. No text outside the JSON.""" % (MAX_NEW, ", ".join(ORDER))


def review(goal: str, chat, board: Board, memories: list[str] | None = None) -> list:
    """One manager round: the board's lines in, at most MAX_NEW new cards out. A bad answer adds nothing."""
    lines = [card.line() for card in board.all()]
    if not lines:
        return []
    user = (f"Goal: {goal}\n\n" if goal else "") + "\n".join(lines)
    if memories:
        user += "\n\nCompany memory:\n" + "\n".join(f"- {row}" for row in memories)
    try:
        parsed = _json_of(chat(SYSTEM, user))
    except (ValueError, json.JSONDecodeError):
        return []
    rows = {"cards": (parsed.get("new_cards") or [])[:MAX_NEW]}
    return cards_from(rows)
