"""Automations: run a task on a schedule (every N minutes, or daily at a time).

Stored in workspace/automations.json:

    [{"id": "a1", "name": "morning brief", "task": "check my email and summarise",
      "every_minutes": 60, "at": "08:30", "enabled": true, "last": 0}]

The runner is a small background loop started by `run_forever()` (used by the
chat/telegram entry point) or one-shot by `tick()`. Each due automation starts
a normal job through the jobs tool, so it has all tools and its own browser.
"""
import json
import threading
import time
import uuid
from datetime import datetime

from firebull.paths import WS

STORE = WS / "automations.json"
_lock = threading.Lock()


def _load():
    if not STORE.exists():
        return []
    try:
        rows = json.loads(STORE.read_text())
        return rows if isinstance(rows, list) else []
    except ValueError:
        return []


def _save(rows):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(rows, indent=1, ensure_ascii=False))


def add(name, task, every_minutes=0, at="", enabled=True):
    if not task:
        return {"ok": False, "error": "Give the task to run."}
    rows = _load()
    row = {
        "id": uuid.uuid4().hex[:8],
        "name": name or task[:40],
        "task": task,
        "every_minutes": int(every_minutes or 0),
        "at": at or "",
        "enabled": bool(enabled),
        "last": 0,
    }
    rows.append(row)
    _save(rows)
    return {"ok": True, "automation": row, "total": len(rows)}


def remove(key):
    rows = _load()
    kept = [row for row in rows if row["id"] != key and row["name"].lower() != str(key).lower()]
    if len(kept) == len(rows):
        return {"ok": False, "error": f"No automation {key}."}
    _save(kept)
    return {"ok": True, "removed": len(rows) - len(kept)}


def toggle(key, enabled):
    rows = _load()
    hit = False
    for row in rows:
        if row["id"] == key or row["name"].lower() == str(key).lower():
            row["enabled"] = bool(enabled)
            hit = True
    _save(rows)
    return {"ok": hit, "enabled": enabled}


def listing():
    return _load()


def _due(row, now):
    if not row.get("enabled"):
        return False
    last = float(row.get("last") or 0)
    every = int(row.get("every_minutes") or 0)
    if every and now - last >= every * 60:
        return True
    at = (row.get("at") or "").strip()
    if at and len(at) == 5 and at[2] == ":":
        today = datetime.now().strftime("%H:%M")
        if today == at and now - last > 300:
            return True
    return False


def tick(starter=None):
    """Run every automation that is due. `starter(task, name)` starts the job."""
    if starter is None:
        starter = _default_starter
    rows = _load()
    now = time.time()
    fired = []
    changed = False
    for row in rows:
        if _due(row, now):
            try:
                starter(row["task"], row.get("name") or row["id"])
                fired.append(row["name"])
            except Exception as error:
                fired.append(f"{row['name']} (error: {str(error)[:120]})")
            row["last"] = now
            changed = True
    if changed:
        _save(rows)
    return fired


def _default_starter(task, name):
    """Start a job through the jobs tool."""
    from firebull import registry

    registry.load_tools()
    registry.call("jobs", {"action": "start", "task": task})


def run_forever(interval=60):
    """Background loop. Runs one tick every `interval` seconds."""
    while True:
        try:
            tick()
        except Exception:
            pass
        time.sleep(interval)


def start_background():
    thread = threading.Thread(target=run_forever, daemon=True)
    thread.start()
    return thread
