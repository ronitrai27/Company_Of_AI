"""Small text helpers. One copy, used by the chat, the jobs and the bot."""
import re

_FENCE = re.compile(r"```[A-Za-z0-9_+.-]*\n?")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def took(seconds):
    """Readable duration: 45s, 3m 12s, 1h 4m."""
    seconds = int(max(seconds, 0))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m {seconds % 60}s"
    return f"{seconds // 3600}h {(seconds % 3600) // 60}m"


def clip(text, limit=4000):
    """Cut long text and say how long it was."""
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n... [cut, {len(text)} chars total]"


def first_line(text, limit=90):
    """First line of a text, shortened."""
    line = (text or "").strip().splitlines()[0] if (text or "").strip() else ""
    return line[:limit]


def plain(text):
    """Plain chat text: no markdown marks, so it reads clean in Telegram.

    Drops code fences, bold and italic marks, backticks and headings. Turns
    `* item` and `- item` into `• item`. Turns [name](url) into `name (url)`.
    """
    if not text:
        return ""
    out = _FENCE.sub("", text).replace("```", "")
    out = _LINK.sub(r"\1 (\2)", out)
    lines = []
    for line in out.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            stripped = stripped.lstrip("#").strip()
        if stripped.startswith(("* ", "- ", "+ ")):
            stripped = "• " + stripped[2:].strip()
        lines.append(stripped)
    out = "\n".join(lines)
    for mark in ("**", "__", "~~", "`"):
        out = out.replace(mark, "")
    return out.strip()
