"""The agent's own instructions: a persona file it may rewrite itself.

The owner can change how the agent talks and behaves just by saying so in chat.
The agent edits workspace/persona.md with the `persona` tool and the new text is
part of its system prompt on the very next step (both in work jobs and in chat).
"""
from firebull.paths import WS

FILE = WS / "persona.md"
MAX_CHARS = 4000


def read():
    try:
        return FILE.read_text(errors="replace").strip()
    except OSError:
        return ""


def _write(text):
    text = (text or "").strip()
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(text[:MAX_CHARS] + ("\n" if text else ""))
    return text[:MAX_CHARS]


def add(line):
    """Append one instruction line (skips a duplicate)."""
    line = " ".join(str(line or "").split())
    if not line:
        return {"ok": False, "error": "Give the instruction text."}
    lines = [row for row in read().splitlines() if row.strip()]
    if line not in lines:
        lines.append(line)
    _write("\n".join(lines))
    return {"ok": True, "lines": lines}


def set_text(text):
    """Replace the whole persona."""
    text = (text or "").strip()
    _write(text)
    return {"ok": True, "lines": [row for row in read().splitlines() if row.strip()]}


def reset():
    try:
        FILE.unlink()
    except OSError:
        pass
    return {"ok": True}


def block():
    """Prompt block for the system prompt, or '' when the owner never changed anything."""
    text = read()
    if not text:
        return ""
    return (
        "Your own instructions from the owner (the owner changed these; follow them over the defaults above "
        "when they conflict, and keep them up to date with the `persona` tool):\n" + text
    )
