"""Runs the company. A goal in, work out: plan, cards, workers, whiteboard, standup.

    python -m company run "ship the landing page this week"
    python -m company overnight        # every open and blocked card gets another try, then the standup
    python -m company status           # the whiteboard
    python -m company standup          # the report of what the team did

Works without the server: the board is a file, the engine reads its own .env.
With the server up, the same workers register in infra/workers/worker.py.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import time
from datetime import date, datetime
from pathlib import Path

from firebull.llm import LLM, LLMError

from . import connectors, flows, memory, personas, schedule
from .fastpath import try_fast
from .board import LOG_DIR, ROOT, STANDUP_DIR, Board, Card, now
from firebull.env import load_env  # the engine's own loader; the repo-root .env carries the keys

load_env(str(ROOT / ".env"))
from .bridge import FirebullWorker, run_card_text, workers_by_role

# Headless company context: there is no chat owner to approve a risky call,
# so eval mode applies (risky calls are always blocked) and the shell falls
# back to a plain-environment direct run when no sandbox can start here.
os.environ.setdefault("FIREBULL_EVAL", "1")
os.environ.setdefault("COMPANY_SHELL_DIRECT", "1")
from .manager import review
from .voice import speak
from .planner import plan

AT_ONCE = max(1, int(os.environ.get("COMPANY_WORKERS") or 2))


def engine_chat():
    """The engine's model, as a plain callable for the planner and the standup."""
    llm = LLM()

    def chat(system: str, user: str) -> str:
        answer = llm.chat([{"role": "system", "content": system}, {"role": "user", "content": user}])
        return answer.get("content") or ""

    return chat


async def execute(board: Board, cards: list[Card], llm=None) -> None:
    """Every card goes to its worker; two at once unless COMPANY_WORKERS says otherwise."""
    workers = workers_by_role()
    gate = asyncio.Semaphore(AT_ONCE)

    async def one(card: Card) -> None:
        role = card.for_role if card.for_role in personas.PERSONAS else personas.DEFAULT_ROLE
        worker = workers[role]
        board.claim(card.id, personas.by_role(role)["name"])
        run = _standalone_run(card, role)
        started = time.perf_counter()
        async with gate:
            decision = await worker.decide(run)
        seconds = int(time.perf_counter() - started)
        log_path = LOG_DIR / f"{personas.by_role(role)['name'].lower()}-{run.id.hex[:8]}.log"
        steps = sum(1 for _ in log_path.open(encoding="utf-8", errors="ignore")) if log_path.exists() else 0
        ok = not decision.answer.strip().lower().startswith("blocked")
        effort = f" ({steps} steps, {seconds}s)" if steps else ""
        board.finish(card.id, ok, decision.answer[:4000] + effort, "" if ok else "the worker could not finish; see the log")
        flows.mark_step(card.title, flows.COMPLETED if ok else flows.BLOCKED)
        if ok:
            real_lines = [line.strip() for line in decision.answer.splitlines() if line.strip()]
            memory.remember("learning", f"{card.title}: {real_lines[-1][:160] if real_lines else 'done'}")

    await asyncio.gather(*(one(c) for c in cards))


def _standalone_run(card: Card, role: str):
    """The smallest Run the runtime protocol allows, for a card that came from the file board."""
    from uuid import uuid4
    from datetime import UTC, datetime

    from agent.agents.shared.run import PastStep, Run

    return Run(tenant_id=uuid4(), id=uuid4(), agent_id=uuid4(), role=role,
               task=f"Card: {card.title}\nGoal: {card.goal}\nDone when: {', '.join(card.done_when)}"
                    + (f"\nDeadline: {card.deadline}" if card.deadline else ""),
               steps=[], asked_at=datetime.now(UTC))


async def run_company(goal: str) -> str:
    board = Board()
    fast = try_fast(goal)
    if fast is not None:  # simple goal: no planner, no worker steps, no LLM key needed
        ids = board.add([Card(title=goal[:120], for_role="Researcher", goal=goal, done_when=[goal[:120]])])
        board.claim(ids[0], "Aikya (fast path)")
        board.finish(ids[0], True, fast + " (fast path, 0 engine steps)")
        return standup(board)
    chat = engine_chat()
    cards = plan(goal, chat)
    board.add(cards)
    flows.start_plan(goal, [card.title for card in cards])
    await execute(board, cards)
    extra = review(goal, chat, board, memories=memory.recall(goal or "company work"))
    if extra:
        board.add(extra)
        flows.append_steps([card.title for card in extra])
        await execute(board, extra)
    report = standup(board, chat)
    return report


