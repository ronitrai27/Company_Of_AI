"""Message router: one small hint, nothing more.

No fixed replies live here and no command menu. Every word the owner reads comes
from the chat model (agent/chat.py). This module only tells the model whether the
message looks like real work, so the model starts a job instead of just chatting.
"""
from dataclasses import dataclass

TASK_MARKERS = (
    "kro", "karo", "kar do", "kardo", "banao", "bana do", "khol", "kholo", "open", "check", "search",
    "dhundo", "do ", "de ", "bhej", "bhejo", "ss ", "screenshot", "send", "download", "install", "run",
    "likh", "fix", "code", "scrape", "fetch", "find", "test", "create", "make", "visit", "goto", "play",
    "apply", "book", "fill", "upload", "band karo", "chala", "chalao", "nikal", "lao", "dekh", "dekho",
    "video", "login", "log in", "record",
)

HINT_WORK = (
    "Note for you: this message looks like real work. If no job is already doing this, "
    "start it with the `jobs` tool. If one is, pass the new detail to it with 'note'."
)


@dataclass
class Reply:
    """The hint for the model. Words are not here on purpose."""

    hint: str = ""
    looks_like_work: bool = False


def _is_task(low, raw):
    """True when the message asks for work, not for talk.

    Length alone does not make work: a long voice transcript or a pasted paragraph
    is still talk unless it asks for an action.
    """
    return any(marker in low + " " for marker in TASK_MARKERS)


def handle(text, chat_id="", max_steps=0):
    """Return the hint for this message. Never starts work and never writes a reply."""
    raw = (text or "").strip()
    if not _is_task(raw.lower(), raw):
        return Reply()
    return Reply(hint=HINT_WORK, looks_like_work=True)
