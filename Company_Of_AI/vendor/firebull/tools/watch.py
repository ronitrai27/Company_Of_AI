"""Watch tool: read a video, reel, live stream or media page completely.

It takes the page that is open in the browser (or a URL), uses the page's own
cookies, gets captions or transcribes the audio fully, and reads text on the
video frames with OCR. Works for YouTube, Instagram reels, TikTok, Facebook,
X, Vimeo and any page with a video or audio element.
"""
import time

from firebull import media
from firebull.registry import register
from firebull.text import clip


def _page_media(page):
    """Media elements on the open page: their source, duration and caption cues."""
    script = r"""
    () => {
      const out = {url: location.href, title: document.title, items: []};
      const nodes = Array.from(document.querySelectorAll('video, audio'));
      for (const el of nodes) {
        const tracks = [];
        const tt = el.textTracks || [];
        for (const t of tt) {
          if (t.kind !== 'subtitles' && t.kind !== 'captions') continue;
          let cues = [];
          try {
            const list = t.cues;
            if (list) for (let i = 0; i < list.length && i < 4000; i++) cues.push(list[i].text);
          } catch (e) {}
          tracks.push({label: t.label || '', language: t.language || '', kind: t.kind, cues: cues});
        }
        const sources = Array.from(el.querySelectorAll('source')).map(s => s.src).filter(Boolean);
        out.items.push({
          tag: el.tagName.toLowerCase(),
          src: el.currentSrc || el.src || (sources[0] || ''),
          sources: sources,
          duration: isFinite(el.duration) ? el.duration : null,
          videoWidth: el.videoWidth || 0,
          tracks: tracks,
          poster: el.poster || '',
        });
      }
      const meta = {};
      for (const m of document.querySelectorAll('meta[property], meta[name]')) {
        const key = m.getAttribute('property') || m.getAttribute('name') || '';
        const val = m.getAttribute('content') || '';
        if (/og:(title|description|video|audio)|twitter:(title|description)/i.test(key) && val) meta[key] = val.slice(0, 2000);
      }
      out.meta = meta;
      return out;
    }
    """
    try:
        return page.evaluate(script)
    except Exception as error:
        return {"url": "", "title": "", "items": [], "meta": {}, "error": str(error)[:160]}



def _bounded(fn, timeout, args, default):
    """Run a slow call in a worker thread and give up after `timeout` seconds with a clear result."""
    import threading

    box = {}

    def run():
        try:
            box["value"] = fn(*args)
        except Exception as error:
            box["error"] = str(error)[:300]

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(max(1, float(timeout)))
    if worker.is_alive():
        return dict(default)
    return box.get("value", dict(default))


