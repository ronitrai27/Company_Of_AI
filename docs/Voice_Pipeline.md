# Voice Pipeline: plan

Status: **M1 to M4 have a first working version** in `agent/voice/tests/preview/` (2026-12-23). Their targets are not signed off: that needs a real person on a real mic (see §9).
Goal: open a page, talk in Punjabi, Hindi, English or another Indian language, and have an agent answer in under about a second, stop when you interrupt it, and never leave you in silence while it works. The tools are fake; everything else is real, so the engine can move into `agent/voice/` later.

Numbers are marked **M** (measured by us), **V** (claimed by the vendor) or **E** (estimate).

## 1. Can we do it?

Yes. `voice_loop_v2.py` already has the hard idea: treat a short pause as a *possible* end, start the LLM early, and hold its audio until we are sure. Three things are missing: a browser with echo cancellation, real interruption, and speech while tools run.

Two newer Sarvam services also remove most of v2's delay. Probe: `agent/voice/tests/preview/probe_stt_llm.py`, small sample, TTS clips instead of a real mic.

| Stage | v2 today (M) | New (M) |
|---|---|---|
| Final transcript after we ask for it | 308–495 ms, spikes to 1.2 s (Groq Whisper) | 117–173 ms Hindi, Hinglish, Punjabi; 218–319 ms English (Sarvam realtime) |
| LLM first token | ~530 ms median (`gpt-6-luna`) | 112–133 ms median (`sarvam-105b-conversations`) |

### Expected time from "you stop talking" to "you hear the agent"

| Step | Clock | Source |
|---|---|---|
| Silence noticed, transcript requested | 180 ms | design choice |
| Final transcript | ~330 ms (English ~420) | M |
| LLM first token | ~460 ms | M |
| First short sentence ready | ~575 ms | E, from v2's +115 ms |
| First TTS audio | ~860 ms | E, from v2's +283 ms |
| Heard in the browser | **~950 ms** | E, adds ~90 ms for WebRTC |

v2's median was 1632 ms. Targets: **p50 ≤ 1.1 s, p95 ≤ 1.8 s**, measured in the browser with a real mic.

## 2. Your four requirements

| You asked for | How |
|---|---|
| Talk while the agent talks, or stop suddenly | The mic is always open. Your speech stops the agent within 200 ms (§5). If you stop mid-sentence, it waits up to 1000 ms, then answers what it has (§4). |
| No silence during tools | Tools run in the background. The agent says what it is doing, reports real progress, and can chat about something else meanwhile (§6). |
| No sequential calls | Every stage streams and overlaps (§4). |
| Send text while you are still speaking | **Audio** streams from your first word, and text comes back while you talk. We use that text to prepare, not to answer (below). |

**Why not send each text chunk to the LLM?** An LLM can't take more input once it has started, so every chunk would be a new request. Hindi and Punjabi also put the verb and often the "not" at the end, so early guesses are often wrong. In the probe, the last live text arrived only 50–190 ms before the final (M), so there is little to win. We use live text to:
- detect the agent's name and load its voice and memory
- tell "haan" from a real interruption
- show live captions

The LLM starts at the 180 ms pause, before we know you have finished.

## 3. Architecture

```
 BROWSER (preview/index.html)
   mic -> echo cancellation + noise suppression + auto gain
   speaker <- agent audio          captions, timings, tool cards, controls
        |  ^                                   ^
        |  |  WebRTC audio                     |  data messages
 LIVEKIT SERVER (open source, runs locally)
   jitter buffer, packet loss, reconnect
        |  ^
 VOICE ENGINE (Python, one asyncio process)
   audio in -> Silero VAD -> Sarvam realtime STT --> Turn manager
                 |                                      |  180 / 300 / 1000 ms
                 | you spoke while agent talks          v
                 +--> Interrupt handler          LLM stream (speculative)
                                                    |            |
                                              sentences      tool calls
                                                    v            v
   audio out <- Speech queue <- TTS (2 warm sockets)      Tool runner (background)
                    ^                                            |
                    +------------ Filler manager <---- progress -+
```

### Choices

