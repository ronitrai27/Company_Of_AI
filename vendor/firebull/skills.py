"""Skills: short how-to notes the agent writes for itself.

One markdown file per skill in workspace/skills/. The loop shows the index,
so the agent sees its own hard-won tricks on every run.
"""
import re

from firebull.paths import WS

DIR = WS / "skills"


def _slug(name):
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug or "skill"


def result_path(name):
    return DIR / f"{_slug(name)}.md"


def save(name, body):
    """Create or replace a skill: first line is the short description."""
    DIR.mkdir(parents=True, exist_ok=True)
    path = result_path(name)
    text = (body or "").strip()
    if not text.startswith("#"):
        text = f"# {name}\n\n{text}"
    path.write_text(text + "\n", encoding="utf-8")
    return path


def names():
    if not DIR.exists():
        return []
    return sorted(path.stem for path in DIR.glob("*.md"))


def read(name):
    for path in (result_path(name), DIR / f"{name}.md"):
        if path.exists():
            return path.read_text(errors="replace")
    return ""


def index(limit=12):
    """One line per skill: name and its first text line."""
    lines = []
    for name in names()[:limit]:
        body = [line.strip() for line in read(name).splitlines() if line.strip()]
        summary = body[1] if len(body) > 1 else ""
        lines.append(f"- {name}: {summary[:100]}")
    return "\n".join(lines)
