"""Tool registry. Tools register themselves; the agent can add or reload tools at runtime."""
import importlib
import json
import os
import sys
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent / "tools"
TOOLS = {}
LOAD_ERRORS = {}

_load_lock = threading.Lock()
_exclusive_lock = threading.Lock()

# Module source as last loaded: (mtime_ns, size). A tool module is reloaded only when
# its file changed. Reloading an unchanged module throws away its module state — the
# browser's open page and its Playwright loop died every time another tool was added.
_LOADED = {}

# Thread-bound state that survives a reload of its own module.
_KEEP = {"browser": ("_local", "_all")}


def register(name, description, parameters=None, exclusive=False):
    """Add one tool. `exclusive` means one job may use it at a time (browser, desktop)."""

    def deco(fn):
        TOOLS[name] = {
            "name": name,
            "description": description,
            "parameters": parameters or {"type": "object", "properties": {}},
            "exclusive": exclusive,
            "func": fn,
            "module": fn.__module__,
        }
        return fn

    return deco


def _stamp(path):
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def load_tools(force=False):
    """Import every tool module, or reload only the ones whose file changed.

    force=True reloads everything (used right after the agent edited its own code).
    """
    with _load_lock:
        LOAD_ERRORS.clear()
        for path in sorted(TOOLS_DIR.glob("*.py")):
            if path.name.startswith("_"):
                continue
            modname = f"firebull.tools.{path.stem}"
            module = sys.modules.get(modname)
            stamp = _stamp(path)
            try:
                if module is None:
                    importlib.import_module(modname)
                else:
                    if not force and stamp is not None and _LOADED.get(modname) == stamp:
                        continue
                    for key in [k for k, tool in TOOLS.items() if tool["module"] == modname]:
                        TOOLS.pop(key, None)
                    kept = {name: getattr(module, name) for name in _KEEP.get(path.stem, ())
                            if hasattr(module, name)}
                    importlib.reload(module)
                    for name, value in kept.items():
                        setattr(module, name, value)
                _LOADED[modname] = stamp
            except Exception:
                LOAD_ERRORS[path.name] = traceback.format_exc(limit=3)
        # A tool file that was deleted must not stay registered: drop its tools and
        # forget its module so a later load starts clean.
        present = {f"firebull.tools.{p.stem}" for p in TOOLS_DIR.glob("*.py") if not p.name.startswith("_")}
        for modname in list(_LOADED):
            if modname in present:
                continue
            for key in [k for k, tool in TOOLS.items() if tool["module"] == modname]:
                TOOLS.pop(key, None)
                ACTIVE.discard(key)
            sys.modules.pop(modname, None)
            _LOADED.pop(modname, None)
        return dict(LOAD_ERRORS)


# --- Tool search-and-load -------------------------------------------------
# When the registry stays small every schema goes to the model. Once it grows
# past SCHEMA_LIMIT (env TOOL_SCHEMA_LIMIT, default 40: MCP servers add dozens
# at once) only the CORE tools plus the ones tool_search loaded are sent, so
# the prompt does not blow up and the model picks better.
CORE = {
    "shell", "browser", "screenshot", "see", "ocr", "state", "read_file", "write_file", "list_dir",
    "message", "ask_owner", "remember", "recall", "forget", "note", "skills", "tool_search",
    "self_edit", "rollback", "snapshots", "send_file", "send_source", "jobs", "job_status",
    "delegate", "integrations", "connector", "mcp", "automate", "models", "machine", "login",
    "approve", "persona", "desktop", "video", "watch", "transcribe", "absorb", "reach",
    "moltskin", "code_review",
}
ACTIVE = set()
SCHEMA_LIMIT = 40


def schema_limit():
    try:
        return int(os.environ.get("TOOL_SCHEMA_LIMIT") or SCHEMA_LIMIT)
    except ValueError:
        return SCHEMA_LIMIT


def activate(names):
    """Make these tools visible to the model from the next step (tool_search calls this)."""
    added = []
    for name in names:
        if name in TOOLS and name not in ACTIVE:
            ACTIVE.add(name)
            added.append(name)
    return added


def visible():
    """The tools the model sees right now: all of them while small, else core + loaded."""
    if len(TOOLS) <= schema_limit():
        return list(TOOLS)
    return [name for name in TOOLS if name in CORE or name in ACTIVE or name.startswith("mcp__composio__")]


def schemas():
    shown = visible()
    return [
        {
            "type": "function",
            "function": {
                "name": TOOLS[name]["name"],
                "description": TOOLS[name]["description"],
                "parameters": TOOLS[name]["parameters"],
            },
        }
        for name in shown
        if name in TOOLS
    ]


def _run(tool, args):
    # A model occasionally sends null or a bare string for the arguments object.
    # Normalising here keeps every tool from crashing on `.get` of None.
    if not isinstance(args, dict):
        args = {}
    try:
        result = tool["func"](args)
    except Exception:
        return json.dumps({"ok": False, "error": traceback.format_exc(limit=4)})
    if isinstance(result, str):
        return result
    return json.dumps(result, ensure_ascii=False, default=str)


def connect_mcp():
    """After tools load, connect mcp.json servers so their tools join the registry."""
    try:
        from firebull import mcp

        return mcp.connect_all()
    except Exception:
        return []


def boot():
    """Load every tool, then attach MCP servers and automations."""
    errors = load_tools()
    try:
        connect_mcp()
    except Exception:
        pass
    return errors


def call(name, args, gate=True):
    tool = TOOLS.get(name)
    if tool is None:
        return json.dumps(
            {"ok": False, "error": f"Unknown tool '{name}'. Loaded tools: {', '.join(TOOLS) or 'none'}."}
        )
    if not isinstance(args, dict):
        args = {}
    if gate:
        try:
            from firebull import policy

            allowed, why = policy.check(name, args)
        except Exception as error:  # a broken gate must never open
            allowed, why = False, f"approval gate error: {error}"
        if not allowed:
            return json.dumps({"ok": False, "error": why, "needs_approval": True, "blocked": True})
    if tool.get("exclusive"):
        with _exclusive_lock:
            return _run(tool, args)
    return _run(tool, args)
