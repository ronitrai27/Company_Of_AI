"""Media reading: videos, reels, live streams and audio become full text.

How a media link or page is read:
1. yt-dlp gets the title, description, duration, captions and the audio stream.
   It uses the cookies of the agent's own browser, so logged-in sites work.
2. Captions, when the site has them, give the full transcript at once.
3. When there are no captions, the audio is downloaded and transcribed on this
   machine with faster-whisper. If faster-whisper is missing or fails, the
   NVIDIA omni audio model transcribes it (same NVIDIA key).
4. A few frames are taken with ffmpeg and read with the local OCR engine, so
   text shown on screen (reels, slides, subtitles burnt into the video) is read
   too. If a frame has no text, a vision model is asked about it when one works.
5. Live streams are recorded for `seconds` and that part is transcribed.
"""
import html
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from firebull import vision
from firebull.paths import SHOTS, WS
from firebull.system import ffmpeg

MEDIA = WS / "media"
COOKIES = MEDIA / "cookies.txt"
MAX_TRANSCRIPT = 300000
MAX_FRAMES = 12

_wlock = threading.Lock()
_wmodels = {}


def _short(text, limit=240):
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    return (lines[-1] if lines else str(text or ""))[:limit]


_ACTIVE = set()
_ACTIVE_LOCK = threading.Lock()
TEMP_PREFIXES = ("watch_", "live_", "incoming_", "frame_", "liveframe_")


def _hold(path):
    """Mark a downloaded media file as in use, so cleanup does not remove it."""
    with _ACTIVE_LOCK:
        _ACTIVE.add(str(path))


def _release(path):
    with _ACTIVE_LOCK:
        _ACTIVE.discard(str(path))


def keep_seconds():
    """How long a watched media file stays before it is deleted. MEDIA_KEEP_MINUTES, default 10."""
    try:
        minutes = float(os.environ.get("MEDIA_KEEP_MINUTES") or 10)
    except ValueError:
        minutes = 10
    return max(0.0, minutes * 60)


def cleanup(max_age=None):
    """Delete downloaded media that was already watched, so storage does not fill."""
    if not MEDIA.exists():
        return []
    age = keep_seconds() if max_age is None else max(0.0, float(max_age))
    now = time.time()
    removed = []
    with _ACTIVE_LOCK:
        active = set(_ACTIVE)
    for path in MEDIA.iterdir():
        if not path.is_file() or str(path) in active:
            continue
        if path.name == "cookies.txt" or not path.name.startswith(TEMP_PREFIXES):
            continue
        try:
            if now - path.stat().st_mtime < age:
                continue
            path.unlink(missing_ok=True)
            removed.append(str(path))
        except OSError:
            pass
    return removed


def delete_later(paths, delay=None):
    """Delete these files after a grace period once they have been watched."""
    rows = [Path(p) for p in paths if p and Path(p).is_file()]
    if not rows:
        return None
    wait = keep_seconds() if delay is None else max(0.0, float(delay))
    names = [str(p) for p in rows]

    def _wipe():
        for name in names:
            try:
                Path(name).unlink(missing_ok=True)
            except OSError:
                pass

    timer = threading.Timer(wait, _wipe)
    timer.daemon = True
    timer.start()
    return timer


def _run(command, timeout=120):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        return done.returncode == 0, (done.stderr or "")
    except (OSError, subprocess.SubprocessError) as error:
        return False, str(error)


def save_cookies(cookies):
    """Write browser cookies as a Netscape cookie file for yt-dlp. Returns the path or ''."""
    rows = ["# Netscape HTTP Cookie File"]
    for cookie in cookies or []:
        domain = cookie.get("domain") or ""
        name = cookie.get("name") or ""
        if not domain or not name:
            continue
        include_sub = "TRUE" if domain.startswith(".") else "FALSE"
        secure = "TRUE" if cookie.get("secure") else "FALSE"
        expires = int(cookie.get("expires") or 0)
        if expires <= 0:
            expires = 0
        rows.append(
            "\t".join([domain, include_sub, cookie.get("path") or "/", secure, str(expires), name, cookie.get("value") or ""])
        )
    if len(rows) < 2:
        return ""
    MEDIA.mkdir(parents=True, exist_ok=True)
    COOKIES.write_text("\n".join(rows) + "\n")
    return str(COOKIES)


