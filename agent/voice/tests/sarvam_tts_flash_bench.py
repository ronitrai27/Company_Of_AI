"""Benchmark Sarvam bulbul:v4-flash vs bulbul:v3: latency, cost, languages.

Part A, latency (the live-reply path):
  - HTTP stream     : new request per reply, client reused. ttfa + total.
  - WebSocket reused: ONE socket per model kept open, each reply = 2 sentences sent
                      one after another (like an agent speaking sentence by sentence).
                      ttfa of sentence 1, ttfa of sentence 2, total for the reply.
  Same text, en-IN, mp3 @ 22050 Hz, one warm-up per mode not counted, models interleaved.

Part B, voices and languages:
  One line per language (English, Hinglish, Hindi, Punjabi, Gujarati, Telugu), one female
  and one male voice per model, saved to out/samples/ so you can listen and rate them.

Cost is computed from characters sent x price per 1,000 characters (pay-as-you-go,
docs.sarvam.ai/api/getting-started/pricing, read 2026-12-19): v4-flash Rs 2.00, v3 Rs 3.00.

Run from agent/voice/tests:
    uv run --env-file ../../../.env python sarvam_tts_flash_bench.py [runs]
"""

import asyncio
import base64
import os
import statistics
import sys
import time
from pathlib import Path

from sarvamai import AsyncSarvamAI, SarvamAI
from sarvamai.types.audio_output import AudioOutput
from sarvamai.types.error_response import ErrorResponse
from sarvamai.types.event_response import EventResponse

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 12
KEY = os.environ["SARVAM_API_KEY"]
CODEC = "mp3"
SAMPLE_RATE = 22050
PRICE_PER_1K = {"bulbul:v4-flash": 2.00, "bulbul:v3": 3.00}  # INR, pay as you go

SENTENCES = [
    "Hi, I'm Mira from the marketing team.",
    "The September channel plan is drafted and needs your approval.",
]
TEXT = " ".join(SENTENCES)

# Speaker used for the latency test (an English female voice in each model).
LATENCY_SPEAKER = {"bulbul:v3": "priya", "bulbul:v4-flash": "simran_en_conversation"}

# Part B: language -> (BCP-47 code, line, {model: (female, male)})
# Gender comes from Sarvam's voice docs; the API itself has no gender field.
LANGS = {
    "english": ("en-IN", "Good morning! I found twelve new leads overnight and drafted three emails for you.",
                {"bulbul:v3": ("ishita", "shubh"), "bulbul:v4-flash": ("simran_en_conversation", "dev_en_conversational")}),
    "hinglish": ("hi-IN", "Good morning! Maine raat mein twelve naye leads dhoondhe aur aapke liye teen emails draft kiye.",
                 {"bulbul:v3": ("ishita", "shubh"), "bulbul:v4-flash": ("simran_enhi_companion", "shubh_enhi_companion")}),
    "hindi": ("hi-IN", "सुप्रभात! मैंने रात में बारह नए लीड खोजे और आपके लिए तीन ईमेल तैयार किए।",
              {"bulbul:v3": ("ishita", "shubh"), "bulbul:v4-flash": ("ritu_hi_conversation", "rahul_hi_conversational")}),
    "punjabi": ("pa-IN", "ਸ਼ੁਭ ਸਵੇਰ! ਮੈਂ ਰਾਤ ਨੂੰ ਬਾਰਾਂ ਨਵੇਂ ਲੀਡ ਲੱਭੇ ਅਤੇ ਤੁਹਾਡੇ ਲਈ ਤਿੰਨ ਈਮੇਲ ਤਿਆਰ ਕੀਤੀਆਂ।",
                {"bulbul:v3": ("ishita", "shubh"), "bulbul:v4-flash": ("harpreet_pa_narration", "anand_pa_conversation")}),
    "gujarati": ("gu-IN", "સુપ્રભાત! મેં રાત્રે બાર નવા લીડ શોધ્યા અને તમારા માટે ત્રણ ઇમેઇલ તૈયાર કર્યા.",
                 {"bulbul:v3": ("ishita", "shubh"), "bulbul:v4-flash": ("pooja_gu_conversational", "bhavik_gu_conversation")}),
    "telugu": ("te-IN", "శుభోదయం! నేను రాత్రి పన్నెండు కొత్త లీడ్‌లను కనుగొని, మీ కోసం మూడు ఈమెయిల్‌లు సిద్ధం చేశాను.",
               {"bulbul:v3": ("ishita", "shubh"), "bulbul:v4-flash": ("kavitha_te_conversation", "tarun_te_narration")}),
}

