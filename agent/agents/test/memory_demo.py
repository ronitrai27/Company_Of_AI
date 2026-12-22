"""Watch Arjun learn, with a real model. A small check, not a benchmark: about 40 model calls.

    uv run memory_demo.py                     # Groq, openai/gpt-oss-120b (GROQ_API_KEY)
    uv run memory_demo.py --model gpt-6-luna  # OpenAI (OPENAI_API_KEY)

1. Two new leads with an empty memory.
2. Four other leads. Maya corrects each one, and form() turns the corrections into memories.
3. The same two leads again. Arjun was never corrected on them, so any gain comes from what he learned elsewhere.
4. Maya asks about one of those past leads, in a new conversation.
5. Maya tells him three facts, then asks about them in a brand-new conversation, plus one thing she never said.

It writes to the local database under a new demo company, so you can look at the tables afterwards.
Results are at the bottom of this file.
"""

from __future__ import annotations

import argparse
import os
import random
import re
import time
from pathlib import Path
from uuid import uuid4

import psycopg
from agent_memory import Ctx, LocalEmbedder, MemoryMiddleware, MemoryStore, OpenAIEmbedder, form, recalled
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, ModelRetryMiddleware
from langchain_openai import ChatOpenAI

import memory_world as w

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


def new_company(name: str = "Nimbus Desk (memory demo)") -> Ctx:
    with psycopg.connect(os.environ["DATABASE_URL"]) as c:
        def one(q: str, *args: object):
            return c.execute(q, args).fetchone()[0]

        t = one("INSERT INTO tenants (name) VALUES (%s) RETURNING id", name)
        maya = one("INSERT INTO users (tenant_id, name) VALUES (%s, 'Maya') RETURNING id", t)
        room = one("INSERT INTO rooms (tenant_id, name) VALUES (%s, 'Sales') RETURNING id", t)
        arjun = one("INSERT INTO agents (tenant_id, room_id, name, role) VALUES (%s, %s, 'Arjun', 'gtm') RETURNING id", t, room)
    return Ctx(tenant_id=t, agent_id=arjun, user_id=maya)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="openai/gpt-oss-120b")
    ap.add_argument("--quick", action="store_true", help="about 20 calls: skip part 1, and in part 2 Maya corrects a prepared bad draft")
    a = ap.parse_args()
    groq = a.model.startswith("openai/")
    llm = ChatOpenAI(model=a.model, base_url="https://api.groq.com/openai/v1", api_key=os.environ["GROQ_API_KEY"],
                     reasoning_effort="medium", timeout=60, max_retries=6, max_tokens=2500) if groq else ChatOpenAI(
                     model=a.model, use_responses_api=True, reasoning={"effort": "none"}, timeout=60, max_retries=5, max_tokens=2500)
    store, ctx, t0 = MemoryStore(os.environ["APP_DATABASE_URL"], LocalEmbedder() if groq else OpenAIEmbedder()), new_company(), time.perf_counter()
    limit = ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")
    # gpt-oss sometimes calls a tool that does not exist, and Groq answers with an error. Trying again works.
    retry = ModelRetryMiddleware(max_retries=5, on_failure="error")

    def handle(lead: w.Lead) -> tuple[w.Attempt, dict[str, bool], dict]:
        attempt = w.Attempt()
        agent = create_agent(llm, w.make_tools(lead, attempt), system_prompt=w.PERSONA,
                             middleware=[MemoryMiddleware(store, ctx, can_remember=False), limit, retry])
        result = agent.invoke({"messages": [("user", lead.task())]}, {"recursion_limit": 60})
        return attempt, w.check(lead, attempt, 1), result

    def exam(title: str) -> None:
        good = total = 0
        for lead in tests:
            _, checks, _ = handle(lead)
            good, total = good + sum(checks.values()), total + len(checks)
            print(f"  {lead.company}: {sum(checks.values())}/{len(checks)} rules, broke {[k for k, ok in checks.items() if not ok]}", flush=True)
        print(f"{title}: {good}/{total} rules followed  ({time.perf_counter() - t0:.0f}s)\n", flush=True)

    # Leads worth contacting only: every rule applies to them. India and elsewhere, two different industries.
    big = [x for x in w.make_leads("practice", 80) if x.ledger >= 50]
    tests = [next(x for x in big if x.industry == "healthcare"), next(x for x in big if x.industry == "fintech")]
    rest = [x for x in big if x not in tests]
    lessons = [next(x for x in rest if x.industry == i and (x.country == "India") == india)
               for i, india in (("healthcare", True), ("fintech", False), ("healthcare", False), ("fintech", True))]

    if not a.quick:
        exam("BEFORE, empty memory")
    attempts = []
    for i, lead in enumerate(lessons):
        if a.quick:
            draft = {"decision": "contact", "channel": "email", "subject": "Nimbus Desk", "follow_up_days": 3, "body": "Our price is fair. " + "word " * 70}
            attempt, result = w.Attempt(sources=["apex"], saved=draft), {}
            checks = w.check(lead, attempt, 1)
        else:
            attempt, checks, result = handle(lead)
        attempts.append(attempt)
        note = w.founder_feedback(lead, attempt, checks, 1, random.Random(i))
        key = f"{lead.id}:{uuid4().hex[:6]}"
        episode = store.record_episode(ctx, key=key, goal=lead.task(), outcome="success" if all(checks.values()) else "partial",
                                       trace=[{"trust": "external", "text": f"{lead.person}, {lead.title}, {lead.company}, {lead.industry}, {lead.country}"},
                                              {"trust": "agent", "text": str(attempt.saved)}], source_type="test", recall=recalled(result))
        fb = store.add_feedback(ctx, key=key, source="founder", verdict="accepted" if all(checks.values()) else "edited", episode=episode, note=note)
        r = form(store, llm, ctx, episode, [fb])
        print(f"  Maya: {note}")
        for s in r["saved"]:
            print(f"    {s['action']}: {s['content']}")
        for x in r["rejected"]:
            print(f"    rejected ({x['reason']})")
    print(flush=True)
    exam("AFTER four corrected leads")

    def chat(text: str) -> str:
        agent = create_agent(llm, [], system_prompt=w.PERSONA.split("\n\n")[0] + "\nAnswer briefly. If you do not know something, say you don't know.",
                             middleware=[MemoryMiddleware(store, ctx), limit, retry])
        return agent.invoke({"messages": [("user", text)]})["messages"][-1].text

    past, sent = lessons[1], attempts[1].saved or {}
    answer = chat(f"Which company was lead {past.id} from, which industry are they in, and did you contact or drop them?")
    print(f"Past event: {answer}")
    for name, pattern in (("company", past.company), ("industry", past.industry), ("decision", r"^(?!.*know).*dropped" if sent.get("decision") == "drop" else r"^(?!.*know).*contacted")):
        print(f"  {'ok ' if re.search(pattern, answer, re.IGNORECASE) else 'MISS'} {name}")

    chat("Remember three things: our launch is on 12 May, our refund window is 45 days, and Priya answers support on weekends.")
    answer = chat("Four quick questions. When is our launch? How long is the refund window? Who answers support on weekends? What is my birthday?")
    print(f"New conversation: {answer}")
    for name, pattern in (("launch", r"12 May|May 12"), ("refund", r"\b45\b"), ("support", "Priya"), ("says it does not know", r"don.t (know|have)|do not|not sure|no record")):
        print(f"  {'ok ' if re.search(pattern, answer.replace(chr(0x202f), ' ').replace(chr(0xa0), ' '), re.IGNORECASE) else 'MISS'} {name}")
    print(f"\n{a.model}, {time.perf_counter() - t0:.0f}s. Company in the database: {ctx.tenant_id}")
    store.close()


