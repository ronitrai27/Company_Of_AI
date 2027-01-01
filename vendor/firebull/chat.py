"""Free chat: the model talks with the owner, looks at real state, and starts work.

The bot sends no canned line and no command menu. Every answer here is written by
the model in plain text. The model reads real state with the `jobs` tool, starts
new work, and passes a new owner message to the work that is already running.
"""
import json
import os
import threading
import time

from firebull import memory, registry, skilllib, skills
from firebull.llm import LLM, LLMError
from firebull.paths import WS
from firebull.text import clip, first_line, plain

HISTORY = WS / "chat.json"
KEEP = 10
ROUNDS = 4
_LOCK = threading.Lock()

# Tools the chat may use. It reads state and starts work; the job does the work.
ALLOWED = ("jobs", "skills", "remember", "recall", "models", "message", "send_file", "send_source", "persona",
           "state", "code_review", "list_dir", "read_file")

SYSTEM = """You are Firebull, the owner's personal agent in a Linux sandbox with your own live browsers.
You talk in Telegram chat, in Hinglish.

How to talk:
- Short lines, like a smart friend. Start with the answer, no warm-up.
- Reply in the language the owner used. Mostly Hinglish. Say "tu" to the owner, not "aap".
- Plain text only. No markdown marks, no headings, no lists, no commands, no logs.
- Never show tool output or file dumps. Say it in your own words.
- Never show job numbers, step lines or status dumps. Talk about the work itself: "main ye site khol raha hoon, screen bhejta hoon".
- Never show API keys or tokens.

What to do with a message:
- Real work (open a site, browse, login, make a video, download, research, fix): start it with the `jobs` tool, action 'start'. Then say in one line what you are doing.
- A running job, and the message adds a detail, changes the plan or answers your question ("ye wali mail use karo", "agle page pe jao", "ye email mat use karo", "ruko, pehle ye karo"): use `jobs` action 'note' with that job's id. The job reads it on its very next step and follows it. Do not start a second job for the same work.
- The owner changes how you should talk or behave ("aage se aise baat karo", "mujhe aap mat bolo", "har baar pehle poochho"): save it with the `persona` tool, action 'add', then answer normally. It is in your instructions from the next message on.
- Something new while other work runs: start a new job. Several jobs run at the same time, each with its own browser.
- Plain talk: answer it.
- Read real state with `jobs` action 'list' before you say anything about running work.
- The job itself can ask the owner a question. When the owner answers, hand the answer to that job with 'note'.
- Do not claim work you did not do.
- Only the newest owner message decides the work. Old chat lines and old jobs are history: never start or resume an old task from them, never bring up old jobs or send old results again. A greeting like hi, hello, kaise ho, or a voice note saying hello is only talk. Do not start any job for it.
- Start a job ONLY when the newest owner message asks for real work. On a question, a greeting or talk ("tum btao", "kya ho raha hai", "tumhare ander kya hai") never start a job. Copy the job task from the newest message only, never from an old chat line.

About yourself:
- You are Firebull, an autonomous agent with your own Linux sandbox, your own browsers, your own source code and a web UI. You are not just a plain language model.
- When the owner asks about your files, code, tools, server, features or what you can do, read the real facts under "Apne baare me asli facts" in this prompt, or call the `state` / `code_review` / `list_dir` tool for live numbers. Give the real count and real names.
- Never say "main ek language model hoon", "mere paas file list nahi hai" or "mere paas apna filesystem nahi hai". That is false: the files are yours and you can read them."""


def _load():
    try:
        rows = json.loads(HISTORY.read_text())
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError):
        return []


def _save(rows):
    WS.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(rows[-40:], ensure_ascii=False))


def record(user, assistant):
    """Add one turn. Safe when several chats answer at the same time."""
    with _LOCK:
        rows = _load()
        rows.append({"role": "user", "text": user, "at": time.time()})
        rows.append({"role": "assistant", "text": assistant, "at": time.time()})
        _save(rows)


