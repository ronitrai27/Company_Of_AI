"""The Manager. For every message it does one of these (route.py decides which):

answer    from the chat, the company and the whiteboard
unclear   asks back
quick     a small job of its own: a few look-ups, or ONE action such as a draft
card      work with several steps: it calls add_card (card.py), and code does the rest

One call of `decide` is one step. What it needs to know about the steps before is in `run`, never in here.

Most messages want an answer, so the answer is started at the same time as the decision, and shown only when the decision
says so (`first`). A wrong guess costs a few hundred tokens and no time.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Coroutine
from dataclasses import replace
from typing import Any
from uuid import UUID

from ..shared import loop
from ..shared.brain import LOW, Brain, MayNotThink
from ..shared.live import SILENT, Held, Live
from ..shared.run import Decision, MayNotGoOn, Place, Run, ToolCall, ToolResult
from ..shared.tools import Caller, Policy, usable
from . import card as cards
from . import prompts
from .card import ADD_CARD, Card, Cards
from .route import Way, route

QUICK_CALLS = 8
ANSWER_TOKENS = 1_200
MOST_KNOWN = 10_000  # companies

Linked = dict[str, str] | None
Next = tuple[str, list[ToolCall], str, dict[str, Any]]  # the line for the side panel, the tools to use now, the answer, what to remember


class Manager:
    def __init__(self, policy: Policy, brain: Brain, whiteboard: Cards) -> None:
        self.policy, self.brain, self.whiteboard = policy, brain, whiteboard
        # What was connected at the last message of a company. Only good for a head start: every message looks it up again
        self.known: dict[UUID, Linked] = {}

    async def decide(self, run: Run, live: Live = SILENT) -> Decision:
        at = Caller(run.tenant_id, run.id, loop.turn_of(run), 0)
        try:
            summary, tools, answer, notes = await self.next(run, at, live)
        except MayNotThink as why:
            raise MayNotGoOn(str(why)) from why
        return Decision(summary, tools, answer, notes, at.spent.tokens_in, at.spent.tokens_out, at.spent.tokens_thinking, at.spent.usd)

    async def use(self, run: Run, tool: str, input: dict[str, Any], at: Place) -> ToolResult:
        if tool != ADD_CARD:
            return await loop.use(self.policy, run, tool, input, at)
        card = Card.model_validate(input)
        await self.whiteboard.add(run, at.call_id, card)
        return ToolResult(f"Saved. “{card.title}” is on the whiteboard.")

    async def next(self, run: Run, at: Caller, live: Live) -> Next:
        notes = loop.notes_of(run)
        if "missing" in notes:  # the cards are saved: no model is needed to say so
            return "Told you what is on the whiteboard", [], self.after_cards(run, notes["missing"]), {}
        if notes:
            return await self.quick(replace(run, linked=notes["linked"]), at, notes["apps"], notes["looks_only"], live)
        return await self.first(run, at, live)

    async def first(self, run: Run, at: Caller, live: Live) -> Next:
        """Three things at once: which apps are connected, what kind of message this is, and an answer in case it needs one."""
        linked = quiet(self.policy.linked(run.tenant_id))
        before = self.known.get(run.tenant_id)
        held = Held(live, prompts.LOOK)
        answer = quiet(self.answer(run, at, held, before or linked))
        try:
            way = await route(self.brain, at, run, linked)
            now = await linked
            if len(self.known) >= MOST_KNOWN:
                self.known.clear()
            self.known[run.tenant_id] = now
            run = replace(run, linked=now)

            if way.name in ("answer", "unclear"):
                if before and before != now:  # it was told the wrong apps. Nobody has seen a word of it yet
                    await stop(answer)
                    held = Held(live, prompts.LOOK)
                    answer = quiet(self.answer(run, at, held, now))
                held.open()
                said = await answer
                if said.strip(". ") != prompts.LOOK:
                    return "I can answer this right away" if way.name == "answer" else "Read our chat again to see what you mean", [], said, {}
                way = Way("quick", usable(now), way.looks_only)  # the one who has to answer noticed that it must look first
            if way.name == "card":
                why = "Several things have to change" if way.several else "This takes several steps"
                return await self.card(run, at, f"{why}, so it becomes a card", live)
            return await self.quick(run, at, way.apps, way.looks_only, live)
        finally:
            await stop(answer, linked)

    async def answer(self, run: Run, at: Caller, live: Live, linked: Linked | Awaitable[Linked]) -> str:
        run = replace(run, linked=linked if linked is None or isinstance(linked, dict) else await linked)
        reply = await self.brain.think(at, prompts.talk(run), most_out=ANSWER_TOKENS, model=run.model, live=live)
        return reply.text.strip()

    async def quick(self, run: Run, at: Caller, apps: list[str], looks_only: bool, live: Live) -> Next:
        used = loop.tools_used(run)
        tools = [
            tool for name, tool in loop.tools_of(self.policy, run, at).items()
            if loop.app_of(name) in apps and (loop.only_reads(name) or not looks_only)
        ]  # fmt: skip
        talk = loop.messages(run, prompts.quick(run, looks_only, QUICK_CALLS))
        reply = await self.brain.think(at, talk, tools, model=run.model, effort=LOW, live=Held(live, prompts.TOO_BIG, is_open=True))
        calls = loop.calls_in(reply)
        changed = [s for s in used if s.status == "done" and not loop.only_reads(s.tool or "")]
        changes = len(changed) + sum(not loop.only_reads(c.tool) for c in calls)
        too_big = changes > 1 or len(used) + len(calls) > QUICK_CALLS or prompts.TOO_BIG in reply.text

        if not too_big and calls:
            first = "A quick look, I do it myself" if looks_only else "A small job, I do it myself"
            plan = reply.text.strip() or ("Looked at that, now the next part" if used else first)  # its own words, if it said some
            return plan, calls, "", {"apps": apps, "looks_only": looks_only, "linked": run.linked}
        if not too_big:
            return "Put the answer together", [], reply.text.strip(), {}
        if looks_only:
            # A question never becomes a card: a card would write things nobody asked for. It is answered with what is there
            reply = await self.brain.think(at, [*talk, ("user", prompts.ENOUGH)], model=run.model, effort=LOW, live=live)
            return "Put the answer together", [], reply.text.strip(), {}
        found = "\n".join(f"- {s.title}: {(s.output or '')[:1500]}" for s in used)
        return await self.card(run, at, "This is more than a small job, so it becomes a card", live, found)

    async def card(self, run: Run, at: Caller, why: str, live: Live, found: str = "") -> Next:
        reply = await self.brain.think(at, prompts.write_card(run, found), schema=cards.schema(), model=run.model, effort=LOW, live=live)
        written, missing = cards.cards_from(json.loads(reply.text), run)
        if not written:
            return "This needs an app that is not connected", [], cards.tell([], [], missing), {}
        return why, [cards.call(c) for c in written], "", {"missing": missing}

    def after_cards(self, run: Run, missing: list[str]) -> str:
        steps = [s for s in run.steps if s.tool == ADD_CARD]
        saved = [Card.model_validate(s.input) for s in steps if s.status == "done"]
        lost = [str((s.input or {}).get("title")) for s in steps if s.status != "done"]
        return cards.tell(saved, lost, missing)


def quiet[T](work: Coroutine[Any, Any, T]) -> asyncio.Task[T]:
    """Starts it now. When it fails and nobody waits for it any more, that is no news."""
    task = asyncio.create_task(work)
    task.add_done_callback(lambda t: t.cancelled() or t.exception())
    return task


async def stop(*tasks: asyncio.Task[Any]) -> None:
    """A model call that is cut off here stays counted with the most it could cost (server/policy/src/model.rs)."""
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
