"""The research itself, as a LangGraph. It runs in the background, one node per step:

    scope -> split -> recall -> next -> route -> [searches] -> collect -> [pages] -> verify -> next -> ...
                                     -> challenge -> next        deep only: what could prove it wrong?
                                     -> chart -> write -> audit -> the report

recall opens what earlier researches already found, so only what is missing or old is searched. chart is for patents: the
parts of the idea against what was found (chart.py).

[ ] are tools of the worker (web.py), which run at the same time and are saved one by one. Extract and check happen inside
each page. After every round `verify` says what is proven. What is not goes back to `next`, with new questions if some came up.

LangGraph knows which node follows which. The worker saves the result of every node in Postgres, and Temporal brings the run
back after a crash. So a node that is done is never done, or paid, again: `step` rebuilds the state from what is saved,
tells the graph which node was the last, and lets it do exactly one more.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections import Counter
from dataclasses import dataclass
from itertools import zip_longest
from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from ..shared.brain import LOW, Brain, MayNotThink
from ..shared.live import Live
from ..shared.run import MayNotGoOn, PastStep, Run, ToolCall
from ..shared.tools import Caller
from ..shared.tools.policy import NotDone
from . import patents, prompts
from .case import (
    AT_ONCE,
    SAVE_AUDIT,
    SAVE_CHALLENGE,
    SAVE_CHART,
    SAVE_QUESTIONS,
    SAVE_REPORT,
    SAVE_SCOPE,
    SAVE_VERDICTS,
    SCOPE_SHAPE,
    TRACKS_SHAPE,
    Cases,
    Challenge,
    Proof,
    Question,
    Questions,
    Scope,
    Verdict,
    Verdicts,
    added,
    challenge_shape,
    count,
    facts_only,
    pick_shape,
    ready,
    route_shape,
    tidy,
    verify_shape,
)
from .chart import Chart, chart_shape, checked, parts_of, searched, sources
from .report import AUDIT_SHAPE, REPORT_SHAPE, Audit, Bad, Report, by_code, lines_in, marked, render, tail_of
from .web import READ, SOURCES, Read, Search

LIKELY = 0.5  # a kind of research that is there but missed costs more than one too many
SURELY_SINGLE = 0.8  # taking a big question for a small one costs more than the other way round
SCOPE_TOKENS, SPLIT_TOKENS, ROUTE_TOKENS, PICK_TOKENS = 1_000, 10_000, 3_000, 2_000
VERIFY_TOKENS, WRITE_TOKENS, AUDIT_TOKENS, CHALLENGE_TOKENS, CHART_TOKENS = 4_000, 16_000, 4_000, 4_000, 8_000
MOST = 12  # searches or pages at the same time. Not a plan: it only stops a model that asks for a hundred
ROUNDS = 30  # the same: the verifier decides when it is enough, this only stops one that never does
STUCK = {"neutral": 2, "deep": 3}  # the same "not enough" so many times in a row: another look brings nothing new
CHALLENGES = 2  # in deep mode. After the second one the report is written, whatever is still in doubt
TRAIL = 6  # the closest patents whose class codes and citations are followed
DRAFTS = 2  # the first, and one corrected after the audit. What is still not proven then is marked
LONGEST_QUERY = 400
EXTRACT = 500  # characters of a result, enough to choose by


class State(TypedDict, total=False):
    scope: Scope
    questions: list[Question]
    verdicts: dict[str, list[Verdict]]  # of each question, one per round
    chosen: list[str]  # the names the research is about, when some of many were asked for
    rounds: int
    facts: int  # how many there were after the last round
    tried: dict[str, list[str]]  # id of a question -> what was searched for it, as "web: the words"
    opened: dict[str, list[str]]  # address -> ids of the questions it was opened for
    batch: list[str]  # ids of the ones that are looked at now
    hits: dict[str, str]  # what the last searches found: address -> title, address and extract
    go: str  # the node that `next` chose
    ways: set[str]  # the tools of the last searches
    challenges: int
    chart: Chart
    draft: Report
    drafts: int
    bad: list[Bad]  # what the audit found in the draft
    line: str  # for the side panel: what this node came to
    save: list[ToolCall]  # what this node wants to keep
    answer: str


@dataclass(frozen=True)
class Work:
    run: Run
    at: Caller
    brain: Brain
    cases: Cases
    live: Live


async def scope(state: State, runtime: Runtime[Work]) -> State:
    """Two at once. The Decision API sorts: which kinds of research, and is it only one question. The model writes the rest."""
    w = runtime.context
    about = {"what has to be found out": w.run.task, "the company that asks": w.run.company}
    found, reply = await asyncio.gather(
        w.brain.judge(w.at, about, prompts.QUESTIONS, w.run.work_model),
        w.brain.think(w.at, prompts.scope(w.run), schema=SCOPE_SHAPE, most_out=SCOPE_TOKENS, model=w.run.work_model, effort=LOW, live=w.live),
    )
    kinds = [kind for kind in prompts.KINDS if (found[kind] or 0.0) >= LIKELY] or ["general"]
    # "Is there a patent for it?" is never one question: the idea has to be cut into its parts first
    single = len(kinds) == 1 and kinds != ["patents"] and (found["single"] or 0.0) >= SURELY_SINGLE
    made = Scope.model_validate(json.loads(reply.text) | {"kinds": kinds, "single": single, "quick": single and (found["quick"] or 0.0) >= LIKELY})
    return {"scope": made, "line": "Wrote down what has to be found out", "save": [ToolCall("Save the goal", SAVE_SCOPE, made.model_dump())]}


async def split(state: State, runtime: Runtime[Work]) -> State:
    """Into questions, and which waits for which. In neutral mode one small question stays one, without asking a model."""
    w, about = runtime.context, state["scope"]
    if about.single and w.run.depth == "neutral":
        tracks = [{"name": "", "questions": [{"id": "A1", "question": w.run.task, "why": "", "important": True, "waits_for": [], "part": ""}]}]
        line = "One question, so there is nothing to split"
    else:
        reply = await w.brain.think(
            w.at, prompts.split(w.run, about), schema=TRACKS_SHAPE, most_out=SPLIT_TOKENS, model=w.run.work_model, effort=LOW, live=w.live
        )
        tracks, line = json.loads(reply.text)["tracks"], ""
    questions = tidy(tracks)
    if not questions:
        raise ValueError("the model wrote no questions")  # the worker tries this step again
    line = line or (f"Split it into {len(questions)} questions" if len(questions) > 1 else "It stays one question")
    call = ToolCall("Save the questions", SAVE_QUESTIONS, Questions(questions=questions).model_dump())
    return {"questions": questions, "line": line, "save": [call]}


async def recall(state: State, runtime: Runtime[Work]) -> State:
    """What earlier researches found on this. Chosen once, before the first search. Without any, no model is asked."""
    w, questions = runtime.context, state["questions"]
    known = await w.cases.known(w.run, " ".join(q.question for q in questions))
    if not known:
        return {"batch": [], "save": []}
    ids = [q.id for q in questions]
    reply = await w.brain.think(
        w.at, prompts.recall(w.run, questions, known), schema=pick_shape(ids), most_out=PICK_TOKENS, model=w.run.work_model, effort=LOW, live=w.live
    )
    save = opening(json.loads(reply.text)["pages"], [(k.url, k.title) for k in known], questions, ids, {})
    return {"batch": [], "line": f"Found {count(len(save), 'page')} from earlier researches" if save else "", "save": save}


async def next_ones(state: State, runtime: Runtime[Work]) -> State:
    """Plain code, no model: which questions are looked at now. When none is left, the report is written."""
    w = runtime.context
    closed = {id for id, all in state["verdicts"].items() if is_closed(all, w.run.depth)}
    batch = ready(state["questions"], closed)[:AT_ONCE] if state["rounds"] < ROUNDS else []
    proofs = await w.cases.proofs(w.run)
    if not proofs and (why := blocked(w.run.steps)):
        raise MayNotGoOn(why)
    if batch:
        return {"go": "route", "batch": [q.id for q in batch], "line": "", "save": []}
    if proofs:
        doubt = w.run.depth == "deep" and state["challenges"] < CHALLENGES and state["rounds"] < ROUNDS
        chart = "chart" not in state and "patents" in state["scope"].kinds and parts_of(state["questions"])
        return {"go": "challenge" if doubt else "chart" if chart else "write", "batch": [], "line": "", "save": []}
    answer = facts_only(state["questions"], state["scope"], [], len(failures(w.run.steps)), "I found nothing that can be proven.")
    return {"go": END, "batch": [], "line": "Every question was looked at", "save": [], "answer": answer}


def is_closed(verdicts: list[Verdict], depth: str) -> bool:
    last = [v.verdict for v in verdicts[-STUCK[depth] :]]
    return last[-1] in ("enough", "unknown") or (len(last) == STUCK[depth] and len(set(last)) == 1)


def failures(steps: list[PastStep]) -> list[PastStep]:
    return [s for s in steps if s.status == "failed" and (s.tool in SOURCES or s.tool == READ)]


def blocked(steps: list[PastStep]) -> str:
    """Two rounds in which not one search, or not one page, worked: then something is broken, and the founder hears what."""
    for name, tools in (("search", set(SOURCES)), ("open any page", {READ})):
        tries = [s for s in steps if s.tool in tools]
        if len({s.turn for s in tries}) > 1 and all(s.status == "failed" for s in tries):
            return f"I could not {name}. {(tries[-1].output or '').removeprefix('FAILED: ')}"
    return ""


async def route(state: State, runtime: Runtime[Work]) -> State:
    """Where to look for each question, and with which words: the web, news, papers, patents, the law, or several of them."""
    w, batch = runtime.context, [q for q in state["questions"] if q.id in state["batch"]]
    tried = state["tried"]
    last = {id: all[-1] for id, all in state["verdicts"].items()}
    proofs = await w.cases.proofs(w.run)
    trail = prompts.trail(await closest(w, proofs))
    reply = await w.brain.think(
        w.at, prompts.route(w.run, state["scope"], batch, proofs, tried, last, trail, state.get("chosen", [])),
        schema=route_shape([q.id for q in batch]), most_out=ROUTE_TOKENS, model=w.run.work_model, effort=LOW, live=w.live,
    )  # fmt: skip
    written, wanted = json.loads(reply.text), []
    for q in batch:
        mine: dict[str, tuple[str, Search]] = {}
        for s in [written[q.id]["first"], *written[q.id]["more"]]:
            query = " ".join(s["query"].split())[:LONGEST_QUERY]
            said = f"{s['source']}: {query}"
            if len(query) > 1 and said not in tried.get(q.id, []):
                mine.setdefault(said, (f"search_{s['source']}", Search(question=q.id, query=query, days=min(max(s["days"], 0), 3650))))
        # one without a search would never be looked at
        wanted.append(list(mine.values()) or [("search_web", Search(question=q.id, query=q.question[:LONGEST_QUERY]))])
    save = [ToolCall(f"Search {SOURCES[tool]}: {s.query}", tool, s.model_dump()) for tool, s in in_turns(wanted)[:MOST]]
    return {"line": f"Looks for {', '.join(q.id for q in batch)}", "save": save}


async def collect(state: State, runtime: Runtime[Work]) -> State:
    """Chooses which of the results are opened. By number, so a model can't invent an address."""
    w, ids, opened = runtime.context, state["batch"], state["opened"]
    batch = [q for q in state["questions"] if q.id in ids]
    found = dict(state["hits"])
    if "search_patents" in state["ways"]:  # the trail: patents that the closest ones cite, and that cite them
        for p in await closest(w, await w.cases.proofs(w.run)):
            for url, about in p.cited.items():
                found.setdefault(url, f"{about}\n{url}\nin the citations of {p.number}")
    hits = {url: hit for url, hit in found.items() if not set(ids) <= set(opened.get(url, []))}
    if not hits:
        return {"line": "Nothing new was found", "save": []}
    results = [f"[{n}] {hit}" for n, hit in enumerate(hits.values(), 1)]
    reply = await w.brain.think(
        w.at, prompts.pick(w.run, batch, results, state.get("chosen", [])), schema=pick_shape(ids), most_out=PICK_TOKENS, model=w.run.work_model, effort=LOW, live=w.live
    )
    chosen, closed = state.get("chosen", []), {id for id, all in state["verdicts"].items() if is_closed(all, w.run.depth)}
    # before it is known which companies it is about, a list of a hundred would bring facts about all of them
    still = [q.id for q in state["questions"] if q.id not in closed and (chosen or set(q.waits_for) <= closed)]
    save = opening(json.loads(reply.text)["pages"], [(url, hit.split("\n")[0]) for url, hit in hits.items()], state["questions"], ids, opened, still, chosen)
    return {"line": f"Opens {count(len(save), 'page')}" if save else "No page fits", "save": save}


