"""Same LangGraph agent as agent.py, but the computer is an E2B Desktop sandbox.

    uv run e2b_agent.py --smoke                 # no LLM: sites reachable? both browser paths?
    uv run e2b_agent.py --task a                # same tasks / flags as agent.py

Daytona code (sandbox.py, agent.py) is not changed: this file imports agent.py and swaps
its `Box` for `E2BBox`, which has the same methods. The browser scripts (browser server +
one-action Playwright script) are the same ones sandbox.py uses.
Test only; not wired to the rest of the app. Results go at the bottom of this file.
"""

from __future__ import annotations

import base64
import io
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import agent  # loads .env, defines the agent, tools, metrics, run_task, smoke
import sandbox as daytona_sandbox  # only to reuse the two in-sandbox browser scripts
from e2b import CommandExitException
from e2b_desktop import Sandbox
from PIL import Image

HOME = "/home/user"
CU_SCALE = 0.6  # agent.py's cu_* tools divide model coordinates by 0.6
BROWSER_SERVER = daytona_sandbox.BROWSER_SERVER.replace("/home/daytona", HOME)
PW_ACTION = daytona_sandbox.PW_ACTION
# E2B list price (third-party price pages checked 2026-12-20, estimate, not a bill):
# $0.000014 per vCPU-second, $0.0000045 per GiB-second (= $0.0504 / $0.0162 per hour).
E2B_VCPU_H, E2B_GIB_H = 0.0504, 0.0162
# Custom template from infra/e2b/template.py (2 vCPU / 2 GiB, Chromium baked in). Empty = E2B default desktop.
TEMPLATE = None


