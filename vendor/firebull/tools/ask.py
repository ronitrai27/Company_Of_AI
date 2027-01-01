"""Ask tool: the agent asks the owner a question in the chat and waits for it.

The answer arrives as a normal chat message. The bot hands it to the running job,
so the job continues with the real value instead of guessing.
"""
from pathlib import Path

from firebull import jobs, notify
from firebull.paths import WS
from firebull.registry import register


@register(
    "ask_owner",
    "Ask the owner one short question in the chat and wait for the answer. Use it when a real "
    "detail is missing, like which email to fill in a form, which file to use, which of two "
    "options to take, or an unsolved captcha. Give `image` to send a picture (a captcha screenshot, a form) "
    "with the question. The owner's answer comes back as the tool result, then you continue.",
    {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "One clear question, plain text."},
            "image": {"type": "string", "description": "Optional picture path to send with the question, like the image_path from solve_captcha."},
            "seconds": {"type": "integer", "description": "How long to wait for the answer. Default 300."},
        },
        "required": ["question"],
    },
)
def ask_owner(args):
    job_id = jobs.current()
    if job_id is None:
        return {"ok": False, "error": "No running job to ask for."}
    question = (args.get("question") or "").strip()
    if not question:
        return {"ok": False, "error": "Question is empty."}
    jobs.take_notes(job_id)
    sent = False
    image = (args.get("image") or "").strip()
    if image:
        target = Path(image)
        if not target.is_absolute():
            target = WS / target
        if target.is_file():
            sent = notify.photo(str(target), question)
    if not sent:
        sent = notify.send(question)
    if not sent:
        return {"ok": False, "error": "The chat is not connected."}
    notes = jobs.wait_note(job_id, timeout=max(30, int(args.get("seconds") or 300)))
    if not notes:
        return {"ok": False, "error": "The owner did not answer in time. Continue the best way you can."}
    return {"ok": True, "answer": " ".join(notes)}
