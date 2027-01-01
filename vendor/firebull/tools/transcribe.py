"""Transcribe tool: full speech-to-text of an audio or video file, voice note or media URL."""
from firebull.registry import register


@register(
    "transcribe",
    "Transcribe the speech in an audio or video file (voice note, recording, mp3, mp4, wav) or in a media URL. "
    "Runs speech-to-text on this machine, and uses NVIDIA's audio model when local speech-to-text is not available. "
    "Give `question` to also ask about the sound itself (music, background noise). Returns the full text.",
    {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Path of an audio or video file."},
            "url": {"type": "string", "description": "Media URL or page to read the audio from."},
            "lang": {"type": "string", "description": "Language hint like hi or en. Optional; auto-detected."},
            "question": {"type": "string", "description": "Optional question about the sound, like 'what music is playing?'."},
            "seconds": {"type": "integer", "description": "For a live stream URL: how many seconds to record. Default 30."},
        },
    },
)
def transcribe(args):
    from firebull import media
    from firebull.paths import WS

    path = (args.get("path") or "").strip()
    url = (args.get("url") or "").strip()
    lang = (args.get("lang") or "").strip()
    question = (args.get("question") or "").strip()
    if path:
        target = __import__("pathlib").Path(path)
        if not target.is_absolute():
            target = WS / target
        return media.transcribe(target, lang=lang, question=question)
    if url:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        result = media.read(url, seconds=int(args.get("seconds") or 30), frame_count=0, lang=lang, audio=True, question=question)
        if not result.get("ok"):
            return result
        out = {
            "ok": bool(result.get("transcript")),
            "url": url,
            "title": result.get("title", ""),
            "transcript": result.get("transcript", ""),
            "transcript_source": result.get("transcript_source", ""),
            "transcript_language": result.get("transcript_language", ""),
            "transcript_chars": result.get("transcript_chars", 0),
            "notes": result.get("notes", []),
        }
        if result.get("sound"):
            out["sound"] = result["sound"]
        return out
    return {"ok": False, "error": "Give an audio file `path` or a media `url`."}
