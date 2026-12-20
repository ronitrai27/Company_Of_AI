"""Daytona sandbox with a desktop + headed Chromium, driven two ways.

Way 1 (Playwright inside the sandbox): a long-lived browser server owns Chromium
on DISPLAY :0 with CDP on 9222. Each action runs `pw_action.py` in the sandbox,
which connects over CDP, does one thing and prints JSON.
Way 2 (Daytona Computer Use API): screenshots + mouse/keyboard on the X desktop.

Both act on the same visible Chromium, so a human can watch / take over in the
noVNC live view (signed preview link on port 6080) at any time.
Test code only: not wired into the app.
"""

from __future__ import annotations

import base64
import json
import time
from pathlib import Path

from daytona import Daytona
from daytona.v0 import CreateSandboxFromSnapshotParams, ScreenshotOptions

HOME = "/home/daytona"

BROWSER_SERVER = r'''
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            "/home/daytona/chrome-profile", headless=False, viewport=None,
            args=["--remote-debugging-port=9222", "--no-first-run", "--start-maximized",
                  "--disable-blink-features=AutomationControlled", "--disable-quic"])
        if not ctx.pages:
            await ctx.new_page()
        await asyncio.Event().wait()

asyncio.run(main())
'''

# One action per process. Reads a base64 JSON command, prints one JSON line.
PW_ACTION = r'''
import base64, json, sys
from playwright.sync_api import sync_playwright

MARK_JS = """() => {
  const sel = 'a[href],button,input,select,textarea,[role=button],[role=link],[role=tab],[role=option],[role=combobox],[role=checkbox],[onclick],summary';
  document.querySelectorAll('[data-aid]').forEach(e => e.removeAttribute('data-aid'));
  const out = []; let i = 0;
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect(), st = getComputedStyle(el);
    if (r.width < 2 || r.height < 2 || st.visibility === 'hidden' || st.display === 'none') continue;
    if (r.bottom < 0 || r.top > window.innerHeight * 3) continue;
    el.setAttribute('data-aid', String(i));
    const lab = (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('placeholder')
                 || el.getAttribute('title') || el.name || el.id || '').trim().replace(/\\s+/g, ' ').slice(0, 70);
    const o = {id: i, tag: el.tagName.toLowerCase(), label: lab};
    if (el.type && el.tagName !== 'BUTTON') o.type = el.type;
    if (el.tagName === 'A') o.href = (el.getAttribute('href') || '').slice(0, 90);
    out.push(o); i++; if (i >= 80) break;
  }
  return out;
}"""

FORM_JS = """() => Array.from(document.querySelectorAll('input,select,textarea'))
  .filter(e => e.type !== 'hidden' && e.offsetParent !== null)
  .map(e => ({field: (e.labels && e.labels[0] ? e.labels[0].innerText : '') || e.name || e.id || e.getAttribute('aria-label') || e.placeholder || '',
              type: e.type,
              value: e.type === 'password' ? '***' : (e.type === 'checkbox' || e.type === 'radio') ? (e.checked ? 'checked' : '') : (e.value || '')}))
  .filter(x => x.value).map(x => ({...x, field: x.field.trim().slice(0, 60), value: String(x.value).slice(0, 200)}))"""

INFO_JS = """(el) => ({tag: el.tagName.toLowerCase(), type: el.type || '',
  label: (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('title') || '').trim().slice(0, 80),
  form_fields: el.form ? el.form.querySelectorAll('input:not([type=hidden]),select,textarea').length : 0})"""

cmd = json.loads(base64.b64decode(sys.argv[1]))
act = cmd["action"]
out = {}
with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    ctx = browser.contexts[0]
    page = ctx.pages[-1] if ctx.pages else ctx.new_page()
    page.bring_to_front()
    loc = lambda: page.locator('[data-aid="%s"]' % cmd["id"]).first
    if act == "goto":
        page.goto(cmd["url"], wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(1500)
    elif act == "read":
        out["elements"] = page.evaluate(MARK_JS)
        out["text"] = page.evaluate("() => document.body ? document.body.innerText : ''")[: cmd.get("max_chars", 3500)]
        out["has_password"] = page.locator("input[type=password]:visible").count() > 0
        out["has_captcha"] = page.locator("iframe[src*='captcha'], iframe[src*='challenges.cloudflare']").count() > 0
    elif act == "info":
        out["el"] = loc().evaluate(INFO_JS)
        out["form"] = page.evaluate(FORM_JS)
    elif act == "click":
        loc().click(timeout=10000)
        page.wait_for_timeout(1500)
    elif act == "type":
        l = loc(); l.fill(cmd["text"], timeout=10000)
        if cmd.get("enter"):
            l.press("Enter"); page.wait_for_timeout(2000)
    elif act == "select":
        loc().select_option(label=cmd["value"], timeout=10000)
    elif act == "scroll":
        page.mouse.wheel(0, 700 if cmd.get("down", True) else -700); page.wait_for_timeout(500)
    elif act == "screenshot":
        page.screenshot(path="/tmp/shot.jpg", type="jpeg", quality=55)
    elif act == "form":
        out["form"] = page.evaluate(FORM_JS)
    page = ctx.pages[-1]  # a click may open a new tab
    out["url"], out["title"] = page.url, page.title()
print("@@JSON@@" + json.dumps(out))
'''


