"""Vision: built-in vision models look at a screenshot and tell the agent what it shows.

The loop model is a fast text model. When a screenshot is taken, `describe`
sends the image to a vision model (for example NVIDIA nemotron VL, Qwen VL,
Gemma 3) and returns a text description the loop model can read and act on.

Any OpenAI-compatible vision API works:
- `VISION_MODELS`: comma list of vision model names to try first.
- `VISION_PROVIDERS`: JSON list like LLM_PROVIDERS, if vision lives on another API.
- `LLM_VISION=0`: turn vision off (screenshots are then sent only to the owner).
"""
import base64
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from firebull import models

DEFAULT_QUESTION = (
    "Look at this browser screenshot carefully and describe it for an agent that cannot see images. "
    "Give: site name and page title, the main heading, visible menu items and buttons, important text and numbers, "
    "images or cards, forms and their fields, popups, ads and cookie banners, and any error or broken layout. "
    "Say clearly if a captcha, robot check, 'I am not a robot' box, image puzzle, Cloudflare check or access block is visible and which kind. "
    "Say if the page looks empty, half loaded, blocked or wrong. Be specific and short, max 12 lines."
)

OCR_QUESTION = (
    "Read all text in this image exactly as it appears. Keep line breaks, numbers and punctuation. "
    "Do not describe the picture and do not explain. Return only the text. "
    "If the image clearly shows a captcha or robot check, add one last line: CAPTCHA DETECTED: <kind>."
)

AUDIO_QUESTION = (
    "Transcribe all speech in this audio exactly as it is spoken. Keep the original language. "
    "Do not translate and do not explain. Return only the transcript."
)

CAPTCHA_QUESTION_HINT = "captcha"
AUDIO_MODELS = (
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
)
KNOWN = (
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
    "qwen/qwen4-35b-a3b",
    "google/gemma-3-12b-it",
    "google/gemma-3-4b-it",
    "meta/llama-3.2-11b-vision-instruct",
)

_picked = []

# Built-in local vision models that need no key and no internet once downloaded.
# Mirage (Cactus Compute) is small (~230 MB) and runs on CPU in under a second.
LOCAL = ("mirage",)
_mirage = None
_mirage_failed = None
_mirage_lock = None


def local_enabled():
    """VISION_LOCAL=0 turns the built-in local vision models off."""
    return os.environ.get("VISION_LOCAL", "1") != "0"


def _mirage_model():
    """Load the local Mirage vision model once per process. None when it is not installed."""
    global _mirage, _mirage_failed, _mirage_lock
    import threading

    if _mirage is not None:
        return _mirage
    if _mirage_failed:
        return None
    if _mirage_lock is None:
        _mirage_lock = threading.Lock()
    with _mirage_lock:
        if _mirage is not None:
            return _mirage
        try:
            import cactus

            _mirage = cactus.Mirage()
            return _mirage
        except Exception as error:
            _mirage_failed = str(error)[:200]
            return None


def _mirage_text(result):
    """Turn Mirage's structured JSON into plain lines a text model can read."""
    parts = []
    scene = result.get("scene") or {}
    if isinstance(scene, dict) and scene:
        parts.append("scene: " + ", ".join(f"{k}: {v}" for k, v in list(scene.items())[:6]))
    texts = []
    for item in result.get("text") or []:
        value = (item.get("string") or "").strip() if isinstance(item, dict) else str(item).strip()
        if value and value not in texts:
            texts.append(value)
    if texts:
        parts.append("text on screen: " + " | ".join(texts[:40]))
    names = []
    for obj in result.get("objects") or []:
        if not isinstance(obj, dict):
            continue
        label = obj.get("name") or ""
        if not label or label in names:
            continue
        desc = obj.get("description") or {}
        extra = ""
        if isinstance(desc, dict) and desc:
            extra = " (" + ", ".join(f"{k}={v}" for k, v in list(desc.items())[:4]) + ")"
        names.append(f"{label}{extra} [{obj.get('position') or '?'}]")
    if names:
        parts.append("objects: " + "; ".join(names[:25]))
    relations = []
    for rel in result.get("relations") or []:
        if isinstance(rel, dict):
            relations.append(str(rel.get("relation") or rel))
        else:
            relations.append(str(rel))
    if relations:
        parts.append("relations: " + "; ".join(relations[:15]))
    events = []
    for ev in result.get("events") or []:
        events.append(str(ev))
    if events:
        parts.append("events: " + "; ".join(events[:10]))
    reasoning = result.get("reasoning")
    if reasoning:
        parts.append("summary: " + str(reasoning)[:600])
    return "\n".join(parts)