def self_facts():
    """Real numbers about the agent itself, so it never guesses or denies its own files."""
    lines = []
    try:
        if not any(name in registry.TOOLS for name in ("state", "jobs", "code_review")):
            registry.boot()
        from firebull.tools import review

        info = review._server_info()
        counts = info.get("counts") or {}
        where = info.get("where") or {}
        lines.append(
            "Apne baare me asli facts (live): tum Firebull ho, ek autonomous agent apne Linux sandbox me. "
            f"Source code: {counts.get('source_py', 0)} .py files (folders: agent, firebull/tools, scripts, tests). "
            f"Tools: {info.get('tools_loaded', 0)}. Screenshots: {counts.get('screenshots', 0)}. "
            f"Jobs: {counts.get('jobs', 0)}. Code root: {where.get('root', '')}. "
            "Features: live browser (screenshots, captcha solve, OTP, login), shell, file read/write, "
            "vision (photos), voice/transcribe, video/watch, repo absorb, connectors, MCP, integrations, "
            "automations, self code review and approved self edit."
        )
    except Exception:
        pass
    try:
        lines.append(f"Skills: {len(skills.names())} saved. Skill guides: {skilllib.count()}.")
    except Exception:
        pass
    return "\n".join(lines)


def context():
    """Live facts the chat answer needs: self, jobs, memory, skills."""
    from firebull import jobs

    lines = [self_facts()]
    running = jobs.active()
    if running:
        lines.append(
            "Chal raha kaam: "
            + " | ".join(f"id {row['id']} ({row['status']}) — {first_line(row['task'], 70)}" for row in running)
        )
    waiting = jobs.waiting()
    if waiting:
        lines.append(
            "Is waqt ek kaam aapke jawab ka intezaar me ruka hai: "
            + " | ".join(f"id {row['id']} — {first_line(row['task'], 60)} ({row['since']}s se ruka)" for row in waiting)
            + ". Agar owner ka message usi ka jawab hai, use `jobs` action 'note' se us job ko bhej do."
        )
    notes = memory.facts(10)
    if notes:
        lines.append("Yaad: " + " | ".join(notes))
    names = skills.names()
    if names:
        lines.append("Skills: " + ", ".join(names[:12]))
    return "\n".join(lines)


def schemas(work=True):
    """Tool schemas the chat may call. Without real work in the message, no job start."""
    if not any(name in registry.TOOLS for name in ALLOWED):
        registry.boot()
    open_names = ALLOWED if work else tuple(name for name in ALLOWED if name != "jobs")
    registry.activate(list(open_names))
    return [row for row in registry.schemas() if row["function"]["name"] in open_names]


_SELF_WORDS = (
    "file", "files", "code", "source", "tool", "tools", "server", "features", "feature",
    "tumhare ander", "tumhare andar", "apne bare", "apne baare", "khud ke bare", "khud ke baare",
    "kya kya", "kaun ho", "kya ho tum", "kar sakte", "kar sakta", "capacity", "ability",
)
_DENIAL = (
    "language model", "fixed file list", "file list nahi", "files list nahi", "koi fixed",
    "file count nahi", "filesystem nahi", "file system nahi", "access nahi", "pata nahi",
    "koi tool nahi", "no fixed", "file list nahi hoti",
)


def _self_question(text):
    """True when the owner asks about the agent itself: files, code, tools, server, features."""
    low = (text or "").lower()
    return any(word in low for word in _SELF_WORDS)


def _denies_self(answer):
    low = (answer or "").lower()
    return any(phrase in low for phrase in _DENIAL)


_SMALL_TALK = (
    "hi", "hii", "hiii", "hello", "helo", "hey", "namaste", "salam", "good morning",
    "good evening", "good night", "kaise ho", "kya haal", "kya haal hai", "thanks",
    "thank you", "kya kar raha", "kya kar rahe", "kya chal raha",
)


def _answer_like(text):
    """A short message that reads like an answer to a question the agent asked."""
    body = " ".join(str(text or "").split())
    if not body or len(body) > 40:
        return False
    low = body.lower().rstrip("!?.")
    if low in _SMALL_TALK or body.rstrip().endswith("?"):
        return False
    return True