def opening(
    chosen: list[dict[str, Any]], results: list[tuple[str, str]], questions: list[Question], ids: list[str], opened: dict[str, list[str]], still: list[str] = [], about: list[str] = [],  # noqa: B006, only read
) -> list[ToolCall]:
    """One step per page. results: address and title, as they were numbered for the model. still: every question without an answer.
    The page is open and paid, so what it says for the later ones is taken too."""
    parts = [q.id for q in questions if q.part]
    pages: dict[str, Read] = {}
    for p in chosen:
        if not 1 <= p["n"] <= len(results):
            continue
        url, title = results[p["n"] - 1]
        wanted = [id for id in ids if id in p["questions"]]
        if set(wanted) & set(parts):  # the table of parts needs this source held against every part, so it is read for all at once
            wanted += parts
        if wanted:
            wanted += still
        if new := [id for id in dict.fromkeys(wanted) if id not in opened.get(url, [])]:
            page = pages.setdefault(url, Read(url=url, title=title, questions=[], about=about))
            page.questions += [id for id in new if id not in page.questions]
    return [ToolCall(f"Read {page.title or url}", READ, page.model_dump()) for url, page in list(pages.items())[:MOST]]


async def closest(w: Work, proofs: list[Proof]) -> list[patents.Patent]:
    """The patents that gave the most facts."""
    often = Counter(p.url for p in proofs if patents.is_patent(p.url))
    urls = [url for url, _ in often.most_common(TRAIL)]
    return [patents.read(page.url, page.text) for page in await w.cases.texts(w.run, urls)] if urls else []


