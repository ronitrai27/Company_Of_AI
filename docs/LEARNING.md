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

## 2026-12-20 — Voice loop v2: 2.0 s → 1.63 s median, and the split-turn bug fixed
Type: build + measurement + decision
Author: Claude (asked by ROX)

**Context:** v1 (`voice_loop.py`, kept unchanged as the baseline) answered in ~2.0 s, and a short pause split one sentence into two turns. Measurement showed the silence wait plus STT (~1 s) cost more than the LLM (~0.6 s). So v2 attacks turn detection and STT, not the model.

**What we built:** `agent/voice/tests/voice_loop_v2.py`, a new file. Run it with `--stt groq|sarvam` and `--selftest`.
- **Models:**
  - LLM: OpenAI `gpt-6-luna` on the Responses API, streamed, `reasoning.effort="none"`.
  - Turn check, agent routing and task check: OpenAI Decisions API (`gpt-6-luna`).
  - STT: Groq Whisper `whisper-large-v3-turbo` (or `whisper-large-v3`), or Sarvam `saaras:v4`.
  - TTS: Sarvam `bulbul:v4-flash`.
- **SDKs and libraries:**
  - `openai` (Python): used for OpenAI and also for Groq, since Groq speaks the OpenAI API at `api.groq.com/openai/v1`. No Groq SDK needed.
  - `sarvamai`, `sounddevice`, `numpy`, `asyncio`.

**How it works (what changed from v1):**
1. **A short pause is only a candidate end.** After 300 ms of silence (v1 waited 500 ms) we transcribe what we have. For Groq that means uploading the utterance as WAV; for Sarvam it means a flush on the open socket.
2. **A Decisions API turn check.** One short predicate: "Has the founder finished their thought?" It takes 254–483 ms. If yes, reply now. If no, keep listening and reply anyway after 1000 ms of silence. A free check comes first: a transcript ending in "and / so / but / um" counts as not finished without any API call.
3. **The LLM starts speculatively** at the candidate end, in parallel with the turn check. Its sentences are held back (a "gate") until the turn is committed, and are thrown away if you keep talking. The first token usually arrived at the same moment as the decision, so the check cost almost no extra time.
4. **One turn at a time.** If you speak again before any agent audio has played, we cancel the reply and merge your new words into the same turn. This fixed v1's "Okay, and." + "which ones…" turning into two overlapping replies.
5. **The critical path is kept small.** Only the "finished?" question blocks the reply. Agent routing and the task check run as a second Decisions call alongside it.
6. **Warm-ups at startup:** one tiny call each to the LLM, Decisions and Whisper. The first real call had been 1.3–1.7 s cold.
7. Everything else is kept from v1: STT starts with speech, the TTS socket stays warm, the sentence chunker, sentence pipelining, and audio is sent only while you speak.

**Observation (5-turn self-test, scripted TTS clips as the founder, ms after the last voiced frame):**

| | v1 (Sarvam STT, 500 ms silence) | v2 (Groq Whisper turbo, 300 ms + turn check) |
|---|---|---|
| Heard, median | ~2000 | **1632** |
| Heard, best | 1616 | 1546 |
| Turns under 1.65 s | 1 of 4 valid | 3 of 5 |
| Split-turn sentence | 2 turns, 2 replies at once | 1 turn (merged) |

- The two slow v2 turns (2263 ms and 2700 ms) were Groq STT spikes on the free tier: 1.0–1.2 s against 308–495 ms normally. The network and a shared free tier set the tail, not the model.
- Whisper spelled "Mira" right; Sarvam wrote "Meera". A Whisper prompt of "Names: Mira, Kabir." produced "Namesh". The prompt "Mira, Kabir." works.
- The turn check gave probabilities 1.0, 0.8, **0.53**, 0.98 and 0.99 on complete sentences. 0.53 is close to the 0.5 cutoff, so the threshold needs a small labelled set before we trust it.
- Cost for 5 turns:
  - TTS: 684 chars = ₹1.37
  - Groq STT: 26 s of audio in 7 calls, free tier
  - LLM: 1,212 tokens in / 174 out
  - Decisions: 2,350 input tokens ≈ $0.0002
- **Rate limit:** on this OpenAI account `gpt-6-luna` allows **50 requests/day and 10 per minute**. v2 makes about 3 requests per turn, so roughly 15 test turns a day. The planned Sarvam-STT comparison run hit that limit and produced no numbers.

**What failed while building:**
- A finished task object was never reset, so every turn after the second never ran the turn check and the loop hung.
- No timeouts on API calls meant one stuck call could freeze the loop. The `openai` client's default timeout is 600 s, so we set 8–15 s and catch errors so a turn never hangs.
- Sticky routing ("keep talking to the last agent") was not saved, so "Make it friendlier" went to Mira instead of Kabir. This was fixed after the measured run.
- A pause after "Mira," triggered a check that was then cancelled. It works, but each one costs an extra STT call.

**What we learned about the whole pipeline:**
- **The metric is "heard", not "total"**: time from the user's last voiced sound to the first sample played. Measure each stage on one timeline.
- **The answer is to overlap stages, not to speed each one up:** open sockets early, stream tokens, speak sentence by sentence, start the LLM speculatively, and hide connects behind speech.
- **Turn detection is a real part of the design.** Silence alone either cuts people off or makes every reply slow. Silence plus a cheap semantic check ("finished?") gets both speed and correctness.
- **Keep decisions off the critical path** unless the reply depends on them, and run them in parallel.
- **Free tiers and rate limits are architecture inputs.** Request count per turn matters as much as tokens.

