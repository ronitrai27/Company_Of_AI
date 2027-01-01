"""Searchable skill library.

Skills are short how-to guides, one markdown file each (front matter + body).
The library is searched by words, and one skill is loaded into the run only
when it is needed, so the prompt stays small however many skills there are.

Layout: workspace/skills_lib/<slug>.md
    ---
    name: pdf
    description: Use this skill whenever the user wants to do anything with PDF files.
    tags: pdf, documents
    source: anthropics/skills
    ---
    # PDF Processing Guide
    ...

Sources can be added from any public GitHub repository that keeps
`SKILL.md` files (the Anthropic skill format).  A local skill saved with
`save()` never leaves the machine.
"""
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from firebull.paths import WS

DIR = WS / "skills_lib"
SEED = Path(__file__).resolve().parent / "skills_seed"
MAX_BODY = 60000

_cache = {"mtime": -1, "rows": []}


def _slug(name):
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return slug or "skill"


def _parse(text):
    """Split a SKILL.md into (meta dict, body)."""
    meta = {}
    body = text or ""
    if body.startswith("---"):
        parts = body.split("---", 2)
        if len(parts) >= 3:
            head, body = parts[1], parts[2]
            for line in head.splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta, body.strip()


def _render(name, description, body, tags="", source=""):
    return (
        "---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        f"tags: {tags}\n"
        f"source: {source}\n"
        "---\n\n"
        f"{body.strip()}\n"
    )


def add(name, description, body, tags="", source=""):
    """Add or replace one skill. Returns the path."""
    DIR.mkdir(parents=True, exist_ok=True)
    slug = _slug(name)
    path = DIR / f"{slug}.md"
    path.write_text(
        _render(name or slug, description or "", body or "", tags or "", source or ""),
        encoding="utf-8",
    )
    _cache["mtime"] = -1
    return path


def save(name, body):
    """Back-compat with the old skills.save: body's first line is the description."""
    lines = [line.strip() for line in (body or "").strip().splitlines() if line.strip()]
    description = lines[0].lstrip("#").strip() if lines else ""
    return add(name, description, body)


def _paths():
    """Every skill file: the owner's library first, then the seed guides shipped with the code."""
    found = {}
    for folder in (SEED, DIR):
        if folder.exists():
            for path in sorted(folder.glob("*.md")):
                found[path.stem] = path
    return found


def _clean_desc(desc, body):
    """YAML folded scalars ('>', '|-') and empty descriptions fall back to the body's first line."""
    text = (desc or "").strip()
    if text in (">", "|", ">-", "|-", ">+", "|+", ""):
        for line in (body or "").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and not line.startswith("```"):
                return line[:300]
        return ""
    return text


def _rows():
    """All skills as index rows, cached by directory mtime."""
    stamp = tuple(
        folder.stat().st_mtime if folder.exists() else 0 for folder in (SEED, DIR)
    )
    if _cache["mtime"] == stamp and _cache["rows"]:
        return _cache["rows"]
    rows = []
    for slug, path in _paths().items():
        try:
            text = path.read_text(errors="replace")[:4000]
        except OSError:
            continue
        meta, body = _parse(text)
        rows.append(
            {
                "name": meta.get("name") or slug,
                "slug": slug,
                "description": _clean_desc(meta.get("description", ""), body),
                "tags": meta.get("tags", ""),
                "source": meta.get("source", ""),
            }
        )
    _cache["mtime"] = stamp
    _cache["rows"] = rows
    return rows


def names():
    return [row["slug"] for row in _rows()]


def count():
    return len(_rows())


def search(query, limit=8):
    """Rank skills by word matches in name, description, tags and body."""
    words = [w for w in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(w) > 1]
    rows = _rows()
    if not words:
        return rows[:limit]
    scored = []
    for row in rows:
        name = (row["name"] + " " + row["slug"]).lower()
        desc = row["description"].lower()
        tags = row["tags"].lower()
        body = ""
        try:
            body = _paths().get(row["slug"], DIR / "nope.md").read_text(errors="replace")[:6000].lower()
        except OSError:
            pass
        score = 0
        for word in words:
            score += 5 if word in name else 0
            score += 3 if word in desc else 0
            score += 2 if word in tags else 0
            score += 1 if word in body else 0
        if score:
            scored.append((score, row))
    scored.sort(key=lambda pair: -pair[0])
    return [row for _, row in scored[:limit]]


def load(name):
    """Full text of one skill by slug or name."""
    slug = _slug(name)
    lookup = _paths()
    hits = [lookup[key] for key in (slug, name) if key in lookup]
    for candidate in hits + [DIR / f"{slug}.md", DIR / f"{name}.md"]:
        if candidate.exists():
            text = candidate.read_text(errors="replace")
            meta, body = _parse(text)
            return {"name": meta.get("name", slug), "description": _clean_desc(meta.get("description", ""), body), "body": body[:MAX_BODY]}
    for row in _rows():
        if row["name"].lower() == (name or "").lower():
            return load(row["slug"])
    return {}


def index(limit=12):
    rows = _rows()
    lines = []
    for row in rows[:limit]:
        lines.append(f"- {row['slug']}: {row['description'][:110]}")
    if len(rows) > limit:
        lines.append(f"... and {len(rows) - limit} more (search them with the `skills` tool, action 'search').")
    return "\n".join(lines)


# ---------------------------------------------------------------- sources


def _get_json(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "firebull-agent", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _get_text(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "firebull-agent"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def install_github(repo, limit=200, timeout=30, subdir=""):
    """Add every SKILL.md in a public GitHub repo (owner/name) to the library."""
    repo = (repo or "").strip().strip("/")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return {"ok": False, "error": "Give a repo as owner/name."}
    url = f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1"
    try:
        tree = _get_json(url, timeout=timeout)
    except Exception as exc:
        return {"ok": False, "error": f"Could not read {repo}: {exc}"}
    paths = [item["path"] for item in tree.get("tree", []) if item.get("type") == "blob" and item["path"].endswith("SKILL.md")]
    if subdir:
        paths = [p for p in paths if p.startswith(subdir.rstrip("/") + "/")]
    added = 0
    skipped = 0
    errors = []
    for path in paths[:limit]:
        try:
            text = _get_text(f"https://raw.githubusercontent.com/{repo}/HEAD/{urllib.parse.quote(path)}", timeout=timeout)
        except Exception as exc:
            errors.append(f"{path}: {exc}")
            continue
        meta, body = _parse(text)
        name = meta.get("name") or path.split("/")[-2]
        desc = meta.get("description", "")
        if not body:
            skipped += 1
            continue
        add(name, desc, body, tags=meta.get("tags", ""), source=repo)
        added += 1
    return {"ok": True, "repo": repo, "found": len(paths), "added": added, "skipped": skipped, "errors": errors[:3], "total": count()}