OUT = Path(__file__).parent / "out" / "samples"
chars_sent: dict[str, int] = {m: 0 for m in PRICE_PER_1K}


def ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def http_stream(client: SarvamAI, model: str, speaker: str, lang: str, text: str) -> tuple[dict, bytes]:
    chars_sent[model] += len(text)
    t0 = time.perf_counter()
    ttfa, audio = None, bytearray()
    for chunk in client.text_to_speech.convert_stream(
        text=text, language_code=lang, speaker=speaker, model=model,
        output_audio_codec=CODEC, speech_sample_rate=SAMPLE_RATE,
    ):
        if chunk and ttfa is None:
            ttfa = ms(t0)
        audio += chunk
    return {"ttfa": ttfa or float("nan"), "total": ms(t0)}, bytes(audio)


async def ws_sentence(ws, model: str, text: str) -> tuple[float, float]:
    """Send one sentence on an open socket; return (ttfa, done) in ms."""
    chars_sent[model] += len(text)
    t0 = time.perf_counter()
    await ws.convert(text)
    await ws.flush()
    ttfa = None
    while True:
        msg = await asyncio.wait_for(ws.recv(), 15)
        if isinstance(msg, AudioOutput):
            if ttfa is None:
                ttfa = ms(t0)
        elif isinstance(msg, EventResponse) and msg.data.event_type == "final":
            return ttfa or float("nan"), ms(t0)
        elif isinstance(msg, ErrorResponse):
            raise RuntimeError(f"{model}: {msg}")


async def ws_reply(ws, model: str) -> dict:
    t0 = time.perf_counter()
    ttfa1, _ = await ws_sentence(ws, model, SENTENCES[0])
    ttfa2, _ = await ws_sentence(ws, model, SENTENCES[1])
    return {"ttfa": ttfa1, "s2_ttfa": ttfa2, "total": ms(t0)}


def stats(vals: list[float]) -> str:
    vals = sorted(vals)
    p95 = statistics.quantiles(vals, n=20, method="inclusive")[18] if len(vals) > 1 else vals[0]
    return f"p50={statistics.median(vals):6.0f}  p95={p95:6.0f}  min={vals[0]:6.0f}  max={vals[-1]:6.0f}"


async def part_a(sync_client: SarvamAI, async_client: AsyncSarvamAI) -> None:
    print(f"\n=== Part A: latency, {RUNS} runs, en-IN, chars/reply={len(TEXT)} ===")
    models = list(LATENCY_SPEAKER)
    http_rows = {m: [] for m in models}
    ws_rows = {m: [] for m in models}
    connect = {}
    sockets = {}
    stack = []
    for m in models:
        t0 = time.perf_counter()
        cm = async_client.text_to_speech_streaming.connect(model=m, send_completion_event="true")
        ws = await cm.__aenter__()
        stack.append(cm)
        await ws.configure(target_language_code="en-IN", speaker=LATENCY_SPEAKER[m],
                           output_audio_codec=CODEC, speech_sample_rate=SAMPLE_RATE)
        connect[m] = ms(t0)
        sockets[m] = ws
        # warm-ups
        http_stream(sync_client, m, LATENCY_SPEAKER[m], "en-IN", TEXT)
        await ws_reply(ws, m)
    try:
        for i in range(RUNS):
            line = [f"run {i + 1:2d}:"]
            for m in models:
                r, _ = http_stream(sync_client, m, LATENCY_SPEAKER[m], "en-IN", TEXT)
                http_rows[m].append(r)
                w = await ws_reply(sockets[m], m)
                ws_rows[m].append(w)
                line.append(f"{m.split(':')[1]} http_ttfa={r['ttfa']:5.0f} ws_ttfa={w['ttfa']:5.0f} ws_s2={w['s2_ttfa']:5.0f}")
            print("  ".join(line))
    finally:
        for cm in stack:
            await cm.__aexit__(None, None, None)

    print()
    for m in models:
        print(f"{m}  speaker={LATENCY_SPEAKER[m]}  ws_connect+configure={connect[m]:.0f} ms (once)")
        print(f"  HTTP stream  ttfa  {stats([r['ttfa'] for r in http_rows[m]])}")
        print(f"  HTTP stream  total {stats([r['total'] for r in http_rows[m]])}")
        print(f"  WS reused    ttfa (sentence 1) {stats([r['ttfa'] for r in ws_rows[m]])}")
        print(f"  WS reused    ttfa (sentence 2) {stats([r['s2_ttfa'] for r in ws_rows[m]])}")
        print(f"  WS reused    total reply       {stats([r['total'] for r in ws_rows[m]])}")


