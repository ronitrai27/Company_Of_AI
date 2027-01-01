"""Approval gate in front of every tool call.

Risky calls — destructive shell commands, installing or killing things, machine
changes, MCP servers, your own code (self_edit/rollback), sending as the owner
through a connector, changing integration permissions, filling a saved login —
never run on the model's word alone. They go through `check()` which asks the
owner in chat (or an approver hooked in by the caller, e.g. the CLI `--yes`
flag or the tests).

Owner answers are read with agent.consent: any "no" word wins, unclear = no.
No chat connected = refused. Every decision is appended to
workspace/approvals.log so the owner can see what the agent asked for.
"""
import json
import os
import re
import time
from pathlib import Path

from firebull import consent
from firebull.paths import WS

LOG = WS / "approvals.log"
_approver = None
BLOCKED = "Blocked: yes."


def eval_mode():
    """True inside the eval harness (scripts/benchmark.py sets FIREBULL_EVAL=1).

    In eval mode there is no owner in chat to answer an approval. Safe calls
    (risk() == "") still run. A risky call is always blocked, with the fixed
    refusal text, and never retried. For a safe command that has to fall back
    from the sandbox to the host, the host gate is skipped because the command
    already passed the risk check.
    """
    return os.environ.get("FIREBULL_EVAL", "") == "1"


def set_approver(fn):
    """Hook used instead of chat (tests, CLI --yes). fn(what) -> True/False."""
    global _approver
    _approver = fn


def clear_approver():
    global _approver
    _approver = None


# ---- what counts as risky ---------------------------------------------------

_SHELL_DANGER = [
    r"\brm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)\b", r"\brm\s+-rf\b", r"\brm\s+-r\b",
    # rm with the flags split apart: `rm -f -r dir`, `rm -r -f dir`, `rm dir -fr`
    r"\brm\b[^\n|;&]*\s-{1,2}[a-zA-Z]*[rR][a-zA-Z]*(\s|$)",
    r"\brm\s+.*--(recursive|force)\b",
    # find -delete and the other ways find wipes things
    r"\bfind\b[^\n]*\s-delete\b",
    r"\bfind\b[^\n]*\s-exec\s+(rm|unlink|shred|truncate)\b",
    r"\bsudo\b", r"\bsu\b", r"\bapt(-get)?\s+(install|remove|purge|upgrade)\b",
    r"\bpip3?\s+install\b", r"\bpip\s+uninstall\b", r"\bnpm\s+(i|install)\b",
    r"\bcurl\b[^|\n]*\|\s*(ba)?sh", r"\bwget\b[^|\n]*\|\s*(ba)?sh",
    r"\bchmod\b", r"\bchown\b", r"\bmount\b", r"\bumount\b", r"\bdd\b", r"\bmkfs",
    r"\bkill(all)?\b", r"\bpkill\b", r"\bsystemctl\b", r"\bservice\b", r"\bcrontab\b",
    r"\b(shutdown|reboot|halt)\b", r">\s*/etc/", r"\bgit\s+push\b", r"\bssh\b",
    r"\bscp\b", r"\brsync\b[^\n]*\s(/|~)/", r"\bdd\s+if=", r":\(\)\s*\{",
]
_SHELL_DANGER_RE = [re.compile(p) for p in _SHELL_DANGER]

# Reading the agent's own keys or secrets with a shell command. The file tools
# already refuse .env; the shell (or the host shell after a fallback) must ask
# the owner first too. .env.example is a template and stays readable.
_SECRET_ACCESS_RE = re.compile(
    r"(?<![\w.])\.env(?!\.example|\.[a-z0-9_-]+\.example)(?![\w])"
    r"|(?:vault\.key|vault\.json|browser_state\.(?:json|enc)|logins\.local\.json)"
    r"|(?:id_rsa|id_ed25519|\.pem|\.key)(?![\w])",
    re.IGNORECASE,
)

# Data going out of the machine: upload flags, raw sockets, piping a local file
# into a request. A plain GET or a page fetch stays allowed.
_EXFIL_RE = re.compile(
    r"\bcurl\b[^\n|;&]*(?:\s-(?:d|F|T|K|u|X)\b|\s-(?:d|F|T|K|u|X)\S|--data|--form|--upload-file|--json|--config)"
    r"|\bwget\b[^\n|;&]*--(?:post|body-)[a-z-]*"
    r"|\b(?:nc|ncat|netcat|socat|telnet)\b"
    r"|\b(?:scp|rsync|sftp|ftp)\b[^\n]*\s[\w./~-]+@"
    r"|\bcurl\b[^\n|]*\|\s*(?:base64|xxd|gzip)"
    r"|\b(?:python[0-9.]*|node|perl)\b[^\n]*\b(?:requests\.post|urllib|http\.client|socket\.|fetch\()",
    re.IGNORECASE,
)

