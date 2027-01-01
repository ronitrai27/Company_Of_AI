"""Multi-tasking tools: the agent splits work into parallel background jobs."""
from firebull import jobs
from firebull.registry import register
from firebull.text import first_line, took


@register(
    "delegate",
    "Start one or more independent tasks as parallel background jobs, and keep working on your own part. Each job is its own agent with its own browser. Use it when a task has parts that do not depend on each other.",
    {
        "type": "object",
        "properties": {
            "tasks": {
                "type": "array",
                "items": {"type": "string"},
                "description": "One clear task per item. Each one must be doable without the others.",
            }
        },
        "required": ["tasks"],
    },
)
def delegate(args):
    tasks = [task for task in (args.get("tasks") or []) if str(task).strip()]
    if not tasks:
        return {"ok": False, "error": "Give at least one task."}
    started = []
    for task in tasks[:5]:
        meta = jobs.start(str(task))
        if meta:
            started.append({"id": meta["id"], "task": first_line(task, 80)})
    return {
        "ok": bool(started),
        "started": started,
        "workers": jobs.workers(),
        "note": "These jobs run in parallel and send their own results to the chat. Do not wait for them.",
    }


@register(
    "job_status",
    "See the background jobs of this agent: status, duration and result. Use job_id for one job, or leave it out for the recent ones.",
    {
        "type": "object",
        "properties": {"job_id": {"type": "integer", "description": "Optional job number."}},
    },
)
def job_status(args):
    job_id = args.get("job_id")
    rows = [jobs.read(job_id)] if job_id else jobs.recent(10)
    rows = [row for row in rows if row]
    if not rows:
        return {"ok": True, "jobs": [], "note": "No job with that number."}
    return {
        "ok": True,
        "jobs": [
            {
                "id": row["id"],
                "status": row["status"],
                "task": first_line(row["task"], 80),
                "took": took((row.get("ended") or row.get("created") or 0) - (row.get("started") or row.get("created") or 0)),
                "result": (row.get("result") or row.get("error") or "")[:800],
            }
            for row in rows
        ],
    }
