"""Background jobs: the agent works while the chat stays free.

A small pool of worker threads runs jobs in parallel, so the agent is never
quiet. Each job keeps a meta file and a log file in workspace/jobs/. A
reporter callback sends live progress to the owner chat, so the user never
has to ask for status.
"""
import json
import os
import queue
import threading
import time
import traceback
from pathlib import Path

from firebull import memory
from firebull.llm import LLM
from firebull.loop import run

JOBS_DIR = Path(__file__).resolve().parent.parent / "workspace" / "jobs"
PROGRESS_GAP = 12      # seconds between two progress messages of one job
PHOTO_LIMIT = 8        # screenshots sent per job
VIDEO_LIMIT = 3        # videos sent per job
ACTIVE = ("queued", "running", "cancel")

_lock = threading.Lock()
_queue = queue.Queue()
_threads = []
_counter = 0
_reporter = None
_last_report = {}
_local = threading.local()
_inbox = {}
_waiting = {}          # job id -> when the job started waiting for the owner


def workers():
    return max(1, int(os.environ.get("AGENT_WORKERS") or 3))


def set_reporter(callback):
    """callback(event, job, line): event is start/log/image/done/cancelled/error."""
    global _reporter
    _reporter = callback


def _meta_path(job_id):
    return JOBS_DIR / f"{job_id}.json"


def _log_path(job_id):
    return JOBS_DIR / f"{job_id}.log"


def read(job_id):
    try:
        return json.loads(_meta_path(int(job_id)).read_text())
    except (OSError, ValueError, TypeError):
        return None


def _write(meta):
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    target = _meta_path(meta["id"])
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    os.replace(tmp, target)


def _next_id():
    """Next job number. Reads the disk every time, so the bot and the web UI
    (two processes on one workspace) never pick the same number."""
    global _counter
    ids = [int(p.stem) for p in JOBS_DIR.glob("*.json") if p.stem.isdigit()] if JOBS_DIR.exists() else []
    _counter = max(_counter, max(ids, default=0)) + 1
    return _counter


def start(task, chat_id="", max_steps=0):
    """Queue a job and return its meta record at once."""
    task = (task or "").strip()
    if not task:
        return None
    JOBS_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        job_id = _next_id()
        meta = {
            "id": job_id,
            "task": task,
            "chat_id": str(chat_id),
            "max_steps": max_steps,
            "status": "queued",
            "created": time.time(),
            "started": None,
            "ended": None,
            "result": "",
            "error": "",
        }
        _write(meta)
        _log_path(job_id).write_text("")
        _ensure_pool()
        _queue.put(job_id)
    return meta


def _ensure_pool():
    alive = [thread for thread in _threads if thread.is_alive()]
    for _ in range(workers() - len(alive)):
        thread = threading.Thread(target=_worker, name=f"job-worker-{len(_threads) + 1}", daemon=True)
        thread.start()
        _threads.append(thread)


def _worker():
    while True:
        job_id = _queue.get()
        try:
            _run_job(job_id)
        except Exception:
            traceback.print_exc()
        finally:
            _last_report.pop(job_id, None)
            _inbox.pop(job_id, None)
            _local.job_id = None
            _close_browser()


def current():
    """The job that runs in this thread, or None."""
    return getattr(_local, "job_id", None)


def _box(job_id):
    """Note box of one job: the owner can talk to a running job."""
    with _lock:
        box = _inbox.get(int(job_id))
        if box is None:
            box = {"notes": [], "cond": threading.Condition()}
            _inbox[int(job_id)] = box
        return box


def note(job_id, text):
    """Hand one owner message to a running job. False when that job is over."""
    meta = read(job_id)
    if meta is None or meta.get("status") not in ("queued", "running"):
        return False
    text = (text or "").strip()
    if not text:
        return False
    box = _box(meta["id"])
    with box["cond"]:
        box["notes"].append(text)
        box["cond"].notify_all()
    return True


def take_notes(job_id):
    """New owner messages since the last look. Never waits."""
    box = _box(job_id)
    with box["cond"]:
        notes, box["notes"] = box["notes"], []
    return notes


def wait_note(job_id, timeout=600):
    """Block until the owner answers. Empty list when the wait timed out."""
    box = _box(job_id)
    with box["cond"]:
        if not box["notes"]:
            _waiting[int(job_id)] = time.time()
            try:
                box["cond"].wait(timeout)
            finally:
                _waiting.pop(int(job_id), None)
        notes, box["notes"] = box["notes"], []
    return notes