async def verify(state: State, runtime: Runtime[Work]) -> State:
    """After every round: is it proven, and what came up that nobody asked yet?"""
    w, questions = runtime.context, state["questions"]
    batch = [q for q in questions if q.id in state["batch"]]
    proofs = await w.cases.proofs(w.run)
    reply = await w.brain.think(
        w.at, prompts.verify(w.run, state["scope"], questions, batch, proofs, state["tried"], state.get("chosen", [])),
        schema=verify_shape([q.id for q in batch]), most_out=VERIFY_TOKENS, model=w.run.work_model, effort=LOW, live=w.live,
    )  # fmt: skip
    written = json.loads(reply.text)
    verdicts = [careful(Verdict(question=q.id, **written["verdicts"][q.id]), proofs, again=q.id in state["verdicts"], part=bool(q.part)) for q in batch]
    round = state["rounds"] + 1
    if not state["tried"]:  # only looked at what earlier researches knew. What that does not prove has not been searched yet
        verdicts, round = [v for v in verdicts if v.verdict == "enough"], 0
    # A round that brought no fact has taught us nothing, so there is nothing new to ask either. Without this it might never end
    new = added(questions, written["new"]) if len(proofs) > state["facts"] else []
    found = Verdicts(round=round, facts=len(proofs), verdicts=verdicts, new=new, chosen=written["chosen"] or state.get("chosen", []))
    said = [f"{v.question}: {prompts.SAID[v.verdict]}" for v in verdicts] + ([count(len(new), "new question")] if new else [])
    return {"line": ", ".join(said) or "Earlier researches don't prove it yet", "save": [ToolCall("Save what is proven", SAVE_VERDICTS, found.model_dump())]}


