"""Approval tool: ask the owner before a big action (post, upload, delete, pay, send)."""
from firebull import consent, jobs, notify
from firebull.registry import register


@register(
    "approve",
    "Ask the owner to approve a big action before you do it: posting or uploading to their account, sending a "
    "message or email as them, deleting anything, changing a connected account, or paying. Give `what` as one "
    "plain sentence. It returns ok=true only when the owner says yes. Use it once per action, not for small steps.",
    {
        "type": "object",
        "properties": {
            "what": {"type": "string", "description": "One plain sentence: what you are about to do."},
            "seconds": {"type": "integer", "description": "How long to wait. Default 300."},
        },
        "required": ["what"],
    },
)
def approve(args):
    what = (args.get("what") or "").strip()
    if not what:
        return {"ok": False, "error": "Say what needs approval."}
    job_id = jobs.current()
    if job_id is None:
        return {"ok": False, "error": "No running job to ask for approval."}
    if not notify.live():
        return {"ok": False, "error": "No chat is connected, so the owner cannot approve. Do not do this action."}
    jobs.take_notes(job_id)
    if not notify.send("Approval chahiye: " + what + "\nHaan ya na, bolo."):
        return {"ok": False, "error": "Could not reach the owner."}
    notes = jobs.wait_note(job_id, timeout=max(30, int(args.get("seconds") or 300)))
    if not notes:
        return {"ok": False, "error": "No answer from the owner in time. Do not do the action."}
    answer = " ".join(notes).strip().lower()
    verdict = consent.parse(answer)
    if verdict is True:
        return {"ok": True, "answer": answer, "approved": True}
    if verdict is False:
        return {"ok": False, "answer": answer, "error": "The owner said no. Do not do it."}
    return {"ok": False, "answer": answer, "error": "The answer was not a clear yes. Do not do it."}
