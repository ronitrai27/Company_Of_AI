"""First Sarvam text-to-speech call: one line, one voice, saved as WAV, with timing.

Run from agent/voice/tests:
    uv run --env-file ../../../.env python sarvam_tts_first.py
"""

import base64
import os
import time
from pathlib import Path

from sarvamai import SarvamAI

TEXT = "Hi, I'm Mira from the marketing team. The September channel plan is drafted and needs your approval."
MODEL = "bulbul:v3"
SPEAKER = "priya"
LANGUAGE = "en-IN"

OUT_DIR = Path(__file__).parent / "out"


def main() -> None:
    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"])

    start = time.perf_counter()
    response = client.text_to_speech.convert(
        text=TEXT,
        language_code=LANGUAGE,
        speaker=SPEAKER,
        model=MODEL,
    )
    elapsed_ms = (time.perf_counter() - start) * 1000

    audio = b"".join(base64.b64decode(chunk) for chunk in response.audios)
    OUT_DIR.mkdir(exist_ok=True)
    out_file = OUT_DIR / f"first_{MODEL.replace(':', '-')}_{SPEAKER}.wav"
    out_file.write_bytes(audio)

    print(f"model={MODEL} speaker={SPEAKER} lang={LANGUAGE}")
    print(f"chars={len(TEXT)} request_ms={elapsed_ms:.0f} bytes={len(audio)}")
    print(f"request_id={response.request_id}")
    print(f"saved {out_file}")


if __name__ == "__main__":
    main()