| Part | Choice | Why | Rejected |
|---|---|---|---|
| Transport | **LiveKit, self-hosted, transport only** | WebRTC gives us your first diagram box for free, and Chrome's echo cancellation is built around WebRTC audio | Plain WebSocket: we would write jitter and reconnect handling ourselves |
| Engine | **Our own, grown from v2** | We keep speculative start and control fillers and tools | LiveKit Agents and Pipecat: good, but LiveKit's turn model has no Punjabi and its Sarvam TTS page doesn't list `v4-flash` |
| VAD | **Silero, on the server** | One clock for all decisions, and tests can replay audio files. Costs server CPU, so re-check before scaling | Browser Silero (current SPECS choice) |
| STT | **Sarvam `saaras:v4` realtime, manual turn control** | Live text, 23 languages plus auto | Groq Whisper: no streaming, slow spikes |
| LLM | **`sarvam-105b-conversations`** for the main agent, **Groq `gpt-oss-120b`** for the background sub-agent (falls back to `gpt-oss-20b`, then `qwen3.8-27b`) | Fastest measured, ₹10 / ₹25 per 1M tokens (V) | `gpt-6-luna`: 50 requests/day on our account. Claude Haiku 5.5 (SPECS choice) is not compared yet |
| TTS | **Sarvam `bulbul:v4-flash`** | Already benchmarked | – |
| Noise | **Browser built-in first** | Free, no added delay. Stacking a second filter can hurt STT | RNNoise only if the noise test in M5 fails. Voice isolation (other people talking) comes later |

**Languages:** STT understands 23. Everything is spoken with `v4-flash`: one voice (`simran_hi_conversation`) for all Indian languages, because Sarvam's own Punjabi and Tamil v4-flash voices are all male, and `simran_en_conversation` for English. Speech to text and back was right in 10 languages (M). No Urdu voice.

## 4. Turn taking (300 / 1000 ms kept, one early step added)

| Silence | What happens | Can you hear it? |
|---|---|---|
| 180 ms | Flush STT. When the final text arrives, start the turn check, the LLM and the first sentence's TTS together | No, held at the gate |
| 300 ms | Earliest commit. If the check says "finished", open the gate | Yes |
| 1000 ms | Commit even if the check said "not finished" | Yes |
| You speak before the commit | Cancel the reply, keep the text, join your next words to it | No |

- **Turn check:** first a free word list in each script (और, तो, ਤੇ, ਕਿ, and, so…). v2's list only has Latin spellings, so it would miss Hindi and Punjabi text. Then a model. M2 compares four on 60 labelled lines:
  - OpenAI Decisions (254–483 ms, M)
  - `sarvam-prism`
  - Smart Turn v3, local, listens to tone; supports Hindi, Marathi and Bengali but not Punjabi, Tamil or Telugu (V)
  - word list only
- If the check fails or is slow, commit at 600 ms.
- **Resume rule (found in the probe):** after a flush we must send `speech_start` again, or Sarvam drops the rest of the sentence.
- **Language rule (found in the probe):** on auto, short pieces came back in Latin script. M1 fixed most of this without locking: after a pause, the turn so far is sent again as one piece, so Sarvam hears the whole sentence. Locking makes it write English in Gurmukhi letters, so auto stays the default. Still open: very short Punjabi at the start of a call comes back in Latin script.

## 5. Interruption

1. You speak while the agent talks. Silero needs about 100 ms of speech, with a stricter threshold than normal.
2. **Stop at once:** clear the server's audio queue and tell the browser to mute. Target: silent ≤ 200 ms after your first sound. Unplayed audio is kept for a moment.
3. Within about 500 ms, decide what it was:
   - **Backchannel** ("haan", "hmm", "ਹਾਂਜੀ", "ok"): continue from where it stopped. Exception: if the agent just asked a question, "haan" is your answer.
   - **Noise, no words:** continue.
   - **Echo** (text matches what the agent is saying): continue, and count it as an echo failure.
   - **Real speech:** cancel the LLM and the rest of the audio, start a new turn.
4. Save only what you **actually heard** in the history, so the agent never thinks it told you something it didn't.
5. Running tools keep going. Only "stop" or "cancel that" ends them.

**Two bugs to avoid:**
- Sarvam TTS has no cancel message (V). v2 waits for the old sentence to finish before it can speak again. We keep **two warm sockets**: drop the busy one, use the spare, reopen in the background.
- Every piece of audio, text and tool output carries a turn number. Anything from an old turn is thrown away.