def local_describe(image_path, question=""):
    """Describe an image with the built-in local model (Mirage). No API key needed."""
    model = _mirage_model()
    if model is None:
        return {"ok": False, "error": _mirage_failed or "Local vision model is not installed (pip install cactus-compute)."}
    try:
        options = {}
        if question:
            options["keywords"] = question
        result = model.describe(str(image_path), **options) if options else model.describe(str(image_path))
    except Exception as error:
        return {"ok": False, "error": f"Mirage failed: {str(error)[:200]}"}
    text = _mirage_text(result if isinstance(result, dict) else {})
    if not text:
        return {"ok": False, "error": "Mirage returned no description."}
    return {"ok": True, "model": "mirage (local)", "description": text[:3000]}


def enabled():
    return os.environ.get("LLM_VISION", "1") != "0"


def _providers():
    """APIs that can look at images: VISION_PROVIDERS first, then the chat APIs."""
    rows = []
    raw = os.environ.get("VISION_PROVIDERS", "").strip()
    if raw:
        try:
            data = json.loads(raw)
        except ValueError:
            data = []
        for row in data if isinstance(data, list) else []:
            if isinstance(row, dict) and row.get("base_url"):
                rows.append(
                    {
                        "base_url": row["base_url"].strip().rstrip("/"),
                        "api_key": (row.get("api_key") or "").strip(),
                        "model": (row.get("model") or "").strip(),
                        "name": row.get("name") or row["base_url"],
                    }
                )
        if rows:
            return rows
    try:
        from firebull.llm import providers

        return providers()
    except Exception:
        return []


def _models(provider):
    """Vision model names for one API, best first. `_picked` wins."""
    prefer = [name.strip() for name in (os.environ.get("VISION_MODELS") or "").split(",") if name.strip()]
    listed = models.list_models(provider["base_url"], provider["api_key"])
    rows = _picked_from_cache() + prefer + list(KNOWN) + models.vision_rank(listed)
    names = [name for name in dict.fromkeys(rows) if name]
    if listed:
        known = set(listed)
        names = [name for name in names if name in known or name in prefer or name in _picked_from_cache()]
    tries = max(1, int(os.environ.get("VISION_TRIES") or 3))
    return names[:tries]


def _picked_from_cache():
    return list(_picked)


def _remember(model):
    if model in _picked:
        _picked.remove(model)
    _picked.insert(0, model)
    del _picked[3:]


def _headers(provider):
    headers = {"Content-Type": "application/json"}
    if provider["api_key"]:
        headers["Authorization"] = f"Bearer {provider['api_key']}"
    return headers


