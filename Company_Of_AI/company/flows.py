"""The plan flow: a goal becomes a plan file with steps, and every step tracks its state.

File-backed plan flow: the step statuses and
marks, kept small and file-backed so the company runs without a server.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .board import BOARD_DIR

NOT_STARTED, IN_PROGRESS, COMPLETED, BLOCKED = "not_started", "in_progress", "completed", "blocked"
MARKS = {COMPLETED: "[✓]", IN_PROGRESS: "[→]", BLOCKED: "[!]", NOT_STARTED: "[ ]"}
ACTIVE = "active.json"


def _dir(base: Path | None) -> Path:
    return base or BOARD_DIR / "plans"


class Plan:
    """One goal's steps and their states, saved as one JSON file."""

    def __init__(self, goal: str, steps: list[str] | None = None, id: str = "", added: str = ""):
        self.id = id or uuid.uuid4().hex[:12]
        self.goal = goal
        self.added = added or datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        self.steps = [{"text": s, "status": NOT_STARTED} for s in (steps or [])]

    def to_dict(self) -> dict:
        return {"id": self.id, "goal": self.goal, "added": self.added,
                "steps": [{"text": s["text"], "status": s["status"]} for s in self.steps]}

    @classmethod
    def from_dict(cls, data: dict) -> "Plan":
        plan = cls(data.get("goal", ""), id=data.get("id", ""), added=data.get("added", ""))
        plan.steps = [{"text": str(s.get("text", "")), "status": s.get("status", NOT_STARTED)}
                      for s in (data.get("steps") or [])]
        return plan

    def current(self) -> int | None:
        """The first step still active (not started or in progress)."""
        for i, step in enumerate(self.steps):
            if step["status"] in (NOT_STARTED, IN_PROGRESS):
                return i
        return None

    def mark(self, index: int, status: str) -> bool:
        if 0 <= index < len(self.steps) and status in MARKS:
            self.steps[index]["status"] = status
            return True
        return False

    def progress(self) -> str:
        done = sum(1 for s in self.steps if s["status"] == COMPLETED)
        return f"{done}/{len(self.steps)}" if self.steps else "0/0"

    def render(self) -> str:
        lines = [f"Plan {self.id}: {self.goal} ({self.progress()})"]
        lines.extend(f"  {MARKS[s['status']]} {s['text']}" for s in self.steps)
        return "\n".join(lines)

    def save(self, base: Path | None = None) -> Path:
        folder = _dir(base)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.id}.json"
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        (folder / ACTIVE).write_text(self.id, encoding="utf-8")
        return path

    @classmethod
    def load(cls, plan_id: str, base: Path | None = None) -> "Plan | None":
        path = _dir(base) / f"{plan_id}.json"
        if not path.exists():
            return None
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def active_plan(base: Path | None = None) -> Plan | None:
    folder = _dir(base)
    marker = folder / ACTIVE
    if not marker.exists():
        return None
    return Plan.load(marker.read_text(encoding="utf-8").strip(), base)


def start_plan(goal: str, steps: list[str], base: Path | None = None) -> Plan:
    plan = Plan(goal, steps)
    plan.save(base)
    return plan


def append_steps(texts: list[str], base: Path | None = None) -> None:
    """Follow-up cards join the active plan as new steps."""
    plan = active_plan(base)
    if plan and texts:
        plan.steps.extend({"text": t, "status": NOT_STARTED} for t in texts)
        plan.save(base)


def mark_step(title: str, status: str, base: Path | None = None) -> bool:
    """Mark the plan step that matches a card title. An exact match wins."""
    plan = active_plan(base)
    if not plan:
        return False
    wanted = " ".join(title.split()).lower()
    for step in plan.steps:
        if " ".join(step["text"].split()).lower() == wanted:
            step["status"] = status
            plan.save(base)
            return True
    for step in plan.steps:
        if wanted and wanted in " ".join(step["text"].split()).lower():
            step["status"] = status
            plan.save(base)
            return True
    return False
