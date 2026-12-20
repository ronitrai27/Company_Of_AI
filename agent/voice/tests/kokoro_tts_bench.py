"""Benchmark Kokoro-82M (free, open-source, runs locally on CPU) via kokoro-onnx.

Compares two model files and two CPU sizes:
  - fp32  : kokoro-v1.0.onnx       (~326 MB)
  - int8  : kokoro-v1.0.int8.onnx  (~92 MB, quantized)
  - threads=all : every core of this laptop (best case)
  - threads=2   : like a 2-vCPU cloud container (what we would pay for on AWS)

Metrics (ms unless noted):
  - load    : time to load the model into memory (once per process)
  - ttfa    : time to first audio. create_stream yields audio sentence by sentence,
              so this is "first sentence ready".
  - total   : whole reply ready
  - RTF     : real-time factor = synthesis time / audio length. < 1.0 = faster than
              real time. RTF decides how many voices one CPU can serve at once.

Part B saves one line per language (female + male voice) to out/kokoro_samples/.
Kokoro voices are named <lang><gender>_<name>: a=American English, b=British,
e=Spanish, h=Hindi, f=French, i=Italian, p=Portuguese, j=Japanese, z=Chinese; f/m = gender.

Model files go in models/ (gitignored), from
https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0

Run from agent/voice/tests:
    uv run python kokoro_tts_bench.py [runs]
"""

import asyncio
import os
import statistics
import sys
import time
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort
from kokoro_onnx import Kokoro

HERE = Path(__file__).parent
MODELS = {"fp32": HERE / "models" / "kokoro-v1.0.onnx", "int8": HERE / "models" / "kokoro-v1.0.int8.onnx"}
VOICES = HERE / "models" / "voices-v1.0.bin"
OUT = HERE / "out" / "kokoro_samples"
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 12
ALL_THREADS = os.cpu_count() or 4

# Same reply as the Sarvam benchmarks, so numbers are comparable.
TEXT = "Hi, I'm Mira from the marketing team. The September channel plan is drafted and needs your approval."
LATENCY_VOICE = "af_heart"

# language -> (kokoro lang code, line, female voice, male voice)
LANGS = {
    "english": ("en-us", "Good morning! I found twelve new leads overnight and drafted three emails for you.", "af_heart", "am_michael"),
    "british": ("en-gb", "Good morning! I found twelve new leads overnight and drafted three emails for you.", "bf_emma", "bm_george"),
    "spanish": ("es", "¡Buenos días! Encontré doce nuevos clientes potenciales esta noche y preparé tres correos para ti.", "ef_dora", "em_alex"),
    "hindi": ("hi", "सुप्रभात! मैंने रात में बारह नए लीड खोजे और आपके लिए तीन ईमेल तैयार किए।", "hf_alpha", "hm_omega"),
    # Hinglish in Roman script, read with the Hindi voice and Hindi phonemizer: expected to be weak.
    "hinglish": ("hi", "Good morning! Maine raat mein twelve naye leads dhoondhe aur aapke liye teen emails draft kiye.", "hf_alpha", "hm_omega"),
}
# Not offered by Kokoro v1.0 at all: Punjabi, Gujarati, Telugu, Tamil, Bengali, Marathi, Kannada, Malayalam, Odia.


def ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000


def load(model: str, threads: int) -> tuple[Kokoro, float]:
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    t0 = time.perf_counter()
    session = ort.InferenceSession(str(MODELS[model]), sess_options=opts, providers=["CPUExecutionProvider"])
    kokoro = Kokoro.from_session(session, str(VOICES))
    return kokoro, ms(t0)


async def synth(kokoro: Kokoro, text: str, voice: str, lang: str) -> tuple[dict, np.ndarray, int]:
    t0 = time.perf_counter()
    ttfa = None
    chunks: list[np.ndarray] = []
    sr = 24000
    async for samples, sr in kokoro.create_stream(text, voice=voice, lang=lang):
        if ttfa is None:
            ttfa = ms(t0)
        chunks.append(samples)
    total = ms(t0)
    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
    audio_s = len(audio) / sr
    return {"ttfa": ttfa or float("nan"), "total": total, "audio_s": audio_s, "rtf": (total / 1000) / audio_s}, audio, sr


def save_wav(path: Path, audio: np.ndarray, sr: int) -> None:
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())


def stats(vals: list[float], fmt: str = "6.0f") -> str:
    vals = sorted(vals)
    p95 = statistics.quantiles(vals, n=20, method="inclusive")[18] if len(vals) > 1 else vals[0]
    return f"p50={statistics.median(vals):{fmt}}  p95={p95:{fmt}}  min={vals[0]:{fmt}}  max={vals[-1]:{fmt}}"


