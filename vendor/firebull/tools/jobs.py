"""Job tool: the chat sees real work and can stop it.

The chat model uses this tool to answer questions about jobs and to stop one.
It reads real state, so the chat never invents a status.
"""
from firebull import jobs
from firebull.registry import register


def _row(meta, full=False):
    row = {
        "id": meta["id"],
        "status": meta["status"],
        "task": meta["task"][:200],
        "seconds": int((meta.get("ended") or 0) - meta["started"]) if meta.get("started") else 0,
    }
    if full:
        row["result"] = (meta.get("result") or "")[:2500]
        row["error"] = (meta.get("error") or "")[:500]
    return row


@register(
    "jobs",
    "Look at the background jobs that do the real work. action 'list' shows the newest jobs with their real status. "
    "action 'read' shows one job and its result. action 'log' shows the last steps of one job. "
    "action 'stop' cancels a running job. action 'start' starts a new job for the owner's request. "
    "action 'note' passes a new owner message to a running job, so it continues the same work with the new detail. "
    "Always read real state before you tell the owner what a job is doing.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "read", "log", "stop", "start", "note"]},
            "id": {"type": "integer", "description": "Job number, for read, log, stop and note."},
            "task": {"type": "string", "description": "What to do, for start."},
            "text": {"type": "string", "description": "The owner's new message, for note."},
        },
        "required": ["action"],
    },
)
def jobs_tool(args):
    action = (args.get("action") or "list").strip()
    job_id = args.get("id")

    if action == "list":
        # Only running work, so old finished jobs never come back into the chat.
        rows = [_row(meta) for meta in jobs.active()]
        out = {"ok": True, "count": len(rows), "jobs": rows, "note": "Only running jobs are listed."}
        waiting = jobs.waiting()
        if waiting:
            out["waiting_for_owner"] = waiting
        return out

    if action == "start":
        task = (args.get("task") or "").strip()
        if not task:
            return {"ok": False, "error": "Task is empty."}
        meta = jobs.start(task)
        return {"ok": bool(meta), "job": _row(meta) if meta else None}

    if action == "note":
        if job_id is None:
            # A job that is waiting for the owner's answer comes first.
            waiting = jobs.waiting()
            if waiting:
                job_id = waiting[0]["id"]
        rows = jobs.active() if job_id is None else [jobs.read(job_id)]
        rows = [row for row in rows if row]
        if not rows:
            return {"ok": False, "error": "No running job takes a note. Start one with action 'start'."}
        target = rows[0]
        sent = jobs.note(target["id"], args.get("text") or "")
        return {"ok": sent, "job": _row(target)}

    if job_id is None:
        rows = jobs.recent(1)
        job_id = rows[0]["id"] if rows else None
    if job_id is None:
        return {"ok": False, "error": "There is no job yet."}

    meta = jobs.read(job_id)
    if meta is None:
        return {"ok": False, "error": f"No job #{job_id}."}

    if action == "read":
        return {"ok": True, "job": _row(meta, full=True)}
    if action == "log":
        return {"ok": True, "id": meta["id"], "log": jobs.tail(meta["id"], 20)}
    if action == "stop":
        fresh = jobs.cancel(meta["id"]) or meta
        return {"ok": True, "job": _row(fresh)}
    return {"ok": False, "error": f"Unknown action: {action}"}