def standup(board: Board, chat=None) -> str:
    """What the founder reads in the morning: the state of every card, in plain words."""
    lines = [c.line() for c in board.all()]
    active = flows.active_plan()
    if active:
        lines.insert(0, active.render())
    head = f"# Company standup, {date.today():%d %B %Y}\n\n"
    if chat is None or not board.all():
        body = "\n".join(f"- {line}" for line in lines) or "- the whiteboard is empty"
    else:
        try:
            body = chat(
                "You write the morning standup of a small AI company for its founder. "
                "Short, plain, no hype: what got done, what is blocked and why, what is next. "
                "Every claim comes from the lines below; do not invent anything.",
                "\n".join(lines))
        except LLMError:
            body = "\n".join(f"- {line}" for line in lines)
    text = head + body + "\n"
    STANDUP_DIR.mkdir(parents=True, exist_ok=True)
    path = STANDUP_DIR / f"{date.today():%Y-%m-%d}.md"
    path.write_text(text, encoding="utf-8")
    return text


def main() -> None:
    parser = argparse.ArgumentParser(prog="company", description="run the company: plan, work, standup")
    parser.add_argument("command", choices=["run", "overnight", "status", "standup", "morning", "schedule", "daemon", "connectors"])
    parser.add_argument("goal", nargs="*", help="the founder's goal, for `run`")
    args = parser.parse_args()
    board = Board()
    if args.command == "connectors":
        print(connectors.listing())
        return
    if args.command == "status":
        print(board.summary())
        return
    if args.command == "standup":
        print(standup(board))
        return
    if args.command == "morning":
        try:
            text = standup(board, engine_chat())
        except LLMError:
            text = standup(board)  # plain standup still speaks without a key
        audio = speak(text, STANDUP_DIR / f"{date.today():%Y-%m-%d}.mp3")
        print(text)
        print(f"[voice] {audio}" if audio else "[voice] no speech engine found: pip install gtts, or apt install espeak-ng")
        return
    if args.command == "schedule":
        sub_args = args.goal
        if sub_args and sub_args[0] == "add" and len(sub_args) >= 3:
            job = schedule.add(sub_args[1], " ".join(sub_args[2:]))
            when = schedule.next_fire(job["cron"], datetime.now())
            print(f"scheduled {job['id']}: {job['cron']} -> {job['goal']}"
                  + (f" (next run {when:%d %b %Y %H:%M})" if when else ""))
        elif sub_args and sub_args[0] == "list":
            rows = schedule.jobs()
            print("\n".join(f"{row['id']}  {row['cron']}  {row['goal']}" for row in rows) or "no scheduled jobs")
        elif sub_args and sub_args[0] == "remove" and len(sub_args) >= 2:
            print("removed" if schedule.remove(sub_args[1]) else "no such job")
        else:
            raise SystemExit('use: schedule add "30 22 * * *" "goal" | schedule list | schedule remove <id>')
        return
    if args.command == "daemon":
        schedule.run_daemon()
        return
    if args.command == "run":
        goal = " ".join(args.goal).strip()
        if not goal:
            raise SystemExit("give the goal: python -m company run \"...\"")
        try:
            print(asyncio.run(run_company(goal)))
        except LLMError as error:
            raise SystemExit(f"[aikya] {error}\nSet the key in .env, or try a simple goal (fast path needs no key).")
        return
    if args.command == "overnight":
        cards = board.pending()
        if not cards:
            print("nothing open on the whiteboard; run `python -m company run \"goal\"` first")
            return
        asyncio.run(execute(board, cards))
        extra = review("", engine_chat(), board, memories=memory.recall("company work"))
        if extra:
            board.add(extra)
            asyncio.run(execute(board, extra))
        print(standup(board, engine_chat()))


if __name__ == "__main__":
    try:
        main()
    except LLMError as error:
        raise SystemExit(f"[aikya] {error}\nSet the key in .env, or try a simple goal (fast path needs no key).")
