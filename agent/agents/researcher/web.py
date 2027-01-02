"""The two tools of a research. Each call is one step of the worker, so it is saved on its own:

search_web, _news, _papers, _patents, _law    one search
read_page                                    one page, from opening it to its facts: open -> extract -> check -> save

A page that an earlier research opened is not opened again while it is fresh: `days`, from case.py.

After a crash a page that is saved is done. One that was only opened is answered by server/policy from what it kept, so
opening it is not paid twice.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from ..shared.brain import Brain, MayNotThink
from ..shared.run import NoInternet, Place, Run, ToolFailed, ToolResult
from ..shared.tools import Caller, Policy
from ..shared.tools.policy import Answer, NotDone, Page
from ..shared.tools.search import write_up
from . import patents, prompts
from .case import Cases, Fact, PageRead, Question, facts_shape
from .check import is_gone, why_not

READ = "read_page"
SOURCES = {"search_web": "web", "search_news": "news", "search_papers": "papers", "search_patents": "patents", "search_law": "law"}
RESULTS = 8  # of one search
FACT_TOKENS = 6_000


class Search(BaseModel):
    question: str  # its id
    query: str
    days: int = 0  # only this recent. 0: any time


class Read(BaseModel):
    url: str
    title: str
    questions: list[str]  # ids
    about: list[str] = []  # the names that were chosen, when some of many were asked for


async def search(policy: Policy, brain: Brain, run: Run, tool: str, asked: Search, at: Place) -> ToolResult:
    args: dict[str, Any] = {"query": asked.query, "results": RESULTS}
    if asked.days and tool in ("search_web", "search_news"):
        args["days"] = asked.days
    answer = await call(policy, brain, Caller(run.tenant_id, run.id, at.turn, at.place), tool, args, at)
    text = write_up([{"source": SOURCES[tool], "query": asked.query}], [answer])
    return ToolResult(text, [{"title": page.title, "url": page.url} for page in answer.pages])


async def read(policy: Policy, brain: Brain, cases: Cases, run: Run, asked: Read, questions: list[Question], days: int, at: Place) -> ToolResult:
    """questions: the ones this page was opened for. days: how old the text of an earlier research may be."""
    if done := await cases.page(run, at.call_id):
        return told(done)
    caller = Caller(run.tenant_id, run.id, at.turn, at.place)
    before = await cases.text_of(run, asked.url, days)
    page, gone = before.page if before else None, []
    if not page:
        found = await call(policy, brain, caller, READ, {"url": asked.url}, at)
        page = found.pages[0] if found.pages else None
    if not page:
        raise ToolFailed("FAILED: the page has no text we can read")
    if not before:
        gone = [f"{day:%d %B %Y}: {f.fact}" for f, day in await cases.facts_before(run, asked.url) if is_gone(f.fact, f.quote, page.text)]
    title = page.title or asked.title
    facts = await extract(brain, caller, run, title, page, questions, asked.about)
    done = PageRead(id=at.call_id, url=asked.url, title=title, published=page.date or "", text=page.text, facts=facts, opened_at=before.at if before else None, gone=gone)
    done.copy_of = await cases.save_page(run, done)
    spent = caller.spent
    result = told(done, before.at if before and before.earlier else None)
    return ToolResult(result.output, result.links, spent.tokens_in, spent.tokens_out, spent.tokens_thinking, spent.usd)


async def extract(brain: Brain, at: Caller, run: Run, title: str, page: Page, questions: list[Question], about: list[str]) -> list[Fact]:
    """The model takes the facts out, and code checks each one."""
    shape = facts_shape([q.id for q in questions])
    text = patents.shown(page.url, page.text, [f"{q.question} {q.part}" for q in questions]) if patents.is_patent(page.url) else page.text
    try:
        reply = await brain.think(at, prompts.facts(run, title, page.url, text, questions, about), schema=shape, most_out=FACT_TOKENS, model=run.work_model)
    except MayNotThink as why:
        raise ToolFailed(f"FAILED: {why}") from why
    try:
        written = json.loads(reply.text)["facts"]
    except ValueError as cut:  # too long. Asking again would cost the same and end the same
        raise ToolFailed("FAILED: the facts of this page could not be read") from cut
    ids, facts = {q.id for q in questions}, []
    for f in written:
        fact, quote = " ".join(f["fact"].split()), f["quote"].strip()
        if f["question"] in ids and fact:
            facts.append(Fact(question=f["question"], fact=fact, quote=quote, why_not=why_not(fact, quote, title, page.text)))
    return facts


async def call(policy: Policy, brain: Brain, caller: Caller, tool: str, args: dict[str, Any], at: Place) -> Answer:
    try:
        return await policy.call(caller, tool, args, str(at.call_id))
    except NotDone as no:
        # One site or provider that is down is a failed step. When nothing can be reached, the step waits instead
        if no.code == "provider_error" and not await brain.online():
            raise NoInternet(str(no)) from no
        raise ToolFailed(f"FAILED: {no}") from no


def told(page: PageRead, kept: datetime | None = None) -> ToolResult:
    """What the side panel shows of a page. kept: when an earlier research opened it."""
    good, bad = [f for f in page.facts if not f.why_not], [f for f in page.facts if f.why_not]
    lines = [f"Facts with their quote on the page: {len(good)}"]
    lines += [f"- {f.question}: {f.fact}\n  “{f.quote}”" for f in good]
    if bad:
        lines += ["", f"Thrown out: {len(bad)}", *(f"- {f.fact}\n  {f.why_not}: “{f.quote}”" for f in bad)]
    if kept:
        lines += ["", f"Not opened again: I already have it from {kept:%d %B %Y}"]
    if page.gone:
        lines += ["", "No longer on the page:", *(f"- {g}" for g in page.gone)]
    if page.copy_of:
        lines += ["", f"Mostly the same text as {page.copy_of}"]
    return ToolResult("\n".join(lines), [{"title": page.title, "url": page.url}])