def careful(v: Verdict, proofs: list[Proof], again: bool, part: bool = False) -> Verdict:
    """What the model may not say: proven without a fact, a contradiction without two, or not public before we looked twice."""
    mine = {n for n, p in enumerate(proofs, 1) if p.question == v.question}
    v.clash = [n for n in dict.fromkeys(v.clash) if 1 <= n <= len(proofs)] if v.verdict == "contradiction" else []
    if v.verdict == "contradiction" and len(v.clash) < 2:
        v.verdict, v.clash = "weak", []
    if v.verdict == "unknown" and part:  # that nobody has it can never be known
        v.verdict = "missing"
    if not mine and (v.verdict in ("enough", "weak") or v.verdict == "unknown" and not again):
        v.verdict = "missing"
    return v


async def challenge(state: State, runtime: Runtime[Work]) -> State:
    """Deep only. A fresh look at the answer: what could prove it wrong? Its questions go the same way as all others."""
    w, questions = runtime.context, state["questions"]
    last = {id: all[-1] for id, all in state["verdicts"].items()}
    reply = await w.brain.think(
        w.at, prompts.challenge(w.run, state["scope"], questions, last, await w.cases.proofs(w.run)),
        schema=challenge_shape([q.id for q in questions]), most_out=CHALLENGE_TOKENS, model=w.run.work_model, effort=LOW, live=w.live,
    )  # fmt: skip
    written = json.loads(reply.text)
    found = Challenge(why=written["why"], new=added(questions, written["new"]))
    line = f"Doubts it: {count(len(found.new), 'new question')}" if found.new else "Found nothing that could prove it wrong"
    return {"line": line, "save": [ToolCall("Save the doubts", SAVE_CHALLENGE, found.model_dump())]}