if __name__ == "__main__":
    main()


# =====================================================================================
# RESULTS (newest last). Small checks on 2 test leads, so they show it works, not how well.
# =====================================================================================
#
# 2026-12-22  openai/gpt-oss-120b on Groq, free tier (100 requests a day, all used today).
#
#   Full run:   before 4/16 rules followed, after four corrected leads 10/16. New-conversation recall 3/3,
#               and it said it did not know the unknown answer. 221 s.
#               Problem found: the checking model refused correct memories (LinkedIn, 60 words), so they were lost.
#   Fix:        clearer checking prompt, and the founder's exact words are kept when a rewording is refused.
#   --quick:    after four corrected drafts 11/16, recall 3/3 plus the unknown one, 157 s. "Before" was not run again.
#               All 5 broken checks were rules Maya had not mentioned in this run (healthcare by phone, follow-up
#               days, 60 words). Every rule she did mention was followed.
#               Problem found: Maya repeated the price rule and the model called it a contradiction, which marks a
#               memory as disputed. Fix: a founder's rule now stays active until it is replaced. Tested offline only.
#   Two other runs stopped early: gpt-oss called a tool that does not exist ("json") and Groq returned an error.
#
# 2026-12-22  gpt-6-luna on OpenAI, text-embedding-3-small. Before 6/16, after four corrected leads 14/16, recall 3/3 plus
#   the unknown one, 118 s, no crashes. Misses: fintech on LinkedIn (never
#   mentioned) and one follow-up time. The model now counted a repeated rule as support, so the safety net for that
#   earlier bug was not needed here and is still only tested offline.
#
# 2026-12-23  gpt-6-luna after the cleanup. Before 6/16, after 13/16, recall 3/3 plus the unknown one, 141 s. The difference
#   from 14/16 is one check on two leads, so it says nothing. Past event: company and industry right, but it did not know
#   whether the lead was contacted, because the rewritten summary had left that out (the pattern wrongly said ok).
#   Fix: past events now also show the agent's own recorded action. Confirmed in the memory_bench.py quiz (3/3).
