"""Haan / Nahi buttons for approvals. Each button works only for the question it was sent with."""
import json
import secrets

_pending = {}  # job id -> one-time code of the question now waiting


def send(notify, job_id, text):
    """Send the question with buttons. False when it could not be sent."""
    if not notify.live():
        return False
    code = secrets.token_hex(4)
    _pending[int(job_id)] = code
    markup = {"inline_keyboard": [[
        {"text": "Haan", "callback_data": f"ap:{job_id}:{code}:y"},
        {"text": "Nahi", "callback_data": f"ap:{job_id}:{code}:n"}]]}
    try:
        notify._client.call("sendMessage", {"chat_id": notify.chat_id(), "text": text[:3900],
                                            "reply_markup": json.dumps(markup)})
        return True
    except Exception as error:
        print(f"[approval] {error}", flush=True)
        return False


def close(job_id):
    """The question is over: its buttons stop working."""
    _pending.pop(int(job_id), None)


def press(bot, query, allowed, jobs):
    """Handle one button tap. Only the owner's chat and the current question count."""
    chat = str(((query.get("message") or {}).get("chat") or {}).get("id", ""))
    reply = "Ye button purana ho gaya."
    parts = str(query.get("data") or "").split(":")
    if allowed and chat == allowed and len(parts) == 4 and parts[0] == "ap" and parts[1].isdigit():
        job_id = int(parts[1])
        if _pending.get(job_id) == parts[2] and parts[3] in ("y", "n"):
            close(job_id)
            if jobs.note(job_id, "haan" if parts[3] == "y" else "nahi"):
                reply = "Haan bola" if parts[3] == "y" else "Mana kiya"
    try:
        bot.call("answerCallbackQuery", {"callback_query_id": query.get("id"), "text": reply})
    except Exception as error:
        print(f"[approval] {error}", flush=True)