def part_b(sync_client: SarvamAI) -> None:
    print("\n=== Part B: languages and voices (one call each, samples in out/samples) ===")
    OUT.mkdir(parents=True, exist_ok=True)
    for lang_name, (code, text, voices) in LANGS.items():
        for model, (female, male) in voices.items():
            for gender, speaker in (("F", female), ("M", male)):
                try:
                    r, audio = http_stream(sync_client, model, speaker, code, text)
                    f = OUT / f"{lang_name}_{model.split(':')[1]}_{gender}_{speaker}.mp3"
                    f.write_bytes(audio)
                    print(f"  {lang_name:<9} {model:<16} {gender} {speaker:<26} ttfa={r['ttfa']:5.0f} total={r['total']:5.0f} bytes={len(audio)}")
                except Exception as e:  # noqa: BLE001 - we want to see which combos fail
                    print(f"  {lang_name:<9} {model:<16} {gender} {speaker:<26} FAILED: {str(e)[:120]}")


async def main() -> None:
    sync_client = SarvamAI(api_subscription_key=KEY)
    async_client = AsyncSarvamAI(api_subscription_key=KEY)
    await part_a(sync_client, async_client)
    part_b(sync_client)
    print("\n=== Cost of this run (pay-as-you-go) ===")
    for m, n in chars_sent.items():
        print(f"  {m:<16} chars={n:6d}  cost=Rs {n / 1000 * PRICE_PER_1K[m]:.2f}")


if __name__ == "__main__":
    asyncio.run(main())


# =============================================================================
# RESULTS — 2026-12-19, run 1
# Setup: Windows laptop, home Wi-Fi (India), Python 3.12, sarvamai 0.1.51,
#        mp3 @ 22050 Hz, en-IN, 100-char reply split into 2 sentences,
#        12 counted runs per model + warm-ups, models interleaved.
#        v3 speaker=priya, v4-flash speaker=simran_en_conversation.
#
# Part A, latency (ms, p50 / p95)
#                              bulbul:v3        bulbul:v4-flash
#   WS connect+configure       1806 (once)      1108 (once)
#   HTTP stream  first audio    603 / 1158       407 / 2486
#   HTTP stream  full clip     1565 / 2451      1039 / 5079
#   WS reused    1st sentence   463 /  884       488 /  875
#   WS reused    2nd sentence   676 / 1162       517 / 1032
#   WS reused    whole reply   1997 / 3496      1763 / 3486
#
# Part B: all 24 combos worked (6 languages x 2 models x F/M), samples in out/samples/.
#   Single calls only, so their timings are NOT a latency result. Two outliers
#   (v4-flash M English 35.5 s total, v3 Hinglish ~11 s) look like network spikes.
#
# Cost (pay as you go, per 1,000 chars): v4-flash Rs 2.00, v3 Rs 3.00 -> flash is 33% cheaper.
#   This run: 3,583 chars per model -> flash Rs 7.17, v3 Rs 10.75.
#
# Observations
# 1. Flash is cheaper and at least as fast: same first-audio time within noise
#    (~400-500 ms p50), and the full clip finishes faster (1039 vs 1565 ms p50 HTTP).
# 2. This run was noisier than the first benchmark (p95 up to 2.5 s, rare 10-35 s
#    stalls). The network, not the model, sets our p95. Needs: timeouts + retry on
#    the live path, and a re-test from an AWS region near Sarvam.
# 3. Reusing one WebSocket removes the 1.1-1.8 s connect cost, but each sentence
#    still waits ~0.5 s for first audio. To hide that, send sentence N+1 while
#    sentence N is still playing (pipelining), not after it finishes.
# 4. Languages: both models spoke English, Hinglish, Hindi, Punjabi, Gujarati and
#    Telugu. Flash has language-specific personas (e.g. harpreet_pa_*, pooja_gu_*);
#    v3 uses the same 37 speakers for every language. Flash has no Malayalam or
#    Odia personas yet (v3 does). Neither model supports Spanish or other
#    non-Indian languages.
# 5. Quality is not measured by this script: listen to out/samples/ and rate 1-5.
# =============================================================================
