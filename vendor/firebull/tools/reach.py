"""Reach tool: read the internet (YouTube, Instagram, Reddit, X, GitHub, web) with Agent Reach.

Agent Reach is an absorbed third-party CLI (branch absorb/Agent-Reach) that reads
platforms the plain web fetch cannot: video pages, comment threads, posts. It
prints JSON, so this tool just runs it and returns its rows.

    action 'channels'  what sites it can read
    action 'read'      read one URL or search with the right channel
    action 'search'    search inside one channel (youtube, github, reddit, ...)
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

from firebull.registry import register

ROOT = Path(__file__).resolve().parent.parent.parent
CLI = ROOT / ".venv" / "bin" / "agent-reach"


def _cli():
    if CLI.exists():
        return str(CLI)
    return shutil.which("agent-reach") or ""


def _run(args, timeout=180):
    binary = _cli()
    if not binary:
        return {"ok": False, "error": "Agent Reach is not installed (pip install the absorbed repo)."}
    # Inside our venv pip refuses --user installs ("User site-packages are not
    # visible"), which broke the opencli backends (reddit, instagram, ...).
    # PIP_USER=0 lets Agent Reach install its helpers into the venv itself.
    env = dict(os.environ)
    env["PIP_USER"] = "0"
    try:
        done = subprocess.run([binary] + args, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"agent-reach took longer than {timeout}s."}
    except OSError as error:
        return {"ok": False, "error": str(error)[:200]}
    raw = (done.stdout or "").strip()
    try:
        return json.loads(raw)
    except ValueError:
        return {"ok": False, "error": "agent-reach did not return JSON.", "stdout": raw[:500], "stderr": (done.stderr or "")[:300]}


@register(
    "reach",
    "Read the internet the way Agent Reach does: YouTube videos and subtitles, Instagram posts and reels, "
    "Reddit threads, X posts, GitHub repos, and any web page. action 'channels' lists what it can read. "
    "action 'read' takes a url (or a query) and returns its text, transcript or search rows. "
    "action 'search' takes channel + query. Use this for social platforms the plain browser cannot read "
    "without a login; use 'watch' when you also need the video's frames.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["channels", "read", "search"]},
            "target": {"type": "string", "description": "URL, video id, or search query."},
            "channel": {"type": "string", "description": "For search: youtube, github, reddit, twitter, instagram, web, ..."},
            "limit": {"type": "integer", "description": "How many rows (default 8)."},
            "timeout": {"type": "integer", "description": "Seconds to allow (default 180)."},
        },
        "required": ["action"],
    },
)
def reach(args):
    action = (args.get("action") or "channels").strip().lower()
    timeout = int(args.get("timeout") or 180)

    if action == "channels":
        return _run(["channels"], timeout=timeout)

    if action == "read":
        target = (args.get("target") or "").strip()
        if not target:
            return {"ok": False, "error": "Give a target: a URL or a query."}
        rows = _run(["read", target], timeout=timeout)
        if rows.get("ok"):
            return rows
        # A bare query is not a URL: fall back to searching the web channel.
        if "://" not in target:
            return _run(["web", "search", target, "--limit", str(int(args.get("limit") or 8))], timeout=timeout)
        return rows

    if action == "search":
        channel = (args.get("channel") or "web").strip().lower()
        target = (args.get("target") or "").strip()
        if not target:
            return {"ok": False, "error": "Give a target: what to search for."}
        return _run([channel, "search", target, "--limit", str(int(args.get("limit") or 8))], timeout=timeout)

    return {"ok": False, "error": f"Unknown action {action}. Use channels, read or search."}
