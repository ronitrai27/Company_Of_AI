"""Chat tools: the agent talks to the owner and sends files by itself."""
from pathlib import Path

from firebull import notify
from firebull.paths import WS
from firebull.registry import register

NO_CHAT = "No chat is connected. These tools work when the bot (scripts/tgbot.py) runs this agent."


def _path(value):
    target = Path(value or "")
    if not target.is_absolute():
        target = WS / target
    return target.resolve()


@register(
    "message",
    "Send a short chat message to the owner right now (Telegram). Use it for a quick update, a question or a finding. Keep it to a few lines.",
    {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "Message text."}},
        "required": ["text"],
    },
)
def message(args):
    if not notify.live():
        return {"ok": False, "error": NO_CHAT}
    text = (args.get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "Text is empty."}
    return {"ok": notify.send(text), "sent": text[:200]}


@register(
    "send_file",
    "Send a file or a screenshot from the sandbox to the owner chat (Telegram). Pictures go as a photo, other files as a document.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path, for example workspace/shots/shot.png"},
            "caption": {"type": "string", "description": "Short caption. Optional."},
            "as_document": {"type": "boolean", "description": "Force a document, even for a picture."},
        },
        "required": ["path"],
    },
)
def send_file(args):
    if not notify.live():
        return {"ok": False, "error": NO_CHAT}
    if not str(args.get("path") or "").strip():
        return {"ok": False, "error": "Give the file path to send."}
    path = _path(args["path"])
    if not path.is_file():
        return {"ok": False, "error": f"No such file: {path}"}
    if path.stat().st_size > 45_000_000:
        return {"ok": False, "error": "File is bigger than 45 MB. Telegram will not take it."}
    suffix = path.suffix.lower()
    if args.get("as_document"):
        sent = notify.document(str(path), args.get("caption", ""))
    elif suffix in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        sent = notify.photo(str(path), args.get("caption", ""))
    elif suffix in (".mp4", ".mov", ".webm", ".mkv"):
        sent = notify.video(str(path), args.get("caption", ""))
    else:
        sent = notify.document(str(path), args.get("caption", ""))
    return {"ok": sent, "path": str(path), "bytes": path.stat().st_size}