@register(
    "watch",
    "Watch and read a video, reel, live stream or audio page completely, like a person does. "
    "Give `url` (YouTube, Instagram reel, TikTok, Facebook, X, Vimeo, any video/audio page or direct media link). "
    "Without `url` it reads the page that is open in the browser. It returns the title, description, the full "
    "transcript (captions when the site has them, otherwise speech-to-text of the whole audio), and text seen "
    "on the video frames. Live streams are recorded for `seconds` and that part is transcribed. "
    "No length limit on the transcript. If the site blocks direct access, it opens the page and downloads "
    "the video for watching; that file is deleted automatically after a short time.",
    {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "Media page or link. Optional when a page is already open."},
            "seconds": {"type": "integer", "description": "For a live stream: how many seconds to record and transcribe. Default 30."},
            "frames": {"type": "integer", "description": "How many video frames to read for on-screen text. Default 4. 0 turns frames off."},
            "frame_mode": {"type": "string", "enum": ["spread", "dense", "scene"],
                           "description": "How to pick frames: 'spread' (a few across the video), 'dense' (every `every` seconds, up to 60), "
                                          "'scene' (whenever the picture changes). Use 'dense' for a video you must follow closely."},
            "every": {"type": "number", "description": "With frame_mode 'dense': one frame every this many seconds. Default 2."},
            "vision_frames": {"type": "boolean", "description": "Describe EVERY frame with the local vision model, not just the first. Slower but sees people, actions and layout."},
            "lang": {"type": "string", "description": "Caption or speech language hint, like hi or en. Optional; auto-detected when empty."},
            "audio": {"type": "boolean", "description": "Transcribe the sound when there are no captions. Default true."},
            "question": {"type": "string", "description": "Optional: ask the audio model about the sound itself, like 'what music or sounds are there?'."},
            "timeout": {"type": "integer", "description": "Overall limit in seconds. Default 240; a slow or huge video returns a clear timeout error instead of hanging."},
        },
    },
)
def watch(args):
    from firebull.tools import browser

    url = (args.get("url") or "").strip()
    seconds = int(args.get("seconds") or 30)
    frame_mode = (args.get("frame_mode") or "spread").strip().lower()
    frame_count = args.get("frames")
    if frame_count is None:
        frame_count = 24 if frame_mode in ("dense", "scene") else 4
    frame_count = int(frame_count)
    lang = (args.get("lang") or "").strip()
    audio = args.get("audio", True) is not False
    question = (args.get("question") or "").strip()
    every = float(args.get("every") or 2.0)
    vision_frames = bool(args.get("vision_frames"))

    page = None
    page_info = None
    if url:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if browser.has_page():
            try:
                browser.export_cookies()
            except Exception:
                pass
    else:
        if not browser.has_page():
            return {"ok": False, "error": "No page is open and no url was given. Open a page or give a media url."}
        page = browser.current_page()
        page_info = _page_media(page)
        url = page_info.get("url") or ""
        if not url.startswith(("http://", "https://")):
            return {"ok": False, "error": "The open page is not a web page. Give a media url."}
        browser.export_cookies()

    timeout = max(15, min(int(args.get("timeout") or 240), 1800))
    deadline = time.time() + timeout
    result = _bounded(media.read, timeout,
                      (url, seconds, frame_count, lang, audio, question, frame_mode, vision_frames, every),
                      {"ok": False, "url": url, "notes": [], "error": f"watch timed out after {timeout}s"})

    # yt-dlp was blocked (login, bot check) or found nothing: read the real page,
    # refresh its cookies, then try again. When the site does not give the stream
    # directly, the page's own media is downloaded to workspace/media, watched,
    # and deleted by itself after MEDIA_KEEP_MINUTES.
    missing = not result.get("ok") or not (result.get("transcript") or result.get("frames_text"))
    if missing:
        opened = None
        try:
            opened = browser.browser_tool({"action": "open", "url": url})
        except Exception as error:
            opened = {"ok": False, "error": str(error)[:160]}
        if opened and opened.get("ok"):
            page = browser.current_page()
            page_info = _page_media(page)
            browser.export_cookies()
            again = _bounded(media.read, max(15, deadline - time.time()),
                            (url, seconds, frame_count, lang, audio, question, frame_mode, vision_frames, every),
                            {"ok": False, "url": url, "notes": [], "error": "watch timed out"})
            if again.get("ok"):
                result = again
            else:
                result["page_opened"] = True
        if not result.get("ok") or not (result.get("transcript") or result.get("frames_text")):
            result.update(_read_page(page, page_info, args, opened) if page_info else {"ok": False})

    if page_info is None and browser.has_page():
        try:
            page_info = _page_media(browser.current_page())
        except Exception:
            page_info = None
    if page_info and not result.get("title"):
        result["title"] = page_info.get("title") or ""
    if page_info:
        result["page_url"] = page_info.get("url") or url
        meta = page_info.get("meta") or {}
        if meta and not result.get("description"):
            result["description"] = clip(meta.get("og:description") or meta.get("description") or "", 4000)
        if page_info.get("items"):
            result["media_elements"] = [
                {"tag": item.get("tag"), "duration": item.get("duration"), "has_audio_tracks": bool(item.get("tracks"))}
                for item in page_info["items"][:6]
            ]
    result["url"] = url
    if time.time() > deadline and not (result.get("transcript") or result.get("frames_text")):
        result["ok"] = False
        result.setdefault("error", f"watch did not finish within {timeout}s")
        result["timed_out"] = True
    return result


def _read_page(page, page_info, args, opened):
    """Fallback: read the open page with the browser itself (text, captions, media src)."""
    out = {"ok": True, "url": page_info.get("url", ""), "title": page_info.get("title", ""), "notes": []}
    if opened and opened.get("captcha", {}).get("found"):
        out["captcha"] = opened["captcha"]
        out["notes"].append("The page shows a captcha or security check. Use browser action 'solve_captcha'.")
    try:
        text = page.inner_text("body")
    except Exception:
        text = ""
    out["page_text"] = (text or "")[:20000]
    cues = []
    for item in page_info.get("items") or []:
        for track in item.get("tracks") or []:
            if track.get("cues"):
                cues.append(" ".join(cue.strip() for cue in track["cues"] if cue.strip()))
    if cues:
        transcript = "\n".join(cues)[:media.MAX_TRANSCRIPT]
        out["transcript"] = transcript
        out["transcript_source"] = "browser_captions"
        out["transcript_chars"] = len(transcript)
    meta = page_info.get("meta") or {}
    out["description"] = clip(meta.get("og:description") or meta.get("description") or "", 4000)
    if not out.get("transcript"):
        sources = []
        for item in page_info.get("items") or []:
            for src in [item.get("src")] + list(item.get("sources") or []):
                if src and src.startswith(("http://", "https://")) and src not in sources:
                    sources.append(src)
        for src in sources[:2]:
            again = media.read(src, frame_count=int(args.get("frames", 4)), lang=args.get("lang", ""), audio=args.get("audio", True) is not False)
            if again.get("ok") and (again.get("transcript") or again.get("frames_text")):
                again["transcript_source"] = (again.get("transcript_source") or "") + " (page media src)"
                out.update({k: v for k, v in again.items() if k not in ("url", "notes")})
                break
    if not out.get("transcript") and not out.get("frames_text"):
        out["notes"].append(
            "The site did not give its media to the reader (login wall, bot check or protected stream). "
            "The page text is included. Log in once in the browser so its cookies work, or try again later."
        )
        # Honesty: only the page text came back, the video itself was not read.
        out["ok"] = False
        out.setdefault("error", "The video itself was not read: the site blocked the media (login, captcha or bot check).")
    return out

