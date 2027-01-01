"""What happened behind one spoken answer: what was decided, which tool was used, what came back, the time and the tokens.

It is saved with the talk as the steps of its run (chat.py), so the side panel shows it like the trace of a written message. Work is
not here: that is a run of the worker, which writes its own steps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any


def now() -> datetime:
    return datetime.now(UTC)


@dataclass
class Step:
    """One line of the trace: something decided, or a tool that was used."""

    turn: int
    place: int  # 0: decided. 1, 2, ...: the tools used after it
    title: str
    tool: str | None = None
    input: dict[str, Any] | None = None
    output: str = ""
    status: str = ""  # empty while it goes on. Saved like that, it was cut off
    tokens_in: int = 0
    tokens_out: int = 0
    began: datetime = field(default_factory=now)
    ended: datetime | None = None

    def end(self, title: str = "", status: str = "done") -> None:
        self.title, self.status, self.ended = title or self.title, status, now()

    def count(self, usage: Any) -> None:
        """What a model says it took (`usage` of an OpenAI-shaped answer)."""
        if usage:
            self.tokens_in, self.tokens_out = usage.prompt_tokens, usage.completion_tokens


class Trace:
    def __init__(self) -> None:
        self.steps: list[Step] = []

    def decision(self, title: str) -> Step:
        turn = self.steps[-1].turn + 1 if self.steps else 1
        return self._add(Step(turn, 0, title))

    def tool(self, name: str, title: str, input: dict[str, Any] | None = None) -> Step:
        last = self.steps[-1] if self.steps else None
        turn, place = (last.turn, last.place + 1) if last else (1, 1)
        return self._add(Step(turn, place, title, name, input))

    def _add(self, step: Step) -> Step:
        self.steps.append(step)
        return step
