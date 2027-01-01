"""The whiteboard. Cards on it, each with a state. A file under workspace/, so the
company runs without the server: the same schema the Postgres table has (db/migrations)."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOARD_DIR = ROOT / "workspace" / "company"
STANDUP_DIR = BOARD_DIR / "standups"
LOG_DIR = BOARD_DIR / "logs"

OPEN, WORKING, DONE, BLOCKED, CANCELLED = "open", "working", "done", "blocked", "cancelled"


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


@dataclass
class Card:
    title: str
    for_role: str
    goal: str
    done_when: list[str] = field(default_factory=list)
    deadline: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = OPEN
    status_reason: str = ""
    result: str = ""
    worker: str = ""
    created_at: str = field(default_factory=now)
    updated_at: str = field(default_factory=now)

    def line(self) -> str:
        """One line for the standup and the run.board field."""
        marks = {"open": "open", "working": "working", "done": "done", "blocked": "blocked", "cancelled": "cancelled"}
        head = f"[{marks.get(self.status, self.status)}] {self.title} ({self.for_role or 'unassigned'})"
        if self.result:
            return f"{head}: {self.result[:200]}"
        return head


class Board:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or (BOARD_DIR / "whiteboard.json")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> list[Card]:
        if not self.path.exists():
            return []
        return [Card(**row) for row in json.loads(self.path.read_text(encoding="utf-8"))]

    def _write(self, cards: list[Card]) -> None:
        self.path.write_text(json.dumps([asdict(c) for c in cards], indent=1, ensure_ascii=False), encoding="utf-8")

    def add(self, cards: list[Card]) -> list[str]:
        here = self._read()
        here.extend(cards)
        self._write(here)
        return [c.id for c in cards]

    def all(self) -> list[Card]:
        return self._read()

    def pending(self) -> list[Card]:
        return [c for c in self._read() if c.status in (OPEN, BLOCKED)]

    def claim(self, card_id: str, worker: str) -> None:
        self._patch(card_id, status=WORKING, worker=worker)

    def finish(self, card_id: str, ok: bool, result: str, reason: str = "") -> None:
        self._patch(card_id, status=DONE if ok else BLOCKED, result=result, status_reason=reason)

    def cancel(self, card_id: str, reason: str = "founder asked") -> None:
        self._patch(card_id, status=CANCELLED, status_reason=reason)

    def _patch(self, card_id: str, **fields) -> None:
        cards = self._read()
        for c in cards:
            if c.id == card_id:
                for key, value in fields.items():
                    setattr(c, key, value)
                c.updated_at = now()
        self._write(cards)

    def summary(self) -> str:
        return "\n".join(c.line() for c in self._read()) or "the whiteboard is empty"