def _ask(provider, model, data_url, prompt, timeout):
    body = {
        "model": model,
        "temperature": 0.1,
        "max_tokens": int(os.environ.get("VISION_MAX_TOKENS") or 700),
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }
    request = urllib.request.Request(
        provider["base_url"] + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers=_headers(provider),
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.load(response)
    message = data["choices"][0]["message"]
    text = (message.get("content") or "").strip()
    if not text:
        text = (message.get("reasoning_content") or "").strip()
    return text


_ocr_engine = None
_ocr_lock = None


def _local_ocr(path):
    """Read text on this machine: tesseract if installed, else rapidocr (pip).

    Returns (engine, text, reason): reason is '' when an engine worked, otherwise the
    plain reason no engine ran (missing module, missing binary, engine error), so the
    OCR tool can say why it could not read the image instead of failing silently.
    """
    import importlib.util
    import shutil
    import subprocess

    binary = shutil.which("tesseract")
    if binary:
        try:
            done = subprocess.run(
                [binary, str(path), "stdout"],
                capture_output=True,
                text=True,
                timeout=int(os.environ.get("OCR_TIMEOUT") or 60),
            )
            text = (done.stdout or "").strip()
            if text:
                return "tesseract", text, ""
            reason = "tesseract ran but found no text"
        except (OSError, subprocess.SubprocessError) as error:
            reason = "tesseract failed: " + str(error)[:120]
    else:
        reason = "tesseract is not installed"

    if importlib.util.find_spec("rapidocr_onnxruntime") is None:
        # Auto-install once when the owner lets us (OCR_AUTO_INSTALL, default on).
        auto = (os.environ.get("OCR_AUTO_INSTALL") or "1").strip().lower() not in ("0", "false", "no", "off")
        if auto:
            import subprocess

            try:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--quiet", "rapidocr_onnxruntime", "opencv-python-headless"],
                    capture_output=True, text=True, timeout=int(os.environ.get("OCR_INSTALL_TIMEOUT") or 240),
                )
            except Exception:
                pass
            importlib.invalidate_caches()
    if importlib.util.find_spec("rapidocr_onnxruntime") is None:
        return None, "", reason + ", and rapidocr_onnxruntime is not installed (pip install rapidocr-onnxruntime)"
    try:
        global _ocr_engine, _ocr_lock
        import threading

        from rapidocr_onnxruntime import RapidOCR

        if _ocr_lock is None:
            _ocr_lock = threading.Lock()
        with _ocr_lock:
            if _ocr_engine is None:
                _ocr_engine = RapidOCR()
            rows, _ = _ocr_engine(str(path))
        text = "\n".join(str(row[1]) for row in (rows or []) if len(row) > 1 and row[1]).strip()
        if text:
            return "rapidocr", text, ""
        return None, "", "rapidocr ran but found no text"
    except Exception as error:
        return None, "", f"rapidocr failed: {str(error)[:120]}"


def ocr(image_path):
    """Read the text in an image. Local OCR first (tesseract or rapidocr), then a vision model."""
    path = Path(str(image_path or ""))
    if not path.is_file():
        return {"ok": False, "error": f"Image not found: {image_path}"}
    engine, text, reason = _local_ocr(path)
    if text:
        return {"ok": True, "engine": engine, "text": text[:20000]}
    if not enabled():
        return {
            "ok": False,
            "error": f"No local OCR worked ({reason}) and vision is off (LLM_VISION=0).",
            "note": "Install with shell: pip install rapidocr_onnxruntime opencv-python-headless, or set LLM_VISION=1.",
        }
    seen = describe(str(path), OCR_QUESTION)
    if not seen.get("ok"):
        return seen
    return {"ok": True, "engine": f"vision:{seen.get('model')}", "text": seen.get("description", "")}


def classify_captcha(image_path):
    """Ask a vision model whether an image shows a captcha and which kind."""
    question = (
        "Is there a captcha, robot check, image puzzle, Cloudflare check or access block in this image? "
        "Answer in one short line: NO CAPTCHA, or YES CAPTCHA: <kind> at <where>, plus one line on what the page wants."
    )
    return describe(image_path, question)


