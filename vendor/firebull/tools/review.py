"""Self review: the agent looks at its own code, its server and its chats.

Actions:
  check   compile every source file, run pyflakes when installed, read tool
          load errors and report every problem with file and line.
  server  where this agent runs: path, Python, OS, how many files, disk, jobs.
  chats   recent chat lines and recent job results.
  logs    newest failed jobs with the error and file:line.
  last    the report of the last periodic self review.

Nothing here changes code. A fix is a normal edit: the owner is asked first
(policy gate on self_edit), then the code change is saved with a snapshot.
"""
import json
import os
import platform
import subprocess
import sys
import time
import py_compile
from pathlib import Path

from firebull.paths import ROOT, WS
from firebull.registry import register

SKIP_DIRS = {".venv", "workspace", ".agentgit", ".sandbox", ".browser-libs", "__pycache__", ".git", "node_modules"}
REPORT = WS / "self_review.json"
_SKIP_MSG = ("imported but unused", "unable to detect undefined names", "redefinition of unused",
             "f-string is missing", "is assigned to but never used")


def _source_files():
    files = []
    for path in sorted(ROOT.rglob("*.py")):
        try:
            rel = path.relative_to(ROOT)
        except ValueError:
            continue
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        files.append(path)
    return files


def compile_errors(files=None):
    """Syntax errors, with file and line."""
    bad = []
    for path in (files or _source_files()):
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as error:
            rel = str(path.relative_to(ROOT)) if path.is_absolute() else str(path)
            line = getattr(getattr(error, "exc_value", None), "lineno", 0) or 0
            bad.append({"file": rel, "line": int(line), "error": str(getattr(error, "exc_value", error))[:300]})
        except Exception as error:
            rel = str(path.relative_to(ROOT)) if path.is_absolute() else str(path)
            bad.append({"file": rel, "line": 0, "error": str(error)[:300]})
    return bad


def lint_errors(files=None):
    """Undefined names and similar real problems from pyflakes, when installed."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pyflakes"] + [str(p) for p in (files or _source_files())],
            capture_output=True, text=True, timeout=180,
        )
    except Exception:
        return []
    issues = []
    for line in (result.stdout or "").splitlines():
        parts = line.split(":", 3)
        if len(parts) != 4:
            continue
        path, line_no, _col, message = parts
        if any(skip in message for skip in _SKIP_MSG):
            continue
        try:
            rel = str(Path(path).resolve().relative_to(ROOT.resolve()))
        except ValueError:
            rel = path
        try:
            number = int(line_no or 0)
        except ValueError:
            number = 0
        issues.append({"file": rel, "line": number, "error": message.strip()[:300]})
    return issues


def load_errors():
    issues = []
    try:
        from firebull import registry
        for name, detail in (registry.LOAD_ERRORS or {}).items():
            last = str(detail).strip().splitlines()[-1] if str(detail).strip() else "load error"
            issues.append({"file": f"firebull/tools/{name}", "line": 0, "error": last[:300]})
    except Exception:
        pass
    return issues


def scan():
    """Full static self review. Returns {"ok", "issues", "count", "lines"}."""
    issues = compile_errors() + lint_errors() + load_errors()
    lines = [f"{item['file']}:{item['line']} — {item['error']}" for item in issues[:15]]
    return {"ok": not issues, "issues": issues, "count": len(issues), "lines": lines}


def save_report(report):
    try:
        WS.mkdir(parents=True, exist_ok=True)
        REPORT.write_text(json.dumps({**report, "at": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False, indent=1))
    except OSError:
        pass


def _server_info():
    from firebull import registry
    from firebull.paths import SHOTS
    counts = {"source_py": len(_source_files()), "jobs": 0, "screenshots": 0}
    try:
        counts["jobs"] = len(list((WS / "jobs").glob("*.json"))) if (WS / "jobs").exists() else 0
    except OSError:
        pass
    try:
        counts["screenshots"] = len(list(SHOTS.glob("*.png"))) if SHOTS.exists() else 0
    except OSError:
        pass
    try:
        usage = __import__("shutil").disk_usage(str(ROOT))
        disk = {"free_gb": round(usage.free / 1e9, 1), "total_gb": round(usage.total / 1e9, 1)}
    except OSError:
        disk = {}
    return {
        "ok": True,
        "where": {
            "hostname": platform.node(),
            "os": platform.platform(),
            "python": sys.version.split()[0],
            "pid": os.getpid(),
            "root": str(ROOT),
            "workspace": str(WS),
            "cwd": os.getcwd(),
        },
        "counts": counts,
        "tools_loaded": len(registry.TOOLS),
        "models": {
            "llm_base_url": os.environ.get("LLM_BASE_URL", ""),
            "llm_model": os.environ.get("LLM_MODEL", ""),
            "deepseek_key": bool(os.environ.get("DEEPSEEK_API_KEY")),
            "code_note": "Jab DEEPSEEK_API_KEY set hoti hai, code ke kaam (self_edit fix) me DeepSeek pehle try hota hai.",
        },
        "disk": disk,
    }


def _chats(limit=20):
    rows = []
    try:
        data = json.loads((WS / "chat.json").read_text())
        for item in data[-limit:]:
            rows.append({"role": item.get("role", ""), "text": str(item.get("text", ""))[:300]})
    except (OSError, ValueError):
        pass
    from firebull import jobs
    recent = []
    for meta in jobs.recent(8):
        recent.append({"id": meta["id"], "status": meta["status"], "task": (meta.get("task") or "")[:80],
                       "result": (meta.get("result") or "")[:160], "error": (meta.get("error") or "")[:160]})
    return {"ok": True, "chat_lines": rows, "recent_jobs": recent}


def _job_logs(limit=5):
    from firebull import jobs
    out = []
    for meta in jobs.recent(40):
        if meta.get("status") != "error":
            continue
        tail = jobs.tail(meta["id"], 6)
        out.append({"job": meta["id"], "task": (meta.get("task") or "")[:80],
                    "error": (meta.get("error") or "")[:300], "log_tail": tail[-800:]})
        if len(out) >= limit:
            break
    return {"ok": True, "failed_jobs": out}


@register(
    "code_review",
    "Look at yourself and your server. action 'check' reviews your own code for errors and gives file and line; "
    "'server' shows where you run, how many files, disk, tools and model config; 'chats' shows recent chat lines and "
    "job results; 'logs' shows failed jobs with the error and file:line; 'last' shows the last periodic self review. "
    "To fix a found error, change the file with self_edit only after the owner approves. Use DeepSeek when its key is in .env.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["check", "server", "chats", "logs", "last"]},
        },
        "required": ["action"],
    },
)
def code_review(args):
    action = (args.get("action") or "check").strip().lower()
    if action == "check":
        report = scan()
        save_report(report)
        return report
    if action == "server":
        return _server_info()
    if action == "chats":
        return _chats()
    if action == "logs":
        return _job_logs()
    if action == "last":
        try:
            return {"ok": True, "report": json.loads(REPORT.read_text())}
        except (OSError, ValueError):
            return {"ok": True, "report": None, "note": "Abhi tak koi periodic review nahi hua."}
    return {"ok": False, "error": f"Unknown action {action}. Use check, server, chats, logs or last."}