class Box:
    """One Daytona sandbox + its browser. Always call close() (use try/finally)."""

    def __init__(self, log=print):
        self.log = log
        self.daytona = Daytona()  # reads DAYTONA_API_KEY from env
        self.sb = None
        self.t_created = None
        self.timings: dict[str, float] = {}

    # ---------- lifecycle ----------
    def create(self):
        t = time.perf_counter()
        self.sb = self.daytona.v0.create(
            CreateSandboxFromSnapshotParams(
                name=f"agent-test-{int(time.time())}",
                labels={"purpose": "langgraph-browser-test"},
                auto_stop_interval=15,  # safety net if the finally block never runs
                auto_delete_interval=0,  # delete as soon as it stops
                env_vars={"VNC_RESOLUTION": "1280x800"},
            ),
            timeout=180,
        )
        self.t_created = time.perf_counter()
        self.timings["create_s"] = self.t_created - t
        self.log(f"[box] sandbox {self.sb.id} cpu={self.sb.cpu} mem={self.sb.memory}GiB disk={self.sb.disk}GiB "
                 f"created in {self.timings['create_s']:.1f}s")
        return self

    def setup_desktop_and_browser(self):
        t = time.perf_counter()
        self.sb.computer_use.start()
        self.timings["desktop_start_s"] = time.perf_counter() - t

        t = time.perf_counter()
        r = self.sh("python3 -m pip install -q playwright 2>&1 | tail -2 && "
                    "python3 -m playwright install chromium 2>&1 | tail -2", timeout=600)
        self.log(f"[box] pip+chromium exit={r['exit_code']} {r['out'][-300:]}")
        self.timings["install_s"] = time.perf_counter() - t

        self.sb.fs.upload_file(BROWSER_SERVER.encode(), f"{HOME}/browser_server.py")
        self.sb.fs.upload_file(PW_ACTION.encode(), f"{HOME}/pw_action.py")

        t = time.perf_counter()
        self.sh(f"cd {HOME} && DISPLAY=:0 nohup python3 browser_server.py > /tmp/browser.log 2>&1 &")
        for _ in range(30):
            time.sleep(1)
            if self.sh("curl -s http://127.0.0.1:9222/json/version | head -c 80")["out"].strip():
                break
        else:
            deps = self.sh("sudo -n python3 -m playwright install-deps chromium 2>&1 | tail -2", timeout=600)
            self.log(f"[box] browser did not start, tried install-deps: {deps['out'][-300:]}\n"
                     f"{self.sh('tail -20 /tmp/browser.log')['out']}")
            self.sh(f"cd {HOME} && DISPLAY=:0 nohup python3 browser_server.py > /tmp/browser.log 2>&1 &")
            time.sleep(5)
        self.timings["browser_start_s"] = time.perf_counter() - t
        self.log(f"[box] desktop {self.timings['desktop_start_s']:.1f}s, install {self.timings['install_s']:.1f}s, "
                 f"browser {self.timings['browser_start_s']:.1f}s")

    def live_view_url(self, ttl_s: int = 3600) -> str:
        u = self.sb.create_signed_preview_url(6080, expires_in_seconds=ttl_s).url
        return u.rstrip("/") + "/vnc.html?autoconnect=true&resize=scale"

    def sandbox_seconds(self) -> float:
        return (time.perf_counter() - self.t_created) if self.t_created else 0.0

    def close(self):
        if self.sb is not None:
            secs = self.sandbox_seconds()
            try:
                self.sb.delete(timeout=60)
                self.log(f"[box] deleted sandbox {self.sb.id} after {secs:.0f}s alive")
            except Exception as e:  # noqa: BLE001 - test code, report and move on
                self.log(f"[box] DELETE FAILED for {self.sb.id}: {e!r} (auto-stop 15 min will clean it)")
        self.daytona.close()

    # ---------- shell ----------
    def sh(self, cmd: str, timeout: int = 60) -> dict:
        r = self.sb.process.exec(cmd, timeout=timeout)
        return {"exit_code": r.exit_code, "out": r.result or ""}

    # ---------- way 1: Playwright in the sandbox ----------
    def pw(self, action: str, timeout: int = 60, **kw) -> dict:
        arg = base64.b64encode(json.dumps({"action": action, **kw}).encode()).decode()
        r = self.sh(f"cd {HOME} && python3 pw_action.py {arg}", timeout=timeout)
        out = r["out"]
        if "@@JSON@@" not in out:
            lines = [l for l in out.strip().splitlines() if l.strip()]
            return {"error": " | ".join(lines[-3:])[-600:] or f"exit {r['exit_code']}"}
        return json.loads(out.split("@@JSON@@", 1)[1].strip().splitlines()[0])

    def pw_screenshot(self, local_path: Path) -> Path:
        self.pw("screenshot")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(self.sb.fs.download_file("/tmp/shot.jpg"))
        return local_path

    # ---------- way 2: Computer Use API ----------
    def cu_screenshot(self, local_path: Path, scale: float = 0.6) -> tuple[Path, str]:
        shot = self.sb.computer_use.screenshot.take_compressed(
            ScreenshotOptions(fmt="jpeg", quality=55, scale=scale, show_cursor=True))
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(base64.b64decode(shot.screenshot))
        return local_path, shot.screenshot

    def cu_click(self, x: int, y: int):
        return self.sb.computer_use.mouse.click(x, y)

    def cu_type(self, text: str):
        return self.sb.computer_use.keyboard.type(text)

    def cu_key(self, key: str, modifiers: list[str] | None = None):
        return self.sb.computer_use.keyboard.press(key, modifiers or [])

    def cu_open_url(self, url: str):
        self.sb.computer_use.keyboard.hotkey("ctrl+l")
        self.sb.computer_use.keyboard.type(url)
        self.sb.computer_use.keyboard.press("Return")
