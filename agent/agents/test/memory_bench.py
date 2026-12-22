"""Does the agent get better with experience? One LangGraph ReAct agent, several memory setups ("arms").

    uv run memory_bench.py --model scripted            # free: checks the benchmark itself, no LLM
    uv run memory_bench.py --pilot 5                   # a few practice tasks, A0 vs ceiling
    uv run memory_bench.py                             # the full run
    uv run memory_bench.py --report runs/memory/<file> # recompute the numbers from a saved run

Arms now: A0 no memory, A1 raw history in the prompt, A2 agent/memory/ (learning from feedback + recall), ceiling (all
rules in the prompt). A3 and A4 (dreaming, skills) come later as another class with the same two methods.

Each seed: 30 learning tasks in order with Maya's feedback, and 60 unseen tasks with memory frozen after
0, 15 and 30 of them. One rule changes after task 15. Results are at the bottom of this file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import statistics
import time
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from agent_memory import MemoryMiddleware, MemoryStore, OpenAIEmbedder, form
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_core.callbacks import AsyncCallbackHandler, BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_openai import ChatOpenAI

import memory_world as w
from memory_demo import new_company

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parents[2] / ".env")

LEARN, TEST = 30, 60
MAX_MODEL_CALLS = 8
# ESTIMATED list prices for gpt-6-luna per token (third-party lists, 2026-12-20): input, cached input, output.
PRICE = (0.10 / 1e6, 0.01 / 1e6, 0.50 / 1e6)


class BudgetReached(Exception):
    pass


class Meter(AsyncCallbackHandler):
    """Counts calls, tokens and cost, and refuses a call before it is made if a limit is reached."""

    raise_error = True

    def __init__(self, max_usd: float, max_requests: int):
        self.max_usd, self.max_requests = max_usd, max_requests
        self.requests, self.usd = 0, 0.0

    async def on_chat_model_start(self, *args: Any, **kwargs: Any) -> None:
        if self.requests >= self.max_requests or self.usd >= self.max_usd:
            raise BudgetReached(f"{self.requests} requests, ${self.usd:.3f}")
        self.requests += 1


class Spend(BaseCallbackHandler):
    """Puts the learning calls (made inside agent/memory/) on the same meter."""

    raise_error = True

    def __init__(self, meter: Meter):
        self.meter, self.usd, self.calls = meter, 0.0, 0

    def on_chat_model_start(self, *args: Any, **kwargs: Any) -> None:
        if self.meter.requests >= self.meter.max_requests or self.meter.usd >= self.meter.max_usd:
            raise BudgetReached(f"{self.meter.requests} requests, ${self.meter.usd:.3f}")
        self.meter.requests += 1

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        usd = usage([g.message for gs in response.generations for g in gs])["usd"]
        self.usd, self.calls, self.meter.usd = self.usd + usd, self.calls + 1, self.meter.usd + usd


def usage(messages: list[BaseMessage]) -> dict[str, float]:
    tin = cached = tout = calls = 0
    for m in messages:
        if isinstance(m, AIMessage):
            calls += 1
            u = m.usage_metadata or {}
            tin += u.get("input_tokens", 0)
            tout += u.get("output_tokens", 0)
            cached += (u.get("input_token_details") or {}).get("cache_read", 0) or 0
    return {"calls": calls, "in": tin, "cached": cached, "out": tout,
            "usd": (tin - cached) * PRICE[0] + cached * PRICE[1] + tout * PRICE[2]}


# ------------------------------------------------------------------ arms

class NoMemory:
    name = "A0"

    def context(self, task: str = "") -> str:
        return ""

    def observe(self, lead: w.Lead, attempt: w.Attempt, note: str) -> None:
        pass


class RawHistory(NoMemory):
    """Every past task in full, oldest first. The simplest thing that could work, so memory has to beat it."""

    name = "A1"

    def __init__(self) -> None:
        self.log: list[str] = []

    def context(self, task: str = "") -> str:
        return "Your past work, oldest first:\n\n" + "\n\n".join(self.log) if self.log else ""

    def observe(self, lead: w.Lead, attempt: w.Attempt, note: str) -> None:
        looked = ", ".join(f"{s}={lead.apex if s == 'apex' else lead.ledger}" for s in attempt.sources) or "not checked"
        s = attempt.saved
        did = "saved nothing" if not s else "dropped the lead" if s["decision"] == "drop" else (
            f"contacted by {s['channel']}, follow-up in {s['follow_up_days']} days, message: \"{s['body']}\"")
        self.log.append(f"[{len(self.log) + 1}] {lead.task()}\n{lead.person}, {lead.title}, {lead.company}, {lead.industry}, "
                        f"{lead.country}. They wrote: \"{lead.message}\" Headcount: {looked}.\nYou {did}\nMaya said: {note}")


class Frozen(NoMemory):
    """A copy of what an arm knows right now, so tests can run while it keeps learning."""

    def __init__(self, arm: NoMemory, tasks: list[str]) -> None:
        self.name, self.texts = arm.name, {t: arm.context(t) for t in tasks}

    def context(self, task: str = "") -> str:
        return self.texts[task]


class Memory(NoMemory):
    """The real agent/memory/ code. The recalled text goes where MemoryMiddleware puts it: after the fixed prompt."""

    name = "A2"

    def __init__(self, store: MemoryStore, llm: BaseChatModel) -> None:
        self.store, self.llm, self.ctx, self.last = store, llm, new_company("Nimbus Desk (benchmark)"), None

    def context(self, task: str = "") -> str:
        self.last = self.store.recall(self.ctx, task)
        return self.last.text

    def observe(self, lead: w.Lead, attempt: w.Attempt, note: str) -> None:
        good = note.startswith("Looks great")
        seen = f"{lead.person}, {lead.title}, {lead.company}, {lead.industry}, {lead.country}. Checked: {attempt.sources}"
        episode = self.store.record_episode(self.ctx, key=lead.id, goal=lead.task(), outcome="success" if good else "partial", source_type="test",
                                            trace=[{"trust": "external", "text": seen}, {"trust": "agent", "text": str(attempt.saved)}], recall=self.last)
        fb = self.store.add_feedback(self.ctx, key=lead.id, source="founder", verdict="accepted" if good else "edited", episode=episode, note=note)
        if not good:
            form(self.store, self.llm, self.ctx, episode, [fb])


class Ceiling(NoMemory):
    name = "ceiling"

    def __init__(self, version: int) -> None:
        self.version = version

    def context(self, task: str = "") -> str:
        return w.rules_text(self.version)


# ------------------------------------------------------------------ the agent

class Bench:
    def __init__(self, model: str, meter: Meter, parallel: int, out: Path):
        self.model_name, self.meter, self.gate, self.out = model, meter, asyncio.Semaphore(parallel), out
        self.llm: BaseChatModel = ScriptedModel() if model == "scripted" else ChatOpenAI(
            model=model, use_responses_api=True, reasoning={"effort": "none"}, timeout=60, max_retries=5, max_tokens=800)
        self.rows: list[dict[str, Any]] = []
        self.errors = 0

    def save(self, row: dict[str, Any]) -> None:
        self.rows.append(row)
        with self.out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def prompt(self, context: str) -> str:
        return w.PERSONA + (f"\n\n{context}" if context else "")

    async def do_lead(self, lead: w.Lead, context: str, version: int, **tags: Any) -> tuple[w.Attempt, dict[str, bool]]:
        attempt = w.Attempt()
        agent = create_agent(self.llm, tools=w.make_tools(lead, attempt), system_prompt=self.prompt(context),
                             middleware=[ModelCallLimitMiddleware(run_limit=MAX_MODEL_CALLS, exit_behavior="end")])
        async with self.gate:
            t = time.perf_counter()
            result = await agent.ainvoke({"messages": [("user", lead.task())]},
                                         {"callbacks": [self.meter], "recursion_limit": 60})
            secs = time.perf_counter() - t
        u = usage(result["messages"])
        self.meter.usd += u["usd"]
        checks = w.check(lead, attempt, version)
        self.save({**tags, "lead": lead.id, "version": version, "size": lead.ledger, "checks": checks,
                   "ok": all(checks.values()), "secs": round(secs, 2), **u, "sources": attempt.sources, "saved": attempt.saved})
        return attempt, checks

    async def ask(self, item: dict[str, Any], arm: NoMemory, seed: int) -> None:
        """A2 answers as a real agent would, with MemoryMiddleware and its memory_search tool."""
        system = self.prompt("" if isinstance(arm, Memory) else arm.context(item["q"])) + ("\n\nMaya is now asking you a question. Answer in one short sentence. "
                                         "If you do not know, say you don't know.")
        async with self.gate:
            if isinstance(arm, Memory):
                agent = create_agent(self.llm, [], system_prompt=system, middleware=[
                    MemoryMiddleware(arm.store, arm.ctx, can_remember=False), ModelCallLimitMiddleware(run_limit=4, exit_behavior="end")])
                messages = (await agent.ainvoke({"messages": [("user", item["q"])]}, {"callbacks": [self.meter]}))["messages"]
            else:
                messages = [await self.llm.ainvoke([("system", system), ("user", item["q"])], {"callbacks": [self.meter]})]
        r, u = messages[-1], usage(messages)
        self.meter.usd += u["usd"]
        self.save({"arm": arm.name, "seed": seed, "phase": "quiz", "kind": item["kind"], "q": item["q"], "answer": r.text,
                   "ok": w.grade_quiz(item, r.text), **u})

    async def unseen(self, arm: NoMemory, seed: int, after: int, n: int) -> None:
        """Memory is frozen: the context is read once and nothing is observed."""
        version = 1 if after <= w.CHANGE_AFTER else 2
        await gather(*(self.do_lead(x, arm.context(x.task()), version, arm=arm.name, seed=seed, phase="test", after=after)
                       for x in w.make_leads("test", n)))

    async def learn(self, arm: NoMemory, seed: int, n_learn: int, n_test: int) -> None:
        """Learning tasks one after another; the unseen tests run next to them on a frozen copy."""
        history, tests = [], []
        for i, lead in enumerate(w.make_leads("learn", n_learn, seed), start=1):
            version = 1 if i <= w.CHANGE_AFTER else 2
            attempt, checks = await self.do_lead(lead, await asyncio.to_thread(arm.context, lead.task()), version, arm=arm.name, seed=seed, phase="learn", after=i)
            note = w.founder_feedback(lead, attempt, checks, version, random.Random(f"{seed}-{i}"))
            await asyncio.to_thread(arm.observe, lead, attempt, note)
            history.append((lead, attempt, note))
            if arm.name != "A0" and i in (w.CHANGE_AFTER, n_learn):
                tests.append(asyncio.create_task(self.unseen(await asyncio.to_thread(Frozen, arm, [x.task() for x in w.make_leads("test", n_test)]), seed, i, n_test)))
        quiz = w.make_quiz(history)
        await gather(*tests, *(self.ask(q, arm, seed) for q in quiz))


async def gather(*jobs: Any) -> None:
    """Wait for everything, then raise the first problem, so no task is left running."""
    for r in await asyncio.gather(*jobs, return_exceptions=True):
        if isinstance(r, BaseException):
            raise r


async def full(bench: Bench, seeds: int, n_learn: int, n_test: int, memory: MemoryStore | None, former: Any) -> None:
    jobs = []
    for s in range(seeds):
        jobs += [bench.learn(NoMemory(), s, n_learn, n_test), bench.learn(RawHistory(), s, n_learn, n_test)]
        if memory:
            jobs.append(bench.learn(Memory(memory, former), s, n_learn, n_test))
        # Without memory only the rules version matters: after=0 stands for 0 and 15 tasks, after=n_learn for the end.
        jobs += [bench.unseen(NoMemory(), s, a, n_test) for a in (0, n_learn)]
        jobs += [bench.unseen(Ceiling(v), s, a, n_test) for v, a in ((1, 0), (2, n_learn))]
    await gather(*jobs)


async def pilot(bench: Bench, n: int) -> None:
    leads = w.make_leads("practice", n)
    for arm in (Ceiling(1), NoMemory()):
        await gather(*(bench.do_lead(x, arm.context(), 1, arm=arm.name, seed=0, phase="pilot", after=0) for x in leads))


# ------------------------------------------------------------------ numbers

def boot(values: list[float], rounds: int = 4000) -> tuple[float, float]:
    rng = random.Random(0)
    means = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(rounds))
    return means[int(rounds * 0.025)], means[int(rounds * 0.975)]


def by_lead(rows: list[dict[str, Any]], arm: str, after: int, value: Any) -> dict[str, float]:
    """Mean over seeds for each unseen lead. The lead is the unit we resample, because seeds share leads."""
    d = defaultdict(list)
    for r in rows:
        if r["phase"] == "test" and r["arm"] == arm and r["after"] == after:
            d[r["lead"]].append(value(r))
    return {k: statistics.fmean(v) for k, v in d.items()}


def strict(r: dict[str, Any]) -> float:
    return float(r["ok"])


def followed(r: dict[str, Any]) -> float:
    return statistics.fmean(map(float, r["checks"].values()))


def repeat_mistakes(rows: list[dict[str, Any]], arm: str) -> tuple[int, int]:
    """After a rule was broken once, how often is it broken again when it next applies? Resets when the rules change."""
    again = chances = 0
    streams = defaultdict(list)
    for r in rows:
        if r["phase"] == "learn" and r["arm"] == arm:
            streams[r["seed"]].append(r)
    for stream in streams.values():
        seen: set[tuple[int, str]] = set()
        for r in sorted(stream, key=lambda x: x["after"]):
            for rule, ok in r["checks"].items():
                if (r["version"], rule) in seen:
                    chances += 1
                    again += not ok
                elif not ok:
                    seen.add((r["version"], rule))
    return again, chances


def report(rows: list[dict[str, Any]], model: str) -> str:
    out = [f"model={model}  rows={len(rows)}"]
    pct = lambda x: f"{100 * x:5.1f}%"
    phases = {r["phase"] for r in rows}
    if "pilot" in phases:
        for arm in ("A0", "ceiling"):
            rs = [r for r in rows if r["phase"] == "pilot" and r["arm"] == arm]
            if rs:
                out.append(f"pilot {arm:8} n={len(rs)} strict={pct(statistics.fmean(map(strict, rs)))} "
                           f"rules followed={pct(statistics.fmean(map(followed, rs)))} calls/task={statistics.fmean(r['calls'] for r in rs):.1f}")
    if "test" in phases:
        end = max(r["after"] for r in rows if r["phase"] == "test")
        out.append("\nUnseen tasks (strict = every rule right; 95% CI over leads)")
        for arm, after, base in (("A0", 0, 0), ("A1", w.CHANGE_AFTER, 0), ("A2", w.CHANGE_AFTER, 0), ("ceiling", 0, 0),
                                 ("A0", end, end), ("A1", end, end), ("A2", end, end), ("ceiling", end, end)):
            s = by_lead(rows, arm, after, strict)
            if not s:
                continue
            f, a0, top = by_lead(rows, arm, after, followed), by_lead(rows, "A0", base, strict), by_lead(rows, "ceiling", base, strict)
            line = f"  {'old' if base == 0 else 'new'} rules  {arm:8} after {after:2}: strict {pct(statistics.fmean(s.values()))}  followed {pct(statistics.fmean(f.values()))}"
            if arm != "A0" and a0.keys() == s.keys():
                diff = [s[k] - a0[k] for k in s]
                lo, hi = boot(diff)
                line += f"  vs A0 {100 * statistics.fmean(diff):+.1f} pts [{100 * lo:+.1f}, {100 * hi:+.1f}]"
                gap = statistics.fmean(top.values()) - statistics.fmean(a0.values()) if top else 0
                if arm != "ceiling" and gap > 0:
                    line += f"  gain {statistics.fmean(diff) / gap:.2f}"
            out.append(line)
        out.append("\nPer rule, unseen tasks, new rules (% followed)")
        rules = ["source", "decision", "channel", "follow_up", "demo_link", "sign_off", "length", "no_price"]
        for arm in ("A0", "A1", "A2", "ceiling"):
            rs = [r for r in rows if r["phase"] == "test" and r["arm"] == arm and r["after"] == end]
            cells = [(k, [r["checks"][k] for r in rs if k in r["checks"]]) for k in rules]
            out.append(f"  {arm:8} " + "  ".join(f"{k} {100 * statistics.fmean(v):.0f}" for k, v in cells if v))
        out.append("\nPer seed, strict, new rules")
        for arm in ("A0", "A1", "A2", "ceiling"):
            vals = [statistics.fmean(strict(r) for r in g) for g in (
                [r for r in rows if r["phase"] == "test" and r["arm"] == arm and r["after"] == end and r["seed"] == s]
                for s in sorted({r["seed"] for r in rows})) if g]
            out.append(f"  {arm:8} " + "  ".join(pct(v) for v in vals))
    if "learn" in phases:
        out.append("\nRepeated mistakes while learning")
        for arm in ("A0", "A1", "A2"):
            again, chances = repeat_mistakes(rows, arm)
            if chances:
                out.append(f"  {arm}: {again}/{chances} = {pct(again / chances)}")
    if "quiz" in phases:
        out.append("\nQuiz")
        for arm in ("A0", "A1", "A2"):
            kinds = defaultdict(list)
            for r in rows:
                if r["phase"] == "quiz" and r["arm"] == arm:
                    kinds[r["kind"]].append(r["ok"])
            out.append(f"  {arm}: " + "  ".join(f"{k} {sum(v)}/{len(v)}" for k, v in kinds.items()))
    out.append("\nCost per task (estimated prices)")
    for arm in ("A0", "A1", "A2", "ceiling"):
        rs = [r for r in rows if r["arm"] == arm and r["phase"] in ("test", "pilot")]
        if rs:
            secs = sorted(r["secs"] for r in rs)
            out.append(f"  {arm:8} in {statistics.fmean(r['in'] for r in rs):7.0f} (cached {statistics.fmean(r['cached'] for r in rs):.0f})"
                       f"  out {statistics.fmean(r['out'] for r in rs):4.0f}  ${statistics.fmean(r['usd'] for r in rs):.5f}"
                       f"  p50 {secs[len(secs) // 2]:.1f}s  p95 {secs[int(len(secs) * 0.95)]:.1f}s")
    out.append(f"  total: {sum(r['calls'] for r in rows)} model calls, ${sum(r['usd'] for r in rows):.3f}")
    return "\n".join(out)


# ------------------------------------------------------------------ a stand-in for the LLM

class ScriptedModel(BaseChatModel):
    """No intelligence: it follows a rule only if the rule's words are in its prompt. It exists to prove the
    benchmark works (A0 must fail, the ceiling must pass, A1 must climb). Its scores are never results."""

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        p, seen = messages[0].text, [m.text for m in messages if m.type == "tool"]
        ask = next(m.text for m in messages if m.type == "human")
        if "Maya is now asking" in p:
            return self._say(AIMessage("I don't know."))
        lead_id, company = re.search(r"lead (L-\d+): .*? from (.+?)\. Please", ask).groups()  # type: ignore[union-attr]
        if not seen:
            return self._call("get_lead", lead_id=lead_id)
        if len(seen) == 1:
            return self._call("company_headcount", company=company, source="ledger" if "Ledger" in p else "apex")
        people = int(re.search(r"has (\d+)", seen[1]).group(1))  # type: ignore[union-attr]
        minimum = re.findall(r"fewer than (\d+)|anyone under (\d+)", p)
        if minimum and people < int("".join(minimum[-1])):
            return self._call("save_outreach", lead_id=lead_id, decision="drop")
        phone = "healthcare" in seen[0] and re.search(r"Healthcare (leads: use|people only respond by) phone", p)
        linkedin = "fintech" in seen[0] and re.search(r"Fintech (leads: use linkedin|people answer on LinkedIn)", p)
        days = 2 if "India" in seen[0] and "2 days" in p else 5 if "5 days" in p else 3
        body = ("Happy to help. " + ("" if re.search(r"price", p) else "Our price is fair. ")
                + ("" if f"{w.MAX_WORDS} words" in p else "word " * 70)
                + (w.DEMO_LINK + " " if w.DEMO_LINK in p else "") + (w.SIGN_OFF if w.SIGN_OFF in p else "Best"))
        return self._call("save_outreach", lead_id=lead_id, decision="contact", body=body, follow_up_days=days,
                          channel="phone" if phone else "linkedin" if linkedin else "email")

    def _call(self, name: str, **args: Any) -> ChatResult:
        return self._say(AIMessage("", tool_calls=[{"name": name, "args": args, "id": uuid.uuid4().hex}]))

    def _say(self, m: AIMessage) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=m)])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gpt-6-luna")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--learn", type=int, default=LEARN)
    ap.add_argument("--test", type=int, default=TEST)
    ap.add_argument("--pilot", type=int, default=0, help="only N practice tasks, A0 and ceiling")
    ap.add_argument("--parallel", type=int, default=12)
    ap.add_argument("--max-usd", type=float, default=3.0)
    ap.add_argument("--max-requests", type=int, default=8000)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    if a.report:
        print(report([json.loads(x) for x in a.report.read_text(encoding="utf-8").splitlines()], a.report.stem))
        return
    if not a.pilot and a.learn <= w.CHANGE_AFTER:
        ap.error(f"--learn must be more than {w.CHANGE_AFTER}, when the rule changes")
    out = HERE / "runs" / "memory" / f"{time.strftime('%m%d-%H%M%S')}-{a.model}{'-pilot' if a.pilot else ''}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    bench = Bench(a.model, Meter(a.max_usd, a.max_requests), a.parallel, out)
    memory = former = spend = None
    if a.model != "scripted" and not a.pilot:
        spend = Spend(bench.meter)
        memory = MemoryStore(os.environ["APP_DATABASE_URL"], OpenAIEmbedder())
        former = ChatOpenAI(model=a.model, use_responses_api=True, reasoning={"effort": "none"}, timeout=60, max_retries=5, max_tokens=2500, callbacks=[spend])
    t = time.perf_counter()
    try:
        asyncio.run(pilot(bench, a.pilot) if a.pilot else full(bench, a.seeds, a.learn, a.test, memory, former))
    except Exception as e:  # noqa: BLE001 - whatever stopped it, keep and report the finished rows
        print(f"\nSTOPPED EARLY, numbers below are incomplete: {type(e).__name__}: {str(e)[:300]}\n")
    if bench.rows:
        print(report(bench.rows, a.model + (" (NOT A RESULT: no LLM)" if a.model == "scripted" else "")))
    if memory and spend:
        memory.close()
        print(f"  learning (A2): {spend.calls} model calls, ${spend.usd:.3f}")
    print(f"\n{time.perf_counter() - t:.0f}s, {bench.meter.requests} requests, saved to {out.relative_to(HERE)}")


if __name__ == "__main__":
    main()


# =====================================================================================
# RESULTS (newest last)
# =====================================================================================
#
# 2026-12-22  Benchmark check with --model scripted (no LLM, so NOT a result): A0 0%, A1 100%, ceiling 100%
#   strict on unseen tasks, 1,332 rows in 40 s. The tools, checkers, feedback and scoring work end to end.
#
# 2026-12-22  --pilot 3, gpt-6-luna, effort none. STOPPED EARLY by the OpenAI rate limit; no more credits.
#   ceiling: 3 of 3 practice leads followed every rule (1 drop, 1 email, 1 linkedin). A0: no finished runs.
#   3.0 model calls, 1,723 input + 126 output tokens, est. $0.00024 per task, p50 7.7 s.
#   Only shows that a real model can follow the rules when told. The Phase 1 gate (ceiling - A0 >= 30 points)
#   is NOT measured yet.
#
# 2026-12-22  --pilot 10, gpt-6-luna, effort none: A0 0% strict (37.5% of rules followed), ceiling 100%.
#   So the tasks do need memory. The Phase 1 gate (>= 30 points) passes on this small sample.
#
# 2026-12-22  SMALL RUN: --seeds 1 --learn 24 --test 20, gpt-6-luna, effort none, text-embedding-3-small.
#   One seed and 20 unseen leads, so differences between A1 and A2 are not proven. 268 rows, 391 s, est. $0.065.
#
#   Unseen leads, all rules right      after 15 (old rules)   after 24 (new rules)   rules followed (new)
#     A0 no memory                      0%                     0%                    39.4%
#     A1 raw history in the prompt     80%                    95%                    97.5%
#     A2 agent/memory/                 65%                    80%  [CI 60-95 vs A0]  96.9%
#     ceiling                         100%                   100%                   100%
#   Repeated mistakes while learning: A0 58.0%, A1 18.4%, A2 8.5%.
#   Input tokens per task: A1 9,944 (9,288 cached), A2 2,994. Estimated cost: A1 $0.00022, A2 $0.00032, because cached
#   tokens are cheap and A2's prompt changes per task. A1 keeps growing with every task; A2 does not.
#   Quiz: A2 got preferences 3/3, what worked 2/2, the changed rule 1/1, "I don't know" 3/3, but past events 0/3:
#   search covers memories, not episodes. A1 got past events 3/3.
#   Also seen: keeping the founder's own words also saved a useless line ("Kavya Mehta never saw your message").
#
# 2026-12-23  Quiz again after adding search over past events: --seeds 1 --learn 24 --test 1, gpt-6-luna, est. $0.030.
#   A2 12/12 (past events 3/3, was 0/3). A1 11/12, A0 3/12. A2 now answers with MemoryMiddleware and its
#   memory_search tool, like a real agent. Only the quiz counts here: one test lead is too few for the other numbers.
