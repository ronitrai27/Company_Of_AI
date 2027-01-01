"""File tools inside the sandbox workspace."""
from pathlib import Path

from firebull.paths import ROOT, WS
from firebull.registry import register


PRIVATE_NAMES = (".agentgit", ".venv", ".sandbox", ".browser-libs", ".git")


def _blocked(target):
    """Private files the agent must not read or list: .env keys and internal folders."""
    if any(part in PRIVATE_NAMES or part == "__pycache__" for part in target.parts):
        return True
    name = target.name
    return name == ".env" or (name.startswith(".env.") and name != ".env.example")


def _inside(target, base):
    try:
        target.resolve().relative_to(Path(base).resolve())
        return True
    except ValueError:
        return False


def _resolve(path, write=False):
    """Relative path under workspace/, or (read-only) your own code files.

    A path may never leave these two roots: `../` and absolute paths outside the
    workspace are refused, both when reading and when writing.
    """
    target = Path(str(path or "."))
    if target.is_absolute():
        # The shell calls the workspace /work; file tools must understand that name too.
        try:
            rel = target.relative_to(Path("/work"))
            target = WS / (str(rel) if str(rel) != "." else "")
        except ValueError:
            pass
        return target.resolve()
    # "workspace/x" and "x" mean the same file: relative paths already start in workspace/.
    while target.parts[:1] == ("workspace",):
        target = Path(*target.parts[1:])
    under = WS / target
    # Own source first: agent/x.py, scripts/x, tests/x, main.py, README.md are the
    # agent's own code even when a same-named folder sits in workspace/.
    first = target.parts[:1]
    if not write and first and first[0] in ("agent", "scripts", "tests", "plugins", "desktop", "main.py", "README.md", "requirements.txt"):
        own = ROOT / target
        if own.exists() and _inside(own, ROOT) and not any(
            part in PRIVATE_NAMES for part in own.resolve().parts
        ):
            return own.resolve()
    if not write and not under.exists():
        own = ROOT / target
        if own.exists() and _inside(own, ROOT) and not any(
            part in PRIVATE_NAMES for part in own.resolve().parts
        ):
            return own.resolve()
    return under.resolve()


def _outside(target):
    return not (_inside(target, WS) or _inside(target, ROOT))


def _own_code(target):
    """True for the agent's own source, which only self_edit may change."""
    try:
        rel = Path(target).resolve().relative_to(ROOT.resolve())
    except ValueError:
        return False
    return bool(rel.parts) and rel.parts[0] in ("agent", "scripts", "tests", "main.py")


@register(
    "read_file",
    "Read a text file. Relative paths go under workspace/.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "start": {"type": "integer", "description": "First line, 1-based. Default 1."},
            "lines": {"type": "integer", "description": "How many lines. Default 200."},
        },
        "required": ["path"],
    },
)
def read_file(args):
    if not str(args.get("path") or "").strip():
        return {"ok": False, "error": "Give a path to read."}
    target = _resolve(args["path"])
    if _outside(target):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Path is outside the workspace. Not readable."}
    if _blocked(target):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. This file is private (keys or internal state). It is not readable."}
    if not target.is_file():
        return {"ok": False, "error": f"No such file: {target}"}
    all_lines = target.read_text(errors="replace").splitlines()
    start = max(int(args.get("start", 1)), 1) - 1
    count = max(int(args.get("lines", 200)), 1)
    return {
        "ok": True,
        "path": str(target),
        "total_lines": len(all_lines),
        "content": "\n".join(all_lines[start : start + count]),
    }


@register(
    "write_file",
    "Create or replace a file under workspace/. Use self_edit to change your own code.",
    {
        "type": "object",
        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
        "required": ["path", "content"],
    },
)
def write_file(args):
    if not str(args.get("path") or "").strip():
        return {"ok": False, "error": "Give a path to write."}
    # Own code is never written through write_file, even when the path is given as
    # /work/agent/... or workspace/agent/... instead of agent/....
    requested = Path(str(args["path"]))
    parts = [p for p in requested.parts if p not in ("/", "")]
    if parts[:1] == ("work",):
        parts = parts[1:]
    if parts[:1] == ("workspace",):
        parts = parts[1:]
    if parts[:1] == ("work",):
        parts = parts[1:]
    if parts and parts[0] in ("agent", "scripts", "tests", "main.py"):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. This is your own code. Use self_edit so a snapshot is saved."}
    target = _resolve(args["path"], write=True)
    if _outside(target):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Path is outside the workspace. Not writable."}
    if _blocked(target):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. This file is private (keys or internal state). It is not writable."}
    if _own_code(target):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. This is your own code. Use self_edit so a snapshot is saved."}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(args["content"], encoding="utf-8")
    return {"ok": True, "path": str(target), "bytes": len(args["content"].encode("utf-8"))}


@register(
    "list_dir",
    "List files and folders. Relative paths go under workspace/.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Default: workspace/."},
            "depth": {"type": "integer", "description": "Default 2."},
        },
    },
)
def list_dir(args):
    base = _resolve(args.get("path", "."))
    if _outside(base):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Path is outside the workspace. Not listable."}
    if _blocked(base):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. This folder is private (keys or internal state). It is not listable."}
    if not base.exists():
        return {"ok": False, "error": f"No such folder: {base}"}
    depth = max(int(args.get("depth", 2)), 0)
    entries = []
    for item in sorted(base.rglob("*")):
        rel = item.relative_to(base)
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        if len(rel.parts) > depth + 1 and item.is_file():
            continue
        entries.append(("d " if item.is_dir() else "f ") + str(rel))
        if len(entries) >= 200:
            entries.append("... [truncated]")
            break
    return {"ok": True, "path": str(base), "entries": entries}
