"""Brings the words of an agent to the screen while the model is still writing them.

    model -> StepLive -> Words -> Postgres NOTIFY "words" -> web server -> browser

Two ways at the same time, because each lacks what the other has:
- NOTIFY is fast and touches no table, but whoever is not listening misses it.
- Every SAVE seconds the text so far goes into the row of the step. Someone who opens the page in the middle starts from there.
Every piece says at which character it belongs (`at`), so the browser notices a gap or a double and never shows wrong text.
Contract: Words in shared/activity.schema.json
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from psycopg import Error
from psycopg_pool import PoolTimeout

from database import Pool, as_tenant

if TYPE_CHECKING:
    from steps import StepRef

SAVE = 1.0  # seconds
PIECE = 1_000  # characters. A notification can't be longer than 8,000 bytes
MOST_WAITING = 10_000  # pieces. More only wait when the database is down, and then the saved row is enough
log = logging.getLogger("live")


class Words:
    """One per process, for all its agents. It uses one connection, however many agents are talking."""

    def __init__(self, pool: Pool) -> None:
        self.pool = pool
        self.waiting: asyncio.Queue[str] = asyncio.Queue(MOST_WAITING)

    def send(self, piece: dict[str, Any]) -> None:
        try:
            self.waiting.put_nowait(json.dumps(piece, ensure_ascii=False))
        except asyncio.QueueFull:
            pass  # the browser sees the gap and waits for the saved row

    async def run(self) -> None:
        while True:
            pieces = [await self.waiting.get()]  # goes at once. What comes in meanwhile goes together the next time
            while not self.waiting.empty():
                pieces.append(self.waiting.get_nowait())
            try:
                async with self.pool.connection() as db:
                    await db.cursor().executemany("SELECT pg_notify('words', %s)", [(p,) for p in pieces])
            except (Error, PoolTimeout) as error:
                log.warning("%d pieces lost: %s", len(pieces), type(error).__name__)
                await asyncio.sleep(1)


class StepLive:
    """The thoughts and the answer of one step. An agent knows it as `Live` (agent_runtime.shared.live)."""

    def __init__(self, words: Words, pool: Pool, step: StepRef) -> None:
        self.words, self.pool, self.step = words, pool, step
        self.text = {"reasoning": "", "draft": ""}
        self.length = {"reasoning": 0, "draft": 0}  # as JavaScript counts: an emoji is 2
        self.began = time.monotonic()
        self.first_ms: int | None = None
        self.changed = False
        self.new_thought = False

    def thought(self, text: str) -> None:
        if self.new_thought:
            self.new_thought = False
            text = "\n\n" + text
        self.add("reasoning", text)

    def said(self, text: str) -> None:
        self.add("draft", text)

    def again(self) -> None:
        self.new_thought = bool(self.text["reasoning"])
        if self.text["draft"]:
            self.text["draft"], self.length["draft"] = "", 0
            self.changed = True
            self.send("draft", "")

    def add(self, part: str, text: str) -> None:
        text = text.replace("\0", "")  # Postgres can't keep it
        if not text:
            return
        if self.first_ms is None:
            self.first_ms = round((time.monotonic() - self.began) * 1000)
        for start in range(0, len(text), PIECE):
            piece = text[start : start + PIECE]
            self.send(part, piece)
            self.text[part] += piece
            self.length[part] += len(piece.encode("utf-16-le")) // 2
        self.changed = True

    def send(self, part: str, text: str) -> None:
        ref = self.step.ref
        self.words.send({"tenant": ref.tenant, "run": ref.run, "turn": self.step.turn, "part": part, "at": self.length[part], "text": text})

    @asynccontextmanager
    async def saved(self) -> AsyncIterator[None]:
        """Saves what is there now and then. Also at the end when it was stopped or failed, so nothing disappears."""

        async def now_and_then() -> None:
            while True:
                await asyncio.sleep(SAVE)
                try:
                    await self.save()
                except (Error, PoolTimeout) as error:  # the answer itself does not depend on this
                    log.warning("not saved: %s", type(error).__name__)

        saving = asyncio.create_task(now_and_then())
        try:
            yield
        except BaseException:
            saving.cancel()
            await asyncio.shield(self.save())
            raise
        finally:
            saving.cancel()

    async def save(self) -> None:
        if not self.changed:
            return
        self.changed = False
        async with as_tenant(self.pool, self.step.ref.tenant) as db:
            await db.execute(
                """UPDATE run_steps SET reasoning = %s, draft = %s, first_ms = %s
                    WHERE run_id = %s AND turn = %s AND place = 0 AND ended_at IS NULL""",
                (self.text["reasoning"], self.text["draft"], self.first_ms, self.step.ref.run, self.step.turn),
            )