def _yt_opts(**extra):
    options = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "socket_timeout": 30, "retries": 2}
    use_browser = os.environ.get("YTDLP_COOKIES_FROM_BROWSER", "").strip()
    if use_browser:
        options["cookiesfrombrowser"] = (use_browser,)
    if COOKIES.is_file() and COOKIES.stat().st_size > 20:
        options["cookiefile"] = str(COOKIES)
    options.update(extra)
    return options


def info(url):
    """Media details of a URL via yt-dlp. Returns (info, error)."""
    try:
        import yt_dlp
    except Exception as error:
        return None, "yt-dlp not installed: " + str(error)
    try:
        with yt_dlp.YoutubeDL(_yt_opts(skip_download=True)) as ydl:
            data = ydl.extract_info(url, download=False)
    except Exception as error:
        return None, _short(error)
    if not isinstance(data, dict):
        return None, "yt-dlp gave no info"
    entries = data.get("entries")
    if entries:
        first = next((row for row in entries if row), None)
        if first:
            data = first
    return data, ""


def _download(url, prefix="watch", live_seconds=0, info_data=None, with_video=False):
    """Download the media of a URL to workspace/media. Returns (path, error).

    A video is downloaded whole so its frames can be read too. The file is
    deleted automatically after it has been watched (MEDIA_KEEP_MINUTES).
    """
    MEDIA.mkdir(parents=True, exist_ok=True)
    cleanup()
    stamp = int(time.time() * 1000)
    if live_seconds and info_data and info_data.get("is_live"):
        path, _ = _record_live(info_data, live_seconds, f"{prefix}_{stamp}")
        if path:
            _hold(path)
            return path, ""
        # Fall through: yt-dlp can sometimes cut a live stream itself.
    try:
        import yt_dlp
    except Exception as error:
        return None, "yt-dlp not installed: " + str(error)
    formats = ["bestaudio/best"]
    if with_video:
        formats = [
            "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b[height<=720]/best",
            "bestaudio/best",
        ]
    last_error = ""
    for fmt in formats:
        options = _yt_opts(
            format=fmt,
            outtmpl=str(MEDIA / f"{prefix}_{stamp}_%(id)s.%(ext)s"),
            noplaylist=True,
            socket_timeout=30,
        )
        if with_video and "+" in fmt:
            options["merge_output_format"] = "mp4"
        if live_seconds:
            options["download_ranges"] = lambda _info, _ydl: [{"start_time": 0, "end_time": int(live_seconds)}]
            options["force_keyframes_at_cuts"] = True
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([url])
        except Exception as exc:
            last_error = _short(exc)
            continue
        files = sorted(MEDIA.glob(f"{prefix}_{stamp}_*"), key=lambda p: p.stat().st_size, reverse=True)
        if files and files[0].stat().st_size > 0:
            _hold(files[0])
            return files[0], ""
        last_error = last_error or "download gave no file"
    return None, last_error or "download gave no file"


def _record_live(info_data, seconds, prefix):
    """Record a live stream for `seconds` with ffmpeg and return the wav path."""
    binary = ffmpeg()
    if not binary:
        return None, "ffmpeg not found"
    stream = info_data.get("url") or ""
    if not stream:
        for row in reversed(info_data.get("formats") or []):
            if row.get("url"):
                stream = row["url"]
                break
    if not stream:
        return None, "no stream url"
    headers = info_data.get("http_headers") or {}
    MEDIA.mkdir(parents=True, exist_ok=True)
    out = MEDIA / f"{prefix}.wav"
    command = [
        binary, "-y", "-hide_banner", "-loglevel", "error",
        "-user_agent", headers.get("User-Agent") or "Mozilla/5.0",
        "-t", str(max(5, int(seconds))),
    ]
    if headers.get("Referer"):
        command += ["-referer", headers["Referer"]]
    command += ["-i", stream, "-vn", "-ac", "1", "-ar", "16000", str(out)]
    ok, error = _run(command, timeout=int(seconds) + 150)
    if ok and out.is_file() and out.stat().st_size > 2000:
        return out, ""
    out.unlink(missing_ok=True)
    return None, _short(error) or "live recording failed"