**Next (estimates until measured):**
- Sarvam STT vs Groq on the same v2 loop once the daily limit resets.
- A labelled set of 30 "finished / not finished" lines to set the cutoff.
- Per-agent filler audio for slow turns.
- A browser version with Silero VAD and echo cancellation, so barge-in works on speakers.
- A higher OpenAI tier, or a fallback LLM, before any demo.

**Interview line:** "I cut voice latency from about 2.0 s to a 1.6 s median by treating end-of-turn as a prediction: on a 300 ms pause I transcribe, ask a fast classifier whether the user has finished, and start the LLM speculatively at the same time, holding its audio until the turn is confirmed. The same mechanism fixed replies that cut people off mid-thought. The remaining tail came from a free-tier STT service, not the model."


## 2026-12-20 — Daytona sandbox for a browser agent: desktop works, but low tiers block the open web
Type: experiment
Author: Claude

**Context:** First test of an agent driving its own sandboxed computer + browser
(`agent/agents/test/`): LangGraph `create_agent` on the laptop, tools run inside one Daytona sandbox.
**Setup:** Windows laptop, home network (India), Python 3.13, `daytona` 2.17.0 (`v0` namespace, needs the
`daytona[v0-sdk]` extra), default snapshot = 1 vCPU / 1 GiB RAM / 3 GiB disk. Smoke test with no LLM, n=2 runs.
**What we did:** Created a sandbox, started the desktop (`computer_use.start()`), installed Playwright + Chromium
inside it, ran Chromium visibly on the desktop with a CDP port, then drove the same browser two ways:
(1) Playwright inside the sandbox, one action per `process.exec`; (2) the Computer Use API (screenshot, mouse,
keyboard). Signed preview link on port 6080 gives a live noVNC view a human can take over. Sandbox deleted in `finally`.
**Observation:** create 4.8 s, desktop start 5.7 s, pip + Chromium install 19.5 s, browser up 2.4 s (run 2).
Playwright action 1.2–1.9 s each; Computer Use screenshot 0.7–0.9 s. Sandbox alive 49 s ≈ $0.0009 (estimate from
list price, not a bill). Both control paths worked on the same browser.
But every normal website failed with ERR_CONNECTION_RESET. Reachable: github.com, pypi.org, go.dev,
the-internet.herokuapp.com, exa.ai. Blocked: duckduckgo.com, wikipedia.org, example.com, a hotel demo site.
**Why / root cause:** Daytona Tier 1 and 2 organizations only reach a fixed "essential services" list (package
registries, git hosts, model APIs, some dev platforms). It is set at organization level: `domain_allow_list` is
rejected with 400 "cannot be overridden at the sandbox level". Tier 3+ gets open internet.
Two smaller bugs on the way: Chrome got ERR_QUIC_PROTOCOL_ERROR (fixed with `--disable-quic`), and an unquoted
CSS attribute selector crashed the CAPTCHA check.
**What we changed:** Testing next on E2B (open internet by default per its docs; not yet verified by us) with the
same agent (separate `e2b_agent.py`, Daytona code untouched). Keep Daytona as an option once the org reaches Tier 3.
Separate known wall for every cloud sandbox: sites like LinkedIn and airlines show CAPTCHAs or block datacenter
IPs; that needs a residential proxy or a browser service, not a different sandbox.
**Interview line:** "My browser agent's sandbox worked on the first day, but every site reset the connection: the
provider's free tiers only allow package registries and git hosts, and it's an org-level rule, so I verified egress
with curl before blaming my code, then made the sandbox provider swappable."

---

## 2026-12-20 — Daytona vs E2B as the agent's computer, and the first real agent runs
Type: experiment
Author: Claude

**Context:** Same LangGraph ReAct agent (`create_agent`, gpt-6-luna, effort "none", InMemorySaver), same tools
and browser scripts; only the sandbox changed (`agent/agents/test/agent.py` vs `e2b_agent.py`).
**Setup:** Windows laptop, home network (India), Python 3.13. Daytona 2.17.0 default snapshot (1 vCPU / 1 GiB);
E2B e2b-desktop 2.7.3 default desktop template (8 vCPU / 8 GiB). n=1–2 runs each, too few for p50/p95.
Costs are list-price estimates (both charge $0.0504 per vCPU-hour, $0.0162 per GiB-hour), not bills.
**Observation:**

| | Daytona (Tier 1/2) | E2B |
|---|---|---|
| Create sandbox | 4.8 s | 7.5–10.9 s |
| Desktop ready | 5.7 s (`computer_use.start()`) | 2.2–3.2 s (already running; `stream.start()`) |
| Playwright + Chromium install | 19.5 s | 9.6–13.0 s |
| Open internet | No: only package registries, git hosts, etc. | Yes (DuckDuckGo, Wikipedia, LinkedIn jobs, demo hotel) |
| Default size / cost per hour | 1 vCPU, 1 GiB ≈ $0.07 | 8 vCPU, 8 GiB ≈ $0.53 |
| Live view | signed noVNC link (port 6080) | `stream.get_url()` |
| Ran the agent tasks | No (sites blocked) | Yes |

Agent on E2B: search task 3 LLM calls, 28.5 s, $0.0007 LLM + $0.007 sandbox. Hotel task 10 LLM calls, 75 s,
$0.0008 LLM + $0.014 sandbox; interrupt() fired at "Book now" with url, screenshot and form values, resume False
stopped it. The sandbox cost 10–18x the LLM.
**Why / root cause:** Daytona's block is its org-level tier rule, not a technical limit. E2B's default desktop is
large, so it costs more per second of use even at the same unit price.
Agent bugs found: (1) `recursion_limit=40` ended the hotel task after 8 LLM calls, because it counts graph
super-steps and the limit middlewares add nodes per turn; (2) a keyword approval gate ("book") fired on a button that
only opens the form, so guest details were never filled; (3) the first LLM call waited ~7 s because
`InMemoryRateLimiter` starts with an empty bucket.
**What we changed:** Use E2B for browser-agent tests now. Cap loops with ModelCallLimit/ToolCallLimit and keep
`recursion_limit` only as a high backstop (~10x model calls). Next: gate approvals on the real final submit (form
submit + payload), and try a smaller E2B template to cut sandbox cost.
**Interview line:** "I ran the same LangGraph agent on two sandbox providers: one blocked the open web on its free
tier, the other worked but defaulted to an 8-vCPU desktop, so the sandbox, not the LLM, was 90%+ of the cost of each
task."