class E2BBox:
    """Drop-in for sandbox.Box, backed by an E2B Desktop sandbox."""

    def __init__(self, log=print):
        self.log = log
        self.sandbox: Sandbox | None = None
        self.sb = None  # SimpleNamespace(id, cpu, memory) - what agent.py reads in its finally
        self.t_created = None
        self.timings: dict[str, float] = {}

    # ---------- lifecycle ----------
    def create(self):
        t = time.perf_counter()
        self.sandbox = Sandbox.create(template=TEMPLATE, resolution=(1280, 800), dpi=96, timeout=900,  # auto-kill after 15 min
                                      metadata={"purpose": "langgraph-browser-test"})
        self.t_created = time.perf_counter()
        self.timings["create_s"] = self.t_created - t
        info = self.sandbox.get_info()
        self.sb = SimpleNamespace(id=self.sandbox.sandbox_id, cpu=info.cpu_count,
                                  memory=round(info.memory_mb / 1024, 2), template=info.template_id)
        self.log(f"[e2b] sandbox {self.sb.id} template={info.template_id} cpu={self.sb.cpu} "
                 f"mem={self.sb.memory}GiB created in {self.timings['create_s']:.1f}s")
        return self

    def setup_desktop_and_browser(self):
        t = time.perf_counter()
        self.sandbox.stream.start()  # noVNC live view; desktop itself is already running
        self.timings["desktop_start_s"] = time.perf_counter() - t

        t = time.perf_counter()
        if TEMPLATE:  # our template has Playwright, Chromium and the scripts baked in
            self.timings["install_s"] = 0.0
            return self._start_after_install(t)
        r = self.sh("python3 -m pip install -q --user playwright 2>&1 | tail -2 || "
                    "python3 -m pip install -q --break-system-packages playwright 2>&1 | tail -2; "
                    "python3 -m playwright install chromium 2>&1 | tail -1", timeout=600)
        self.log(f"[e2b] pip+chromium exit={r['exit_code']} {r['out'][-300:]}")
        self.timings["install_s"] = time.perf_counter() - t

        self.sandbox.files.write(f"{HOME}/browser_server.py", BROWSER_SERVER)
        self.sandbox.files.write(f"{HOME}/pw_action.py", PW_ACTION)
        self._start_after_install(time.perf_counter())

    def _start_after_install(self, t):
        if not self._start_browser():
            deps = self.sh("sudo python3 -m playwright install-deps chromium 2>&1 | tail -2", timeout=600)
            self.log(f"[e2b] browser did not start; install-deps: {deps['out'][-200:]}\n"
                     f"{self.sh('tail -15 /tmp/browser.log')['out']}")
            self._start_browser()
        self.timings["browser_start_s"] = time.perf_counter() - t
        self.log(f"[e2b] stream {self.timings['desktop_start_s']:.1f}s, install {self.timings['install_s']:.1f}s, "
                 f"browser {self.timings['browser_start_s']:.1f}s")

    def _start_browser(self) -> bool:
        self.sandbox.commands.run(f"cd {HOME} && DISPLAY=:0 python3 browser_server.py > /tmp/browser.log 2>&1",
                                  background=True)
        for _ in range(30):
            time.sleep(1)
            if self.sh("curl -s http://127.0.0.1:9222/json/version | head -c 80")["out"].strip():
                return True
        return False

    def live_view_url(self, ttl_s: int = 3600) -> str:
        return self.sandbox.stream.get_url(auto_connect=True, resize="scale")

    def sandbox_seconds(self) -> float:
        return (time.perf_counter() - self.t_created) if self.t_created else 0.0

    def close(self):
        if self.sandbox is not None:
            secs = self.sandbox_seconds()
            try:
                self.sandbox.kill()
                self.log(f"[e2b] killed sandbox {self.sb.id} after {secs:.0f}s alive")
            except Exception as e:  # noqa: BLE001 - test code
                self.log(f"[e2b] KILL FAILED for {self.sb.id}: {e!r} (15 min timeout will clean it)")

    # ---------- shell ----------
    def sh(self, cmd: str, timeout: int = 60) -> dict:
        try:
            r = self.sandbox.commands.run(cmd, timeout=timeout)
            return {"exit_code": r.exit_code, "out": (r.stdout or "") + (r.stderr or "")}
        except CommandExitException as e:
            return {"exit_code": e.exit_code, "out": (e.stdout or "") + (e.stderr or "")}

    # ---------- way 1: Playwright in the sandbox (same script as Daytona) ----------
    def pw(self, action: str, timeout: int = 60, **kw) -> dict:
        arg = base64.b64encode(json.dumps({"action": action, **kw}).encode()).decode()
        out = self.sh(f"cd {HOME} && python3 pw_action.py {arg}", timeout=timeout)["out"]
        if "@@JSON@@" not in out:
            lines = [ln for ln in out.strip().splitlines() if ln.strip()]
            return {"error": " | ".join(lines[-3:])[-600:] or "no output"}
        return json.loads(out.split("@@JSON@@", 1)[1].strip().splitlines()[0])

    def pw_screenshot(self, local_path: Path) -> Path:
        self.pw("screenshot")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(bytes(self.sandbox.files.read("/tmp/shot.jpg", format="bytes")))
        return local_path

    # ---------- way 2: E2B Desktop API (screenshot / mouse / keyboard) ----------
    def cu_screenshot(self, local_path: Path, scale: float = CU_SCALE) -> tuple[Path, str]:
        img = Image.open(io.BytesIO(self.sandbox.screenshot())).convert("RGB")
        img = img.resize((int(img.width * scale), int(img.height * scale)))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=55)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(buf.getvalue())
        return local_path, base64.b64encode(buf.getvalue()).decode()

    def cu_click(self, x: int, y: int):
        return self.sandbox.left_click(x, y)

    def cu_type(self, text: str):
        return self.sandbox.write(text)

    def cu_key(self, key: str, modifiers: list[str] | None = None):
        return self.sandbox.press([*(modifiers or []), key] if modifiers else key)

    def cu_open_url(self, url: str):
        self.sandbox.press(["ctrl", "l"])
        self.sandbox.write(url)
        self.sandbox.press("enter")


SITES = ["https://example.com", "https://html.duckduckgo.com/html/?q=test", "https://www.wikipedia.org",
         "https://automationintesting.online", "https://the-internet.herokuapp.com/login",
         "https://www.booking.com", "https://www.linkedin.com/jobs"]


