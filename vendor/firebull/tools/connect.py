"""Other machines (SSH), another agent, batched browser steps, AI video."""
import json
import os
import subprocess
import urllib.request

from firebull import registry
from firebull.paths import ROOT, WS
from firebull.registry import register

_STR = {"type": "string"}


def _load(name):
    """Owner-written config next to the code; the file tools cannot write it."""
    try:
        return json.loads((ROOT / name).read_text())
    except (OSError, ValueError):
        return {}


@register("remote", "Run a command on one of the owner's other machines. action 'list' or 'run' (machine, command). Every run is approved.",
          {"type": "object", "properties": {"action": _STR, "machine": _STR, "command": _STR}, "required": ["action"]})
def remote(args):
    machines = _load("machines.json")
    if args.get("action") != "run":
        return {"ok": True, "machines": list(machines)}
    host = str(machines.get(args.get("machine")) or "")
    command = str(args.get("command") or "")
    if not host or host.startswith("-") or not command:
        return {"ok": False, "error": "Give a machine from machines.json and a command."}
    try:
        done = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", host, command],
                              capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "error": str(error)[:300]}
    return {"ok": done.returncode == 0, "stdout": done.stdout[-6000:], "stderr": done.stderr[-2000:]}


@register("peer", "Give a task to another FireBull agent (peers.json). action 'list', 'send' (peer, task) or 'status' (peer, id).",
          {"type": "object", "properties": {"action": _STR, "peer": _STR, "task": _STR, "id": {"type": "integer"}},
           "required": ["action"]})
def peer(args):
    peers = _load("peers.json")
    if args.get("action") == "list":
        return {"ok": True, "peers": list(peers)}
    item = peers.get(args.get("peer"))
    if not item:
        return {"ok": False, "error": "Unknown peer."}
    headers = {"X-Webui-Token": item.get("token", ""), "Content-Type": "application/json"}
    try:
        if args.get("action") == "send":
            request = urllib.request.Request(item["url"].rstrip("/") + "/api/chat",
                                             json.dumps({"text": args.get("task", "")}).encode(), headers)
        else:
            request = urllib.request.Request(f"{item['url'].rstrip('/')}/api/job?id={int(args.get('id') or 0)}", headers=headers)
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except Exception as error:
        return {"ok": False, "error": str(error)[:300]}


@register("browser_plan", "Run up to 16 browser steps in one go; each step is a browser tool argument object. Stops at the first failure.",
          {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "object"}}}, "required": ["steps"]})
def browser_plan(args):
    steps = args.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 16:
        return {"ok": False, "error": "Give 1 to 16 steps."}
    done = []
    for number, step in enumerate(steps, 1):
        out = json.loads(registry.call("browser", step))  # same approval gate as a single step
        done.append({"step": number, "ok": bool(out.get("ok"))})
        if not out.get("ok") or out.get("captcha"):
            return {"ok": False, "done": done, "error": out.get("error") or "Stopped at a captcha.", "last": str(out)[:1500]}
    return {"ok": True, "done": done, "last": str(out)[:1500]}


@register("video_generate", "Make an AI video from a prompt with the owner's video API. May cost money.",
          {"type": "object", "properties": {"prompt": _STR, "output": _STR}, "required": ["prompt", "output"]})
def video_generate(args):
    url = os.environ.get("VIDEO_API_URL", "").strip()
    if not url:
        return {"ok": False, "error": "Set VIDEO_API_URL (and VIDEO_API_KEY) in .env."}
    out = (WS / str(args.get("output") or "")).resolve()
    if WS.resolve() not in out.parents or out.suffix.lower() != ".mp4":
        return {"ok": False, "error": "Output must be an .mp4 inside workspace/."}
    request = urllib.request.Request(url, json.dumps({"prompt": args.get("prompt", "")}).encode(), {
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ.get("VIDEO_API_KEY", "")})
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            kind, data = response.headers.get("Content-Type", ""), response.read(200_000_000)
    except Exception as error:
        return {"ok": False, "error": str(error)[:300]}
    if not kind.startswith("video/"):
        return {"ok": False, "error": "The API did not return a video.", "reply": data[:500].decode("utf-8", "replace")}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return {"ok": True, "path": str(out)}
