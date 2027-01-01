"""Pinned-notes tool: the agent keeps a small plan that never gets trimmed away."""
from firebull import jobs, scratch
from firebull.registry import register


@register(
    "note",
    "Your own pinned memory for a long task. Notes stay in your system prompt on every step, even when older "
    "steps are trimmed from the conversation. Use it for the plan, what is already done, what is left, facts you "
    "must not forget. Actions: add (one line), list, replace (whole list), clear.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list", "replace", "clear"]},
            "text": {"type": "string", "description": "For add: one short line."},
            "lines": {"type": "array", "items": {"type": "string"}, "description": "For replace: the full new list."},
        },
        "required": ["action"],
    },
)
def note_tool(args):
    job_id = jobs.current()
    action = args.get("action") or "list"
    if action == "add":
        lines = scratch.add(args.get("text", ""), job_id)
        return {"ok": True, "notes": lines}
    if action == "replace":
        lines = scratch.set_notes(args.get("lines") or [], job_id)
        return {"ok": True, "notes": lines}
    if action == "clear":
        scratch.clear(job_id)
        return {"ok": True, "notes": []}
    return {"ok": True, "notes": scratch.notes(job_id)}
