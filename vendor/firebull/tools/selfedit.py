"""Self-edit and rollback tools. Each change is a git snapshot of the agent code."""
from pathlib import Path

from firebull import registry, snapshots
from firebull.paths import ROOT
from firebull.registry import register


@register(
    "self_edit",
    "Create or replace your own code file (must be under agent/ and end with .py). Saves a git snapshot before and after. If the module fails to load, it rolls back by itself.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Example: firebull/tools/ocr.py"},
            "content": {"type": "string", "description": "Complete Python file content."},
        },
        "required": ["path", "content"],
    },
)
def self_edit(args):
    if not str(args.get("path") or "").strip():
        return {"ok": False, "error": "Give the file path to edit."}
    rel = str(args["path"]).removeprefix("./").replace("\\", "/")
    if ".." in Path(rel).parts or ".." in rel.split("/"):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Path may not contain '..'."}
    target = (ROOT / rel).resolve()
    agent_dir = (ROOT / "agent").resolve()
    if not rel.startswith("firebull/") or not rel.endswith(".py"):
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Path must start with 'agent/' and end with '.py'."}
    try:
        target.relative_to(agent_dir)
    except ValueError:
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Path must stay inside agent/."}
    if target.name == "__init__.py":
        return {"ok": False, "blocked": True, "error": "Blocked: yes. Do not edit __init__.py."}

    before = snapshots.commit(f"before self_edit: {rel}")
    if not before.get("ok"):
        return {"ok": False, "error": f"Snapshot failed: {before.get('error')}"}
    before_ref = before["commit"]

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(args["content"], encoding="utf-8")
    errors = registry.load_tools()
    module_file = target.name
    if module_file in errors:
        detail = errors[module_file]
        snapshots.rollback(before_ref)
        registry.load_tools()
        return {
            "ok": False,
            "error": "New code failed to load. Rolled back.",
            "traceback": detail,
        }

    after = snapshots.commit(f"self_edit: {rel}")
    return {
        "ok": True,
        "path": rel,
        "before": before_ref,
        "after": after.get("commit"),
        "tools": sorted(registry.TOOLS),
    }


@register(
    "snapshots",
    "List recent git snapshots of your own code, with short hash and message.",
    {"type": "object", "properties": {"count": {"type": "integer", "description": "Default 15."}}},
)
def snapshots_tool(args):
    return {"ok": True, "snapshots": snapshots.log(int(args.get("count", 15))), "head": snapshots.head()}


@register(
    "rollback",
    "Restore your own code to a snapshot. Use a short hash from the snapshots tool, or HEAD~1 for the one before.",
    {
        "type": "object",
        "properties": {"ref": {"type": "string", "description": "Snapshot hash, or HEAD~1."}},
        "required": ["ref"],
    },
)
def rollback_tool(args):
    if not str(args.get("ref") or "").strip():
        return {"ok": False, "error": "Give the snapshot ref to roll back to."}
    result = snapshots.rollback(args["ref"])
    if not result.get("ok"):
        return result
    errors = registry.load_tools()
    return {
        "ok": not errors,
        "restored_to": result["commit"],
        "tool_load_errors": errors,
        "note": "Rollback only restores files. The running process reloads tool modules now. Core files need a restart to take effect.",
    }