---


## 2026-12-21 — Why we wrote a Rust sandbox controller in front of E2B (and what the live test caught)
Type: decision + experiment
Author: Claude (asked by ROX)

**Context:** E2B is now our only sandbox provider. Every agent gets its own E2B computer and works all night.
The question was: can agents just call the E2B SDK directly? We built `server/sandbox` (Rust) instead.
**Why we need a controller at all (E2B alone does not give us these):**
- **Tenant isolation.** E2B knows one API key = one account. It has no idea which of *our* customers owns a
  sandbox. The controller tags every sandbox with `tenant_id`/`agent_id` and refuses to touch another tenant's
  sandbox (it answers 404, so it does not even reveal it exists). CLAUDE.md rule 1.
- **Budgets before acting.** Without it, a buggy agent loop could start 50 sandboxes or keep one alive all night.
  The controller checks max running sandboxes per tenant and a running-time budget per lease (across pause/resume)
  *before* it calls E2B, and a reaper kills anything past its budget. Rule 6.
- **Idempotency.** Temporal retries activities; a retried "give me a computer" must not create a second one.
  The controller forwards our key to E2B's `Idempotency-Key` and returns the existing sandbox on retry. Rule 5.
- **One door.** The E2B API key lives only in this service, never in agent code or a sandbox. Rules 2 and 3.
  It is also the single place to swap or add a provider later.
- It does **not** run VMs; it is ~400 lines over 6 E2B endpoints. Building our own sandbox fleet was rejected:
  months of infra work that is not what makes the product different.
**Why Rust for this piece (honest version):** Rust does not make agents faster; LLM calls take seconds either way.
It fits here because this service is always on, security-critical and small:
- the type system + `thiserror` make every failure path explicit (no `unwrap()`, no unhandled exception that
  skips the tenant check); `serde(deny_unknown_fields)` rejects malformed requests at the edge;
