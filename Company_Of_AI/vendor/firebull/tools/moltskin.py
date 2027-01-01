"""Moltskin tool: read 14 social/commerce platforms with the absorbed Moltskin CLI.

Moltskin-Browser is an absorbed third-party project (branch absorb/moltskin-browser).
Its `moltskin-browser site` CLI returns structured rows for YouTube, X, TikTok,
Instagram, LinkedIn, Amazon, Reddit, GitHub, Threads, Facebook, Hacker News,
Bilibili, Douyin and Xiaohongshu.

Some actions work with no login and no Chromium kernel (fast API path: github
repo/search/issues/releases, hn top/search/new, YouTube oembed)... other actions
need a Moltskin Chromium kernel (`moltskin install`, ~200 MB) and a denoised run.
This tool calls the CLI and reports honestly what came back.

    action 'platforms'  list platforms and actions it can read
    action 'get'        platform + command (e.g. 'repo', 'search', 'top') + query
    action 'status'     is the Moltskin daemon/kernel ready
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from firebull.registry import register

ROOT = Path(__file__).resolve().parent.parent.parent
VENV_BIN = ROOT / ".venv" / "bin"
CLI = VENV_BIN / "moltskin-browser"
DAEMON = VENV_BIN / "moltskin"

PLATFORMS = [
    "youtube", "x", "tiktok", "instagram", "linkedin", "amazon", "reddit",
    "github", "threads", "facebook", "hn", "bilibili", "douyin", "xhs",
]


def _cli():
    if CLI.exists():
        return str(CLI)
    # Running from another checkout (a fresh unzip) with the venv elsewhere:
    # look next to the interpreter that is running this code.
    import sys

    beside = Path(sys.executable).parent / "moltskin-browser"
    if beside.exists():
        return str(beside)
    return shutil.which("moltskin-browser") or ""


def _ensure_web_assets():
    """The pip package ships without its web/ UI folder; copy it from the absorbed repo.

    Without it Moltskin's daemon crashes on start with FileNotFoundError:
    .../site-packages/web/index.html. Returns True when the folder is in place.
    """
    try:
        import moltskin as _pkg

        pkg_root = Path(_pkg.__file__).resolve().parent
    except Exception:
        return False
    # config.ROOT is parents[3] of moltskin/services/core/config.py -> site-packages
    # config.ROOT is parents[3] of moltskin/services/core/config.py -> site-packages
    target = pkg_root.parent / "web"
    if (target / "index.html").is_file():
        return True
    source = ROOT / "workspace" / "repos" / "moltskin-browser" / "web"
    if not (source / "index.html").is_file():
        return False
    try:
        shutil.copytree(source, target, dirs_exist_ok=True)
        return (target / "index.html").is_file()
    except OSError:
        return False


def _daemon_alive(timeout=3):
    import urllib.request

    try:
        with urllib.request.urlopen("http://127.0.0.1:8765/", timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def _ensure_daemon():
    """Start Moltskin's local daemon if it is not already up."""
    if _daemon_alive():
        return True
    if not DAEMON.exists():
        return False
    _ensure_web_assets()
    env = os.environ.copy()
    if not env.get("MOLTSKIN_CHROMIUM_BINARY") and env.get("BROWSER_EXECUTABLE"):
        env["MOLTSKIN_CHROMIUM_BINARY"] = env["BROWSER_EXECUTABLE"]
    try:
        subprocess.Popen(
            [str(DAEMON), "serve", "--port", "8765", "-q"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
    except OSError:
        return False
    for _ in range(40):
        time.sleep(0.5)
        if _daemon_alive(1):
            return True
    return False


def _run(args, timeout=60):
    binary = _cli()
    if not binary:
        return {"ok": False, "error": "Moltskin is not installed (pip install moltskin)."}
    env = os.environ.copy()
    if not env.get("MOLTSKIN_CHROMIUM_BINARY") and env.get("BROWSER_EXECUTABLE"):
        env["MOLTSKIN_CHROMIUM_BINARY"] = env["BROWSER_EXECUTABLE"]
    try:
        done = subprocess.run(
            [binary] + args, capture_output=True, text=True, timeout=timeout, env=env
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"moltskin took longer than {timeout}s."}
    except OSError as error:
        return {"ok": False, "error": str(error)[:200]}
    raw = (done.stdout or "").strip()
    combined = raw + "\n" + (done.stderr or "").strip()
    if "CHROMIUM_UNAVAILABLE" in combined or "TOKEN_NOT_FOUND" in combined:
        reason = "This action needs a Moltskin Chromium kernel or daemon."
        if "does not report the Moltskin Local Font Access capability" in combined:
            reason = (
                "This action needs Moltskin's own patched Chromium kernel (stock Chrome "
                "is refused). Install it with `moltskin install`; the fast API actions "
                "(github, youtube oembed) work without it."
            )
        return {"ok": False, "error": reason, "detail": combined[-500:]}
    try:
        return {"ok": done.returncode == 0, "data": json.loads(raw)}
    except ValueError:
        return {"ok": done.returncode == 0 and bool(raw), "text": raw[:3000], "stderr": (done.stderr or "")[:300]}


@register(
    "moltskin",
    "Read 14 platforms (YouTube, X, TikTok, Instagram, LinkedIn, Amazon, Reddit, GitHub, Threads, "
    "Facebook, Hacker News, Bilibili, Douyin, Xiaohongshu) through the absorbed Moltskin CLI — "
    "structured search/profile/repo/thread rows, no browser needed for the fast API actions. "
    "action 'platforms' lists what it can read; action 'get' takes platform + command + query "
    "(e.g. platform 'github', command 'search', query 'agent'); action 'status' checks readiness.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["platforms", "get", "status"]},
            "platform": {
                "type": "string",
                "description": "youtube, x, tiktok, instagram, linkedin, amazon, reddit, github, threads, facebook, hn, bilibili, douyin, xhs",
            },
            "command": {
                "type": "string",
                "description": "The action inside the platform: search, repo, issues, top, profile, job...",
            },
            "query": {"type": "string", "description": "Search query, URL, handle or owner/repo."},
            "limit": {"type": "integer", "description": "How many rows (default 8)."},
            "timeout": {"type": "integer", "description": "Seconds to allow (default 60)."},
        },
        "required": ["action"],
    },
)
def moltskin_tool(args):
    action = (args.get("action") or "").strip().lower()
    if action == "platforms":
        out = _run(["site", "list", "--format", "md"], timeout=60)
        return out
    if action == "status":
        installed = bool(_cli())
        return {
            "ok": installed,
            "error": "" if installed else "Moltskin is not installed (pip install moltskin).",
            "installed": installed,
            "daemon": _daemon_alive(),
            "platforms": PLATFORMS,
        }
    if action == "get":
        platform = (args.get("platform") or "").strip().lower()
        command = (args.get("command") or "search").strip().lower()
        if platform not in PLATFORMS:
            return {"ok": False, "error": f"Unknown platform {platform!r}. Use one of: {', '.join(PLATFORMS)}."}
        _ensure_daemon()
        cli = ["site", platform, command]
        query = (args.get("query") or "").strip()
        if query:
            cli.append(query)
        cli += ["--limit", str(int(args.get("limit") or 8)), "--format", "json"]
        return _run(cli, timeout=int(args.get("timeout") or 60))
    return {"ok": False, "error": "action must be platforms, get or status."}