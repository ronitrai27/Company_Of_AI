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

## 2026-12-19 — Kokoro on CPU: free and multilingual, but too slow for live voice
Type: measurement + decision
Author: Claude (approved by ROX)

**Context:** Find a cheaper voice than Sarvam flash, and cover languages Sarvam lacks (Spanish etc.).
**What we did:** `agent/voice/tests/kokoro_tts_bench.py`. Kokoro-82M via `kokoro-onnx` 0.6.1 on CPU, int8 (92 MB) and fp32 (326 MB) models, all 18 threads vs 2 threads, same 100-char reply (~6 s audio), 12 runs + warm-up. Laptop: Intel Core Ultra 5 125H, 16 GB, on AC power.
**Observation (ms, p50 / p95):**

| Model | Threads | First audio | Time vs audio length |
|---|---|---|---|
| int8 | 18 | 7620 / 8408 | 1.24x |
| int8 | 2 | 5299 / 7322 | 0.86x |
| fp32 | 18 | 10181 / 17255 | 1.66x |
| fp32 | 2 | 8948 / 12307 | 1.46x |
| Sarvam flash (streamed) | – | ~407 | – |

- 18 threads was slower than 2. Thread sweep (int8): best ~0.5x real time at 6–8 threads.
- First audio = total: kokoro-onnx processed both sentences as one batch, so streaming gave no early audio.
- Languages: English (US/UK), Spanish, Hindi, French, Italian, Portuguese, Japanese, Chinese. No Punjabi, Gujarati, Telugu, Tamil, Bengali, Marathi, Kannada, Malayalam, Odia.

