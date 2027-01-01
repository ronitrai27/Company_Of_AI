"""Desktop tool: a virtual X display, desktop screenshots, and a headed browser on it."""
import json
import os
import socket
import subprocess
import sys
import time

from firebull import sandbox
from firebull.paths import ROOT, SHOTS, WS
from firebull.registry import register
from firebull.system import ffmpeg
from firebull.tools import browser

STATE = WS / ".desktop.json"
LIVE_URL = WS / "live_url.txt"
LIVE_LOG = WS / "live_view.log"
LIVE_SCRIPT = ROOT / "scripts" / "live_server.py"
GEOMETRY = "1280x800"
LIVE_PORT = 3100
FIRST_DISPLAY = 99
LAST_DISPLAY = 90
NOT_RUNNING = "Desktop is not running. Use action 'start' first."

START = """
APT="apt-get -o APT::Sandbox::User=root -o Acquire::ForceIPv4=true"
if ! command -v Xvfb >/dev/null 2>&1; then
  $APT update -qq >/dev/null 2>&1
  DEBIAN_FRONTEND=noninteractive $APT install -y -qq --no-install-recommends xvfb fonts-dejavu-core >/dev/null 2>&1
fi
setsid nohup Xvfb ":{}" -screen 0 {}x24 -listen tcp -ac >{log} 2>&1 &
"""

STOP = """
for proc in /proc/[0-9]*; do
  if [ "$(cat "$proc/comm" 2>/dev/null)" = "Xvfb" ]; then
    kill "$(basename "$proc")" 2>/dev/null
  fi
done
"""


def _open(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _up(number):
    """True when an X server answers on this display."""
    return _open(6000 + number)


def _address(number):
    return f"127.0.0.1:{number}"


def _state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def _save(**fields):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(fields))


def _tail(path, size=400):
    try:
        return path.read_text()[-size:].strip()
    except OSError:
        return ""


def start():
    running = _state().get("display")
    if running is not None and _up(running):
        return {"ok": True, "display": _address(running), "note": "Desktop was already running."}
    number = next((n for n in range(FIRST_DISPLAY, LAST_DISPLAY - 1, -1) if not _up(n)), None)
    if number is None:
        return {"ok": False, "error": f"Displays :{FIRST_DISPLAY} to :{LAST_DISPLAY} are all busy."}
    statelog = WS / "xvfb.log"
    result = sandbox.run(START.format(number, GEOMETRY, log=statelog), timeout=300)
    if not result["ok"]:
        return {"ok": False, "error": "Could not start Xvfb.", "log": (result["stderr"] or "")[-400:]}
    for _ in range(10):
        if _up(number):
            _save(display=number)
            return {"ok": True, "display": _address(number)}
        time.sleep(1)
    return {"ok": False, "error": "Xvfb did not open its display port.", "log": _tail(WS / "xvfb.log")}


def stop():
    state = _state()
    if state.get("view_pid"):
        try:
            os.kill(int(state["view_pid"]), 15)
        except OSError:
            pass
    browser.close_all()
    result = sandbox.run(STOP, timeout=60)
    STATE.unlink(missing_ok=True)
    return {"ok": result["ok"]}


def screenshot(name=None):
    number = _state().get("display")
    if number is None:
        return {"ok": False, "error": NOT_RUNNING}
    encoder = ffmpeg()
    if not encoder:
        return {"ok": False, "error": "ffmpeg not found. Set FFMPEG=/path/to/ffmpeg."}
    SHOTS.mkdir(parents=True, exist_ok=True)
    probe = name or time.strftime("desktop_%Y%m%d_%H%M%S")
    path = SHOTS / f"{probe.removesuffix('.png')}.png"
    result = subprocess.run(
        [
            encoder, "-hide_banner", "-loglevel", "error", "-f", "x11grab",
            "-video_size", GEOMETRY, "-i", _address(number), "-frames:v", "1", "-y", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        return {"ok": False, "error": (result.stderr or "grab failed").strip()[:400]}
    return {"ok": True, "image_path": str(path)}


def headed(url=None):
    number = _state().get("display")
    if number is None:
        return {"ok": False, "error": NOT_RUNNING}
    browser.launch(headless=False, display=_address(number))
    return browser.browser_tool({"action": "open", "url": url or "about:blank"})


def view(port=LIVE_PORT):
    """Start the token-protected live view page of the desktop."""
    token = os.environ.get("LIVE_TOKEN", "")
    if not token:
        return {"ok": False, "error": "LIVE_TOKEN is not set. Add it to .env."}
    number = _state().get("display")
    if number is None:
        return {"ok": False, "error": NOT_RUNNING}
    LIVE_URL.write_text(f"http://127.0.0.1:{port}/?t={token}\n")
    if _open(port):
        return {"ok": True, "port": port, "login_link": str(LIVE_URL)}
    env = dict(os.environ, VDISPLAY=_address(number), PORT=str(port), LIVE_TOKEN=token)
    with open(LIVE_LOG, "wb") as log:
        process = subprocess.Popen(
            [sys.executable, str(LIVE_SCRIPT)], env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
    for _ in range(10):
        if _open(port):
            _save(display=number, view_pid=process.pid)
            return {"ok": True, "port": port, "login_link": str(LIVE_URL)}
        time.sleep(1)
    return {"ok": False, "error": "Live view did not start.", "log": _tail(LIVE_LOG)}


@register(
    "desktop",
    "Control a virtual Linux desktop: start or stop it, take a screenshot of it, open a headed browser on it, or start its live view page.",
    {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["start", "stop", "status", "screenshot", "browser", "view"],
            },
            "url": {"type": "string", "description": "Page to open for action 'browser'."},
            "name": {"type": "string", "description": "Screenshot file name. Optional."},
            "port": {"type": "integer", "description": "Port for action 'view'. Optional."},
        },
        "required": ["action"],
    },
    exclusive=True,
)
def desktop(args):
    action = args.get("action")
    if action == "start":
        return start()
    if action == "stop":
        return stop()
    if action == "screenshot":
        return screenshot(args.get("name"))
    if action == "browser":
        return headed(args.get("url"))
    if action == "view":
        return view(args.get("port") or LIVE_PORT)

    number = _state().get("display")
    return {
        "ok": True,
        "display": _address(number) if number is not None else None,
        "running": number is not None and _up(number),
    }
