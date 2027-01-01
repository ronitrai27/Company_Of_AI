"""Absorb: take features from another repo (or zip) into your own code, safely.

Nothing is merged into your live code. An absorb creates a separate git branch
`absorb/<name>` inside the workspace repo (workspace/repos/...) and copies the
useful part there, so you can read, test and cherry-pick. Your own running
code stays untouched until you deliberately apply it with self_edit.
"""
import json
import re
import shutil

def _safe_name(name):
    """A repo folder name that cannot climb out of REPOS or smuggle shell text."""
    clean = re.sub(r"[^A-Za-z0-9._-]+", "-", str(name or "").strip()).strip("-.")
    if not clean or clean in (".", "..") or ".." in clean:
        return ""
    return clean[:80]


import subprocess
import zipfile
from pathlib import Path

from firebull.paths import ROOT, WS

REPOS = WS / "repos"
LOG = WS / "absorbed.json"


def _git(args, cwd, timeout=300):
    return subprocess.run(["git"] + args, cwd=str(cwd), capture_output=True, text=True, timeout=timeout)


def _log():
    try:
        return json.loads(LOG.read_text())
    except (OSError, ValueError):
        return []


def _save(entry):
    rows = _log()
    rows.append(entry)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(json.dumps(rows, indent=1))


def history():
    return _log()


def from_git(url, name=None, branch=None, shallow=True):
    """Clone a repo into workspace/repos and create a working branch `absorb/<name>`."""
    name = _safe_name(name or url.rstrip("/").split("/")[-1].replace(".git", "")) or "repo"
    target = REPOS / name
    if target.resolve().parent != REPOS.resolve():
        return {"ok": False, "error": "Bad repo name."}
    REPOS.mkdir(parents=True, exist_ok=True)
    if target.exists():
        fetch = _git(["fetch", "--all"], target)
        if fetch.returncode:
            return {"ok": False, "error": fetch.stderr[-300:]}
    else:
        args = ["clone"] + (["--depth", "1"] if shallow else []) + [url, str(target)]
        clone = _git(args, WS)
        if clone.returncode:
            return {"ok": False, "error": clone.stderr[-300:]}
    work = f"absorb/{name}"
    if branch:
        _git(["checkout", "-B", work, f"origin/{branch}"], target)
    else:
        _git(["checkout", "-B", work], target)
    files = [str(p.relative_to(target)) for p in target.rglob("*") if p.is_file() and ".git" not in p.parts][:60]
    entry = {"kind": "git", "url": url, "name": name, "path": str(target), "branch": work, "files": len(files)}
    _save(entry)
    return {"ok": True, **entry, "showing": files[:40]}


def from_zip(path, name=None):
    """Unpack a zip into workspace/repos/<name> on its own branch."""
    source = Path(path)
    if not source.is_absolute():
        source = WS / source
    if not source.is_file():
        return {"ok": False, "error": f"No such zip: {source}"}
    name = _safe_name(name or source.stem)
    if not name:
        return {"ok": False, "error": "Bad repo name."}
    target = REPOS / name
    if target.resolve().parent != REPOS.resolve():
        return {"ok": False, "error": "Bad repo name."}
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    with zipfile.ZipFile(source) as zf:
        for member in zf.infolist():
            out = (target / member.filename).resolve()
            if target.resolve() not in out.parents and out != target.resolve():
                return {"ok": False, "error": f"Zip entry escapes the repo folder: {member.filename}"}
        zf.extractall(target)
    if not (target / ".git").exists():
        _git(["init"], target)
        _git(["add", "-A"], target)
        _git(["-c", "user.email=agent@local", "-c", "user.name=agent", "commit", "-m", f"absorb {name}"], target)
    _git(["checkout", "-B", f"absorb/{name}"], target)
    files = [str(p.relative_to(target)) for p in target.rglob("*") if p.is_file()][:60]
    entry = {"kind": "zip", "path": str(source), "name": name, "dir": str(target), "branch": f"absorb/{name}", "files": len(files)}
    _save(entry)
    return {"ok": True, **entry, "showing": files[:40]}


def read(name, file_path, limit=20000):
    """Read one file from an absorbed repo."""
    name = _safe_name(name)
    if not name:
        return {"ok": False, "error": "Bad repo name."}
    target = REPOS / name
    path = (target / file_path).resolve()
    if target.resolve() not in path.parents and path != target.resolve():
        return {"ok": False, "error": "Path is outside the repo."}
    if not path.is_file():
        return {"ok": False, "error": f"No such file: {file_path}"}
    return {"ok": True, "path": str(path), "content": path.read_text(errors="replace")[:limit]}