- low, steady memory and no GC pauses for a long-running service with a background reaper;
- one small static binary, easy to ship to ECS; same stack (axum + tokio) as `gateway` and `policy`;
- it is a good interview story because it is the security/cost boundary, not a "rewrite it in Rust" exercise.
Cost of choosing Rust: slower to write than Python, and this Windows laptop has no MSVC linker, so we build and
test inside a `rust:1-bookworm` Docker container (also the Linux target we deploy).
**Observation:** 9 tests against a fake E2B (wiremock) + 1 live test against real E2B, all passing, clippy 0
warnings. Live, n=1 (too few for p50/p95): lease 1.65 s, visible in list 0.53 s, pause 1.25 s, resume 1.47 s.
The live test caught 3 bugs the mocks could not: (1) list `state` must be comma-separated, not repeated (400);
(2) an empty POST to pause needs `Content-Length: 0` (411); (3) E2B's list is eventually consistent right after
create, so list-based budget/idempotency checks can race. A first version of the live test also panicked before
cleanup and leaked a sandbox: tests must clean up in all paths.
Also built: E2B template `ai-company-agent-desktop` (2 vCPU / 2 GiB, Chromium baked in): ~4.7x cheaper per second
than the 8 vCPU default, setup time about the same (~25 s; Chromium's first start is slower on 2 vCPU).
**What we changed:** Mocks for logic, one live test for the provider contract, both kept. Next: a Postgres lease
table as the source of truth (fixes the race in 3), and the controller called only through `server/policy`.
**Interview line:** "I put a small Rust controller between my agents and E2B because the provider can't know my
tenants or budgets. Mock tests proved the logic, but one live test against the real API found three bugs in an
hour, including a race from its eventually consistent list."

---

## 2026-12-22 — How to build memory for an AI agent (the concept, step by step)
Type: concept
Author: Claude

**Context:** we built the memory layer in `agent/memory/`. This entry explains how agent memory works and how to build one from zero. The next entry has what we measured. Full design: `docs/MEMORY.md`.

### 1. The basic idea
An LLM remembers nothing between calls. It only knows what is in the prompt. So "memory" is ordinary software around the model: save things somewhere, then put the right few back into the prompt later.

```
task → RECALL (find useful memories) → add to prompt → agent works
                                                          │
next task ← SAVE ← CHECK ← EXTRACT lessons ← RECORD what happened + feedback
```

Three simple options, and why we did not stop there:

| Option | Good | Bad |
|---|---|---|
| Paste all history into the prompt | Very simple, scores well | Grows with every task, and one day it no longer fits |
| Search over old chats (RAG) | Scales | Finds old text, not lessons. Old and new rules both come back |
| Extract lessons, then recall them | Small prompt, rules can be updated | Extraction can lose or distort things |

### 2. Kinds of memory

| Kind | Meaning | Example | Where it lives |
|---|---|---|---|
| Working memory | The current conversation | Messages in this run | LangGraph state |
| Episode | What happened. Never edited | "Emailed lead L-2011, Maya edited it" | `episodes` |
| Fact | Something true | "Our refund window is 45 days" | `memories` |
| Preference | How a person wants it | "First messages: 60 words or less" | `memories` |
| Lesson | What to do differently | "Healthcare leads: use phone" | `memories` |
| Skill | A how-to guide with steps | "How to handle a fintech lead" | Not built yet |

**The most important split: episodes are history, memories are conclusions.** History never changes. Conclusions change often, so they need versions.

### 3. How to build it, in order
**Step 1: Tables.** Postgres + pgvector is enough. No separate vector database.
- `episodes` and `feedback`: append-only. The app role has no UPDATE or DELETE rights on them.
- `memories`: content, kind, scope, trust, status, importance, confidence, version.
- `memory_versions`: a full copy at every change. A database trigger writes it, so no code can skip it.
- `memory_evidence`: the exact quote that proves each memory.
- `memory_embeddings`: separate from `memories`, with the model name, so changing the embedding model is safe.

**Step 2: Decide who can see what.** Every memory has a scope: `agent`, `team`, `user` or `tenant` (whole company).
- Tenant isolation is enforced by Postgres row-level security (RLS), not by remembering to write `WHERE tenant_id = ...`.
- The tenant is set inside each transaction, so a pooled connection cannot carry it over to the next customer.
- The app must not connect as the table owner or a superuser: superusers skip RLS, and so do owners unless it is forced.

**Step 3: Two ways to save.**
- *Fast path:* the founder says "remember this". The agent calls a `remember` tool and it is active on the next turn.
- *Background path:* after a task, `form()` reads the episode and feedback and extracts lessons. The user does not wait for it.

**Step 4: The model proposes, the code decides.** The model returns JSON operations: `create`, `update`, `supersede`, `support`, `contradict`. Then:
1. Plain code checks that the quote really is in the source, the target exists, and nothing touches permissions, approvals, budgets or passwords.
2. Trust check. Order: founder > company tool > teammate > the agent itself > outside content (web, email). A weaker source cannot change a stronger memory.
3. A second model call: does the quote support the claim?
4. Everything is saved in one transaction, or nothing is.

**Step 5: Find the right ones.** Two parts, because search alone is not enough:
- *Always loaded* (up to 800 tokens): preferences, lessons and company facts. "Sign off with Cheers, Arjun" never looks similar to "handle this new lead", so search would miss it.
- *Searched* (up to 8, 1,200 tokens): the top 30 by meaning (embeddings), the top 30 by keyword (Postgres full-text) and entity-name matches. Then drop the unrelated ones, then rank:

```
score = 0.45 × meaning + 0.25 × keyword/entity match + 0.20 × importance + 0.10 × recency
```
These weights are starting guesses, not tuned. Relevance is checked *before* scoring, so an important but unrelated memory cannot win on points.

**Step 6: Handle change.** A new rule *supersedes* the old one: the old memory stays in the table but is no longer used. States: `candidate → active → disputed / superseded / archived`. Rollback copies an old version forward as a new version, so history is never rewritten.

**Step 7: Make it safe to repeat.** Background jobs retry and crash. Every write has an idempotency key, so running the same job four times at once still saves one memory (tested).

**Step 8: Plug it into the agent.** `MemoryMiddleware` hooks into LangGraph: `before_agent` recalls, `wrap_model_call` adds the text after the fixed prompt (so prompt caching still works for the fixed part), and the agent gets two tools, `memory_search` and `remember`.

**Step 9: Test it against "paste everything".** That is the baseline to beat, not "no memory".

### 4. Dreaming and skills
**Dreaming** is a background job that looks back over past work, like sleep.

| Level | When | Does | Status |
|---|---|---|---|
| Micro | After each task | Extracts lessons from one episode | Built (`form()`) |
| Consolidation | Nightly | Merges duplicates, resolves conflicts, promotes repeated lessons | Not built |
| Deep | Weekly | Finds patterns over many tasks, proposes skills | Not built |

**Skills** are how-to files (`SKILL.md`). A memory is one sentence that is always true. A skill is a procedure, loaded only when that kind of task comes up. Plan: propose one after 3 similar successes, test it on unseen tasks with and without the skill, and let the founder approve it.

### 5. Security
Memory makes prompt injection worse: a bad instruction on one web page could stay forever and affect every later task. Our rules:
- Outside content can only become a `candidate` fact, which agents never see in recall. It can never become a preference or lesson. The database enforces this second part too, with a CHECK.
- Saying the same thing many times does not promote it if it comes from outside or from the agent itself.
- Memory never grants permissions. Approvals stay in `server/policy`.

**Interview line:** "Agent memory is not a vector database, it is a write pipeline. The hard part is deciding what may become a memory, who said it and what happens when it changes; retrieval is the easier half."

---

## 2026-12-22 — Agent memory: the engineering behind it, what it proved, and what it still lacks
Type: decision, experiment
Author: Claude
Rewritten 2026-12-23: the first version listed results but not the engineering.

**The problem:** an agent gets corrected ("healthcare leads only by phone") and repeats the mistake next week. Three things make this hard:
1. **Writing is lossy.** A model turns a messy correction into one sentence. If that sentence is wrong, every later task is wrong.
2. **Truth changes.** "Minimum 20 employees" becomes "minimum 50". Search finds both, and they look almost the same.
3. **Memory is an attack surface.** A bad line on a web page is normally gone after one run. Once saved, it affects every run.

So we treat memory as **a database with a strict write path**, not as "a vector store with chat history in it".

### Architecture

```
WRITE (after a task, the user does not wait)
episode + feedback ─► LLM proposes ─► code checks ─► second LLM call ─► one transaction
 (append-only)         JSON ops        quote, trust    "does the quote     memory + proof
                                       forbidden       support this?"      + version

READ (before a task)
always loaded: rules and company facts, max 800 tokens ───────────┐
searched: meaning + words + names ─► drop unrelated ─► rank, max 1,200 ─┴─► system prompt
past work: only when the agent calls memory_search ─► tool result, never the system prompt
```

### The engineering decisions

**1. Event log and derived state are separate.** `episodes` and `feedback` are append-only: the app's database role has no UPDATE or DELETE on them. `memories` are conclusions drawn from them. This is the idea behind event sourcing: when a conclusion is wrong, the raw evidence is still there to learn from again. *Cost:* more storage, and two things to search. We forgot the second one, see "What broke".

**2. The model proposes, the code decides.** The LLM never writes to the database. It returns typed operations (`create`, `update`, `supersede`, `support`, `contradict`), each with an exact quote. Plain code rejects an operation if the quote is not really in the source, so an invented quote cannot get through. Then a second model call checks that the quote supports the claim, because a real quote can still be misread. *Cost:* one extra model call per learning run, and good lessons are sometimes refused.

**3. Trust belongs to the source, not to the model's opinion.** Order: founder > company tool > teammate > the agent itself > outside content.
- A weaker source cannot rewrite a stronger memory.
- Outside content can only become a `candidate` fact, which agents never see unless the founder confirms it. A database CHECK also stops it from becoming a preference or lesson, so a bug in our Python cannot undo that.
- `confidence` is calculated from evidence. We never ask the model how sure it is. Ten quotes from one conversation count as one piece of evidence.

**4. Changes are versioned, not overwritten.** A new rule *supersedes* the old one: the old row stays but recall skips it. That solves "search finds both". A database trigger writes every version, so no code path can skip the history. Rollback copies an old version forward as a new version, so undoing something is also recorded.

**5. Safe under retries and parallel workers.** Background jobs crash and run again.
- Each learning run has an idempotency key made from its inputs. The save step locks that run's row (`SELECT ... FOR UPDATE`), so if four workers run the same job, one saves and the others stop.
- An advisory lock on scope + text stops two writers from creating the same sentence twice.
- Embeddings are requested *before* the transaction opens, so a slow API never holds database locks.

**6. Two ways to read, because similarity is not the same as relevance.** "Sign off with Cheers, Arjun" is not similar to "handle this new lead", so vector search would miss a rule that always applies. Rules are therefore always loaded, and search is for the rest.
- Search is hybrid: embeddings find meaning, Postgres full-text finds exact words, and entity names find people and companies.
- Relevance is a **gate before the ranking**. If importance only added points, an important but unrelated memory could win.

**7. It degrades instead of failing.** If the embedding API is down, the memory is still saved and keyword search still works. A catch-up function (`embed_pending`) fills in the vectors later. Each vector stores its model name and memory version, so vectors from two models are never compared and an old vector is never used for edited text.

**8. Isolation is enforced by the database.** Row-level security separates companies even if a query forgets `WHERE tenant_id`. The tenant is set per transaction, so a pooled connection cannot carry it to the next customer.

### Did it work?
**Setup:** Windows laptop, Postgres 18 + pgvector in Docker, LangGraph `create_agent`, `gpt-6-luna` with reasoning off, `text-embedding-3-small`. A made-up founder has 8 hidden rules. The agent learns only from corrections on 24 leads, then memory is frozen and it gets 20 new leads. One rule changes after lead 15. Checkers are plain code, not an AI judge. **1 seed, 20 leads: a small check.**

| Setup | Leads with every rule right | Single rules followed | Repeated mistakes while learning | Input tokens per task (all model calls added up) |
|---|---|---|---|---|
| No memory | 0% | 39.4% | 58.0% | 1,442 |
| **Our memory** | **80%** | **96.9%** | **8.5%** | **2,994** |
| All past work pasted in | 95% | 97.5% | 18.4% | 9,944 |
| Told every rule (ceiling) | 100% | 100% | not measured | 1,632 |

**How to read it:**
- **Learning works.** +80 points over no memory (95% interval +60 to +95).
- **We did not beat pasting everything on unseen leads.** We did repeat fewer mistakes while learning (8.5% vs 18.4%). On single rules the two are almost equal (96.9% vs 97.5%). The gap shows up in the strict score, where one missed rule fails the whole lead. With 20 leads the gap is not proven either way.
- **The real argument for memory is growth.** Pasting added about 350 input tokens per task for every past lead, so 1,000 past leads would mean roughly 350,000 tokens per task (*estimate, straight-line*). What we load is capped at 2,000 tokens of memory per model call, however long the agent works.
- **Fewer tokens was not cheaper here:** $0.00032 vs $0.00022 per task (*estimated prices*). Pasted history is the same every time, so 9,288 of its 9,944 tokens were cached at a discount. Our prompt changes per task, so less of it is cached.
- **Changed rule:** after "20" became "50", all contact-or-drop decisions were right.

**Not proven:** we never switched parts off one at a time (an ablation). We know the whole system works, not how much each decision above adds.

### What broke, and what it taught us

| What happened | Cause | Lesson |
|---|---|---|
| Questions about past events: 0/3 | We stored episodes but only searched memories | Lessons drop details like "which company was L-1003?". You need both. After adding event search: 3/3 (1 seed) |
| A correct rule was switched off | The founder *repeated* a rule the agent broke, and the model called it a contradiction | Do not let a model's label switch off a trusted rule. Now only a replacement can |
| Correct lessons were refused | The checking model rejected any rewording | A checker has false negatives too. Fallback: save the founder's exact words |
| Junk was saved ("Kavya Mehta never saw your message") | Side effect of that fallback | Catching more also lets in more noise. Not fixed |
| Learned "Germany: 5 days" when the rule was "everywhere except India" | It tied the rule to the one example it saw | One correction does not show how wide a rule is. Not fixed |
| "Discuss price on the call" made the agent mention price in an email | The wording of the memory | A memory is a prompt: wording changes behaviour. Not fixed |

### What it still lacks

| Gap | Why it matters | Next step |
|---|---|---|
| **The always-loaded part does not scale** | It is cut at 800 tokens by importance, and the learning model usually picks that number. With enough rules, some silently drop out | Load rules by task type, and log what was cut |
| **No consolidation** | Only exact duplicates are caught. "Use phone for healthcare" and "Call healthcare leads" both stay | Nightly job: merge, generalise, archive |
| **It does not learn which memories help** | We log which memories each task was given, but nothing reads that log | Compare results with and without a memory, then adjust its importance |
| **Ranking is not tuned** | The weights (0.45 / 0.25 / 0.20 / 0.10) and similarity cut-offs are guesses | Build a labelled query set, measure recall@k, then tune |
| **The forbidden-topic filter is an English word list** | Rewording or another language gets past it, and it also blocks harmless facts about a customer's "budget" | Keep real permissions in `server/policy`, which is why memory never grants any |
| **The checker is the same model by default** | It can share the first model's blind spots | Use a different model as judge |
| **Privacy between users of one company is in our SQL, not RLS** | A new query that forgets the filter could leak inside the company | Add user-level policies |
| **Every human message counts as the founder** | Once a company has several users, any of them could set rules for everyone's agent | Map trust to the user's role |
| **English full-text search, exact vector scan** | Weak keyword search in Hindi or Punjabi, and slower as memories grow | Language-aware search. Add an HNSW index when measured latency needs it |
| **Thin evaluation** | 1 seed, 20 leads, made-up data | More seeds, ablations, and a public benchmark such as LongMemEval |

### If the interviewer asks
- **"Why not just a vector database?"** It finds similar text. It does not know which rule is current, who said it, or whether to trust it. Those are write-path problems.
- **"Why not paste everything into a long context?"** For a short history, do that: it scored 95% in our test. Memory pays off when history keeps growing, when rules change, and when you need to audit or undo.
- **"How do you stop memory poisoning?"** Source trust, quotes checked by code, outside content kept out of the loaded memories, and permissions kept outside memory completely.
- **"What would you fix first?"** Ablations, to learn which parts matter. Then consolidation, because duplicates and narrow rules fill the 800-token budget.

**Interview line:** "I built agent memory as a write pipeline, not a vector store: the model proposes changes with quotes, code checks the quote and who said it, and every change is versioned and safe to retry. In a small test it went from 0% to 80% on unseen tasks with about 3,000 input tokens. Pasting the full history scored 95%, but its prompt grows with every task and ours is capped. Its main gap is consolidation: it cannot yet merge similar lessons or learn which ones actually help."

---

## 2026-12-23 — Voice part 1, the ears: you speak, and your words appear live (LiveKit + Silero VAD + Sarvam)
Type: experiment, concept
Author: Claude

**Context:** before an agent can talk back, it must hear well: know when you start, show your words as you speak, and know when you stop. We built only this part, in `agent/voice/tests/preview/`.

**How your voice becomes text:**

```
your mic → browser cleans the sound → LiveKit → our Python engine → Silero VAD: is this speech?
                                                                        yes ↓
page shows the words ← LiveKit ← our Python engine ← partial text ← Sarvam speech-to-text
```

**What is LiveKit, and why use it?**
- It is an open source server that carries live audio between the browser and our code. It uses WebRTC, the technology behind browser video calls.
- **It suits live sound:** WebRTC normally uses UDP, so one lost packet doesn't hold up the rest. A plain WebSocket uses TCP, where later sound waits for the lost piece.
- **It saves us work:** it handles connecting, encryption, reconnecting and sending sound both ways. The browser's echo cancellation also works with it.
- **It is free:** we run it ourselves, with no account. Our server makes its own key each time it starts.
- LiveKit only moves sound. It does not understand speech.

**What is Silero VAD, and how do we use it?**
- VAD means voice activity detection. Silero is a small, free, ready-made model (1.3 MB) that runs on a normal CPU.
- It gives every 32 ms of sound a score from 0 to 1 for "is this speech?". Our rules turn scores into decisions:

| What it hears | What we do |
|---|---|
| Score of 0.5 or more for about 100 ms | You started talking. We also send the 320 ms before it, so the first word isn't cut |
| About 190 ms of quiet | Ask Sarvam for the final text early |
| You speak again | Same turn: join both parts |
| 600 ms of quiet | Turn over |
| 1000 ms of quiet | Turn over even if the last word was "and" or "ਤੇ" |

**Why it feels so fast:** nothing waits for you to finish.
1. Sound goes out in tiny pieces while you are still speaking.
2. The connection to Sarvam opens at the start of the call and stays open.
3. Sarvam sends **partial text**, its best guess so far, and we show it at once. In one browser run, new words came every 0.3 to 0.6 s.
4. The final text then replaces the guess. That is why "Mira" can change to "Meera" at the end.

**Why a sound without words does nothing:** there are two filters.
1. **Silero:** steady noise doesn't score as speech, so nothing is sent to Sarvam and it costs nothing.
2. **Words:** if a sound does pass as speech but Sarvam finds no words, we drop the turn. The page says "Heard a sound, but no words", and later the agent won't reply to it.

**Setup:** Windows laptop, local LiveKit 1.14.1, home wifi, Sarvam `saaras:v4`, language on auto. Recorded text-to-speech clips in Punjabi, Hindi, Hinglish and English, 5 cases × 3 runs. A small check, not a benchmark.

**Observation:**

| Check | Result |
|---|---|
| Cases correct | 14 of 15 |
| Last speech → final text | 316–477 ms, median 341 (10 turns). About 190 ms of this is our own wait |
| Last speech → turn over | 599–612 ms (our 600 ms rule) |
| 4 s of steady noise | Never triggered, 3 of 3 runs |

ROX also tried it live with a real mic, and it worked.

**What broke, and why:**

| Problem | Root cause | Fix |
|---|---|---|
| "Could not establish pc connection" in the browser | We told LiveKit to use `127.0.0.1` for audio, and the browser couldn't connect that way. Our Python test still passed | Let LiveKit use the network card's address. Fixed |
| "Mira, … kal subah" came back in English letters | The pause cut off "Mira", which alone sounds English, and the rest followed that guess | After a pause, send the whole turn again. Fixed, but uses more audio: 7.5 s sent for a 3.7 s sentence |
| "Haanji, ki haal chaal?" written in English letters | Too short for auto language detection | Not fixed. Choosing Punjabi gives Gurmukhi, but then English words come out in Gurmukhi too |
| One sentence split into two (1 of 15) | The pause was right at our 600 ms limit | Not fixed. Part 2 adds a check for "has this person finished?" |

**Not tested yet:** whether the agent's own voice from laptop speakers triggers it.

**What we take from it:**
1. Speed came mostly from doing things at the same time, not from one fast model.
2. VAD knows *if* you are speaking, not *whether you have finished*. Those are two different problems.
3. Test in a real browser. Our script passed while the browser failed.

**Next:** part 2, the agent talks back.

**Interview line:** "I built the listening half of a real-time voice agent: browser audio over self-hosted LiveKit, Silero VAD on the server, and streaming speech-to-text for Punjabi, Hindi and English. Words appear while you speak, and in a small test the final text came a median 341 ms after the last speech. Silence and noise are filtered before they cost anything, and a pause mid-sentence usually stays one turn."

---

## 2026-12-23 — Voice part 2: Mira talks back, can be interrupted, and works in the background
Type: experiment, concept
Author: Claude

**Context:** part 1 could only listen. Now Mira answers, stops when interrupted, and does slow work (fake tools, 10–45 s) without going silent. Code: `agent/voice/tests/preview/`.

```
mic → browser (echo + noise cleaning) → LiveKit → Silero VAD → Sarvam speech-to-text
                                                                   ↓ partial, then final text
speaker ← LiveKit ← Sarvam bulbul:v4-flash ← by sentence ← MAIN AGENT (Sarvam 105B, always free)
                                                             ↓ start / change / cancel   ↑ progress, approval, result
                                                           SUB-AGENT (Groq gpt-oss-120b, LangGraph) → 8 fake tools
```

**1. Why it feels fast: work overlaps**

| After your last word | What happens |
|---|---|
| while you speak | Sound streams out, and partial words (best guess so far) appear in grey |
| ~190 ms | You paused: ask for the final text early |
| ~340–500 ms | Final text replaces the guess. Mira **prepares her answer, but it is held back** |
| 600 ms | You are really done: the held answer may play |
| ~0.75–1.1 s | You hear her |

- If you go on before 600 ms, the prepared answer is thrown away. We pay a few wasted tokens for speed.
- Her first sentence is spoken while she writes the second.
- Three text-to-speech sockets wait open, because connecting takes over a second. A warm-up call cut the first answer from 2015 to 1013 ms.
- A fast model talks, a stronger one works.

**2. Why she is always free:** the main agent has three tools: start, change and cancel a job. Each returns at once, and the job reports back later. This is LangGraph's **async sub-agent pattern**. A status board in her prompt answers "what are you doing?". Jobs are `asyncio` tasks on one thread, not background threads: they mostly wait on the network.

**3. The engineering practices, by name**

| Practice | Where we used it |
|---|---|
| Speculative execution | Prepare the answer before we know you finished |
| Gate on side effects | An answer can be thrown away, a started job can't, so jobs wait until your turn is over |
| Streaming | Text, model output and voice move in small pieces |
| Connection pooling | Warm voice sockets, replaced when one is cut off |
| State machine | Turns (speaking, paused, resumed, finished) and jobs (running, waiting, done, failed, cancelled) |
| Human in the loop | Emails, Slack posts and bookings wait for your yes. A bare "ok" counts only right after the question |
| Guardrails in code | The app checks an email was really sent instead of trusting the model |
| Fallback, retry, backoff | Backup Groq models, reconnecting sockets, unsent audio replayed |
| Idempotency | A retried tool call never acts twice |
| Dependency injection | Fake clock, models and speech allow 37 free tests |

**4. Interruptions:** any speech pauses her. "Haan", "hmm" or a cough: she goes on from the same spot. Real words: she stops, and her memory keeps **only what you actually heard**.

**5. Fillers are real:** after 6 s of silence she says the step the job is truly on, never the same one twice in a row. A finished result replaces a filler that hasn't started. If no answer is ready 0.7 s after your turn ends, a short recorded "hmm" covers the gap.

**Setup:** Windows laptop, Wi-Fi or phone hotspot, LiveKit 1.14.1. Recorded voices, plus a few real calls by ROX on a laptop and an iPhone. A small check, not a benchmark.

**Observation:**

| Check | Result |
|---|---|
| Last word → heard (recorded voice, calm laptop) | 946–1238 ms, median 1050 (12 answers) |
| Last word → first sound, measured on the server (ROX's voice) | 751–1134 ms, median 940 (5 answers) |
| Text-to-speech, first audio | 89–171 ms, median 94 (36 sentences) |
| Main agent picks the right action (text test) | 57 of 57 |
| Interrupted → quiet | 281 and 301 ms. **Goal was 200, not met** |
| Busy laptop | up to 2.2 s, and sentences get cut wrongly |

ROX then ran it end to end on an Android phone and recorded it.

**6. Barge-in: the hard part is deciding, not stopping**

```
you make a sound → speech for 128 ms? → PAUSE her at once → you go quiet → what was it?
   no words (cough, noise)           → resume from the same spot
   "haan", "hmm", "ok" (1–3 words)   → resume from the same spot
   real words                        → stop, cancel the unspoken answer, answer you
   yes / no to an approval           → stop and act on it
```

- **Pause first, judge later.** Waiting for the words before pausing would mean she talks over you. A pause can be undone, so we do it at once and decide when your turn ends.
- **A stricter ear while she talks.** Normally speech needs a score of 0.5 for 96 ms. While she speaks it needs 0.65 for 128 ms, so her own echo is less likely to trigger it.
- **Stopping within a step.** Audio is fed in 20 ms steps into a queue of at most 200 ms. On a barge-in we clear the queue. What was still in it was never heard, so we move her position back by that much. That is why she resumes at the exact spot.
- **Sarvam's voice has no "stop" message.** To cut a sentence we close its socket, take a warm one from the pool and open a replacement in the background.
- **Honest memory.** We know how many bytes were played, so we can work out which words you heard. Only those go into the chat history. She is also told what she didn't get to say, so "go on" works.
- **Running jobs survive.** Interrupting her voice never cancels the work. Only "leave it" or "stop" does.

**7. Fillers: silence is a bug, but so is a lie**

A loop checks every 100 ms. If you are talking, she is talking or an answer is being prepared, it does nothing. Otherwise the first rule that fits wins:

| Quiet for | What she says | Where it comes from |
|---|---|---|
| 0.5 s | A result, a failure or an approval question | The job's real outcome |
| 6 s | The step running now, like "still searching Notion" | Progress events sent by the tool |
| 6 s, job older than 20 s | The same, plus "it needs a bit more time, anything else meanwhile?" | Once per job |

- The tool reports the step, and the model only turns it into one short sentence in your language. It has nothing to invent.
- We remember the last step said for each job, so she doesn't repeat it.
- If the result arrives before a filler has started playing, the filler is dropped.
- If you interrupt a result before hearing any of it, it goes back to the front of the queue and is told later.
- The "hmm" is separate: a clip recorded at the start of the call, played only if nothing is ready 0.7 s after your turn ends.

**8. Turn-taking: when have you really finished?**
- **Two thresholds, not one.** A score of 0.5 starts speech, but 0.35 keeps it going. Soft word endings don't cut you off, and the state doesn't flicker. This is called *hysteresis*.
- **Pre-roll.** We always keep the last 320 ms of sound. Detection takes about 100 ms, so without this your first word would lose its start.
- **Unfinished words.** If you stop on "and", "aur" or "ਤੇ", we wait 1000 ms instead of 600 ms.
- **Rejoin.** After a short pause we send the turn so far again as one piece. Heard alone, "Mira" sounds English and the rest came back in the wrong script.
- **Old text is ignored.** Every piece of audio has a number. A late transcript from a finished turn matches nothing and is dropped.

**9. The hand-off between the two agents**

```
main agent:  talk → wants a job? → GATE (your turn is really over) → start_job returns at once → free again
sub-agent:   own LangGraph thread → tools → progress ... → approval → result → back to the main agent as news
```

- Up to 3 jobs run at a time. Each has its own LangGraph thread and checkpointer, so it can pause and continue.
- **Changing a job** ("only the Baner ones") stops the run and restarts it on the *same thread*. It keeps what it already found.
- Stopping halfway leaves tool calls without results, and models reject such a history. We close each open call with "stopped by the user".
- The main agent never sees raw tool output. It gets a short status board and the final result, which keeps its prompt small and fast.

**10. Approvals: a yes must mean yes**
- `send_email` calls LangGraph's `interrupt()`. The job freezes *before* the action, and only the app can resume it. The model has no tool for approving.
- "Yes" is checked by code with word lists in English, Hindi and Punjabi, not by the model. "Yes, but shorter" is not a yes: it goes to the main agent as a change.
- A bare "ok" counts only if you heard at least 60% of the question and it was the last thing said. Otherwise she asks again.
- Each approval has an id, so a button for an older draft does nothing.

**11. Many languages in one call**
- Speech-to-text often writes short Punjabi or Hindi in English letters. A free word check ("tusi", "kiven", "kaise") corrects the language.
- The voice follows the *script* of each sentence. One voice covers all Indian languages and a matching one covers English.
- Sentences are cut before speaking, and "Dr. Rao" and "10.30" stay whole.

**12. Failure handling: never leave the user in silence**

| If this fails | What happens |
|---|---|
| Speech-to-text socket drops | Reconnect with growing waits (0.3 s up to 5 s) and replay audio that has no final text yet |
| Main agent is silent for 6 s or crashes | She says she lost her connection and asks you to repeat |
| Text-to-speech fails | One retry on a fresh socket, then an error on the page |
| Groq model is down or at its limit | The next model in the list takes over |
| A whole job fails | It is marked failed, and she tells you and offers to try again |

**13. Security and the phone link**
- API keys stay on the server. The browser gets only a short-lived room token.
- Phones allow the microphone only over HTTPS, so the server makes its own certificate and shows a QR link with a secret that changes on every start.
- LiveKit's control port stays on localhost. Our server passes the phone's call setup through, and the audio goes directly over UDP.

**14. How we tested something that talks**
- **Logic:** 37 free tests with a fake clock, fake speech and fake models. They run in about 15 s with no API calls.
- **Whole system:** a script joins a real call, plays recorded voices, interrupts her, and measures when her sound comes back.
- **One switch for tool speed:** seconds in tests, the real 10–45 s in demos.

**The design in one line:** do everything you can undo early, and hold everything you can't undo until you are sure.

**Interview line:** "I built a real-time voice agent for Punjabi, Hindi and English that you can interrupt. It prepares its reply during your first pause and holds it until you've finished, so in small tests you hear it about a second after your last word. A fast agent keeps talking while a LangGraph sub-agent works in the background, and anything irreversible waits for a spoken or tapped approval."

---