**Why / root cause:** CPU inference of the whole reply before any audio is returned; the hybrid CPU (fast P-cores + slow E-cores) makes "use all cores" spread work onto slow cores and threads contend.
**What we changed:** live replies stay on Sarvam flash. Kokoro int8 becomes the candidate for the overnight standup (speed doesn't matter there; rough estimate ~$0.002 per 2,000-char standup on 2 vCPU vs ~$0.04 on flash, ~20x cheaper — AWS price to verify) and for non-Indian languages. Always sweep thread counts instead of defaulting to all cores.
**Open questions:** quality by ear (especially Hindi); GPU or a Linux server CPU could change the live-reply verdict; splitting sentences ourselves.
**Interview line:** "I benchmarked a self-hosted model against an API; it was ~20x cheaper but ~10x slower to first audio.

## 2026-12-20 — First real-time voice loop: you speak, agent answers in ~2.0 s
Type: build + measurement
Author: Claude (asked by ROX)

**Context:** Phase 2 goal is talk-and-listen with under 1.5 s from "you stop talking" to "you hear the agent". The naive pipeline (record → transcribe → LLM writes whole answer → TTS makes whole clip → play) waits for every stage to finish before the next starts, which adds up to 5+ s. Budget rule: test as cheaply as possible.

**What we built:** `agent/voice/tests/voice_loop.py`, one Python file.
- **Models:**
  - Speech-to-text: Sarvam `saaras:v4` over WebSocket
  - LLM: OpenAI `gpt-6-luna` on the Responses API, streamed, `reasoning.effort="none"`, max 120 output tokens, `store=False`
  - Routing check: OpenAI Decisions API with `gpt-6-luna`
  - TTS: Sarvam `bulbul:v4-flash` over WebSocket, `linear16` at 22,050 Hz
- **SDKs and libraries:**
  - `sarvamai` 0.1.51 (`AsyncSarvamAI`: `speech_to_text_streaming`, `text_to_speech_streaming`)
  - `openai` 3.74.1 (`AsyncOpenAI`: `responses.create(stream=True)`, `decisions.create`)
  - `sounddevice` for the mic and speakers
  - `numpy` for the volume-based VAD
  - `asyncio` so every stage runs concurrently
  - Run with `uv`; keys come from `.env`.
- **Voices:** Mira uses `simran_en_conversation` (female) and Kabir uses `dev_en_conversational` (male). Saying an agent's name switches the voice on the same socket.

**How we got it down to ~2.0 s.** Each trick removes one wait.
1. **Open the STT socket when you start talking, not when you stop.** The connect costs 218–1100 ms, and it happens while you are still speaking, so you never wait for it. Audio from before the socket is ready waits in a queue; a 300 ms pre-roll keeps the first word from being cut off.
2. **Local VAD sends only speech.** An energy gate in Python: the first 1 s calibrates background noise, 90 ms of speech starts a turn, and 500 ms of silence ends it. Silence is never sent, so it is never billed, and each utterance is capped at 15 s.
3. **Flush at end of turn.** When VAD decides you are done, we send `flush`, and Sarvam returns the final transcript about 370 ms later.
4. **Stream the LLM and cut sentences.** We read `response.output_text.delta` events, and as soon as there is a `. ! ? ।` followed by a space, that sentence goes to TTS while the LLM keeps writing. If the first clause runs past 60 characters, we cut at a comma.
5. **Prompt for a short first sentence.** The persona says to keep the first sentence under 8 words, so the first sentence was done about 100 ms after the first token.
6. **`reasoning.effort="none"`.** Warm first token was about 300–500 ms. `"minimal"` is not accepted for `gpt-6-luna`; the API returned a 400 error.
7. **One warm TTS WebSocket for the whole session**, opened at startup and pinged every 40 s because Sarvam closes idle sockets after 60 s. The ~0.6–1.1 s connect is paid once, not per reply. First audio arrived about 150 ms after a sentence was sent.
8. **Pipeline sentences.** A TTS worker sends sentence N+1 while the player is still playing sentence N. Generation runs faster than playback, so there are no gaps between sentences.
9. **Warm the OpenAI connection at startup** with `models.retrieve`, so TLS setup isn't paid on the first turn. The first LLM call was still slow, at 1.4 s.
10. **Decisions API runs in parallel, not in the path.** A free regex on the name decides which agent answers ("Mira"/"Meera", "Kabir"), and if no name is said we stay with the last agent. The Decisions API runs alongside to check "which agent?" and "is this a task?" and only logs the answer, so it adds no latency.

**Observation (5-turn self-test, ms after the founder's last voiced frame, home wifi in India):**
The self-test played TTS clips of the founder's lines in place of the mic.

| Stage | Typical warm turn |
|---|---|
| Silence wait (VAD) | ~590 |
| STT final transcript after VAD | ~370 |
| LLM first token after transcript | ~620 (cold first call: 1,400) |
| First sentence complete | +~100 |
| TTS first audio | +~150 |
| **Heard** | **~2.0 s** (best 1.6 s, cold first turn 2.8 s) |

- Decisions API: 171–378 ms warm, 1,386 ms cold. It picked the right agent when one was named and returned "none" when none was.
- Cost for 5 turns:
  - TTS: 821 chars = ₹1.64
  - STT: 16.8 s of audio
  - LLM: 1,127 tokens in / 151 out, 0 cached, because the prompt is under the 1,024-token caching minimum
  - Decisions: 1,584 input tokens, about $0.0002; output is free.
- Ears first: about 1 s of the 2 s is the silence wait plus STT, which is more than the LLM's ~0.6 s.

**What failed:**
- STT wrote "Mira" as "Meera". Fixed by matching name aliases on word boundaries. The `keyterms` setting did not help.
- A 500 ms pause after "Okay and." split one sentence into two turns. Two replies then ran at once, and the "heard" timer for one turn was wrong.
- The laptop mic has no echo cancellation in Python, so the mic is ignored while the agent speaks. Barge-in only works with headphones.

**How we plan to reach 1.5 s (each item is an estimate until measured):**

| Change | Expected saving |
|---|---|
| Smart end of turn: Decisions API predicate "has the founder finished?" on the partial transcript. Use 300 ms of silence when the answer is yes and 800 ms when it is no. Also fixes the split turn. | ~200–300 ms |
| Speculative LLM start: start the LLM when silence begins, and cancel it if you keep talking | ~300 ms |
| Pre-recorded per-agent fillers ("Sure, on it"), played only if the first token is slow | first sound under 1 s |
| Longer persona plus memory (≥1,024 tokens) so prompt caching applies | lower first token, lower cost |
| Browser version: Silero VAD plus `echoCancellation`, which makes barge-in work on speakers | correctness |
| Host in AWS Mumbai, near Sarvam | network time |

**Interview line:** "I built a streaming voice loop where STT, LLM and TTS overlap instead of running one after another: I open the STT socket when speech starts, stream LLM tokens into a sentence chunker, and reuse one warm TTS socket. It answers in about 2 s end to end. I measured that the silence detector and STT cost more than the LLM, so the next gains come from turn detection, not a faster model."