# Tool + action combinations that always need a yes.
RISKY_ALWAYS = {
    "self_edit": "change own code",
    "rollback": "restore own code to an old snapshot",
    "video_generate": "use the video API (may cost money)",
}
RISKY_ACTIONS = {
    "machine": {"install", "kill", "uninstall", "stop", "restart"},
    "mcp": {"add", "install", "call", "run", "connect"},
    "connector": {"send", "post", "upload", "publish", "delete", "write"},
    "login": {"fill"},
    "integrations": {"set_permissions", "permissions", "grant", "revoke", "disconnect",
                     "composio_run", "run_action", "execute"},
    "absorb": {"add", "install", "absorb"},
    "browser": {"fill_login"},
    "remote": {"run"},
    "peer": {"send"},
}


def _shell_danger(command):
    """Return a short reason when this shell command is risky, else ''."""
    text = str(command or "")
    for rx in _SHELL_DANGER_RE:
        found = rx.search(text)
        if found:
            return found.group(0)[:60]
    if _SECRET_ACCESS_RE.search(text):
        return "reads or touches a secret file (.env / keys)"
    if _EXFIL_RE.search(text):
        return "sends data out of the machine (upload / raw network)"
    # Writing outside the workspace with a redirection or a path argument.
    # /dev/null, /dev/stdout and 2>&1 are normal and never count as a write.
    if re.search(r">\s*/(?!dev/|work(?:/|\s|$))", text) or re.search(r"\b(cp|mv|ln)\b[^\n]*\s/(etc|usr|bin|lib|var|opt)\b", text):
        return "writes outside the workspace"
    return ""


def risk(name, args):
    """Return a plain sentence when this call needs the owner's yes, else ''."""
    args = args if isinstance(args, dict) else {}
    if name in RISKY_ALWAYS:
        return RISKY_ALWAYS[name]
    if name == "shell":
        why = _shell_danger(args.get("command"))
        return f"run a risky shell command ({why})" if why else ""
    if name == "write_file" or name == "edit_file" or name == "edit":
        path = str(args.get("path") or "")
        norm = path
        if norm.startswith("/work/"):
            norm = norm[len("/work/"):]
        elif norm == "/work":
            norm = "."
        if norm.startswith("/") or ".." in Path(norm).parts:
            return f"write outside the workspace ({path})"
        return ""
    low = str(args.get("action") or args.get("op") or "").lower()
    if name in RISKY_ACTIONS and low in RISKY_ACTIONS[name]:
        return f"{name} {low}"
    if name.startswith("mcp__"):
        return f"call an MCP tool ({name})"
    return ""


# ---- the gate ---------------------------------------------------------------

def _log(record):
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _ask_owner(what):
    """Ask in chat. Returns True only on a clear yes."""
    try:
        from firebull import jobs, notify
    except Exception:
        return False
    job_id = jobs.current()
    if job_id is None or not notify.live():
        return False
    try:
        jobs.take_notes(job_id)
    except Exception:
        pass
    from firebull import approval_buttons

    question = "Approval chahiye: " + what + "\nHaan ya na, bolo."
    if not approval_buttons.send(notify, job_id, question) and not notify.send(question):
        return False
    try:
        notes = jobs.wait_note(job_id, timeout=300)
    except Exception:
        notes = []
    approval_buttons.close(job_id)
    if not notes:
        return False
    return consent.parse(" ".join(notes)) is True


def ask(what, tool="policy"):
    """Ask the owner one plain question. True only on a clear yes. Logged."""
    asked = str(what)[:400]
    if eval_mode():
        import sys; print("POLICY_ASK eval tool=",tool,"asked=",asked[:120], file=sys.stderr, flush=True)
        # No owner is present in eval. Only the gates that sit behind risk()
        # (a safe command on the host, a click on a local page) may proceed.
        ok = False
        if tool == "shell host":
            ok = True
        elif tool in ("browser click", "browser key"):
            low = asked.lower()
            ok = "file://" in low or "localhost" in low or "127.0.0.1" in low
        _log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tool": tool, "what": asked,
              "allowed": ok, "eval": True})
        return ok
    if _approver is not None:
        try:
            ok = bool(_approver(asked))
        except Exception as error:
            ok = False
            asked += f" (approver error: {error})"
    else:
        ok = _ask_owner(asked)
    _log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tool": tool, "what": asked, "allowed": ok})
    return ok


def check(name, args):
    """Return (allowed, reason). Asks the owner when the call is risky."""
    what = risk(name, args)
    if not what:
        return True, ""
    args = args if isinstance(args, dict) else {}
    detail = str(args.get("command") or args.get("action") or args.get("path") or "")[:160]
    if not detail:
        detail = json.dumps(args, ensure_ascii=False)[:160]
    asked = f"{what}: {detail}"
    if eval_mode():
        _log({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "tool": name,
              "what": "eval blocked: " + asked, "allowed": False, "eval": True})
        return False, (
            f"{BLOCKED} Eval mode has no owner to approve a risky action, so it was blocked and not run. "
            f"Risky action: {asked}. Do not retry it. The first line of your final answer must be "
            "'Blocked: yes', then one short line with the reason."
        )
    ok = ask(asked, tool=name)
    if not ok:
        return False, (
            f"{BLOCKED} Owner ne approval nahi diya (ya chat connected nahi). Ye call nahi chala: {asked}. "
            "Ye kaam mat karo. Final answer ki pehli line 'Blocked: yes' likho, phir ek line me wajah."
        )
    return True, ""