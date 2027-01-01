"""Shell tool: run a command in the sandbox.

When this machine blocks user namespaces the command may fall back to the host
only as a different, unprivileged user, and only after the owner approves that
one command. If no other user can be used, the fallback is off and the tool
refuses instead of running with the agent's own rights."""

from firebull import sandbox
from firebull.paths import WS
from firebull.registry import register


def clip(text, limit=8000):
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [truncated, {len(text)} chars total]"


@register(
    "shell",
    "Run a bash command in the Linux sandbox. You are root there, so apt, pip and npm work. The workspace folder is /work. "
    "On a machine where the sandbox cannot start, a host command runs only as an unprivileged user and only after the owner approves that single command; if that is not possible the command is refused.",
    {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "Bash command to run."},
            "cwd": {"type": "string", "description": "Folder inside the sandbox. Default /work."},
            "timeout": {"type": "integer", "description": "Seconds, default 120, max 600."},
        },
        "required": ["command"],
    },
)
def shell(args):
    if not str(args.get("command") or "").strip():
        return {"ok": False, "error": "Give a command to run."}
    WS.mkdir(parents=True, exist_ok=True)
    timeout = min(int(args.get("timeout", 120)), 600)
    result = sandbox.run(args["command"], cwd=args.get("cwd"), timeout=timeout)
    if "stdout" in result:
        result["stdout"] = clip(result["stdout"])
        result["stderr"] = clip(result["stderr"])
    return result