async def chart(state: State, runtime: Runtime[Work]) -> State:
    """For patents: every source against every part of the idea."""
    w, parts = runtime.context, parts_of(state["questions"])
    proofs = await w.cases.proofs(w.run)
    found = sources(state["questions"], proofs)
    made = Chart(parts=parts, rows=[])
    if found:
        reply = await w.brain.think(
            w.at, prompts.chart(state["questions"], parts, found, proofs), schema=chart_shape(len(found), len(parts)),
            most_out=CHART_TOKENS, model=w.run.work_model, effort=LOW, live=w.live,
        )  # fmt: skip
        made = checked(json.loads(reply.text), parts, found)
    return {"line": f"Held {count(len(made.rows), 'source')} against {count(len(parts), 'part')}", "save": [ToolCall("Save the table of parts", SAVE_CHART, made.model_dump())]}


async def write(state: State, runtime: Runtime[Work]) -> State:
    """Only from the facts that are saved. The second time with what the audit found."""
    w = runtime.context
    last = {id: all[-1] for id, all in state["verdicts"].items()}
    draft, bad = state.get("draft"), state.get("bad", [])
    reply = await w.brain.think(
        w.at, prompts.write(w.run, state["scope"], state["questions"], last, await w.cases.proofs(w.run), draft, bad, state.get("chart"), state.get("chosen", [])),
        schema=REPORT_SHAPE, most_out=WRITE_TOKENS, model=w.run.work_model, effort=LOW, live=w.live,
    )  # fmt: skip
    made = Report.model_validate(json.loads(reply.text))
    line = "Corrected the report" if draft else "Wrote the report"
    return {"line": line, "save": [ToolCall("Save the report", SAVE_REPORT, made.model_dump())]}


