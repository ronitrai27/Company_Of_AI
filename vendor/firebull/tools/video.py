"""Video tool: real MP4 files with ffmpeg, straight from the browser or from pictures.

Two ways:
- record: take pictures of the open browser page for a few seconds, then encode them.
- make: turn a list of pictures into one video, each shown for a set time.

The result is a real .mp4 file that `send_file` sends to the chat as a video.
"""
import subprocess
import time
from pathlib import Path

from firebull.paths import SHOTS, WS
from firebull.registry import register
from firebull.system import ffmpeg

VIDEOS = WS / "video"
MAX_SECONDS = 120


def _clamp(value, low, high, default):
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(number, high))


def _encode(command):
    """Run ffmpeg. Falls back to a simpler codec when libx264 is missing."""
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if result.returncode == 0:
        return True, ""
    fallback = list(command)
    for index, part in enumerate(fallback):
        if part == "libx264":
            fallback[index] = "mpeg4"
    try:
        again = subprocess.run(fallback, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        again = None
    if again is not None and again.returncode == 0:
        return True, ""
    detail = (result.stderr or "").strip().splitlines()
    return False, (detail[-1] if detail else "ffmpeg failed")[:400]


def _result(path, seconds):
    return {
        "ok": True,
        "video_path": str(path),
        "seconds": round(seconds, 1),
        "size_mb": round(path.stat().st_size / 1e6, 2),
        "note": "Send it with send_file; it goes out as a real video.",
    }


def _plan(args):
    """Browser actions to do while the camera rolls: [(browser args, hold seconds), ...]."""
    hold = _clamp(args.get("hold") or 1.5, 0.4, 15, 1.5)
    plan = []
    for step in args.get("steps") or []:
        if isinstance(step, str):
            step = {"action": step}
        if not isinstance(step, dict) or not step.get("action"):
            continue
        step = dict(step)
        pause = _clamp(step.pop("pause", hold), 0.3, 20, hold)
        plan.append((step, pause))
    return plan


def _record(args, encoder):
    from firebull.tools import browser

    if not browser.has_page():
        return {"ok": False, "error": "No browser page is open. Use browser action 'open' first."}
    fps = _clamp(args.get("fps") or 2, 1, 8, 2)
    step_time = 1.0 / fps
    prefix = (args.get("name") or time.strftime("rec_%Y%m%d_%H%M%S")).removesuffix(".mp4")
    SHOTS.mkdir(parents=True, exist_ok=True)
    plan = _plan(args)
    seconds = _clamp(args.get("seconds") or 6, 1, MAX_SECONDS, 6)
    frames = 0
    closed = time.time() + (MAX_SECONDS * 3 if plan else seconds)

    def shot():
        nonlocal frames
        browser.take_screenshot(False, f"{prefix}_{frames:04d}")
        frames += 1

    def hold(pause):
        """Keep filming the same page while a click or a page load settles."""
        end = min(time.time() + pause, closed)
        while time.time() < end:
            time.sleep(min(step_time, max(0.0, end - time.time())))
            shot()

    shot()  # the page as it is before anything moves
    done = 0
    for step, pause in plan:
        try:
            browser.browser_tool(step)
            done += 1
        except Exception:
            pass
        time.sleep(min(0.35, step_time))  # let the page move or load
        shot()
        hold(pause)
    if not plan:
        end = min(time.time() + seconds, closed)
        while time.time() < end:
            time.sleep(min(step_time, max(0.0, end - time.time())))
            shot()

    VIDEOS.mkdir(parents=True, exist_ok=True)
    out = VIDEOS / f"{prefix}.mp4"
    ok, error = _encode(
        [
            encoder, "-y", "-hide_banner", "-loglevel", "error",
            "-framerate", str(int(round(fps))),
            "-i", str(SHOTS / f"{prefix}_%04d.png"),
            "-vf", "scale=1280:-2", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", str(out),
        ]
    )
    for frame in SHOTS.glob(f"{prefix}_*.png"):
        frame.unlink(missing_ok=True)
    if not ok:
        return {"ok": False, "error": error}
    result = _result(out, max(frames, 1) / fps)
    result["steps_done"] = done
    return result


def _make(args, encoder):
    images = [Path(str(item)) for item in (args.get("images") or [])]
    images = [path if path.is_absolute() else WS / path for path in images]
    missing = [str(path) for path in images if not path.is_file()]
    if missing:
        return {"ok": False, "error": "Missing pictures: " + ", ".join(missing[:4])}
    if not images:
        return {"ok": False, "error": "Give at least one image path in `images`."}
    each = _clamp(args.get("seconds_per_image") or 2, 0.5, 30, 2)
    VIDEOS.mkdir(parents=True, exist_ok=True)
    prefix = (args.get("name") or time.strftime("video_%Y%m%d_%H%M%S")).removesuffix(".mp4")
    out = VIDEOS / f"{prefix}.mp4"
    listing = VIDEOS / f"{prefix}.txt"
    lines = []
    for path in images:
        lines.append(f"file '{path.resolve()}'")
        lines.append(f"duration {each}")
    lines.append(f"file '{images[-1].resolve()}'")  # concat needs the last frame twice
    listing.write_text("\n".join(lines) + "\n")
    ok, error = _encode(
        [
            encoder, "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(listing),
            "-vf",
            "scale=1280:720:force_original_aspect_ratio=decrease,"
            "pad=1280:720:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
            "-r", "25", "-c:v", "libx264", "-preset", "veryfast", str(out),
        ]
    )
    listing.unlink(missing_ok=True)
    if not ok:
        return {"ok": False, "error": error}
    total = each * len(images)
    return _result(out, total)


@register(
    "video",
    "Make a real MP4 video. action 'record' films the open browser page and can act while filming: "
    "give `steps`, a list of browser actions like {\"action\":\"click\",\"text\":\"Batches\"}, "
    "{\"action\":\"scroll\",\"dy\":600}, {\"action\":\"open\",\"url\":\"...\"}. Each step is held for "
    "`hold` seconds (default 1.5). Without steps it films one still page for `seconds`. "
    "For a tour video always give steps, so the video shows real clicks, scrolling and new pages. "
    "action 'make' builds a video from picture paths (give `images`). "
    "Then send it to the chat with send_file.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["record", "make"]},
            "seconds": {"type": "number", "description": "For record without steps: length in seconds. Default 6."},
            "steps": {
                "type": "array",
                "items": {"type": "object"},
                "description": "For record: browser tool arguments done in order while filming, e.g. {\"action\":\"click\",\"text\":\"Login\"}. Optional per-step \"pause\" in seconds.",
            },
            "hold": {"type": "number", "description": "For record: seconds to hold after each step. Default 1.5."},
            "fps": {"type": "integer", "description": "For record: pictures per second. Default 2."},
            "images": {"type": "array", "items": {"type": "string"}, "description": "For make: picture paths."},
            "seconds_per_image": {"type": "number", "description": "For make: time for each picture. Default 2."},
            "name": {"type": "string", "description": "File name without .mp4. Optional."},
        },
        "required": ["action"],
    },
)
def video(args):
    encoder = ffmpeg()
    if not encoder:
        return {"ok": False, "error": "ffmpeg not found. Set FFMPEG=/path/to/ffmpeg, or install it with shell."}
    action = (args.get("action") or "record").strip()
    try:
        if action == "record":
            return _record(args, encoder)
        if action == "make":
            return _make(args, encoder)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "error": f"{type(error).__name__}: {error}"[:400]}
    return {"ok": False, "error": f"Unknown action: {action}"}
