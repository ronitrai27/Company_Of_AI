"""Benchmark Sarvam TTS: standard REST vs HTTP streaming vs WebSocket streaming.

What each number means (all in ms, measured on this machine with time.perf_counter):
- connect : WebSocket handshake + open (WebSocket mode only; HTTP modes reuse a warm client)
- ttfa    : time to first audio = request sent -> first audio bytes received.
            This is what the listener feels. For REST it equals total, because REST
            returns nothing until the whole clip is ready.
- total   : request sent -> last audio bytes received.

Fairness: same text, model, speaker, language and codec (mp3, 22050 Hz) in every mode.
One warm-up call per mode is made first and not counted.

Run from agent/voice/tests:
    uv run --env-file ../../../.env python sarvam_tts_bench.py [runs]
"""

import asyncio
import base64
import os
import statistics
import sys
import time

from sarvamai import AsyncSarvamAI, SarvamAI
from sarvamai.types.audio_output import AudioOutput
from sarvamai.types.error_response import ErrorResponse
from sarvamai.types.event_response import EventResponse

TEXT = "Hi, I'm Mira from the marketing team. The September channel plan is drafted and needs your approval."
MODEL = "bulbul:v3"
SPEAKER = "priya"
LANGUAGE = "en-IN"
CODEC = "mp3"
SAMPLE_RATE = 22050
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 12

KEY = os.environ["SARVAM_API_KEY"]


def ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def run_rest(client: SarvamAI) -> dict[str, float]:
    t0 = time.perf_counter()
    resp = client.text_to_speech.convert(
        text=TEXT, language_code=LANGUAGE, speaker=SPEAKER, model=MODEL,
        output_audio_codec=CODEC, speech_sample_rate=SAMPLE_RATE,
    )
    total = ms(t0)
    size = sum(len(base64.b64decode(a)) for a in resp.audios)
    return {"ttfa": total, "total": total, "bytes": size}


def run_http_stream(client: SarvamAI) -> dict[str, float]:
    t0 = time.perf_counter()
    ttfa = None
    size = 0
    for chunk in client.text_to_speech.convert_stream(
        text=TEXT, language_code=LANGUAGE, speaker=SPEAKER, model=MODEL,
        output_audio_codec=CODEC, speech_sample_rate=SAMPLE_RATE,
    ):
        if chunk and ttfa is None:
            ttfa = ms(t0)
        size += len(chunk)
    return {"ttfa": ttfa or float("nan"), "total": ms(t0), "bytes": size}


async def run_ws(client: AsyncSarvamAI) -> dict[str, float]:
    t_connect = time.perf_counter()
    async with client.text_to_speech_streaming.connect(model=MODEL, send_completion_event="true") as ws:
        connect = ms(t_connect)
        await ws.configure(
            target_language_code=LANGUAGE, speaker=SPEAKER,
            output_audio_codec=CODEC, speech_sample_rate=SAMPLE_RATE,
        )
        t0 = time.perf_counter()
        await ws.convert(TEXT)
        await ws.flush()
        ttfa = None
        size = 0
        total = float("nan")
        async for msg in ws:
            if isinstance(msg, AudioOutput):
                if ttfa is None:
                    ttfa = ms(t0)
                size += len(base64.b64decode(msg.data.audio))
                total = ms(t0)
            elif isinstance(msg, EventResponse) and msg.data.event_type == "final":
                break
            elif isinstance(msg, ErrorResponse):
                raise RuntimeError(f"WebSocket error: {msg}")
    return {"connect": connect, "ttfa": ttfa or float("nan"), "total": total, "bytes": size}


def summary(name: str, rows: list[dict[str, float]]) -> list[str]:
    lines = [f"{name}  (n={len(rows)})"]
    for key in ("connect", "ttfa", "total"):
        vals = sorted(r[key] for r in rows if key in r)
        if not vals:
            continue
        p95 = statistics.quantiles(vals, n=20, method="inclusive")[18] if len(vals) > 1 else vals[0]
        lines.append(
            f"  {key:<8} p50={statistics.median(vals):6.0f}  p95={p95:6.0f}  "
            f"min={vals[0]:6.0f}  max={vals[-1]:6.0f}"
        )
    lines.append(f"  audio bytes (mp3) median={statistics.median(r['bytes'] for r in rows):.0f}")
    return lines


async def main() -> None:
    sync_client = SarvamAI(api_subscription_key=KEY)
    async_client = AsyncSarvamAI(api_subscription_key=KEY)

    print(f"model={MODEL} speaker={SPEAKER} lang={LANGUAGE} codec={CODEC}@{SAMPLE_RATE} chars={len(TEXT)} runs={RUNS}")

    # Warm-ups (not counted): DNS, TLS, server-side model warm.
    run_rest(sync_client)
    run_http_stream(sync_client)
    await run_ws(async_client)

    # Interleave modes so network drift affects all three equally.
    results: dict[str, list[dict[str, float]]] = {"REST": [], "HTTP stream": [], "WebSocket": []}
    for i in range(RUNS):
        results["REST"].append(run_rest(sync_client))
        results["HTTP stream"].append(run_http_stream(sync_client))
        results["WebSocket"].append(await run_ws(async_client))
        print(
            f"run {i + 1:2d}: rest={results['REST'][-1]['total']:5.0f}  "
            f"http_ttfa={results['HTTP stream'][-1]['ttfa']:5.0f}  "
            f"ws_connect={results['WebSocket'][-1]['connect']:5.0f} ws_ttfa={results['WebSocket'][-1]['ttfa']:5.0f}"
        )

    print()
    for name, rows in results.items():
        print("\n".join(summary(name, rows)))


if __name__ == "__main__":
    asyncio.run(main())


# =============================================================================
# RESULTS — 2026-12-19, run 1
# Setup: Windows laptop, home Wi-Fi (India), Python 3.12, sarvamai 0.1.51,
#        bulbul:v3, speaker=priya, en-IN, mp3 @ 22050 Hz, 100-char line (~7 s audio),
#        12 counted runs per mode + 1 warm-up each, modes interleaved.
#
#                     connect p50/p95   TTFA p50/p95   total p50/p95   (ms)
#   REST                    -            2057 / 2398    2057 / 2398
#   HTTP stream             -             363 /  623    1511 / 1693
#   WebSocket          702 / 1435         331 /  549    1496 / 1991
#
# Observations
# 1. Streaming cuts time-to-first-audio ~6x (2057 -> ~350 ms p50). REST makes the
#    listener wait for the whole clip; streaming starts playback after ~0.35 s.
# 2. Streaming is also faster in total (~1.5 s vs ~2.1 s): less waiting on one big
#    response, and mp3 chunks start flowing while the rest is still being made.
# 3. HTTP stream and WebSocket have about the same TTFA once connected.
# 4. The WebSocket handshake is expensive and jumpy (p50 702, max 1604 ms). Opening a
#    socket per reply would eat most of the gain -> keep one socket open per voice
#    session (ping every <60 s, the server closes idle sockets after 1 min) and
#    reuse it for every sentence.
# 5. Variance comes mostly from the network: p95 is ~1.5-2x p50 in every mode.
#
# Takeaway for the live voice budget (< 1.2 s end of speech -> first audio):
#   TTS can fit in ~350 ms p50 / ~600 ms p95 if we stream and keep the connection
#   warm. REST is only for the pre-rendered standup.
#
# Not measured yet: bulbul:v4-flash, other speakers, sentence-sized chunks,
#   one reused WebSocket for many sentences, wav/pcm vs mp3, server region (where
#   Sarvam's endpoint is vs our future AWS region).
# =============================================================================