def smoke_e2b():
    run_dir = agent.RUNS / (time.strftime("%Y%m%d-%H%M%S") + "-smoke")
    box = E2BBox()
    res = {}
    try:
        box.create()
        box.setup_desktop_and_browser()
        res["setup"] = dict(box.timings)
        print(f"LIVE VIEW: {box.live_view_url()}")
        for u in SITES:
            r = box.sh(f"curl -sS -m 10 -o /dev/null -w '%{{http_code}}' '{u}'", timeout=20)
            res[f"curl {u}"] = r["out"].strip()[-60:]
            print(f"curl {u}: {res[f'curl {u}']}")
        steps = [
            ("pw_goto", lambda: box.pw("goto", url="https://html.duckduckgo.com/html/?q=langgraph")),
            ("pw_read", lambda: box.pw("read", max_chars=300)),
            ("pw_screenshot", lambda: str(box.pw_screenshot(run_dir / "pw.jpg"))),
            ("cu_screenshot", lambda: str(box.cu_screenshot(run_dir / "cu.jpg")[0])),
            ("cu_open_url", lambda: (box.cu_open_url("https://example.org"), time.sleep(3))),
            ("pw_read_after_cu", lambda: box.pw("read", max_chars=200)),
            ("cu_screenshot_2", lambda: str(box.cu_screenshot(run_dir / "cu2.jpg")[0])),
        ]
        for name, fn in steps:
            t = time.perf_counter()
            try:
                out = fn()
                res[name] = {"secs": round(time.perf_counter() - t, 2), "out": agent._short(out, 300)}
            except Exception as e:  # noqa: BLE001
                res[name] = {"secs": round(time.perf_counter() - t, 2), "error": repr(e)[:300]}
            print(f"{name}: {res[name]}")
    finally:
        res["sandbox_seconds"] = round(box.sandbox_seconds(), 1)
        cpu, mem = (box.sb.cpu, box.sb.memory) if box.sb else (0, 0)
        res["est_usd"] = round(res["sandbox_seconds"] / 3600 * (cpu * E2B_VCPU_H + mem * E2B_GIB_H), 5)
        box.close()
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "smoke.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        print(f"sandbox alive {res['sandbox_seconds']}s, est ${res['est_usd']}")


if __name__ == "__main__":
    # Swap the computer, keep everything else from agent.py. Runs go to runs/e2b/.
    agent.Box = E2BBox
    agent.RUNS = agent.HERE / "runs" / "e2b"
    agent.DAYTONA_VCPU_H, agent.DAYTONA_GIB_H = E2B_VCPU_H, E2B_GIB_H  # agent.py's cost fields -> E2B price
    import argparse

    ap = argparse.ArgumentParser()  # same flags as agent.py
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--task", default="a", help="a | b | c | free text")
    ap.add_argument("--job-url", default="", help="form URL for task c")
    ap.add_argument("--browser", choices=["pw", "cu"], default="pw")
    ap.add_argument("--approve", choices=["ask", "reject", "approve"], default="reject")
    ap.add_argument("--effort", choices=["none", "low"], default="none")
    ap.add_argument("--max-model-calls", type=int, default=12)
    ap.add_argument("--max-tool-calls", type=int, default=20)
    ap.add_argument("--max-loop", type=int, default=40, help="LangGraph recursion_limit")
    ap.add_argument("--template", default="", help="E2B template name, e.g. ai-company-agent-desktop")
    a = ap.parse_args()
    TEMPLATE = a.template or None
    smoke_e2b() if a.smoke else agent.run_task(a)