## 6. No silence while working

The LLM call that talks to you never waits for a tool. As built, there are two agents:

- **Main agent** (`talker.py`): a small LangGraph graph that only talks. Its three tools, `start_job`, `update_job` and `cancel_job`, return at once.
- **Sub-agent** (`assistant.py`): a LangGraph agent on Groq that does the work with the fake tools, one thread per job, up to 3 at a time. `background.py` runs it and reports progress, approvals and the result back to the main agent.

This is LangGraph's async sub-agent pattern. Their packaged version needs their Agent Server, so the preview uses asyncio tasks; the product would use Temporal.

| When | What you hear | Where it comes from |
|---|---|---|
| Reply not ready 700 ms after commit | A very short "Hmm…" / "ਹਾਂਜੀ…" | Pre-recorded per voice and language |
| A tool starts | "Ek second, calendar dekhti hoon." | The LLM says it before the call; a per-tool template if it doesn't |
| After 6 s of silence | "Barah clinics mil gayi, ab phone numbers check kar rahi hoon." | **Real progress events** from the tool |
| About 20 s | "Isme ek-do minute lagenge. Tab tak kuch aur baat karein?" | Template with the tool's own estimate |
| After that | Only real milestones, at most every 20–30 s. You can talk about anything else | Events |
| Tool finishes | The result, once nobody is speaking | LLM |
| Tool fails or hangs | "Search atak gaya, dobara try karoon?" | Timeout per tool |

Rules:
- A filler never claims work is done and never invents progress.
- Never repeat the same line twice in a row.
- A filler is dropped if the real answer is ready, and you can interrupt it.
- **Fillers don't count as the answer** in our latency numbers. We report "first sound" and "first real answer" separately, as Sierra does.
- Target: no silence over 3 s in the first 20 s of a task.

### Fake tools (first plan; `tools.py` has the 8 that were built, 10-45 s each)

| Tool | Takes | Tests |
|---|---|---|
| `read_calendar` | 1.5 s | Short wait |
| `web_search` | 8 s, with progress | Medium wait, fillers |
| `find_leads` | 60–90 s, with progress | Long job, chatting meanwhile |
| `draft_email` | 5 s | Runs in parallel with others |
| `send_email` | waits for you | **Approval** by voice or button; nothing is sent |
| `flaky_tool` | fails or hangs | Errors and timeouts |

Each tool is `run(args, ctx)` with `ctx.progress(...)`, a timeout, cancel and an idempotency key. In the real product the same call goes through `server/policy` (CLAUDE.md rule 3); long jobs go to the agent's Temporal workflow. Fake tools touch nothing outside the process.

## 7. The test page

- Start / stop, mic meter, language (Auto or fixed), agent (Mira / Kabir)
- State: listening, thinking, speaking, working
- Live captions for both sides, with words you cut off greyed out
- Tool cards with progress, plus Approve / Reject
- A timing bar per turn: silence, STT, check, LLM, TTS, playback
- Session cost in ₹
- Test controls: tool speed, noise suppression on/off, 180/300/1000 ms sliders

## 8. Files

```
agent/voice/tests/preview/
  server.py        page, LiveKit token, starts a session (localhost; `--phone` adds a secret HTTPS link on your Wi-Fi)
  engine.py        turn manager: when you started, paused and finished
  conversation.py  what she says and when: early reply, interruption, fillers, approvals, memory of heard words
  talker.py        the main agent (Sarvam), always free
  background.py    runs sub-agent jobs and keeps the status board
  audio.py         LiveKit in/out, Silero VAD
  setup.py         downloads the LiveKit server and the Silero model
  providers.py     STT, LLM, TTS, turn check: one small class each, swappable
  tools.py         8 fake tools, 10-45 s each (built)
  assistant.py     the sub-agent (Groq) that does the work
  index.html       the test page (voice.js = its logic, face.js = the animated face, face.html = the face alone)
  selftest.py      plays recorded clips through the full pipeline, prints the timing table
  talktest.py      talks to Mira over real WebRTC with recorded voices; results at the bottom
  test_*.py        free tests: engine, conversation, assistant
  probe_stt_llm.py done
```
`engine.py` never imports LiveKit or Sarvam directly. That is what lets it move to `agent/voice/` unchanged. API keys stay on the server; the browser only gets a short-lived room token.

