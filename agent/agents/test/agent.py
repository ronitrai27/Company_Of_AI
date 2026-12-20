"""Test-only ReAct agent (LangGraph create_agent) that drives its own Daytona sandbox + browser.

    uv run agent.py --smoke                 # no LLM: sandbox, desktop, both browser paths
    uv run agent.py --task a                # web search + summarise 3 results
    uv run agent.py --task b                # hotel search, stop at booking (approval)
    uv run agent.py --task c                # job form with dummy profile, stop at Submit
    uv run agent.py --task "free text" --browser cu   # Computer Use API instead of Playwright

Loop limits: ModelCallLimit + ToolCallLimit (per thread) + recursion_limit (--max-loop).
Approvals: risky clicks / Enter-in-form call interrupt() with url, screenshot, form values;
resumed with Command(resume=True/False). Login pages interrupt with the live-view link.
The sandbox is always deleted in `finally`. Results of each run are appended at the bottom
of this file (see RESULTS) and the raw numbers are saved in runs/*.json.
Not wired to the rest of the app; no policy service, no secrets in the sandbox.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")

from langchain.agents import create_agent  # noqa: E402
from langchain.agents.middleware import (  # noqa: E402
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ToolCallLimitMiddleware,
)
from langchain_core.messages import AIMessage  # noqa: E402
from langchain_core.rate_limiters import InMemoryRateLimiter  # noqa: E402
from langchain_core.tools import tool  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from langgraph.checkpoint.memory import InMemorySaver  # noqa: E402
from langgraph.errors import GraphInterrupt, GraphRecursionError  # noqa: E402
from langgraph.types import Command, interrupt  # noqa: E402

from sandbox import Box  # noqa: E402

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"

MODEL = "gpt-6-luna"
# Prices are ESTIMATES from third-party price lists checked 2026-12-20, not from a bill:
# gpt-6-luna $0.10 / 1M input, $0.01 / 1M cached input, $0.50 / 1M output.
# Daytona $0.0504 per vCPU-hour, $0.0162 per GiB-hour of RAM (disk not counted).
PRICE_IN, PRICE_CACHED, PRICE_OUT = 0.10 / 1e6, 0.01 / 1e6, 0.50 / 1e6
DAYTONA_VCPU_H, DAYTONA_GIB_H = 0.0504, 0.0162

RISKY = re.compile(
    r"\b(submit|send|book|reserve|pay|apply|checkout|check out|place order|confirm|purchase|buy|"
    r"post|sign up|register|subscribe)\b", re.I)

TASKS = {
    "a": ("Search the web for 'LangGraph interrupts human in the loop' using DuckDuckGo "
          "(https://html.duckduckgo.com/html/?q=...). From the results page, give me the top 3 "
          "organic results: title, URL and a one-sentence summary each."),
    "b": ("Go to https://automationintesting.online (a public demo B&B booking site). Find the rooms "
          "for check-in 2027-01-14, check-out 2027-01-16, pick the cheapest room and go as far as the "
          "booking step. Fill the guest details with this dummy data: Firstname Test, Lastname Agent, "
          "email test.agent@example.com, phone 01234567890. Do NOT book: the final Book/Reserve click "
          "needs human approval. Report the room, price and where you stopped."),
    "c": ("Go to {job_url} . Fill the application form with this dummy profile: name Test Agent, "
          "email test.agent@example.com, phone 01234567890, city Bengaluru, 3 years of Python, "
          "short cover note 'This is an automated test, please ignore.'. Do NOT submit: the Submit "
          "click needs human approval. Report what you filled and where you stopped."),
}

SYSTEM = """You are a careful web agent driving a real Chromium browser inside your own sandbox.
Work in small steps: open_url, then read_page to see text and numbered clickable elements, then
click/type by element id. Re-read the page after anything that changes it.
Rules:
- Use only harmless public sites. Never type passwords or payment details.
- If a login page, CAPTCHA or bot check appears, stop and say so; do not try to get around it.
- Clicking Submit/Send/Book/Pay/Apply (or similar) asks a human first. If the human rejects,
  do not retry it another way: stop and report.
