"""Pinned working notes: the agent's own short-term memory for a long task.

The transcript gets trimmed on long jobs so the model stays inside its context
window. These notes never get trimmed: they are put back into the system prompt
on every step, so the agent keeps its plan, decisions and open points.

Notes live per job (job_<id>.txt) or globally (global.txt) and are plain lines.
"""
import threading

from firebull.paths import WS

DIR = WS / "notes"
_lock = threading.Lock()

MAX_CHARS = 6000
MAX_LINES = 60


def _path(job_id=None):
    if job_id is None:
        return DIR / "global.txt"
    return DIR / f"job_{int(job_id)}.txt"


def _read(path):
    if not path.exists():
        return []
    return [line for line in path.read_text(errors="replace").splitlines() if line.strip()]


def _write(path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = lines[-MAX_LINES:]
    while len("\n".join(lines)) > MAX_CHARS and len(lines) > 1:
        lines = lines[1:]
    path.write_text("\n".join(lines) + ("\n" if lines else ""))


def add(text, job_id=None):
    """Append one note line. Returns the lines kept."""
    text = " ".join(str(text or "").split())
    if not text:
        return []
    path = _path(job_id)
    with _lock:
        lines = _read(path)
        if text not in lines:
            lines.append(text)
        _write(path, lines)
        return lines


def notes(job_id=None):
    return _read(_path(job_id))


def set_notes(lines, job_id=None):
    clean = [" ".join(str(line).split()) for line in (lines or []) if str(line).strip()]
    path = _path(job_id)
    with _lock:
        _write(path, clean)
    return clean


def clear(job_id=None):
    path = _path(job_id)
    try:
        path.unlink()
    except OSError:
        pass
    return True


def prompt_block(job_id=None):
    """The block the loop adds to the system prompt, or '' when there is nothing."""
    lines = notes(job_id) + [line for line in notes(None) if line not in notes(job_id)]
    if not lines:
        return ""
    return (
        "Your own pinned notes for this work (you wrote them, they survive context trimming; "
        "update them with `note` tool):\n" + "\n".join(f"- {line}" for line in lines[-MAX_LINES:])
    )