async def audit(state: State, runtime: Runtime[Work]) -> State:
    """Every sentence against its facts: numbers by code, the meaning by a model that sees nothing else."""
    w, draft = runtime.context, state["draft"]
    proofs = await w.cases.proofs(w.run)
    bad = by_code(draft, proofs, f"{w.run.task} {w.run.asked_at.year}")
    found = {b.n for b in bad}
    lines = {n: line for n, line in lines_in(draft) if line.facts and line.text.strip() and n not in found}
    if lines:
        reply = await w.brain.think(
            w.at, prompts.audit(lines, proofs), schema=AUDIT_SHAPE, most_out=AUDIT_TOKENS, model=w.run.work_model, effort=LOW, live=w.live
        )
        wrong = {x["n"]: x["why"] for x in json.loads(reply.text)["wrong"]}
        bad += [Bad(n=n, text=lines[n].text, why=why) for n, why in wrong.items() if n in lines]
    if bad and state["drafts"] < DRAFTS:
        return {"line": f"{count(len(bad), 'sentence')} not proven, so it is written again", "save": [ToolCall("Save what is wrong", SAVE_AUDIT, Audit(bad=bad).model_dump())]}
    last = {id: all[-1] for id, all in state["verdicts"].items()}
    good = marked(draft, bad)
    used = {proofs[i - 1].url for _, line in lines_in(good) for i in line.facts if 1 <= i <= len(proofs)}
    used |= {r.url for r in state["chart"].rows} if "chart" in state else set()
    tail = tail_of(len(state["questions"]), state["rounds"], len(used), len(failures(w.run.steps)), len(bad))
    answer = render(good, state["scope"], state["questions"], last, proofs, tail, state.get("chart"), await w.cases.gone(w.run), searched(state["tried"]))
    line = f"Marked {count(len(bad), 'statement')} as unverified" if bad else "Every sentence has its proof"
    return {"line": line, "save": [], "answer": answer}


def in_turns[T](lists: list[list[T]]) -> list[T]:
    """The first of each, then the second of each. So when something is cut, no question loses everything."""
    return [x for row in zip_longest(*lists) for x in row if x is not None]


GRAPH = (
    StateGraph(State, context_schema=Work)
    .add_node("scope", scope)
    .add_node("split", split)
    .add_node("recall", recall)
    .add_node("next", next_ones)
    .add_node("challenge", challenge)
    .add_node("chart", chart)
    .add_node("route", route)
    .add_node("collect", collect)
    .add_node("verify", verify)
    .add_node("write", write)
    .add_node("audit", audit)
    .add_edge(START, "scope")
    .add_edge("scope", "split")
    .add_edge("split", "recall")
    .add_conditional_edges("recall", lambda state: "verify" if state["batch"] else "next", ["verify", "next"])
    .add_conditional_edges("next", lambda state: state["go"], ["route", "challenge", "chart", "write", END])
    .add_edge("challenge", "next")
    .add_edge("chart", "write")
    .add_edge("route", "collect")
    .add_edge("collect", "verify")
    .add_edge("verify", "next")
    .add_edge("write", "audit")
    .add_conditional_edges("audit", lambda state: END if state.get("answer") else "write", ["write", END])
)
# tool -> who asked for it
NODE_OF = {
    SAVE_SCOPE: "scope", SAVE_QUESTIONS: "split", **dict.fromkeys(SOURCES, "route"), READ: "collect",
    SAVE_VERDICTS: "verify", SAVE_CHALLENGE: "challenge", SAVE_CHART: "chart", SAVE_REPORT: "write", SAVE_AUDIT: "audit",
}  # fmt: skip


