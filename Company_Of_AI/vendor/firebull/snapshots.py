"""Private git snapshots of the agent code. Lets the agent change itself and roll back."""
import os
import subprocess
import threading

from firebull.paths import ROOT

_lock = threading.Lock()

GITDIR = ROOT / ".agentgit"
EXCLUDES = [
    ".agentgit/",
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "vault.key",
    "vault.json",
    "browser_state.json",
    "logins.local.json",
    "*.local.json",
    "workspace/",
    ".venv/",
    "__pycache__/",
    "*.pyc",
    ".pytest_cache/",
]


def _run(*args):
    env = dict(os.environ, GIT_DIR=str(GITDIR), GIT_WORK_TREE=str(ROOT))
    return subprocess.run(
        ["git", "-c", "user.name=agent", "-c", "user.email=agent@local", *args],
        capture_output=True,
        text=True,
        env=env,
    )


def init():
    if not GITDIR.exists():
        GITDIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "--bare", "-q", str(GITDIR)], capture_output=True, text=True)
        exclude = GITDIR / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a") as handle:
            handle.write("\n" + "\n".join(EXCLUDES) + "\n")
    if not head():
        commit("initial snapshot")


def head():
    return _run("rev-parse", "--verify", "HEAD").stdout.strip()


def commit(message):
    """Snapshot the agent code. Two worker threads may ask at the same time."""
    with _lock:
        _run("add", "-A")
        status = _run("status", "--porcelain").stdout.strip()
        if not status:
            return {"ok": True, "changed": False, "commit": head()}
        result = _run("commit", "-q", "-m", message)
        if result.returncode != 0:
            return {"ok": False, "error": (result.stderr or result.stdout).strip()}
        return {"ok": True, "changed": True, "commit": head()}


def log(count=20):
    result = _run("log", f"-{count}", "--pretty=format:%h %s")
    if result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def rollback(ref):
    result = _run("reset", "--hard", ref)
    if result.returncode != 0:
        return {"ok": False, "error": (result.stderr or result.stdout).strip()}
    _run("clean", "-fd")
    return {"ok": True, "commit": head()}