def waiting():
    """Jobs that are blocked right now, waiting for the owner's answer in chat."""
    out = []
    for job_id, since in list(_waiting.items()):
        meta = read(job_id)
        if meta and meta.get("status") == "running":
            out.append({"id": job_id, "task": meta.get("task", ""), "since": int(time.time() - since)})
    return out


def _close_browser():
    """Free this thread's browser when the job is over."""
    try:
        from firebull.tools import browser

        browser.reset()
    except Exception:
        pass


def _report(event, job, line=""):
    callback = _reporter
    if callback is None:
        return
    try:
        callback(event, job, line)
    except Exception:
        traceback.print_exc()


def _progress(job, line):
    """Send a step line to the chat, but not more often than PROGRESS_GAP."""
    now = time.time()
    with _lock:
        if now - _last_report.get(job["id"], 0) < PROGRESS_GAP:
            return
        _last_report[job["id"]] = now
    _report("log", job, line)


def _cancelled(job_id):
    return (read(job_id) or {}).get("status") == "cancel"


def _state_path(job_id):
    return JOBS_DIR / f"job_{int(job_id)}.state.json"


def _run_job(job_id):
    meta = read(job_id)
    if meta is None:
        return
    if meta.get("status") == "cancel":
        _finish(meta, "cancelled")
        return

    meta.update(status="running", started=time.time())
    _write(meta)
    _local.job_id = meta["id"]
    _report("start", meta)
    photos = 0
    videos = 0

    with _log_path(job_id).open("a") as log_file:

        def log(line):
            log_file.write(line + "\n")
            log_file.flush()
            _progress(meta, line)

        def image(path):
            nonlocal photos
            if photos >= PHOTO_LIMIT:
                return
            photos += 1
            _report("image", meta, str(path))

        def video(path):
            nonlocal videos
            if videos >= VIDEO_LIMIT:
                return
            videos += 1
            _report("video", meta, str(path))

        try:
            answer = run(
                meta["task"],
                max_steps=meta.get("max_steps") or 0,
                llm=LLM(),
                log=log,
                stop=lambda: _cancelled(job_id),
                image_sink=image,
                video_sink=video,
                steer=lambda: take_notes(job_id),
                state_path=str(_state_path(job_id)),
            )
            fresh = read(job_id) or meta
            status = "cancelled" if fresh.get("status") == "cancel" else "done"
            _finish(fresh, status, result=answer or "")
        except Exception as error:
            traceback.print_exc()
            where = ""
            try:
                for frame in reversed(traceback.extract_tb(error.__traceback__)):
                    if "/agent/" in str(frame.filename).replace("\\", "/"):
                        where = f" ({Path(frame.filename).name}:{frame.lineno})"
                        break
            except Exception:
                where = ""
            _finish(read(job_id) or meta, "error", error=f"{type(error).__name__}: {error}{where}")


def _finish(meta, status, result="", error=""):
    meta.update(status=status, ended=time.time(), result=result, error=error)
    _write(meta)
    memory.note_job(meta)
    _report(status, meta)


def cancel(job_id):
    meta = read(job_id)
    if meta is None:
        return None
    if meta["status"] in ("queued", "running"):
        meta["status"] = "cancel"
        _write(meta)
    return meta


def recent(limit=10):
    """Newest jobs first."""
    if not JOBS_DIR.exists():
        return []
    metas = [read(path.stem) for path in JOBS_DIR.glob("*.json")]
    metas = [meta for meta in metas if meta]
    metas.sort(key=lambda meta: meta["id"], reverse=True)
    return metas[:limit]


def active():
    return [meta for meta in recent(50) if meta["status"] in ACTIVE]


def tail(job_id, lines=30):
    try:
        content = _log_path(int(job_id)).read_text(errors="replace").splitlines()
    except (OSError, ValueError):
        return ""
    return "\n".join(content[-lines:])


def recover(resume=False):
    """On start, close jobs left unfinished by a dead bot.

    Old work is never started again by itself (the owner's rule: only the newest
    message decides the work). Each unfinished job is marked as stopped and its
    saved state is dropped, so it can never wake up later.
    """
    resumed = 0
    for meta in recent(limit=200):
        if meta["status"] not in ACTIVE:
            continue
        state = _state_path(meta["id"])
        try:
            state.unlink(missing_ok=True)
        except Exception:
            pass
        if resume and meta.get("status") != "cancel":
            meta.update(status="queued", note="resumed after a restart")
            _write(meta)
            _ensure_pool()
            _queue.put(meta["id"])
            resumed += 1
        else:
            meta.update(status="error", ended=time.time(),
                        error="Bot restart hua, isliye ye adhoora kaam band kar diya. Naya message bhejo to naya kaam shuru hoga.")
            _write(meta)
    return resumed