async def part_a() -> None:
    print(f"=== Part A: latency, {RUNS} runs, voice={LATENCY_VOICE}, chars={len(TEXT)}, cpu threads available={ALL_THREADS} ===")
    for model in ("int8", "fp32"):
        for threads in (ALL_THREADS, 2):
            kokoro, load_ms = load(model, threads)
            await synth(kokoro, TEXT, LATENCY_VOICE, "en-us")  # warm-up, not counted
            rows = [(await synth(kokoro, TEXT, LATENCY_VOICE, "en-us"))[0] for _ in range(RUNS)]
            print(f"\n{model}  threads={threads}  load={load_ms:.0f} ms  audio={rows[0]['audio_s']:.1f} s")
            print(f"  ttfa  {stats([r['ttfa'] for r in rows])}")
            print(f"  total {stats([r['total'] for r in rows])}")
            print(f"  RTF   {stats([r['rtf'] for r in rows], '6.2f')}")
            del kokoro


async def part_b() -> None:
    print("\n=== Part B: languages (int8, all threads, one call each, samples in out/kokoro_samples) ===")
    OUT.mkdir(parents=True, exist_ok=True)
    kokoro, _ = load("int8", ALL_THREADS)
    for name, (lang, text, female, male) in LANGS.items():
        for gender, voice in (("F", female), ("M", male)):
            try:
                r, audio, sr = await synth(kokoro, text, voice, lang)
                save_wav(OUT / f"{name}_kokoro_{gender}_{voice}.wav", audio, sr)
                print(f"  {name:<9} {gender} {voice:<11} ttfa={r['ttfa']:5.0f} total={r['total']:5.0f} audio={r['audio_s']:.1f}s rtf={r['rtf']:.2f}")
            except Exception as e:  # noqa: BLE001 - we want to see which languages fail
                print(f"  {name:<9} {gender} {voice:<11} FAILED: {str(e)[:120]}")


async def main() -> None:
    await part_a()
    await part_b()


if __name__ == "__main__":
    asyncio.run(main())


# =============================================================================
# RESULTS — 2026-12-19, run 1
# Setup: Samsung laptop, Intel Core Ultra 5 125H (18 logical threads: P + E + low-power
#        E cores), 16 GB RAM, on AC power, Samsung power mode. Python 3.12,
#        kokoro-onnx 0.6.1, onnxruntime 1.32 CPU. Same 100-char reply as the Sarvam
#        tests (~6.1 s of audio), voice af_heart, 12 runs + 1 warm-up per config.
#
# Part A (ms, p50 / p95)
#   model  threads  load   first audio     total          RTF p50/p95
#   int8   18       2408   7620 / 8408     7620 / 8408    1.24 / 1.37
#   int8    2       1072   5299 / 7322     5299 / 7322    0.86 / 1.19
#   fp32   18       2314  10181 / 17255   10181 / 17256   1.66 / 2.81
#   fp32    2       1872   8948 / 12307    8948 / 12307   1.46 / 2.00
#
# Thread sweep (int8, sync create(), 5 runs, RTF p50): 1 -> 0.88, 2 -> 0.74,
#   4 -> 0.77, 6 -> 0.65, 8 -> 0.53. Best case ~0.5 = 6 s of audio takes ~3 s.
#
# Part B: English (US, UK), Spanish, Hindi, Hinglish all produced audio; samples in
#   out/kokoro_samples/. Single calls, RTF 0.94-2.15. Kokoro has NO Punjabi,
#   Gujarati, Telugu, Tamil, Bengali, Marathi, Kannada, Malayalam or Odia.
#
# Observations
# 1. On this laptop CPU, Kokoro is far too slow for live replies: first audio 3.5-10 s
#    vs ~0.4 s for Sarvam flash streaming.
# 2. "first audio" = "total": kokoro-onnx batches the two sentences into one chunk,
#    so create_stream gives no early audio here. Splitting sentences ourselves would
#    bring first audio down to the first sentence only (~1-1.5 s), still too slow.
# 3. More threads made it SLOWER (18 threads worse than 2). The hybrid CPU spreads
#    work onto slow E-cores and threads fight each other; ~6-8 threads was best.
#    Lesson: always sweep thread counts; "use all cores" is not a default.
# 4. int8 (92 MB) beats fp32 (326 MB) on speed with 3.5x less memory; quality to
#    be judged by ear.
# 5. Where Kokoro fits: offline, batch work where speed does not matter (the
#    overnight standup) and languages Sarvam lacks (Spanish, French, Italian,
#    Portuguese, Japanese, Chinese). Rough cost estimate for a 2,000-char standup
#    (~2 min audio) at RTF ~0.6 on 2 vCPU: ~72 s x 2 vCPU = 0.04 vCPU-hours, about
#    $0.002 at ~$0.04 per vCPU-hour (AWS Fargate list price, verify) vs Rs 4
#    (~$0.04) on Sarvam flash -> ~20x cheaper, IF quality is acceptable.
# 6. Not tested: GPU (would change the live-reply verdict), a Linux server CPU,
#    sentence splitting, the PyTorch `kokoro` package.
# =============================================================================
