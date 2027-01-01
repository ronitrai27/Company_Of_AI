"""What the founder sees while an agent is still busy: its thoughts and its words, the moment they come from the model.

Nothing here waits: every method only hands the text on. The worker (infra/workers/live.py) brings it to the screen.
What counts is the Decision that is saved at the end. If words get lost on the way, the saved row repairs it.
"""

from __future__ import annotations

from typing import Protocol


class Live(Protocol):
    def thought(self, text: str) -> None:
        """A piece of the summary the model gives of its reasoning."""

    def said(self, text: str) -> None:
        """A piece of the answer."""

    def again(self) -> None:
        """A new model call begins: what was said until now is not the answer. The thoughts stay."""


class Silent:
    """For tests, and for calls whose text is not for people."""

    def thought(self, text: str) -> None: ...
    def said(self, text: str) -> None: ...
    def again(self) -> None: ...


SILENT = Silent()


class Held:
    """Keeps the words back until it is sure that they are the answer:
    - until `open` is called, for an answer that was started before we knew that we need one
    - while they could still become `secret`, a word that is meant for our code, such as LOOK
    """

    def __init__(self, live: Live, secret: str, is_open: bool = False) -> None:
        self.live, self.secret, self.is_open = live, secret, is_open
        self.waiting, self.passed = "", False

    def open(self) -> None:
        self.is_open = True
        self.said("")

    def said(self, text: str) -> None:
        self.waiting += text
        if not self.is_open:
            return
        self.passed = self.passed or not self.secret.startswith(self.waiting.strip(" .\n"))
        if self.passed and self.waiting:
            self.live.said(self.waiting)
            self.waiting = ""

    def thought(self, text: str) -> None:
        if self.is_open:
            self.live.thought(text)

    def again(self) -> None:
        self.waiting, self.passed = "", False
        if self.is_open:
            self.live.again()