## 9. Build order

Each step ends with something you can try. **M1 to M4 have a first version (2026-12-23)**. Results are at the bottom of `selftest.py` and `talktest.py`. Still open:

- M1: echo on real laptop speakers.
- M2: 30 turns by a real person. With recorded voices: median 1050 ms over 12 turns on a calm laptop, up to 2.2 s on a busy one. The turn check is the word list only; the other three are not compared.
- M3: she went quiet after 281 and 301 ms, above the 200 ms target. Only 2 backchannels tried.
- M4: email approval, changing and cancelling a job work by voice; not yet run with the full 10-45 s waits after the last fixes.

| Step | You can… | Done when |
|---|---|---|
| **M1 Ears** | Speak and see live captions in the browser | Punjabi, Hindi, Hinglish and English work; the agent's own voice on laptop speakers causes ≤ 1 false trigger in 5 min |
| **M2 Conversation** | Have a real back-and-forth | p50 ≤ 1.1 s and p95 ≤ 1.8 s over 30 turns; LLM and turn check chosen from test results |
| **M3 Interruption** | Cut the agent off, say "haan", stop mid-sentence | Stops ≤ 200 ms p95; ≥ 9 of 10 backchannels don't derail it; ≤ 1 of 20 mid-sentence pauses gets cut off |
| **M4 Tools, no silence** | Ask for leads and chat while it works | No gap over 3 s in the first 20 s; no false "done"; approval works by voice |
| **M5 Hard cases** | Use it with a fan, TV or bad wifi | Survives a 10 s network drop and an STT or TTS socket drop; cost per minute measured |
| **Port** | – | `engine.py` moves to `agent/voice/`, real tools replace fake ones |

## 10. Risks

| Risk | Plan |
|---|---|
| **The Sarvam LLM calls tools too eagerly.** It checked the calendar for "how are you?" 20 of 20 times; 3 of 10 with a stricter prompt (M) | Tighter prompt and tool descriptions, then compare with Claude Haiku 5.5 on 30 lines in M2 |
| **It answered Hindi small talk in Marathi** (M) | State the reply language in every request; reject a sentence in the wrong language before TTS |
| STT mistakes: "bees" (20) became "beej", "मीरा" became "मेरा" (M) | Match names by sound; the agent repeats numbers and names back before acting |
| Speculative replies waste tokens and TTS characters | Speculate only the first sentence's audio; show the waste in the UI |
| Voices are per language, so Mira may sound different in Punjabi and Hindi | Pick by ear in M2. `bulbul:v3` keeps one voice across languages at ₹3 instead of ₹2 per 1k characters |
| Laptop echo is worse than expected | Echo text check (§5); headphones as fallback |
| Real mic is slower than our clips | All targets are judged on real mic turns |

**Cost (E):** a 10-minute call with the agent talking half the time is about ₹9 TTS + ₹3–5 STT + ₹1 LLM, so roughly **₹13–15**.

## 11. What changes in SPECS.md

Done 2026-12-23: LiveKit in scope and VAD on the server. The STT, reply model and gate changes below wait for M2.

- §2 lists "live two-way voice with LiveKit" as out of scope. It becomes in scope, self-hosted.
- §3 stack: VAD moves from browser to server; STT becomes Sarvam realtime; spoken replies use the M2 winner instead of assuming Haiku.
- Phase 2 gate becomes the M2 and M3 targets above.

## Sources

- Sarvam: [realtime STT](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming), [TTS streaming](https://docs.sarvam.ai/api/api-guides-tutorials/text-to-speech/streaming-api), [conversational LLM](https://docs.sarvam.ai/api/token-factory/models/sarvam-105b), [pricing](https://docs.sarvam.ai/api/getting-started/pricing)
- [Sierra: Engineering low-latency voice agents](https://sierra.ai/blog/voice-latency)
- LiveKit: [turn detector](https://docs.livekit.io/agents/logic/turns/turn-detector/), [running locally](https://docs.livekit.io/transport/self-hosting/local/), [Sarvam TTS plugin](https://docs.livekit.io/agents/models/tts/plugins/sarvam/)
- [Smart Turn v3](https://github.com/pipecat-ai/smart-turn)
- Our own v1 and v2 results: `docs/LEARNING.md`, 2026-12-20
