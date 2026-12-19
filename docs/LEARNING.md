# LEARNING.md — what we tried, what broke, what we measured, why we chose it

This is the real output of the project. Code shows *what* we built; this file shows *how we think*.
Both of us write here: ROX by hand, Claude after every experiment, failure, measurement or technology choice.

Rules:
- Newest entry on top.
- Numbers need a setup line (machine, network, sample size, p50/p95). No setup = it's an estimate, label it so.
- Failures are worth more than successes. Write them the same day, while the details are fresh.
- Every entry ends with **Interview line**: how you'd say it in one or two sentences.

---

## Template (copy this)

```
## YYYY-MM-DD — <short title>
Type: decision | experiment  | measurement | concept
Author: ROX | Claude

**Context:** what we were trying to do.
**What we did:** ...
**Observation:** what actually happened, with numbers and setup.
**Why / root cause:** ...
**What we changed:** ...
**Interview line:** ...
```
---


## 2026-12-19 — First Sarvam TTS call: works, but REST is too slow for live replies
Type: measurement
Author: Claude

**Context:** First call to Sarvam text-to-speech (`agent/voice/tests/sarvam_tts_first.py`).
**Setup:** Windows laptop, home network (India), Python 3.12, `sarvamai` 0.1.51, REST endpoint, `bulbul:v3`, speaker `priya`, `en-IN`, 100-character line, default 22050 Hz WAV. 4 runs, each a fresh process (new connection every time).
**Observation:** request time 2643 / 2988 / 4552 / 2754 ms (n=4, too few for p95). Output ≈ 7.0 s of audio, ~300 KB WAV. Audio size varied slightly per run (default temperature 0.6 makes each render a little different).
**Why / root cause:** REST returns the whole clip at once, so time-to-first-audio = full synthesis time (~2.6–4.5 s). That alone blows the < 1.2 s live-reply budget. Fine for the pre-rendered standup, not for live talk. Each run also paid a fresh TLS handshake.
**What we changed:** next benchmark measures (1) the streaming TTS API (time to first audio chunk), (2) a reused client/connection, (3) `bulbul:v4-flash` vs `v3`, (4) sentence-sized chunks, with 20+ runs for p50/p95.
**Interview line:** "My first TTS call took ~2.7 s because REST waits for the whole clip; for live voice the metric that matters is time to first audio chunk, so I moved to streaming and measured that instead."

## 2026-12-19 — Streaming TTS cuts time-to-first-audio ~6x (REST vs HTTP stream vs WebSocket)
Type: measurement
Author: Claude (asked by ROX)

**Context:** The first REST call took ~2.6 s, too slow for live replies (< 1.2 s budget end of speech → first audio).
**Options considered:** REST (whole clip in one response), HTTP streaming (chunks over one HTTP response), WebSocket streaming (send text, receive audio chunks).
**What we did:** `agent/voice/tests/sarvam_tts_bench.py`. Same 100-char line (~7 s audio), `bulbul:v3`, `priya`, en-IN, mp3 @ 22050 Hz, 12 runs per mode + 1 warm-up, modes interleaved. Windows laptop, home Wi-Fi, India.
**Observation (ms, p50 / p95):**

| Mode | Connect | First audio | Full clip |
|---|---|---|---|
| REST | – | 2057 / 2398 | 2057 / 2398 |
| HTTP stream | – | 363 / 623 | 1511 / 1693 |
| WebSocket (new socket each time) | 702 / 1435 | 331 / 549 | 1496 / 1991 |

**Why / root cause:** REST sends nothing until the whole clip exists, so the listener waits for all of it. Streaming sends audio as it is made. The WebSocket handshake itself is slow and jumpy (up to 1.6 s).
**What we changed:** live replies use streaming; one WebSocket per voice session, kept alive (ping < 60 s, server closes idle sockets after 1 min) and reused for every sentence. REST only for the pre-rendered standup.
**Interview line:** "REST TTS made users wait ~2 s for the whole clip; streaming got first audio to ~350 ms p50. The real metric for voice is time to first audio, not total time."

## 2026-12-19 — Sarvam bulbul:v4-flash vs v3: flash is 33% cheaper and as fast
Type: measurement + decision
Author: Claude (asked by ROX)

**Context:** Voice must be cheap, support many Indian languages, and offer male/female voices the user can pick (agents' genders are not fixed).
**What we did:** `agent/voice/tests/sarvam_tts_flash_bench.py`. Part A: 12 interleaved runs per model, en-IN, 100-char reply sent as 2 sentences; HTTP stream and one reused WebSocket per model. Part B: one line each in English, Hinglish, Hindi, Punjabi, Gujarati, Telugu, one female + one male voice per model (24 samples in `out/samples/`). Same laptop and network as above.
**Price (pay as you go, per 1,000 chars, docs read 2026-12-19):** v4-flash ₹2.00, v3 ₹3.00 (same price for REST, HTTP stream and WebSocket). Free signup credit ₹100 ≈ 50k chars on flash.
**Observation (ms, p50 / p95):**

| | bulbul:v3 | bulbul:v4-flash |
|---|---|---|
| WS connect + configure (once) | 1806 | 1108 |
| HTTP stream, first audio | 603 / 1158 | 407 / 2486 |
| HTTP stream, full clip | 1565 / 2451 | 1039 / 5079 |
| WS reused, 1st sentence first audio | 463 / 884 | 488 / 875 |
| WS reused, 2nd sentence first audio | 676 / 1162 | 517 / 1032 |
| Cost of this run (3,583 chars) | ₹10.75 | ₹7.17 |

- First audio is the same within noise; flash finishes the full clip faster.
- All 24 language × model × gender combos worked. Flash has per-language personas (`<name>_<lang>_<style>`, e.g. `harpreet_pa_narration`, `pooja_gu_conversational`); v3 reuses 37 speakers across languages.
- Language coverage: v3 = 11 Indian languages (bn, en, gu, hi, kn, ml, mr, od, pa, ta, te). Flash = hi, en, Hinglish (`enhi`), bn, gu, kn, mr, pa, ta, te — **no Malayalam or Odia yet**. **Neither supports Spanish** or other non-Indian languages.
- The API has no gender field: gender, language and style come from Sarvam's voice docs, so our voice catalogue must store them.
- This run had network stalls (p95 up to 2.5 s, rare 10–35 s): the network, not the model, sets p95.

**Why / root cause:** flash is a lighter model (lower price, faster full render); first-audio time is dominated by network + buffering, so it barely changes.
**What we changed:** default TTS = `bulbul:v4-flash`. Fallback v3 only for Malayalam/Odia. Non-Indian languages (Spanish etc.) need another provider (to test: Kokoro, free/self-hosted). Live path needs timeouts + retry, and sentence pipelining (send sentence N+1 while N plays) to hide the ~0.5 s per-sentence wait.
**Open questions:** quality ratings (listen to `out/samples/`, rate 1–5); re-test from an AWS region; caching repeated lines (own cache keyed by text+voice in S3) to cut cost further.
**Interview line:** "I benchmarked two TTS models on latency, cost and 6 languages; the cheaper flash model was 33% cheaper with the same time-to-first-audio, so it became the default, with the older model only as a fallback for languages flash lacks."