def _live_frames(info_data, seconds, count, prefix):
    """Best effort: take a few frames from a live stream with ffmpeg."""
    binary = ffmpeg()
    stream = info_data.get("url") or ""
    if not binary or not stream:
        return []
    headers = info_data.get("http_headers") or {}
    SHOTS.mkdir(parents=True, exist_ok=True)
    every = max(1.0, float(seconds) / max(count, 1))
    stamp = int(time.time())
    pattern = str(SHOTS / f"{prefix}_{stamp}_%02d.png")
    command = [
        binary, "-y", "-hide_banner", "-loglevel", "error",
        "-user_agent", headers.get("User-Agent") or "Mozilla/5.0",
        "-t", str(max(5, int(seconds))), "-i", stream,
        "-vf", f"fps=1/{every:.2f},scale=960:-2", "-frames:v", str(count), pattern,
    ]
    _run(command, timeout=int(seconds) + 150)
    return sorted(SHOTS.glob(f"{prefix}_{stamp}_*.png"))


def parse_subtitles(raw, ext=""):
    """Turn a VTT, SRT or json3 subtitle file into plain text."""
    if not raw:
        return ""
    if ext == "json3" or raw.lstrip().startswith("{"):
        try:
            import json

            data = json.loads(raw)
            parts = []
            for event in data.get("events") or []:
                segs = event.get("segs") or []
                row = "".join(seg.get("utf8", "") for seg in segs)
                row = row.replace("\n", " ").strip()
                if row:
                    parts.append(row)
            return " ".join(parts).strip()
        except ValueError:
            pass
    lines = []
    for line in raw.splitlines():
        row = line.strip()
        if not row or row.startswith(("WEBVTT", "NOTE", "STYLE", "Kind:", "Language:")):
            continue
        if "-->" in row or re.fullmatch(r"\d+", row):
            continue
        row = re.sub(r"<[^>]+>", "", row)
        row = html.unescape(row).strip()
        if not row:
            continue
        if not lines or lines[-1] != row:
            lines.append(row)
    return " ".join(lines).strip()