def listen(audio_path, question=""):
    """Hear an audio file: speech transcript or a sound description, via an audio model (NVIDIA omni).

    Returns {"ok": True, "model": ..., "text": ...} or {"ok": False, "error": ...}.
    """
    path = Path(str(audio_path or ""))
    if not path.is_file():
        return {"ok": False, "error": f"Audio not found: {audio_path}"}
    try:
        import base64
        from firebull.system import ffmpeg

        data = path.read_bytes()
        fmt = path.suffix.lower().lstrip(".") or "wav"
        if fmt not in ("wav", "mp3"):
            binary = ffmpeg()
            if not binary:
                return {"ok": False, "error": "ffmpeg not found, cannot read this audio format."}
            import subprocess
            import tempfile

            limit = int(os.environ.get("AUDIO_MAX_SECONDS") or 240)
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                out = tmp.name
            done = subprocess.run(
                [binary, "-y", "-hide_banner", "-loglevel", "error", "-t", str(limit), "-i", str(path),
                 "-vn", "-ac", "1", "-ar", "16000", out],
                capture_output=True, text=True, timeout=max(60, limit + 60),
            )
            if done.returncode != 0 or not Path(out).is_file():
                return {"ok": False, "error": "Could not convert the audio: " + (done.stderr or "")[-160:]}
            data = Path(out).read_bytes()
            Path(out).unlink(missing_ok=True)
            fmt = "wav"
        encoded = base64.b64encode(data).decode("ascii")
    except OSError as error:
        return {"ok": False, "error": f"Cannot read audio: {error}"}
    prompt = question or AUDIO_QUESTION
    if fmt != "wav":
        prompt += " (audio format: " + fmt + ")"
    wanted = [name.strip() for name in (os.environ.get("AUDIO_MODEL") or "").split(",") if name.strip()]
    names = wanted + list(AUDIO_MODELS)
    timeout = int(os.environ.get("AUDIO_TIMEOUT") or 90)
    errors = []
    for provider in _providers():
        for model in dict.fromkeys(names):
            body = {
                "model": model,
                "temperature": 0.1,
                "max_tokens": int(os.environ.get("AUDIO_MAX_TOKENS") or 1200),
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "input_audio", "input_audio": {"data": encoded, "format": fmt}},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            }
            request = urllib.request.Request(
                provider["base_url"] + "/chat/completions",
                data=json.dumps(body).encode("utf-8"),
                headers=_headers(provider),
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    data_json = json.load(response)
                message = data_json["choices"][0]["message"]
                text = (message.get("content") or "").strip()
                if not text:
                    text = (message.get("reasoning_content") or "").strip()
                if text:
                    return {"ok": True, "model": model, "text": text[:30000]}
                errors.append(f"{model}: empty reply")
            except urllib.error.HTTPError as error:
                detail = error.read().decode("utf-8", "replace")[:160]
                errors.append(f"{model}: HTTP {error.code} {detail}")
                if error.code in (401, 403):
                    break
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                errors.append(f"{model}: {getattr(error, 'reason', error)}")
            except (ValueError, KeyError, IndexError) as error:
                errors.append(f"{model}: bad reply {error}")
    seen = "; ".join(errors[-3:]) or "no audio model configured"
    return {"ok": False, "error": seen[:500]}


def describe(image_path, question=""):
    """One vision model looks at an image and returns what it sees.

    Returns {"ok": True, "model": ..., "description": ...} or
    {"ok": False, "error": ..., "note": ...}.
    """
    path = Path(str(image_path or ""))
    if not path.is_file():
        return {"ok": False, "error": f"Image not found: {image_path}"}
    # Built-in local model first: free, fast, no key, no rate limit.
    if local_enabled():
        local = local_describe(str(path), question)
        if local.get("ok"):
            return local
    kind = mimetypes.guess_type(str(path))[0] or "image/png"
    if not kind.startswith("image/"):
        return {"ok": False, "error": f"Not an image: {path.name}"}
    try:
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError as error:
        return {"ok": False, "error": f"Cannot read image: {error}"}
    data_url = f"data:{kind};base64,{encoded}"
    prompt = DEFAULT_QUESTION
    if question:
        prompt += "\nThe agent asks: " + question
    timeout = int(os.environ.get("VISION_TIMEOUT") or 60)
    errors = []
    for provider in _providers():
        blocked = False
        for model in _models(provider):
            for attempt in range(2):
                try:
                    text = _ask(provider, model, data_url, prompt, timeout)
                except urllib.error.HTTPError as error:
                    detail = error.read().decode("utf-8", "replace")[:160]
                    errors.append(f"{model}: HTTP {error.code} {detail}")
                    if error.code in (401, 402, 403):
                        blocked = True
                        break
                    if error.code in (429, 500, 502, 503, 504) and attempt == 0:
                        time.sleep(2)
                        continue
                    break
                except (urllib.error.URLError, TimeoutError, OSError) as error:
                    errors.append(f"{model}: {getattr(error, 'reason', error)}")
                    break
                except (ValueError, KeyError, IndexError) as error:
                    errors.append(f"{model}: bad reply {error}")
                    break
                if text:
                    _remember(model)
                    return {"ok": True, "model": model, "description": text[:3000]}
                errors.append(f"{model}: empty reply")
                break
            if blocked:
                break
        if blocked:
            continue
    seen = "; ".join(errors[-3:]) or "no vision model configured"
    return {
        "ok": False,
        "error": seen[:500],
        "note": "The vision model could not look at the image right now. Use browser action 'text' for the full page text, `ocr` for text in the image, or `watch` for videos and audio. Try the vision model again in a minute.",
    }
