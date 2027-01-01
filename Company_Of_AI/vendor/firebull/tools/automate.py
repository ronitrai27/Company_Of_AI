"""Automations tool: the agent schedules its own recurring work."""
from firebull import scheduler
from firebull.registry import register


@register(
    "automate",
    "Make your own automations. action 'add' saves a task to run again and again: give 'task' and either 'every_minutes' (e.g. 60) "
    "or 'at' (HH:MM, every day, local time). 'list' shows them, 'remove' deletes one by id or name, 'pause'/'resume' switch one off or on, "
    "'run' runs one right now. Automations start a normal job, so they can use every tool.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["add", "list", "remove", "pause", "resume", "run"]},
            "name": {"type": "string", "description": "Short name of the automation."},
            "task": {"type": "string", "description": "What to do each time, in plain words."},
            "every_minutes": {"type": "integer", "description": "Repeat every N minutes."},
            "at": {"type": "string", "description": "Or run daily at HH:MM (24h)."},
            "id": {"type": "string", "description": "For remove/pause/resume/run: the automation id or name."},
        },
        "required": ["action"],
    },
)
def automate(args):
    action = args.get("action")
    if action == "add":
        return scheduler.add(args.get("name") or "", args.get("task") or "", args.get("every_minutes") or 0, args.get("at") or "")
    if action == "list":
        return {"ok": True, "automations": scheduler.listing()}
    if action == "remove":
        return scheduler.remove(args.get("id") or args.get("name") or "")
    if action == "pause":
        return scheduler.toggle(args.get("id") or args.get("name") or "", False)
    if action == "resume":
        return scheduler.toggle(args.get("id") or args.get("name") or "", True)
    if action == "run":
        from firebull import registry

        rows = [row for row in scheduler.listing() if row["id"] == args.get("id") or row["name"].lower() == str(args.get("name") or args.get("id") or "").lower()]
        if not rows:
            return {"ok": False, "error": "No such automation."}
        return {"ok": True, "started": registry.call("jobs", {"action": "start", "task": rows[0]["task"]})}
    return {"ok": False, "error": f"Unknown action {action}."}
