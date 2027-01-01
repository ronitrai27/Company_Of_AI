"""The company's shared memory: decisions and learnings that outlive one run.

Ported from our kun-zero repo's memory design (its memory guide and recall
tests): remember, recall by word overlap, forget, and never two copies of one
line. One JSON file, so the company runs without a server.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .board import BOARD_DIR

MEMORY_PATH = BOARD_DIR / "memory.json"
KINDS = ("decision", "learning", "fact")


def _path(path: Path | None) -> Path:
    return path or MEMORY_PATH


def _load(path: Path | None = None) -> list[dict]:
    file = _path(path)
    if not file.exists():
        return []
    try:
        rows = json.loads(file.read_text(encoding="utf-8"))
        return rows if isinstance(rows, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _save(rows: list[dict], path: Path | None = None) -> None:
    file = _path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(text).lower()))


def remember(kind: str, text: str, path: Path | None = None) -> dict | None:
    """Save one memory. A line already on file is skipped (returns None)."""
    text = " ".join(str(text).split())
    if not text:
        return None
    rows = _load(path)
    for row in rows:
        if row["text"].lower() == text.lower():
            return None
    entry = {"id": uuid.uuid4().hex[:10], "kind": kind if kind in KINDS else "fact",
             "text": text, "added": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")}
    rows.append(entry)
    _save(rows, path)
    return entry


def recall(query: str, limit: int = 3, path: Path | None = None) -> list[str]:
    """The memories that share the most words with the query, best first."""
    want = _tokens(query)
    scored = []
    for row in _load(path):
        score = len(want & _tokens(row["text"])) / max(1, len(want))
        if score:
            scored.append((score, row["added"], row["text"]))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [text for _, _, text in scored[:limit]]


def forget(entry_id: str, path: Path | None = None) -> bool:
    rows = _load(path)
    left = [row for row in rows if row["id"] != entry_id]
    if len(left) == len(rows):
        return False
    _save(left, path)
    return True


def all_entries(path: Path | None = None) -> list[dict]:
    return _load(path)
