"""Model discovery: ask the API which models exist, rank them, probe them, cache the pick.

The agent does not need a hand-typed model name. It can list the models of any
OpenAI-compatible API (NVIDIA NIM, Groq, OpenRouter, a local server), drop the
ones that cannot chat or call tools, try the best few, and remember the winner
in workspace/models.json.
"""
import json
import os
import queue
import threading
import time
import urllib.error
import urllib.request

from firebull.paths import WS

CACHE = WS / "models.json"
TTL = int(os.environ.get("LLM_MODEL_TTL") or 12 * 3600)

# Models that cannot chat with tools: embeddings, rerankers, guards, images, speech.
DENY = (
    "embed", "rerank", "retriev", "guard", "safety", "moderation", "pii", "reward",
    "classif", "whisper", "tts", "speech", "ocr", "diffusion", "flux", "sdxl",
    "stable-diff", "detector", "parse", "deplot", "kosmos", "audio", "video", "lip",
)
# Words that usually mean a capable chat model.
GOOD = ("instruct", "chat", "nemotron", "kimi", "deepseek", "gpt-oss", "llama-3", "llama3",
        "qwen", "mistral", "glm", "gemma", "minimax", "phi")
BIG = ("pro", "-70b", "30b", "32b", "34b", "8x", "27b", "24b", "22b")
SMALL = ("0.5b", "1b", "-2b", "3b", "-4b", "7b", "tiny", "nano")
# Models bigger than 70B are slow and rarely the best chat pick.
HUGE = ("72b", "100b", "120b", "235b", "405b")
# Vision / omni models are for images and audio, not for fast chat.
CHAT_VISION = ("-vl", "vl-", "vision", "omni", "multimodal", "pixtral", "llava")
# Fast chat models: first word comes quickly.
FAST = ("lightning", "flash", "mini", "turbo", "fast")

_memory = {}


def _get(url, key, timeout=20):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _post(url, key, body, timeout=10):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def rank(ids):
    """Best chat models first. `LLM_PREFER` puts exact names on top."""
    prefer = [name.strip() for name in (os.environ.get("LLM_PREFER") or "").split(",") if name.strip()]
    scored = []
    for name in ids:
        low = name.lower()
        if any(bad in low for bad in DENY):
            continue
        score = 0
        if name in prefer:
            score += 100 - prefer.index(name)
        score += sum(2 for word in GOOD if word in low)
        score += sum(2 for word in BIG if word in low)
        score -= sum(3 for word in SMALL if word in low)
        score -= sum(10 for word in HUGE if word in low)
        if any(word in low for word in CHAT_VISION):
            score -= 8
        score += sum(6 for word in FAST if word in low)
        scored.append((score, name))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [name for _, name in scored]


# Words that usually mean a vision model: it can look at screenshots and photos.
VISION_GOOD = ("-vl", "vl-", "vision", "gemma-3", "qwen", "pixtral", "llava", "internvl", "omni", "multimodal", "maverick", "scout")


def vision_rank(ids):
    """Vision models first. `VISION_MODELS` puts exact names on top."""
    prefer = [name.strip() for name in (os.environ.get("VISION_MODELS") or "").split(",") if name.strip()]
    scored = []
    for name in ids:
        low = name.lower()
        if any(bad in low for bad in ("embed", "rerank", "guard", "safety", "clip", "detector", "speech", "tts", "ocr", "video")):
            continue
        if not any(word in low for word in VISION_GOOD):
            continue
        score = 0
        if name in prefer:
            score += 100 - prefer.index(name)
        if "-vl" in low or "vision" in low:
            score += 6
        score += sum(2 for word in BIG if word in low)
        score -= sum(3 for word in SMALL if word in low)
        if "gemma-3-4b" in low:
            score -= 4
        scored.append((score, name))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [name for _, name in scored]


def list_models(base_url, key="", timeout=20):
    """Model ids of one API. Falls back to the cached list when the call fails."""
    stamp = _memory.get(base_url)
    if stamp and time.time() - stamp["at"] < TTL:
        return stamp["ids"]
    try:
        data = _get(base_url.rstrip("/") + "/models", key, timeout)
        ids = [row.get("id") for row in data.get("data", []) if isinstance(row, dict) and row.get("id")]
    except (urllib.error.URLError, ValueError, KeyError, OSError):
        ids = _cached().get("lists", {}).get(base_url, [])
    _memory[base_url] = {"ids": ids, "at": time.time()}
    return ids


def _cached():
    try:
        data = json.loads(CACHE.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data):
    WS.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=1))


def picked(base_url):
    """The model this API last answered with, or ""."""
    row = _cached().get("picked", {}).get(base_url) or {}
    if row.get("model") and time.time() - (row.get("at") or 0) < TTL:
        return row["model"]
    return ""


def remember(base_url, model):
    data = _cached()
    data.setdefault("picked", {})[base_url] = {"model": model, "at": time.time()}
    known = _memory.get(base_url, {}).get("ids")
    if known:
        data.setdefault("lists", {})[base_url] = known
    _save(data)


def candidates(base_url, key="", limit=6):
    """Ranked model names to try on one API, cached pick first."""
    chosen = picked(base_url)
    ranked = rank(list_models(base_url, key))[: max(limit, 1)]
    if chosen and chosen not in ranked:
        ranked.insert(0, chosen)
    elif chosen:
        ranked.remove(chosen)
        ranked.insert(0, chosen)
    return ranked


def probe(base_url, key, model, timeout=10):
    """True when this model answers a small tool call."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": "Say ok."}],
        "max_tokens": 32,
        "temperature": 0,
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "noop",
                    "description": "Does nothing.",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
    }
    try:
        data = _post(base_url.rstrip("/") + "/chat/completions", key, body, timeout)
    except (urllib.error.URLError, ValueError, KeyError, OSError):
        return False
    return bool(data.get("choices"))


def pick(base_url, key="", skip=(), tries=3):
    """Probe the top models at the same time and remember the first that works."""
    names = [name for name in candidates(base_url, key)[: max(tries, 1)] if name not in skip]
    if not names:
        return ""
    results = queue.Queue()

    def worker(model):
        try:
            ok = probe(base_url, key, model)
        except Exception:
            ok = False
        results.put((model, ok))

    for model in names:
        threading.Thread(target=worker, args=(model,), daemon=True).start()
    for _ in names:
        try:
            model, ok = results.get(timeout=12)
        except queue.Empty:
            continue
        if ok:
            remember(base_url, model)
            return model
    return ""
