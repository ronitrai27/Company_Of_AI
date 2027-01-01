"""The work the agent does for you while you talk, as the talking model knows it: where it is, what waits for you, what came out.

It reads the same rows as the side panel, again after every change (NOTIFY "activity", db/0010_runs.sql). It can give work and
stop it. It can't accept anything: only the web app can.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import psycopg

from chat import Chat

log = logging.getLogger("desk")

ENDED = {"done", "failed", "stopped"}
STATES = {
    "queued": "has not started yet",
    "running": "RUNNING NOW",
    "waiting": "WAITS FOR THE USER",
    "done": "finished",
    "failed": "FAILED",
    "stopped": "was stopped",
}
CARD_STATES = {
    "ready": "waiting, nobody has started",
    "in_progress": "in progress",
    "checking": "being checked",
    "delivering": "being handed in",
    "done": "done",
    "needs_approval": "waits for the user's yes",
}
SHOWN = 5
LOOK_AGAIN_S = 5  # Postgres wakes us at once; this is for when that message got lost
TOGETHER_S = 0.1  # changes this close to each other are read in one go
SORRY = "What the user just asked could not be saved, so nobody works on it. They should say it again."


@dataclass
class Job:
    id: UUID
    task: str
    status: str
    result: str
    began: float
    steps: list[dict[str, Any]]
    asks: list[dict[str, Any]]

    def line(self) -> str:
        now = time.time()
        steps = [step for step in self.steps if step["kind"] == "tool"]
        done = [step["title"] for step in steps if step["status"] == "done"]
        failed = [f"{step['title']} (reason: {step['why'] or 'unknown'})" for step in steps if step["status"] == "failed"]
        parts = [f'"{self.task[:300]}" {STATES[self.status]}']
        if self.status == "running":
            running = [f"{step['title']}, for {now - (step['began'] or now):.0f} seconds" for step in steps if step["status"] == "running"]
            parts.append(f"now: {'; '.join(running) or 'thinking about the next step'}")
        if self.status not in ENDED:
            parts.append(f"asked {now - self.began:.0f} seconds ago")
        parts.append(f"finished steps: {'; '.join(done) or 'none'}")
        if failed:
            parts.append(f"failed steps: {'; '.join(failed)}")
        parts += [f"NEEDS ACCEPT OR REJECT ON THE SCREEN: {ask['title']}. {ask['about']} {ask['args']}" for ask in self.asks]
        if self.status in ENDED:
            parts.append(f"{'why it failed' if self.status == 'failed' else 'what came out'}: {self.result[:2500] or 'nothing'}")
        return " | ".join(parts)


def card_line(card: dict[str, Any]) -> str:
    parts = [CARD_STATES.get(card["status"], card["status"])]
    if card["why"]:
        parts.append(f"reason: {card['why'][:300]}")
    if card["checked"]:
        parts.append(f"{card['checked']} of {card['points']} points finished")
    parts.append(f"done by {card['owner']}" if card["owner"] else f"fits {card['role']}, nobody has it yet")
    if card["deadline"]:
        parts.append(f"{'LATE, was due' if card['late'] else 'due'} {card['deadline'].astimezone():%A %d %B, %H:%M}")
    return f'- "{card["title"]}": {"; ".join(parts)}'


class Desk:
    def __init__(self, chat: Chat, database_url: str) -> None:
        self.chat, self.url = chat, database_url
        self.since = datetime.now(UTC)
        self.jobs: list[Job] = []
        self.told: set[str] = set()
        self.problems: list[str] = []

    async def run(self) -> None:
        while True:
            try:
                await self._follow()
            except (psycopg.Error, OSError) as error:
                log.warning("not live, trying again: %s", type(error).__name__)
                await asyncio.sleep(1)

    async def _follow(self) -> None:
        async with await psycopg.AsyncConnection.connect(self.url, autocommit=True) as listener:
            await listener.execute("LISTEN activity")
            while True:
                await self.look()
                async for _ in listener.notifies(timeout=LOOK_AGAIN_S, stop_after=1):
                    pass
                await asyncio.sleep(TOGETHER_S)

    async def look(self) -> None:
        rows = await self.chat.work(self.since)
        self.jobs = [Job(r["id"], r["task"], r["status"], r["result"], r["created_at"].timestamp(), r["steps"], r["asks"]) for r in rows]

    async def give(self, text: str) -> None:
        try:
            await self.chat.give(text)
            await self.look()
        except psycopg.Error as error:
            log.error("work was not saved: %s", error)
            self.problems.append(SORRY)

    async def whiteboard(self) -> str:
        """Every task of the company, as it is on the board right now."""
        try:
            cards = await self.chat.cards()
        except psycopg.Error as error:
            log.error("the whiteboard was not read: %s", error)
            return "It could not be read just now."
        if not cards:
            return "It is empty: there are no tasks."
        done, late = sum(card["status"] == "done" for card in cards), sum(card["late"] for card in cards)
        # counted here, because models count badly
        return "\n".join([f"Tasks: {len(cards)}. Done: {done}. Not done: {len(cards) - done}. Late: {late}.", *map(card_line, cards)])

    async def stop(self) -> None:
        """Everything of this chat that is still going, also what waits for a yes."""
        await self.chat.stop([job.id for job in self.jobs if job.status not in ENDED])

    def board(self) -> str:
        return "\n".join(f"- {job.line()}" for job in self.jobs[-SHOWN:]) or "Nothing yet."

    def working(self) -> bool:
        return any(job.status in ("queued", "running") for job in self.jobs)

    def open(self) -> bool:
        return any(job.status not in ENDED for job in self.jobs)

    def news(self) -> list[tuple[str, str]]:
        """What the user should hear and has not heard yet: (what to remember once it is told, what to say)."""
        news = []
        for job in self.jobs:
            if job.status in ("done", "failed"):
                news.append((f"end:{job.id}", f'"{job.task[:120]}" has ended. Say what came out of it, or what failed and why.'))
            news += [
                (ask["id"], f"This needs their Accept or Reject on the screen: {ask['title']}. Say what it is and to whom.")
                for ask in job.asks
            ]
        return [(key, text) for key, text in news if key not in self.told]