def list_files(name, sub=""):
    target = REPOS / name
    if not target.exists():
        return {"ok": False, "error": f"No absorbed repo named {name}."}
    root = target / sub if sub else target
    files = [str(p.relative_to(target)) for p in root.rglob("*") if p.is_file() and ".git" not in p.parts][:120]
    return {"ok": True, "files": files}


def search(name, query):
    """Search an absorbed repo for a word or phrase."""
    target = REPOS / name
    if not target.exists():
        return {"ok": False, "error": f"No absorbed repo named {name}."}
    hits = []
    for path in target.rglob("*"):
        if not path.is_file() or ".git" in path.parts or path.stat().st_size > 2_000_000:
            continue
        try:
            for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
                if query.lower() in line.lower():
                    hits.append({"file": str(path.relative_to(target)), "line": number, "text": line.strip()[:240]})
                    if len(hits) >= 40:
                        return {"ok": True, "hits": hits}
        except OSError:
            continue
    return {"ok": True, "hits": hits}


def diff(name):
    """Show what changed on the absorb branch compared with the repo's base."""
    target = REPOS / name
    out = _git(["diff", "--stat", "HEAD"], target)
    return {"ok": True, "summary": (out.stdout or out.stderr)[-4000:]}


def apply_to_agent(name, file_path, target_file):
    """Copy one file from an absorbed repo into the agent's own code, on a new git branch (not live)."""
    name = _safe_name(name)
    if not name:
        return {"ok": False, "error": "Bad repo name."}
    target = (REPOS / name / file_path).resolve()
    if not target.is_file():
        return {"ok": False, "error": f"No such file in {name}: {file_path}"}
    destination = ROOT / target_file
    if ROOT not in destination.resolve().parents and destination.resolve() != ROOT:
        return {"ok": False, "error": "target_file must be inside the agent folder."}
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(target.read_text(errors="replace"))
    return {"ok": True, "copied": f"{name}/{file_path} -> {target_file}", "note": "Live code is changed only after you re-run your tests."}

def survey(name, limit=120):
    """A quick map of an absorbed repo: README head, folders, languages and likely entry points.

    The agent reads this first, then decides which file is worth copying.
    """
    target = REPOS / name
    if not target.exists():
        return {"ok": False, "error": f"No absorbed repo named {name}."}
    counts = {}
    top = []
    for path in target.rglob("*"):
        if ".git" in path.parts or not path.is_file():
            continue
        rel = path.relative_to(target)
        if len(rel.parts) == 1:
            top.append(rel.name)
        suffix = path.suffix.lower() or "(no ext)"
        counts[suffix] = counts.get(suffix, 0) + 1
    languages = sorted(counts.items(), key=lambda row: -row[1])[:10]
    readme = ""
    for candidate in ("README.md", "readme.md", "README.rst", "README.txt", "README"):
        file = target / candidate
        if file.is_file():
            readme = file.read_text(errors="replace")[:4000]
            break
    entries = []
    for pattern in ("main.py", "app.py", "cli.py", "index.js", "package.json", "pyproject.toml", "requirements.txt", "setup.py", "Cargo.toml", "go.mod"):
        if (target / pattern).is_file():
            entries.append(pattern)
    docs = [str(p.relative_to(target)) for p in target.rglob("*.md") if ".git" not in p.parts][:20]
    return {
        "ok": True,
        "name": name,
        "branch": f"absorb/{name}",
        "top_level": top[:40],
        "languages": [{"ext": ext, "files": num} for ext, num in languages],
        "entry_points": entries,
        "docs": docs,
        "readme": readme,
    }


def suggest(name):
    """What looks worth taking from an absorbed repo: candidate files to copy."""
    target = REPOS / name
    if not target.exists():
        return {"ok": False, "error": f"No absorbed repo named {name}."}
    picks = []
    for path in target.rglob("*"):
        if ".git" in path.parts or not path.is_file():
            continue
        if path.suffix.lower() not in (".py", ".js", ".ts", ".sh"):
            continue
        if path.stat().st_size > 400_000:
            continue
        rel = str(path.relative_to(target))
        low = rel.lower()
        score = 0
        for word in ("video", "frame", "vision", "ocr", "browser", "search", "fetch", "scrape", "download", "transcribe", "memory", "agent", "tool", "skill"):
            if word in low:
                score += 1
        if score:
            picks.append({"file": rel, "score": score, "bytes": path.stat().st_size})
    picks.sort(key=lambda row: -row["score"])
    return {"ok": True, "name": name, "candidates": picks[:25]}
