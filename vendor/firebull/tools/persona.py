"""Persona tool: the agent changes its own instructions when the owner asks."""
from firebull import persona as persona_module
from firebull.registry import register


@register(
    "persona",
    "Your own standing instructions from the owner (how you talk, what you always do or never do). "
    "Use it when the owner says something like 'aage se aise baat karo' or 'ye mat karo'. "
    "Actions: show (current instructions), add (append one line), set (replace all), reset (back to defaults). "
    "The new text is in your system prompt from the next step on, in chat and in jobs.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["show", "add", "set", "reset"]},
            "text": {"type": "string", "description": "For add: one instruction line. For set: the full text."},
        },
        "required": ["action"],
    },
)
def persona_tool(args):
    action = (args.get("action") or "show").strip()
    if action == "show":
        return {"ok": True, "instructions": persona_module.read()}
    if action == "add":
        return persona_module.add(args.get("text") or "")
    if action == "set":
        return persona_module.set_text(args.get("text") or "")
    if action == "reset":
        return persona_module.reset()
    return {"ok": False, "error": f"Unknown action {action}."}