async def step(run: Run, at: Caller, brain: Brain, cases: Cases, live: Live) -> State:
    """Goes on after the last node that was saved, until there is something to save again, or the answer."""
    last, state = saved(run)
    graph = GRAPH.compile(checkpointer=InMemorySaver(), interrupt_after="*")  # only for this step: Postgres is what stays
    config: Any = {"configurable": {"thread_id": str(run.id)}}
    given: State | None = state
    if last:
        await graph.aupdate_state(config, state, as_node=last)
        given = None  # go on after `last`
    while True:
        try:
            done: Any = await graph.ainvoke(given, config, context=Work(run, at, brain, cases, live))
        except MayNotThink as why:
            # No money left: what was paid for is not lost
            no, proofs = why.__cause__, await cases.proofs(run)
            if not (isinstance(no, NotDone) and no.code == "over_budget" and proofs):
                raise
            answer = facts_only(state["questions"], state["scope"], proofs, len(failures(run.steps)), f"I had to stop before the report: {why}.")
            return {"line": "No money left, so these are the facts until now", "save": [], "answer": answer}
        if done.get("save") or done.get("answer"):
            return done  # type: ignore[no-any-return]
        given = None


def saved(run: Run) -> tuple[str, State]:
    """The state after the last node that is done, from its saved steps. A search or a page that failed is done too."""
    last, turn, state = "", 0, State(hits={}, verdicts={}, rounds=0, facts=0, tried={}, opened={}, batch=[], ways=set(), challenges=0, drafts=0, bad=[])
    for s in run.steps:
        if s.tool not in NODE_OF:
            continue
        if s.tool.startswith("save_") and s.status != "done":
            raise MayNotGoOn("the research could not be saved")
        last = NODE_OF[s.tool]
        if s.tool == SAVE_SCOPE:
            state["scope"] = Scope.model_validate(s.input)
        elif s.tool == SAVE_QUESTIONS:
            state["questions"] = Questions.model_validate(s.input).questions
        elif s.tool == SAVE_VERDICTS:
            found = Verdicts.model_validate(s.input)
            state["rounds"], state["facts"], state["chosen"] = found.round, found.facts, found.chosen
            state["questions"] = state["questions"] + found.new
            for v in found.verdicts:
                state["verdicts"].setdefault(v.question, []).append(v)
        elif s.tool == SAVE_CHALLENGE:
            doubt = Challenge.model_validate(s.input)
            state["questions"] = state["questions"] + doubt.new
            state["challenges"] = state["challenges"] + 1 if doubt.new else CHALLENGES
        elif s.tool == SAVE_CHART:
            state["chart"] = Chart.model_validate(s.input)
        elif s.tool == SAVE_REPORT:
            state["draft"], state["drafts"] = Report.model_validate(s.input), state["drafts"] + 1
        elif s.tool == SAVE_AUDIT:
            state["bad"] = Audit.model_validate(s.input).bad
        elif s.tool == READ:
            page = Read.model_validate(s.input)
            state["opened"].setdefault(page.url, []).extend(page.questions)
            if not state["tried"]:  # before the first search: pages of earlier researches
                last = "recall"
                state["batch"] += [id for id in page.questions if id not in state["batch"]]
        else:
            if s.turn != turn:
                turn, state["batch"], state["hits"], state["ways"] = s.turn, [], {}, set()
            search = Search.model_validate(s.input)
            state["tried"].setdefault(search.question, []).append(f"{SOURCES[s.tool]}: {search.query}")
            state["ways"].add(s.tool)
            if search.question not in state["batch"]:
                state["batch"].append(search.question)
            if s.status == "done":
                state["hits"] = hits_in(s.output or "") | state["hits"]
    return last, state


def hits_in(text: str) -> dict[str, str]:
    """address -> title, address and extract, from what a search answered (`write_up` in shared/tools/search.py)."""
    found = re.findall(r"^- (.*)\n  (https?://\S+)\n((?:(?!- ).*\n?)*)", text, re.MULTILINE)
    return {url: f"{title}\n{url}\n{extract.strip()[:EXTRACT]}" for title, url, extract in found}
