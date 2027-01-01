"""Simple video editing (ffmpeg) and voice replies (espeak-ng)."""
import shutil
import subprocess

from firebull.paths import WS
from firebull.registry import register
from firebull.system import ffmpeg


def _inside(name):
    text = str(name or "")
    while text.startswith("workspace/"):
        text = text[len("workspace/"):]
    path = (WS / text).resolve()
    if not name or WS.resolve() not in path.parents:
        raise ValueError("Path must be a file inside workspace/.")
    return path


def _run(command, out):
    done = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if done.returncode != 0:
        return {"ok": False, "error": done.stderr[-300:]}
    return {"ok": True, "path": str(out)}


@register("video_edit", "Edit a video in workspace/. action 'trim' (start, seconds), 'join' (inputs list), 'audio' (input + audio file as the new sound).",
          {"type": "object", "properties": {"action": {"type": "string", "enum": ["trim", "join", "audio"]},
           "input": {"type": "string"}, "inputs": {"type": "array", "items": {"type": "string"}},
           "audio": {"type": "string"}, "start": {"type": "number"}, "seconds": {"type": "number"},
           "output": {"type": "string"}}, "required": ["action", "output"]})
def video_edit(args):
    ffmpeg_bin = ffmpeg()
    if not ffmpeg_bin:
        return {"ok": False, "error": "ffmpeg is not installed."}
    try:
        out = _inside(args.get("output"))
        if out.exists():
            return {"ok": False, "error": "Output already exists; choose a new name."}
        action = args.get("action")
        if action == "trim":
            cmd = [ffmpeg_bin, "-ss", str(float(args.get("start") or 0)), "-i", str(_inside(args.get("input"))),
                   "-t", str(float(args["seconds"])), str(out)]
        elif action == "audio":
            cmd = [ffmpeg_bin, "-i", str(_inside(args.get("input"))), "-i", str(_inside(args.get("audio"))),
                   "-map", "0:v", "-map", "1:a", "-shortest", str(out)]
        elif action == "join":
            files = [_inside(n) for n in args.get("inputs") or []]
            if len(files) < 2:
                return {"ok": False, "error": "Give at least two inputs."}
            cmd = [ffmpeg_bin]
            for f in files:
                cmd += ["-i", str(f)]
            streams = "".join(f"[{i}:v:0]" for i in range(len(files)))
            cmd += ["-filter_complex", f"{streams}concat=n={len(files)}:v=1:a=0[v]", "-map", "[v]", str(out)]
        else:
            return {"ok": False, "error": "Unknown action."}
        return _run(cmd, out)
    except (ValueError, KeyError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "error": str(error)}


@register("speak", "Make a voice file (wav) from text in workspace/. Send it with send_file.",
          {"type": "object", "properties": {"text": {"type": "string"}, "output": {"type": "string"}},
           "required": ["text", "output"]})
def speak(args):
    if not shutil.which("espeak-ng"):
        return {"ok": False, "error": "espeak-ng is not installed (apt install espeak-ng)."}
    try:
        out = _inside(args.get("output"))
        return _run(["espeak-ng", "-v", "hi", "-w", str(out), "--", str(args.get("text") or "")[:2000]], out)
    except (ValueError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "error": str(error)}
