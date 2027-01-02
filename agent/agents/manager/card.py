"""The add_card tool. The model fills in a few details, and that is all it does. Saving the card, telling the founder,
walking to the whiteboard and writing it there is code: infra/workers/context.py and client/src/modules/board/.
"""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel, Field

from ..shared.run import Run, ToolCall
from .history import Days
from .prompts import ROLES

ADD_CARD = "add_card"
MOST_CARDS = 3


class Card(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    for_role: str = ""  # which kind of agent fits. Nobody has to have it yet
    goal: str
    done_when: list[str] = Field(min_length=1, max_length=6)
    deadline: str = ""  # with the time zone. Empty: the founder named none


class Cards(Protocol):
    async def add(self, run: Run, call_id: UUID, card: Card) -> None:
        """Saves it on the whiteboard. A second time with the same call_id changes nothing."""

    async def look(self, run: Run, days: Days) -> str:
        """The cards that were done or added in these days."""


def schema() -> dict[str, Any]:
    text = {"type": "string"}
    card = {"title": text, "for_role": {"type": "string", "enum": list(ROLES)}, "goal": text, "done_when": {"type": "array", "items": text}, "deadline": text}
    cards = {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": list(card), "properties": card}}
    gap = {"type": "object", "additionalProperties": False, "required": ["app", "part"], "properties": {"app": text, "part": text}}
    fields = {"not_connected": {"type": "array", "items": gap}, "cards": cards}  # in this order: first what is left out
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


def cards_from(plan: dict[str, Any], run: Run) -> tuple[list[Card], list[str]]:
    """Checks what the model wrote. Returns the cards, and the apps that are needed and not connected."""
    # models also list what is connected. "Google Calendar" and googlecalendar are the same app
    here = {"web", "vault", "thevault", *(app for app, state in (run.linked or {}).items() if state == "connected")}
    missing = [m for m in plan["not_connected"] if run.linked is not None and "".join(filter(str.isalnum, m["app"].lower())) not in here]
    names = list(dict.fromkeys(m["app"] for m in missing))
    left_out = "; ".join(f"{m['app']}: {m['part']}" for m in missing)
    written = plan["cards"][:MOST_CARDS]
    if not written and not missing:  # nothing may get lost: then the founder's own words are the card
        written = [{"title": run.task, "for_role": "", "goal": run.task, "done_when": [], "deadline": ""}]
    cards = []
    for c in written:
        title = " ".join(c["title"].split())[:120] or run.task[:120]
        # a card with a part that can't be done would never be finished
        done_when = [d for d in c["done_when"] if d.strip() and not any(n.lower() in d.lower() for n in names)][:6]
        goal = c["goal"] + (f"\n\nNot part of this card, because it is not connected: {left_out}." if left_out else "")
        deadline = in_time(c["deadline"], run.asked_at)
        cards.append(Card(title=title, for_role=c["for_role"], goal=goal, done_when=done_when or [title], deadline=deadline))
    return cards, names


def in_time(said: str, asked: datetime) -> str:
    """ "2026-01-31" is the end of that day, where the founder is. What is not a date, or is over, is no deadline."""
    try:
        when = datetime.fromisoformat(said) if "T" in said else datetime.combine(date.fromisoformat(said), time(23, 59))
    except ValueError:
        return ""
    when = when if when.tzinfo else when.replace(tzinfo=asked.tzinfo)
    return when.isoformat() if when > asked else ""


def call(card: Card) -> ToolCall:
    return ToolCall(f"Add a card: {card.title}", ADD_CARD, card.model_dump())


def due(card: Card) -> str:
    when = datetime.fromisoformat(card.deadline)
    return f"{when:%A} {when.day} {when:%B}" + (f", {when:%H:%M}" if (when.hour, when.minute) != (23, 59) else "")


def tell(saved: list[Card], not_saved: list[str], missing: list[str]) -> str:
    """What the founder hears. From code, so it says exactly what happened."""
    said = []
    if saved:
        titles = " and ".join(f"“{c.title}”" + (f", due {due(c)}," if c.deadline else "") for c in saved)
        said.append(f"I put {titles} on the whiteboard. Nobody has started on {'it' if len(saved) == 1 else 'them'} yet.")
    if not_saved:
        said.append(f"I could not save {' and '.join(f'“{t}”' for t in not_saved)}. Please tell me again.")
    if missing:
        apps, many = " and ".join(missing), len(missing) > 1
        said.append(f"{'The ' + apps + ' part has' if saved else 'This has'} to wait, because {apps} {'are' if many else 'is'} not connected.")
    return " ".join(said)
