"""What the Manager does with a message: answer, do a quick job, write a card, or ask back.

The Decision API decides, not the model that talks. It gives a probability, so code can choose the careful way when it is
not sure.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..shared.brain import Brain, Choice, choice
from ..shared.run import Run
from ..shared.tools import GOOD_FOR, Caller, usable

UNSURE = 0.55  # below this the small questions have a say
LIKELY = 0.7
MAYBE = 0.2

WAYS = {
    "answer": "It can be answered right now without opening any app: small talk, a question about the company or its agents, how far the work on the whiteboard is, which tasks need the founder, or how many tasks were done today, last week or last month.",
    "quick": "It needs one or a few look-ups in an app, or exactly one small action, such as writing one draft, sending one email (also with files of our Vault attached), adding one row or labelling one email. Also: comparing what the whiteboard says with what is in an app.",
    "card": "It needs several actions, or research, or finding something first and then changing or writing several other things, or keeping two apps in sync, or work on many people, emails or rows.",
    "unclear": "Nobody could start, because it does not say what should be done.",
}


QUESTIONS = [
    choice("way", "How should the manager handle what the founder just said? Look at everything that is asked, not only the first part.", WAYS),
    choice("changes", "How many things in apps have to be created, changed or sent to do everything the founder says?", {
        "none": "Nothing is created, changed or sent. It is talk, a question, or a look at how things are.",
        "one": "Exactly one thing: one draft, one email, one row, one label, one page, one document.",
        "several": "More than one thing: several drafts, rows or emails, one for each or every person, a list of things, or two places that must match.",
    }),
    choice("size", "How much must be looked up before the founder has the answer?", {
        "nothing": "Nothing, or only what the whiteboard and the chat already say.",
        "little": "One to five look-ups: an email, a page, a board, one web search.",
        "a lot": "Real research: many sources, many emails or many pages have to be read and put together.",
    }),
    {"type": "predicate", "name": "orders", "instructions": "Does the founder order that something is written, changed, sent, moved or created?"},
    {"type": "predicate", "name": "vague", "instructions": "Is it impossible to start, because it is not said what should be done or with what?"},
]  # fmt: skip


def needs(app: str) -> dict[str, Any]:
    ask = f"Does the manager have to open this to do what the founder says? {app}: {GOOD_FOR[app]}"
    return {"type": "predicate", "name": app, "instructions": ask}


NEEDS_CHAT = {"type": "predicate", "name": "needs_chat", "instructions": "Is it impossible to know who or what is meant without the earlier conversation? For example: send it to him, and the other one?"}


@dataclass
class Way:
    name: str  # answer, quick, card, unclear
    apps: list[str] = field(default_factory=list)
    looks_only: bool = False  # a question: it gets no tool that can change something
    several: bool = False  # several things have to be changed
    facts: str = ""  # what the decision was made of, for the tests


async def route(brain: Brain, at: Caller, run: Run, linked: Awaitable[Mapping[str, str] | None] | None = None) -> Way:
    """One big question, and a few small ones about facts. Where the big one is unsure, the facts decide.
    linked: the apps, still being looked up. It is asked about every app we have tools for, so nobody has to wait for that."""
    questions = [*QUESTIONS, *map(needs, GOOD_FOR)]
    alone = {"founder says": run.task, "earlier in this chat": [], "whiteboard": run.board, "tasks done": [*run.counts, *run.done]}
    if run.chat:
        # Earlier talk pulls the decision towards itself. So it is asked twice at the same time, and the chat only
        # counts for words like "send it to him"
        inside = alone | {"earlier in this chat": run.chat[-6:]}
        found, in_chat = await asyncio.gather(brain.judge(at, alone, [*questions, NEEDS_CHAT], run.model), brain.judge(at, inside, questions, run.model))
        alone_is = found["way"] or Choice("unclear")
        # "In detail tell me" makes no sense alone, and all the sense in the world after an answer
        if (found["needs_chat"] or 0.0) >= 0.5 or (found["vague"] or 0.0) >= 0.5 or alone_is.value == "unclear":
            found = in_chat
    else:
        found = await brain.judge(at, alone, questions, run.model)
    here = usable(await linked if linked else run.linked)
    way, changes, size = found["way"] or Choice("unclear"), found["changes"], found["size"]
    orders, vague = found["orders"] or 0.0, found["vague"] or 0.0
    chances = {app: found[app] or 0.0 for app in here}
    apps = [app for app, chance in chances.items() if chance >= MAYBE]  # a missing app hurts more than one too many
    name = choose(way, changes, size, orders, vague, max(chances.values()))
    facts = f"{show(way)}, changes {show(changes)}, size {show(size)}, orders {orders:.2f}, vague {vague:.2f}"
    return Way(name, apps or here, orders < 0.3, bool(changes and changes.value == "several"), facts)


def show(choice: Choice | None) -> str:
    return f"{choice.value} {choice.sure:.2f}" if choice else "-"


def choose(way: Choice, changes: Choice | None, size: Choice | None, orders: float, vague: float, app: float) -> str:
    """app: how likely the most likely app is needed. A quick job that turns out too big becomes a card by itself, so
    between those two the small one is the safe mistake, unless several things have to be changed."""
    many, much = changes or Choice("none"), size or Choice("nothing")
    if vague >= 0.5 and way.value != "answer":
        return "unclear"
    if way.value == "answer":
        return "quick" if app >= 0.5 and much.value != "nothing" else "answer"
    if orders < 0.5 and way.value != "unclear":  # only wants to know: a look, unless it is real research
        return "card" if way.value == "card" and much.value == "a lot" else "quick"
    if way.value == "quick" and way.sure < UNSURE and many.value == "several":
        return "card"
    if way.value == "quick" and (many.value == "several" and many.sure >= LIKELY or much.value == "a lot" and much.sure >= LIKELY):
        return "card"
    return way.value