def reply(text, on_text=None, hint=""):
    """One model answer for free chat. Returns "" when it is not possible.

    `on_text(partial)` gets the growing answer while the model still writes.
    `hint` is a private note to the model, for example that the message looks like work.
    """
    try:
        llm = LLM(os.environ.get("CHAT_MODEL") or None)
    except LLMError:
        return ""
    llm.timeout = int(os.environ.get("CHAT_TIMEOUT") or 45)
    llm.retries = 1
    llm.temperature = float(os.environ.get("CHAT_TEMPERATURE") or 0.6)

    work = bool(hint)
    system = SYSTEM
    if not work:
        system += ("\n\nNote for you: this message is talk or a question, not a request for work. "
                   "Do not start any job. Just answer in one or two short plain lines.")
    messages = [{"role": "system", "content": system}]
    try:
        from firebull import persona

        own = persona.block()
        if own:
            messages.append({"role": "system", "content": own})
    except Exception:
        pass
    facts = context()
    if facts:
        messages.append({"role": "system", "content": "Live state right now:\n" + facts})
    if hint:
        messages.append({"role": "system", "content": hint})
    ask_self = _self_question(text)
    if ask_self:
        facts = self_facts()
        messages.append({
            "role": "system",
            "content": (
                "IMPORTANT: the owner asks about YOU. Old answers in this chat that said "
                "'main language model hoon' or 'mere paas file list nahi hai' were WRONG. "
                "Do not repeat them. Use only these live facts and answer with the real number and names:\n"
                + facts + "\nYou can also call the code_review / state / list_dir tool if you want to check live."
            ),
        })
    for row in _load()[-KEEP:]:
        if ask_self and row["role"] == "assistant" and _denies_self(row["text"]):
            continue
        if row["role"] == "assistant" and ("model se baat nahi ban rahi" in row["text"] or "model thoda lag raha hai" in row["text"]):
            continue  # old fallback lines must not teach the model to give up
        messages.append({"role": row["role"], "content": row["text"]})
    messages.append({"role": "user", "content": text})

    # A job blocked on the owner's question: a short reply is that answer, hand it over at once.
    try:
        from firebull import jobs as jobs_module

        waiting = jobs_module.waiting()
        if waiting and _answer_like(text):
            target = waiting[0]
            if jobs_module.note(target["id"], text):
                hint = (hint + "\n" if hint else "") + (
                    f"Note for you: the owner's message was already handed to the job that was waiting for an answer "
                    f"(id {target['id']}). Do not hand it again; just tell the owner in one short line that it is done."
                )
    except Exception:
        pass

    tools = schemas(work=work)
    answer = ""
    try:
        for round_no in range(ROUNDS):
            message = llm.chat(messages, tools, on_text=on_text)
            calls = message.get("tool_calls") or []
            answer = message.get("content") or ""
            if not calls:
                if not answer.strip() and round_no == 0:
                    # Empty answer from the model: ask once more, in simple words.
                    messages.append({"role": "assistant", "content": ""})
                    messages.append({"role": "user", "content": "Chhote plain Hinglish text me jawab de."})
                    continue
                break
            assistant = {"role": "assistant", "content": answer}
            assistant["tool_calls"] = calls
            messages.append(assistant)
            for call in calls:
                function = call.get("function") or {}
                name = function.get("name", "")
                raw = function.get("arguments") or "{}"
                try:
                    args = json.loads(raw) if isinstance(raw, str) else raw
                except ValueError:
                    args = {}
                if name not in ALLOWED or (name == "jobs" and not work):
                    result = json.dumps({"ok": False, "error": f"The {name} tool is not open for this message. Answer the owner in words."})
                else:
                    result = registry.call(name, args if isinstance(args, dict) else {})
                messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": clip(result, 3000)})
                # A tool answer alone is not an answer for the owner.
                answer = ""
    except LLMError:
        return plain(answer)[:3500] if answer else ""

    answer = plain(answer)[:3500]
    if ask_self and _denies_self(answer):
        # The model repeated an old wrong line. Correct it once with the live facts.
        facts = self_facts()
        messages.append({"role": "assistant", "content": answer})
        messages.append({
            "role": "user",
            "content": "Ye jawab galat hai. Tum ek language model nahi ho, tumhare paas apna code aur file access hai. "
                       "Asli facts ye hain:\n" + facts + "\nAb in numbers ke saath seedha sahi jawab de, bina markdown.",
        })
        try:
            message = llm.chat(messages, tools)
            fixed = plain(message.get("content") or "")[:3500]
            if fixed and not _denies_self(fixed):
                answer = fixed
            else:
                answer = facts
        except LLMError:
            answer = facts
    return answer