- Be economical: you have a small budget of steps. When you have the answer, reply with it.
"""


# ----------------------------------------------------------------- metrics
class Meter(AgentMiddleware):
    """Times every model and tool call and sums tokens, printing them live."""

    def __init__(self):
        super().__init__()
        self.t0 = time.perf_counter()
        self.steps: list[dict] = []
        self.tok = {"input": 0, "cached": 0, "output": 0, "reasoning": 0}
        self.model_calls = 0

    def _t(self):
        return round(time.perf_counter() - self.t0, 2)

    def wrap_model_call(self, request, handler):
        t = time.perf_counter()
        resp = handler(request)
        dt = time.perf_counter() - t
        msgs = resp.result if hasattr(resp, "result") else [resp]
        ai = next((m for m in reversed(msgs) if isinstance(m, AIMessage)), None)
        u = (ai.usage_metadata or {}) if ai else {}
        it, ot = u.get("input_tokens", 0), u.get("output_tokens", 0)
        cached = (u.get("input_token_details") or {}).get("cache_read", 0) or 0
        reas = (u.get("output_token_details") or {}).get("reasoning", 0) or 0
        self.tok["input"] += it
        self.tok["cached"] += cached
        self.tok["output"] += ot
        self.tok["reasoning"] += reas
        self.model_calls += 1
        calls = [tc["name"] for tc in (ai.tool_calls if ai else [])]
        self.steps.append({"kind": "llm", "n": self.model_calls, "at_s": self._t(), "secs": round(dt, 2),
                           "in": it, "cached": cached, "out": ot, "reasoning": reas, "tool_calls": calls})
        print(f"  [llm #{self.model_calls}] {dt:5.1f}s  in={it} (cached {cached}) out={ot} "
              f"reasoning={reas} -> {calls or 'final answer'}   total tokens so far "
              f"{self.tok['input'] + self.tok['output']}  ${self.cost():.5f}", flush=True)
        return resp

    def wrap_tool_call(self, request, handler):
        name, args = request.tool_call["name"], request.tool_call.get("args", {})
        t = time.perf_counter()
        status = "ok"
        try:
            res = handler(request)
            content = getattr(res, "content", "")
            if isinstance(content, str) and content.startswith("ERROR"):
                status = "error"
            return res
        except GraphInterrupt:
            status = "interrupted"
            raise
        except Exception as e:  # noqa: BLE001
            status = f"exception {e!r}"[:200]
            raise
        finally:
            dt = time.perf_counter() - t
            self.steps.append({"kind": "tool", "name": name, "args": _short(args), "at_s": self._t(),
                               "secs": round(dt, 2), "status": status})
            print(f"  [tool {name}] {dt:5.1f}s {status}  {_short(args)}", flush=True)

    def cost(self):
        return ((self.tok["input"] - self.tok["cached"]) * PRICE_IN + self.tok["cached"] * PRICE_CACHED
                + self.tok["output"] * PRICE_OUT)


def _short(x, n=120):
    s = json.dumps(x, ensure_ascii=False, default=str) if not isinstance(x, str) else x
    return s if len(s) <= n else s[:n] + "…"


# ----------------------------------------------------------------- tools
def make_tools(box: Box, run_dir: Path, mode: str):
    shots = {"n": 0}

    def shot_path():
        shots["n"] += 1
        return run_dir / f"shot_{shots['n']:02d}.jpg"

    def ask_login(url: str):
        ok = interrupt({"kind": "login_required", "url": url, "live_view": box.live_view_url(),
                        "message": "A login page appeared. Log in yourself in the live view, then resume "
                                   "with True (or False to skip)."})
        return ok

    def approval(action: str, target: str, page: dict) -> bool:
        path = box.pw_screenshot(shot_path()) if mode == "pw" else box.cu_screenshot(shot_path())[0]
        form = page.get("form") if "form" in page else box.pw("form").get("form", [])
        return bool(interrupt({"kind": "approval", "action": action, "target": target,
                               "url": page.get("url", ""), "screenshot": str(path), "form_values": form}))

    @tool
    def open_url(url: str) -> str:
        """Open a URL in the sandbox browser."""
        if mode == "cu":
            box.cu_open_url(url)
            time.sleep(2.5)
            return "opened (take a screenshot to see it)"
        r = box.pw("goto", url=url)
        return f"ERROR {r['error']}" if "error" in r else f"opened {r['url']} title={r['title']!r}"

    @tool
    def read_page(max_chars: int = 3500) -> str:
        """Read the current page: url, visible text and numbered clickable/typable elements."""
        r = box.pw("read", max_chars=min(max_chars, 6000))
        if "error" in r:
            return f"ERROR {r['error']}"
        if r.get("has_captcha"):
            return f"STOP: CAPTCHA / bot check on {r['url']}. Do not try to bypass it."
        note = ""
        if r.get("has_password"):
            if ask_login(r["url"]):
                r = box.pw("read", max_chars=min(max_chars, 6000))
                note = "(human finished logging in)\n"
            else:
                return "STOP: page needs a login and the human declined. Avoid it."
        els = "\n".join(
            f"[{e['id']}] {e['tag']}{'/' + e['type'] if e.get('type') else ''} {e['label']!r}"
            + (f" -> {e['href']}" if e.get("href") else "") for e in r["elements"])
        return f"{note}URL: {r['url']}\nTITLE: {r['title']}\n--- TEXT ---\n{r['text']}\n--- ELEMENTS ---\n{els}"

    @tool
    def click(element_id: int) -> str:
        """Click an element by its id from the last read_page."""
        info = box.pw("info", id=element_id)
        if "error" in info:
            return f"ERROR {info['error']} (re-run read_page; ids change)"
        el = info["el"]
        label = el.get("label", "")
        risky = RISKY.search(label) or (el.get("type") == "submit" and el.get("form_fields", 0) > 2)
        if risky and not approval("click", label or el.get("type", ""), info):
            return f"REJECTED by human: did not click {label!r}. Stop and report where you are."
        r = box.pw("click", id=element_id)
        return f"ERROR {r['error']}" if "error" in r else f"clicked {label!r}; now at {r['url']}"

    @tool
    def type_text(element_id: int, text: str, press_enter: bool = False) -> str:
        """Fill an input/textarea by id with text. press_enter=True submits search boxes."""
        info = box.pw("info", id=element_id)
        if "error" in info:
            return f"ERROR {info['error']} (re-run read_page; ids change)"
        if info["el"].get("type") == "password":
            return "REFUSED: never type passwords. Ask the human to log in via the live view."
        if press_enter and info["el"].get("form_fields", 0) > 3:
            if not approval("press Enter (may submit form)", info["el"].get("label", ""), info):
                return "REJECTED by human: did not press Enter. Field was not filled."
        r = box.pw("type", id=element_id, text=text, enter=press_enter)
        return f"ERROR {r['error']}" if "error" in r else f"typed into [{element_id}]; now at {r['url']}"

    @tool
    def select_option(element_id: int, option_label: str) -> str:
        """Choose an option (by its visible label) in a <select> element."""
        r = box.pw("select", id=element_id, value=option_label)
        return f"ERROR {r['error']}" if "error" in r else f"selected {option_label!r}"

    @tool
    def scroll(down: bool = True) -> str:
        """Scroll the page down (or up)."""
        r = box.pw("scroll", down=down)
        return f"ERROR {r['error']}" if "error" in r else "scrolled"

    @tool
    def screenshot() -> list:
        """Take a screenshot of the browser to look at the page."""
        if mode == "cu":
            p, b64 = box.cu_screenshot(shot_path())
        else:
            import base64
            p = box.pw_screenshot(shot_path())
            b64 = base64.b64encode(p.read_bytes()).decode()
        return [{"type": "text", "text": f"screenshot saved {p.name}"},
                {"type": "image", "base64": b64, "mime_type": "image/jpeg"}]

    @tool
    def run_shell(command: str) -> str:
        """Run a shell command inside the sandbox (Linux). Output is truncated."""
        r = box.sh(command, timeout=60)
        return f"exit={r['exit_code']}\n{r['out'][-2500:]}"

    # --- Computer Use API tools (mode=cu). Coordinates are in screenshot pixels. ---
    scale = 0.6

    @tool
    def cu_click(x: int, y: int, what: str) -> str:
        """Click at (x, y) in screenshot pixels. `what` = the visible label of what you click."""
        if RISKY.search(what) and not approval("click", what, {"url": box.pw("form").get("url", "")}):
            return f"REJECTED by human: did not click {what!r}. Stop and report."
        box.cu_click(int(x / scale), int(y / scale))
        time.sleep(1.5)
        return f"clicked {what!r} at ({x},{y})"

    @tool
    def cu_type(text: str) -> str:
        """Type text with the keyboard into whatever is focused. Never passwords."""
        box.cu_type(text)
        return "typed"

    @tool
    def cu_key(key: str) -> str:
        """Press one key, e.g. Return, Tab, Escape, Page_Down."""
        box.cu_key(key)
        time.sleep(1)
        return f"pressed {key}"

    if mode == "cu":
        return [open_url, screenshot, cu_click, cu_type, cu_key, run_shell]
    return [open_url, read_page, click, type_text, select_option, scroll, screenshot, run_shell]


# ----------------------------------------------------------------- run
def decide(payload: dict, policy: str):
    print("\n================ INTERRUPT ================")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    if policy == "ask" and sys.stdin.isatty():
        a = input("Approve? [y/N] (for login: log in via live view first, then y): ").strip().lower()
        ok = a in ("y", "yes")
    else:
        ok = policy == "approve"
    print(f"-> resume with {ok} ({policy})\n===========================================\n")
    return ok


def run_task(args):
    task = TASKS.get(args.task, args.task)
    if args.task == "c":
        task = task.format(job_url=args.job_url)
    run_id = time.strftime("%Y%m%d-%H%M%S") + f"-{args.task if len(args.task) == 1 else 'custom'}"
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    meter = Meter()
    record = {"run": run_id, "task": task, "model": MODEL, "browser": args.browser,
              "limits": {"model_calls": args.max_model_calls, "tool_calls": args.max_tool_calls,
                         "recursion": args.max_loop}, "interrupts": [], "failures": []}
    box = Box()
    t_start = time.perf_counter()
    try:
        box.create()
        box.setup_desktop_and_browser()
        print(f"\nLIVE VIEW (watch / take control): {box.live_view_url()}\n", flush=True)
        record["setup"] = dict(box.timings)

        llm = ChatOpenAI(model=MODEL, use_responses_api=True, reasoning={"effort": args.effort},
                         timeout=60, max_retries=1, max_tokens=800,
                         rate_limiter=InMemoryRateLimiter(requests_per_second=0.15, max_bucket_size=2))
        agent = create_agent(
            llm,
            tools=make_tools(box, run_dir, args.browser),
            system_prompt=SYSTEM,
            middleware=[
                meter,
                ModelCallLimitMiddleware(thread_limit=args.max_model_calls, exit_behavior="end"),
                ToolCallLimitMiddleware(thread_limit=args.max_tool_calls, exit_behavior="end"),
            ],
            checkpointer=InMemorySaver(),
        )
        config = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": args.max_loop}
        inp = {"messages": [{"role": "user", "content": task}]}
        print(f"TASK: {task}\n")
        t_agent = time.perf_counter()
        while True:
            out = agent.invoke(inp, config, version="v2")
            if not out.interrupts:
                break
            answers = {}
            for it in out.interrupts:
                ok = decide(it.value, args.approve)
                answers[it.id] = ok
                record["interrupts"].append({**it.value, "resumed_with": ok, "at_s": meter._t()})
            inp = Command(resume=answers if len(answers) > 1 else next(iter(answers.values())))
        record["agent_s"] = round(time.perf_counter() - t_agent, 1)
        last = out.value["messages"][-1]
        record["final"] = getattr(last, "text", None) or str(last.content)
        print("\n================ FINAL ================\n" + record["final"])
    except GraphRecursionError:
        record["failures"].append(f"hit recursion_limit={args.max_loop} (max_loop)")
    except Exception as e:  # noqa: BLE001 - test code: record and clean up
        record["failures"].append(repr(e)[:600])
        print(f"FAILED: {e!r}")
    finally:
        secs = box.sandbox_seconds()
        cpu = getattr(box.sb, "cpu", 0) or 0
        mem = getattr(box.sb, "memory", 0) or 0
        box.close()
        record.update({
            "total_s": round(time.perf_counter() - t_start, 1),
            "daytona": {"seconds": round(secs, 1), "cpu": cpu, "memory_gib": mem,
                        "est_usd": round(secs / 3600 * (cpu * DAYTONA_VCPU_H + mem * DAYTONA_GIB_H), 5)},
            "tokens": meter.tok, "model_calls": meter.model_calls, "llm_est_usd": round(meter.cost(), 6),
            "steps": meter.steps,
        })
        (run_dir / "run.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        print_summary(record)


def print_summary(r):
    llm = [s for s in r["steps"] if s["kind"] == "llm"]
    tools = [s for s in r["steps"] if s["kind"] == "tool"]
    avg = lambda xs: sum(xs) / len(xs) if xs else 0  # noqa: E731
    print("\n================ METRICS ================")
    print(f"run {r['run']}  total {r['total_s']}s  agent {r.get('agent_s')}s  setup {r.get('setup')}")
    print(f"LLM: {r['model_calls']} calls, avg {avg([s['secs'] for s in llm]):.1f}s; tokens {r['tokens']}; "
          f"est ${r['llm_est_usd']}")
    print(f"tools: {len(tools)} calls, avg {avg([s['secs'] for s in tools]):.1f}s; "
          f"errors {[s['name'] for s in tools if s['status'] != 'ok']}")
    d = r["daytona"]
    print(f"Daytona: {d['seconds']}s alive, {d['cpu']} vCPU / {d['memory_gib']} GiB, est ${d['est_usd']}")
    print(f"interrupts: {[(i['kind'], i.get('target'), i['resumed_with']) for i in r['interrupts']]}")
    print(f"failures: {r['failures']}")


def smoke(args):
    """No LLM. Checks: sandbox up, desktop up, Playwright path, Computer Use path, cleanup."""
    run_dir = RUNS / (time.strftime("%Y%m%d-%H%M%S") + "-smoke")
    box = Box()
    res = {}
    try:
        box.create()
        box.setup_desktop_and_browser()
        res["setup"] = dict(box.timings)
        print(f"LIVE VIEW: {box.live_view_url()}")
        for name, fn in [
            ("net_curl", lambda: box.sh("curl -sS -o /dev/null -w '%{http_code}' https://example.com; echo; curl -sS -o /dev/null -w '%{http_code}' https://html.duckduckgo.com/html/?q=test")),
            ("pw_goto", lambda: box.pw("goto", url="https://example.com")),
            ("pw_read", lambda: box.pw("read", max_chars=300)),
            ("pw_screenshot", lambda: str(box.pw_screenshot(run_dir / "pw.jpg"))),
            ("cu_screenshot", lambda: str(box.cu_screenshot(run_dir / "cu.jpg")[0])),
            ("cu_open_url", lambda: (box.cu_open_url("https://example.org"), time.sleep(3))),
            ("pw_read_after_cu", lambda: box.pw("read", max_chars=200)),
            ("cu_click_link", lambda: (box.cu_click(640, 400), time.sleep(2))),
            ("cu_screenshot_2", lambda: str(box.cu_screenshot(run_dir / "cu2.jpg")[0])),
        ]:
            t = time.perf_counter()
            try:
                out = fn()
                res[name] = {"secs": round(time.perf_counter() - t, 2), "out": _short(out, 300)}
            except Exception as e:  # noqa: BLE001
                res[name] = {"secs": round(time.perf_counter() - t, 2), "error": repr(e)[:300]}
            print(f"{name}: {res[name]}")
    finally:
        res["daytona_seconds"] = round(box.sandbox_seconds(), 1)
        box.close()
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "smoke.json").write_text(json.dumps(res, indent=2), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--task", default="a", help="a | b | c | free text")
    ap.add_argument("--job-url", default="", help="form URL for task c")
    ap.add_argument("--browser", choices=["pw", "cu"], default="pw")
    ap.add_argument("--approve", choices=["ask", "reject", "approve"], default="reject")
    ap.add_argument("--effort", choices=["none", "low"], default="none")
    ap.add_argument("--max-model-calls", type=int, default=12)
    ap.add_argument("--max-tool-calls", type=int, default=20)
    ap.add_argument("--max-loop", type=int, default=40, help="LangGraph recursion_limit")
    a = ap.parse_args()
    smoke(a) if a.smoke else run_task(a)


# =====================================================================================
# RESULTS (measured runs; newest last). Setup: Windows laptop, home network (India),
# Python 3.13, daytona 2.17.0 (v0 namespace), langchain 1.7.0, langgraph 1.3.5,
# default Daytona snapshot. Costs are estimates from list prices (see constants above).
# =====================================================================================
#
# 2026-12-20  --smoke (no LLM), run 2 of 2. Sandbox 1 vCPU / 1 GiB / 3 GiB disk.
#   create 4.8s | computer_use.start 5.7s | pip playwright + chromium 19.5s | browser up 2.4s
#   Playwright action (exec python in sandbox, CDP connect, 1 action): 1.2-1.9s each
#   Computer Use screenshot (jpeg, scale 0.6): 0.7-0.9s | open URL via keyboard: ~2.3s + wait
#   sandbox alive 49s -> est $0.0009 Daytona. LLM: 0 calls.
#   WORKS: both paths drive the same visible Chrome (CU typed the URL, Playwright read the
#     resulting page). Signed noVNC live view link created.
#   FAILED: every web page -> ERR_CONNECTION_RESET (curl: connection reset). Daytona org is on
#     Tier 1/2: egress limited to "essential services" (github, pypi, npm, ...) and
#     domain_allow_list is rejected with 400 "cannot be overridden at the sandbox level".
#   Fixed on the way: run 1 got ERR_QUIC_PROTOCOL_ERROR (added --disable-quic) and a bad CSS
#     selector (unquoted attribute value) in the captcha check.
