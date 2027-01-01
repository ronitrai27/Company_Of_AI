"""Scheduled company runs: a small cron file of goals and a daemon that fires them.

Ported from our kunomax repo's cron jobs idea: one file, five-field cron
expressions, each job marked with when it last ran. `python -m company schedule`
manages the file, `python -m company daemon` runs the goals at their times.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from .board import BOARD_DIR

SCHEDULE_PATH = BOARD_DIR / "schedule.json"


def _path(path: Path | None) -> Path:
    return path or SCHEDULE_PATH


def _expand(field: str, low: int, high: int) -> set[int]:
    """One cron field: *, a number, a list, a range, or any of those with a /step."""
    out: set[int] = set()
    for part in field.strip().split(","):
        part = part.strip()
        step = 1
        if "/" in part:
            part, step_text = part.split("/", 1)
            step = max(1, int(step_text))
        if part == "*":
            start, end = low, high
        elif "-" in part:
            start_text, end_text = part.split("-", 1)
            start, end = int(start_text), int(end_text)
        else:
            start = end = int(part)
        out.update(range(start, end + 1, step))
    return out


def parse_cron(expr: str) -> dict:
    """A five-field cron expression into five sets. Day of week: 0 and 7 are Sunday."""
    fields = expr.split()
    if len(fields) != 5:
        raise ValueError("cron needs five fields: minute hour day month weekday")
    minute = _expand(fields[0], 0, 59)
    hour = _expand(fields[1], 0, 23)
    dom = _expand(fields[2], 1, 31)
    month = _expand(fields[3], 1, 12)
    dow = _expand(fields[4], 0, 7)
    dow = {0 if day == 7 else day for day in dow}
    return {"min": minute, "hour": hour, "dom": dom, "mon": month, "dow": dow}


def matches(expr: str, moment: datetime) -> bool:
    cron = parse_cron(expr)
    return (moment.minute in cron["min"] and moment.hour in cron["hour"]
            and moment.day in cron["dom"] and moment.month in cron["mon"]
            and moment.weekday() in cron["dow"])
    # datetime.weekday(): Monday is 0; cron's 0 is Sunday, so Sunday maps to 6.


def next_fire(expr: str, after: datetime) -> datetime | None:
    """The first minute after `after` this cron fires (within one year)."""
    moment = after.replace(second=0, microsecond=0) + timedelta(minutes=1)
    for _ in range(366 * 24 * 60):
        if matches(expr, moment):
            return moment
        moment += timedelta(minutes=1)
    return None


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


def add(cron: str, goal: str, path: Path | None = None) -> dict:
    parse_cron(cron)  # raises on a bad expression
    job = {"id": uuid.uuid4().hex[:8], "cron": cron, "goal": goal.strip(),
           "added": datetime.now().astimezone().isoformat(timespec="seconds"), "last_run": ""}
    rows = _load(path)
    rows.append(job)
    _save(rows, path)
    return job


def remove(job_id: str, path: Path | None = None) -> bool:
    rows = _load(path)
    left = [row for row in rows if row["id"] != job_id]
    if len(left) == len(rows):
        return False
    _save(left, path)
    return True


def jobs(path: Path | None = None) -> list[dict]:
    return _load(path)


def mark_run(job_id: str, when: str, path: Path | None = None) -> None:
    rows = _load(path)
    for row in rows:
        if row["id"] == job_id:
            row["last_run"] = when
    _save(rows, path)


def run_daemon(poll_seconds: int = 20) -> None:
    """Fires every job's goal when its cron time comes. Runs until stopped."""
    from .runner import run_company

    print(f"company daemon up, checking every {poll_seconds}s. Ctrl+C stops it.")
    while True:
        now = datetime.now()
        key = now.strftime("%Y-%m-%d %H:%M")
        for job in jobs():
            try:
                if matches(job["cron"], now) and job.get("last_run") != key:
                    mark_run(job["id"], key)
                    print(f"[schedule] {job['id']} firing: {job['goal']}")
                    run_company(job["goal"])
            except KeyboardInterrupt:
                raise
            except Exception as error:
                print(f"[schedule] job {job['id']} failed: {error}")
        time.sleep(poll_seconds)
