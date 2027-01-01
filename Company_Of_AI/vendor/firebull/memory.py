"""Long-term memory: owner facts, preferences and task cards.

Kept as JSON lines (easy to read and edit) plus a SQLite FTS index for fast
search. The model reads a short summary on every run and can save facts with
the `remember` tool. Nothing here needs a model call, so it stays fast.

Facts carry an importance score (1-5) and a tag. `recall` ranks matches by
full-text relevance, importance and freshness, so the agent remembers the
things that matter rather than just the last 15 lines.
"""
import json
import math
import sqlite3
import time

from firebull.paths import WS

DIR = WS / "memory"
FACTS = DIR / "facts.jsonl"
CARDS = DIR / "cards.jsonl"
DB = DIR / "memory.db"

SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(text, tag, content='');
CREATE TABLE IF NOT EXISTS facts_meta (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT UNIQUE, tag TEXT, importance INTEGER, at REAL);
CREATE TABLE IF NOT EXISTS cards (id TEXT, task TEXT, status TEXT, result TEXT, at REAL);
"""


def _append(path, row):
    DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def _rows(path, limit=None):
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows[-limit:] if limit else rows


def _db():
    DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def _init():
    conn = _db()
    conn.executescript(SCHEMA)
    count = conn.execute("SELECT COUNT(*) FROM facts_meta").fetchone()[0]
    if count == 0 and FACTS.exists():
        for row in _rows(FACTS):
            _index(conn, row.get("text", ""), row.get("tag", "note"), int(row.get("importance", 3)), float(row.get("at", time.time())))
    conn.commit()
    conn.close()


def _index(conn, text, tag, importance, at):
    try:
        conn.execute("INSERT OR IGNORE INTO facts_meta(text, tag, importance, at) VALUES (?,?,?,?)", (text, tag, importance, at))
        row_id = conn.execute("SELECT id FROM facts_meta WHERE text=?", (text,)).fetchone()
        conn.execute("DELETE FROM facts_fts WHERE rowid=?", (row_id["id"],))
        conn.execute("INSERT INTO facts_fts(rowid, text, tag) VALUES (?,?,?)", (row_id["id"], text, tag))
        conn.execute("UPDATE facts_meta SET importance=?, at=? WHERE id=?", (importance, at, row_id["id"]))
    except sqlite3.Error:
        pass


def remember(text, tag="note", importance=3):
    """Save one fact. The same text is not saved twice."""
    text = (text or "").strip()
    if not text:
        return None
    for row in _rows(FACTS):
        if row.get("text") == text:
            return row
    row = {"text": text, "tag": tag, "importance": int(importance), "at": time.time()}
    _append(FACTS, row)
    try:
        _init()
        conn = _db()
        _index(conn, text, tag, int(importance), row["at"])
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass
    return row


def forget(text):
    """Remove one fact by exact text (or a piece of it)."""
    text = (text or "").strip()
    rows = _rows(FACTS)
    kept = [row for row in rows if text.lower() not in row.get("text", "").lower()]
    if len(kept) == len(rows):
        return {"ok": False, "error": "No matching fact."}
    DIR.mkdir(parents=True, exist_ok=True)
    FACTS.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in kept) + ("\n" if kept else ""))
    try:
        conn = _db()
        conn.execute("DELETE FROM facts_meta WHERE text LIKE ?", (f"%{text}%",))
        conn.execute("DELETE FROM facts_fts WHERE text LIKE ?", (f"%{text}%",))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass
    return {"ok": True, "removed": len(rows) - len(kept)}


def facts(limit=25):
    """Most important and most recent facts for the prompt."""
    rows = _rows(FACTS)
    rows.sort(key=lambda r: (-(r.get("importance", 3)), -r.get("at", 0)))
    return [row["text"] for row in rows[:limit] if row.get("text")]


def search(query, limit=10):
    """Ranked recall: full-text first, then a plain substring fallback."""
    needle = (query or "").strip()
    if not needle:
        return facts(limit)
    try:
        _init()
        conn = _db()
        rows = conn.execute(
            "SELECT m.text, m.tag, m.importance, m.at, bm25(facts_fts) AS score FROM facts_fts "
            "JOIN facts_meta m ON m.id = facts_fts.rowid WHERE facts_fts MATCH ? ORDER BY score LIMIT 40",
            (needle,),
        ).fetchall()
        conn.close()
        if rows:
            now = time.time()
            ranked = sorted(
                rows,
                key=lambda r: r["score"] - 0.6 * r["importance"] - 0.3 * math.exp(-max(0, now - r["at"]) / (14 * 86400)),
            )
            return [r["text"] for r in ranked[:limit]]
    except sqlite3.Error:
        pass
    words = needle.lower().split()
    rows = _rows(FACTS)
    hits = [row for row in rows if any(word in row.get("text", "").lower() for word in words)]
    hits.sort(key=lambda r: (-(r.get("importance", 3)), -r.get("at", 0)))
    return [row["text"] for row in hits[:limit]]


def stats():
    rows = _rows(FACTS)
    tags = {}
    for row in rows:
        tags[row.get("tag", "note")] = tags.get(row.get("tag", "note"), 0) + 1
    return {"facts": len(rows), "cards": len(_rows(CARDS)), "tags": tags, "db": str(DB)}


def note_job(meta):
    """Task card: what was asked and how it ended. Cheap, no model call."""
    row = {
        "id": meta.get("id"),
        "task": (meta.get("task") or "")[:400],
        "status": meta.get("status"),
        "result": (meta.get("result") or meta.get("error") or "")[:400],
        "at": time.time(),
    }
    _append(CARDS, row)
    try:
        _init()
        conn = _db()
        conn.execute("INSERT INTO cards(id, task, status, result, at) VALUES (?,?,?,?,?)",
                     (row["id"], row["task"], row["status"], row["result"], row["at"]))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass


def cards(limit=8):
    return _rows(CARDS, limit)