def subtitles_text(info_data, lang=""):
    """Pick the best caption track of a media info and return (text, source, language)."""
    manual = info_data.get("subtitles") or {}
    auto = info_data.get("automatic_captions") or {}
    order = []
    if lang:
        order.append(lang)
    order += ["hi", "hi-IN", "en", "en-IN", "en-US", "en-GB"]
    for bucket in (manual, auto):
        for key in bucket:
            if key not in order:
                order.append(key)
    for bucket, source in ((manual, "subtitles"), (auto, "auto_captions")):
        if not bucket:
            continue
        keys = [key for key in order if key in bucket]
        for key in keys:
            rows = bucket.get(key) or []
            sorted_rows = sorted(rows, key=lambda row: {"vtt": 0, "srt": 1, "json3": 2}.get(row.get("ext"), 9))
            for row in sorted_rows:
                ext = row.get("ext")
                if ext not in ("vtt", "srt", "json3", "srv3", "ttml"):
                    continue
                try:
                    request = urllib.request.Request(row["url"], headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(request, timeout=30) as response:
                        raw = response.read().decode("utf-8", "replace")
                except Exception:
                    continue
                text = parse_subtitles(raw, ext)
                if text:
                    return text, source, key
    return "", "", ""


def _duration(path):
    """Length in seconds, read from ffmpeg's own info line."""
    binary = ffmpeg()
    if not binary:
        return 0.0
    try:
        done = subprocess.run([binary, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return 0.0
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", done.stderr or "")
    if not match:
        return 0.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _has_video(path):
    binary = ffmpeg()
    if not binary:
        return False
    try:
        done = subprocess.run([binary, "-hide_banner", "-i", str(path)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    text = done.stderr or ""
    return "Video:" in text and "attached pic" not in text.split("Video:", 1)[1].splitlines()[0]


def frames(path, count=4, prefix="frame"):
    """Take `count` frames spread over a media file. Returns picture paths."""
    count = max(0, min(int(count or 0), MAX_FRAMES))
    binary = ffmpeg()
    if not count or not binary or not Path(path).is_file():
        return []
    if not _has_video(path):
        return []
    total = _duration(path)
    if total <= 0.2:
        return []
    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    paths = []
    step = total / (count + 1)
    for index in range(count):
        target = SHOTS / f"{prefix}_{stamp}_{index}.png"
        ok, _ = _run(
            [binary, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{step * (index + 1):.2f}",
             "-i", str(path), "-frames:v", "1", "-vf", "scale=960:-2", str(target)],
            timeout=60,
        )
        if ok and target.is_file() and target.stat().st_size > 0:
            paths.append(target)
    return paths


MAX_FRAMES_DENSE = 60


def _stamp(seconds):
    try:
        total = float(seconds)
    except (TypeError, ValueError):
        return ""
    minutes, rest = divmod(total, 60)
    return f"{int(minutes)}:{rest:05.2f}"


def scene_frames(path, count=24, threshold=0.22, prefix="scene"):
    """Frames where the picture really changes (cuts, new slides, new shots).

    Returns [(path, seconds), ...] so every frame can be named with its time.
    """
    count = max(1, min(int(count or 1), MAX_FRAMES_DENSE))
    binary = ffmpeg()
    if not binary or not Path(path).is_file() or not _has_video(path):
        return []
    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    pattern = SHOTS / f"{prefix}_{stamp}_%03d.png"
    command = [
        binary, "-y", "-hide_banner", "-loglevel", "info", "-i", str(path),
        "-vf", f"select='gt(scene,{float(threshold):.2f})',showinfo,scale=960:-2",
        "-vsync", "vfr", "-frames:v", str(count), str(pattern),
    ]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=600)
        times = [float(value) for value in re.findall(r"pts_time:\s*([0-9.]+)", done.stderr or "")]
    except (OSError, subprocess.SubprocessError):
        return []
    files = sorted(SHOTS.glob(f"{prefix}_{stamp}_*.png"))
    pairs = []
    for index, file in enumerate(files):
        when = times[index] if index < len(times) else 0.0
        if file.stat().st_size > 0:
            pairs.append((file, when))
    # Too few cuts (a talking head, a screen recording): fill in with even samples.
    if len(pairs) < min(count, 6):
        have = len(pairs)
        filler = frames(path, count=max(1, min(count - have, 12)), prefix=f"{prefix}f")
        total = _duration(path)
        step = total / (len(filler) + 1) if filler else 0
        for index, file in enumerate(filler):
            pairs.append((file, step * (index + 1)))
        pairs.sort(key=lambda row: row[1])
    return pairs


def dense_frames(path, seconds_each=2.0, count=None, prefix="dense"):
    """Frames every `seconds_each` seconds across the whole video: [(path, seconds), ...]."""
    binary = ffmpeg()
    if not binary or not Path(path).is_file() or not _has_video(path):
        return []
    total = _duration(path)
    if total <= 0.2:
        return []
    every = max(0.4, float(seconds_each or 2.0))
    wanted = int(total / every) + 1
    limit = max(1, min(int(count or wanted), MAX_FRAMES_DENSE))
    SHOTS.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    pattern = SHOTS / f"{prefix}_{stamp}_%03d.png"
    command = [
        binary, "-y", "-hide_banner", "-loglevel", "error", "-i", str(path),
        "-vf", f"fps=1/{every:.3f},scale=960:-2", "-frames:v", str(limit), str(pattern),
    ]
    ok, _ = _run(command, timeout=600)
    files = sorted(SHOTS.glob(f"{prefix}_{stamp}_*.png"))
    return [(file, every * index) for index, file in enumerate(files) if file.stat().st_size > 0]


def read_frames(paths, describe_first=False, times=None, describe="first", question=""):
    """Read every frame: OCR for on-screen text plus the local vision model.

    describe: "first" (old default), "all" (one description per frame), "none".
    Returns (frames_text, frames_seen).
    """
    paths = list(paths or [])
    times = list(times or [])
    rows = []
    seen_rows = []
    want_all = describe == "all"
    for index, path in enumerate(paths, 1):
        at = _stamp(times[index - 1]) if index - 1 < len(times) else ""
        label = f"[frame {index}" + (f" @{at}" if at else "") + "]"

        seen = vision.ocr(str(path))
        text = (seen.get("text") or "").strip() if seen.get("ok") else ""
        if text:
            rows.append(f"{label} text: {text}")

        if want_all and (vision.local_enabled() or vision.enabled()):
            look = vision.describe(str(path), question)
            if look.get("ok"):
                seen_rows.append(f"{label} {look.get('model', '')}: {look.get('description', '').strip()[:1200]}")

    seen_text = ""
    if describe == "all":
        seen_text = "\n".join(seen_rows)[:20000]
    elif describe_first and paths and (vision.local_enabled() or vision.enabled()):
        look = vision.describe(str(paths[0]), question)
        if look.get("ok"):
            seen_text = (look.get("model", "") + ": " + look.get("description", ""))[:2000]
    return "\n".join(rows), seen_text


def _whisper(name):
    """Load and cache one faster-whisper model."""
    from faster_whisper import WhisperModel

    with _wlock:
        model = _wmodels.get(name)
        if model is None:
            threads = max(1, min(4, os.cpu_count() or 2))
            model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads)
            _wmodels[name] = model
    return model


def _pcm(path, limit_seconds=0):
    """Decode media to 16 kHz mono float samples with ffmpeg (no other decoder needed)."""
    binary = ffmpeg()
    if not binary:
        return None
    command = [binary, "-y", "-hide_banner", "-loglevel", "error"]
    if limit_seconds and limit_seconds > 0:
        command += ["-t", str(int(limit_seconds))]
    command += ["-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    try:
        done = subprocess.run(command, capture_output=True, timeout=600)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout:
        return None
    try:
        import numpy as np

        return np.frombuffer(done.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        return None


def transcribe(path, lang=None, question="", model=None, use_omni=True):
    """Transcribe an audio or video file to text.

    Local faster-whisper first. When it cannot run, NVIDIA's omni audio model
    does it with the same NVIDIA key. `question` asks the audio model about the
    sound itself (music, noise, tone) and adds that as a separate note.
    Returns {"ok": ..., "text": ..., "engine": ..., "language": ...}.
    """
    target = Path(str(path or ""))
    if not target.is_file():
        return {"ok": False, "text": "", "error": f"Audio file not found: {path}"}
    name = (model or os.environ.get("WHISPER_MODEL") or "base").strip()
    text = ""
    language = ""
    duration = 0.0
    error = ""
    whisper_ran = False
    if os.environ.get("WHISPER", "1") != "0":
        try:
            whisper = _whisper(name)
            limit = int(os.environ.get("WHISPER_MAX_SECONDS") or 5400)
            samples = _pcm(target, limit)
            source = samples if samples is not None else str(target)
            segments, meta = whisper.transcribe(
                source,
                language=(lang or None),
                beam_size=1,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            whisper_ran = True
            parts = []
            for segment in segments:
                row = (segment.text or "").strip()
                if row:
                    parts.append(row)
            text = " ".join(parts).strip()
            language = getattr(meta, "language", "") or ""
            duration = float(getattr(meta, "duration", 0) or 0)
        except Exception as caught:
            error = f"{type(caught).__name__}: {caught}"[:300]
    result = {
        "ok": bool(text),
        "text": text[:MAX_TRANSCRIPT],
        "engine": f"whisper:{name}" if text else "",
        "language": language,
        "seconds": round(duration, 1),
    }
    if not text and not whisper_ran and use_omni:
        # Local speech-to-text is not available: let NVIDIA's audio model hear it.
        heard = vision.listen(str(target), vision.AUDIO_QUESTION)
        spoken = (heard.get("text") or "").strip()
        if heard.get("ok") and re.search(r"[A-Za-z0-9\u0900-\u097F]", spoken):
            result.update(ok=True, text=spoken[:MAX_TRANSCRIPT], engine=f"nvidia:{heard.get('model')}")
            error = ""
        elif heard.get("ok"):
            error = "no clear speech in this audio"
        elif not error:
            error = heard.get("error", "")
    if error:
        result["error"] = error
    if question and use_omni:
        asked = vision.listen(str(target), question)
        result["sound"] = asked.get("text", "") if asked.get("ok") else ""
        if not asked.get("ok"):
            result["sound_error"] = asked.get("error", "")
    return result


def _grab_frames(path, frame_count, frame_mode, every, vision_all, question):
    """Take frames from a video and read them. Returns (paths, text, seen)."""
    mode = (frame_mode or "spread").strip().lower()
    times = []
    if mode == "scene":
        pairs = scene_frames(path, count=max(frame_count, 24))
        times = [when for _file, when in pairs]
        paths = [file for file, _when in pairs]
    elif mode in ("dense", "every"):
        pairs = dense_frames(path, seconds_each=every, count=frame_count)
        times = [when for _file, when in pairs]
        paths = [file for file, _when in pairs]
    else:
        paths = frames(path, frame_count, "frame")
        total = _duration(path)
        step = total / (len(paths) + 1) if paths else 0
        times = [step * (index + 1) for index in range(len(paths))]
    if not paths:
        return [], "", ""
    text, seen = read_frames(
        paths,
        describe_first=not vision_all,
        times=times,
        describe="all" if vision_all else "first",
        question=question,
    )
    return paths, text, seen


def read(url, seconds=30, frame_count=4, lang="", audio=True, question="", frame_mode="spread", vision_frames=False, every=2.0):
    """Read one media URL fully: details, captions or audio transcript, and on-screen text.

    frame_mode: "spread" (a few frames), "dense" (every `every` seconds),
    "scene" (when the picture changes). vision_frames=True describes every frame.
    """
    result = {
        "ok": True,
        "url": url,
        "title": "",
        "uploader": "",
        "duration": None,
        "live": False,
        "description": "",
        "transcript": "",
        "transcript_source": "",
        "transcript_language": "",
        "transcript_chars": 0,
        "frames_text": "",
        "frames_seen": "",
        "frames": [],
        "notes": [],
    }
    info_data, error = info(url)
    if info_data is None:
        result.update(ok=False, error=error or "yt-dlp could not open this URL")
        return result
    result.update(
        title=info_data.get("title") or "",
        uploader=info_data.get("uploader") or info_data.get("channel") or info_data.get("creator") or "",
        duration=info_data.get("duration"),
        live=bool(info_data.get("is_live") or info_data.get("live_status") == "is_live"),
        description=(info_data.get("description") or "")[:8000],
    )
    if result["uploader"]:
        result["creator"] = result["uploader"]

    if result["live"]:
        seconds = max(10, min(int(seconds or 30), 300))
        path, clip_error = _download(url, prefix="live", live_seconds=seconds, info_data=info_data)
        live_shots = []
        if path:
            try:
                heard = transcribe(path, lang=lang, question=question)
                if heard.get("text"):
                    result.update(
                        transcript=heard["text"],
                        transcript_source=f"live_audio:{heard.get('engine')}",
                        transcript_language=heard.get("language", ""),
                        transcript_chars=len(heard["text"]),
                    )
                else:
                    result["notes"].append("Live audio could not be transcribed: " + str(heard.get("error") or "no speech")[:160])
                if heard.get("sound"):
                    result["sound"] = heard["sound"]
            finally:
                _release(path)
        else:
            result["notes"].append("Live stream could not be recorded: " + clip_error)
        if frame_count:
            live_shots = _live_frames(info_data, seconds, min(int(frame_count), MAX_FRAMES), "liveframe")
            if live_shots:
                text, seen = read_frames(
                    live_shots, describe_first=not vision_frames,
                    describe="all" if vision_frames else "first", question=question,
                )
                result["frames"] = [str(p) for p in live_shots]
                result["frames_text"] = text
                result["frames_seen"] = seen
        if path:
            delete_later([path] + live_shots)
        result["transcript"] = result["transcript"][:MAX_TRANSCRIPT]
        result["transcript_chars"] = len(result["transcript"])
        result["note"] = "Live stream: the last " + str(seconds) + " seconds were watched."
        return result

    sub_text, sub_source, sub_lang = subtitles_text(info_data, lang)
    if sub_text:
        result.update(
            transcript=sub_text[:MAX_TRANSCRIPT],
            transcript_source=sub_source,
            transcript_language=sub_lang,
            transcript_chars=len(sub_text[:MAX_TRANSCRIPT]),
        )
        # Captions answer the sound, but the picture still has to be watched.
        if frame_count:
            path, clip_error = _download(url, prefix="watch", info_data=info_data, with_video=True)
            if path:
                try:
                    paths, text, seen = _grab_frames(
                        path, frame_count, frame_mode, every, vision_frames, question
                    )
                    if paths:
                        result["frames"] = [str(p) for p in paths]
                        result["frames_text"] = text
                        result["frames_seen"] = seen
                        result["frames_count"] = len(paths)
                        result["frame_mode"] = frame_mode
                finally:
                    _release(path)
                    delete_later([path] + list(result.get("frames") or []))
            elif clip_error:
                result["notes"].append("Video could not be downloaded for frames: " + clip_error)
    elif audio or frame_count:
        path, clip_error = _download(url, prefix="watch", info_data=info_data, with_video=bool(frame_count))
        if path:
            try:
                if audio:
                    heard = transcribe(path, lang=lang, question=question)
                    if heard.get("text"):
                        result.update(
                            transcript=heard["text"],
                            transcript_source=heard.get("engine", ""),
                            transcript_language=heard.get("language", ""),
                            transcript_chars=len(heard["text"]),
                        )
                    else:
                        result["notes"].append("Audio could not be transcribed: " + str(heard.get("error") or "no speech found")[:160])
                    if heard.get("sound"):
                        result["sound"] = heard["sound"]
                if frame_count:
                    paths, text, seen = _grab_frames(
                        path, frame_count, frame_mode, every, vision_frames, question
                    )
                    if paths:
                        result["frames"] = [str(p) for p in paths]
                        result["frames_text"] = text
                        result["frames_seen"] = seen
                        result["frames_count"] = len(paths)
                        result["frame_mode"] = frame_mode
            finally:
                _release(path)
                delete_later([path] + list(result.get("frames") or []))
        elif clip_error:
            result["notes"].append("Media could not be downloaded: " + clip_error)
    else:
        result["notes"].append("No captions on this media. Set audio=true to transcribe its sound, or frames>0 to watch the picture.")
    result["transcript"] = (result["transcript"] or "")[:MAX_TRANSCRIPT]
    result["transcript_chars"] = len(result["transcript"])
    if not result["transcript"] and not result["frames_text"]:
        # Honesty: nothing from the sound or the picture was actually read, so the
        # call is not a success even if the page details came back.
        result["notes"].append("No transcript and no on-screen text found.")
        result["ok"] = False
        result.setdefault("error", "No transcript and no on-screen text were read (login wall, bot check or no captions).")
    return result