# =====================================================================================
# RESULTS (E2B; newest last). Setup: Windows laptop, home network (India), Python 3.13,
# e2b-desktop 2.7.3 / e2b 2.68.0, default desktop template. Costs are list-price estimates.
# Note: in runs/e2b/*/run.json the sandbox numbers sit under the key "daytona" because
# agent.py is reused unchanged; they are E2B numbers there.
# =====================================================================================
#
# 2026-12-20  --smoke (no LLM), n=1. Default desktop template = 8 vCPU / 8 GiB (set by the
#   template, not by Sandbox.create) -> ~$0.53/hour, about 8x Daytona's 1 vCPU / 1 GiB default.
#   create 7.5s | stream.start 2.6s (desktop already running) | pip + chromium 9.9s | browser up 4.1s
#   curl from sandbox: example.com 200, wikipedia 200, automationintesting.online 200,
#     the-internet.herokuapp.com 200, linkedin.com/jobs 200, duckduckgo html 202, booking.com 202
#     (202 = bot-check page for curl; Chromium still got DuckDuckGo results: title "langgraph at DuckDuckGo").
#   Playwright action 0.8-3.9s (goto 3.9s, read 0.8-1.3s) | E2B screenshot + resize 2.0-2.7s
#   Both paths drive the same Chrome: E2B keyboard opened example.org, Playwright read it.
#   Sandbox alive 43.5s -> est $0.0064. Open internet works, unlike Daytona Tier 1/2.
#
# 2026-12-20  task (a) web search, --browser pw, defaults (12 model / 20 tool calls, max-loop 40).
#   OK. 3 LLM calls (open_url -> read_page -> answer), 2 tool calls. Agent 28.5s, total 59.7s.
#   Tokens in 5,385 / out 257 / reasoning 0 -> est $0.00067. Sandbox 48s, 8 vCPU/8 GiB -> est $0.0071.
#   LLM step 2.9-14.6s; the 14.6s first call is mostly the InMemoryRateLimiter (0.15 req/s,
#   bucket starts empty -> ~7s wait), not the model. Tool step 1.0-3.4s.
#   Answer: 3 correct results (LangChain interrupts docs, LangChain blog, dev.to article).
#
# 2026-12-20  task (b) hotel demo, run 1 (max-loop 40): FAILED with GraphRecursionError after only
#   8 LLM calls. recursion_limit counts graph super-steps, and the limit middlewares add nodes
#   around each model call, so 40 steps ~= 8 ReAct turns. ModelCallLimit (12) was never reached.
#   Sandbox 83s -> est $0.0123. Lesson: cap the loop with ModelCallLimit/ToolCallLimit and set
#   recursion_limit as a high backstop (~10x model calls), not as the loop counter.
#
# 2026-12-20  task (b) hotel demo, run 2 (--max-loop 150 --max-model-calls 16 --max-tool-calls 24).
#   OK. 10 LLM calls, 10 tool calls. Agent 74.9s, total 102.5s. Tokens in 21,153 (16,412 cached)
#   / out 255 -> est $0.00077. Sandbox 93s -> est $0.0138 (sandbox cost 18x the LLM cost).
#   Agent set dates 14/01/2027-16/01/2027, checked availability, clicked "Book now" on the room ->
#   interrupt() fired with url, screenshot, form values (the two dates) -> resumed False ->
#   tool re-ran from the top (interrupt semantics), returned REJECTED, agent stopped and reported
#   "Single, £100/night (£200 for 2 nights), no booking made".
#   Stuck / weak spots: the approval gate fired on the room card's "Book now" (which only opens the
#   guest form), so guest details were never filled - the keyword gate is too early for this site.
#   Date inputs were typed as text and worked; no CAPTCHA, no login.
#
# 2026-12-21  --smoke --template ai-company-agent-desktop (infra/e2b/template.py, 2 vCPU / 2 GiB,
#   Playwright + Chromium baked in; template build took 1m0s). n=1.
#   create 9.1s | stream 2.7s | install 0s (was 9.9s) | browser up 13.8s (was 4.1s: first Chromium
#   launch on 2 vCPU is slower) -> setup ~25.6s vs ~24.1s before: about the same time.
#   Same sites reachable, both browser paths work. Sandbox alive 37s -> est $0.0014 vs $0.0064 on the
#   default 8 vCPU / 8 GiB (~4.7x cheaper per second).
