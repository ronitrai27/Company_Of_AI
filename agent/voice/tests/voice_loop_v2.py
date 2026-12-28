"""Phase 2 test v2: same loop as voice_loop.py (v1, 2.0 s baseline, left unchanged) plus:

  1. Smart end of turn. A short pause (300 ms) is only a *candidate* end. We transcribe what we have and ask the
     Decisions API "has the founder finished?". Yes -> reply now. No (e.g. "Okay, and...") -> keep listening;
     reply anyway after the long pause (1000 ms). This fixes v1's split turn.
  2. Speculative LLM. At the candidate end, the LLM starts at the same time as the Decisions check. Its
     sentences are held back until the turn is committed; if you keep talking they are thrown away.
  3. One turn at a time. If you start talking again before the agent's audio has started, the in-flight reply
     is cancelled and your new words are merged into the same turn (no more two replies at once).
  4. Choice of STT: --stt sarvam (saaras:v4 WebSocket, flush) or --stt groq (Whisper over REST, one upload
     of the utterance; whisper-large-v3-turbo by default, --groq-model whisper-large-v3 for the big one).

Run (from agent/voice/tests):
    uv run --env-file ../../../.env python voice_loop_v2.py --stt groq              # talk with the mic
    uv run --env-file ../../../.env python voice_loop_v2.py --stt groq --selftest   # no mic, scripted lines
Options: --short-ms 300 --long-ms 1000 --lang en-IN|hi-IN --max-turns 10 --barge-in (headphones only)

Budget guards as in v1, plus: self-test clips are synthesized once and cached in out/selftest_clips/.
Each turn is appended to out/voice_loop_v2_turns.jsonl. Results of the runs are at the bottom of this file.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import contextlib
import hashlib
import io
import json
import os
import re
import threading
import time
import wave
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import sounddevice as sd
from openai import AsyncOpenAI
from sarvamai import AsyncSarvamAI
from sarvamai.types.audio_output import AudioOutput
from sarvamai.types.error_response import ErrorResponse
from sarvamai.types.event_response import EventResponse

# ---------- config ----------
MIC_SR = 16_000
FRAME_MS = 30
FRAME = MIC_SR * FRAME_MS // 1000
TTS_SR = 22_050
LLM_MODEL = "gpt-6-luna"
SARVAM_STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"
TTS_INR_PER_1K = 2.0
MAX_OUTPUT_TOKENS = 120
MAX_UTTERANCE_S = 15
TTS_CHAR_CAP = 4000
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
OUT = Path(__file__).parent / "out"

AGENTS = {
    "mira": {"name": "Mira", "aliases": ["mira", "meera", "myra"], "role": "research lead",
             "voice": {"en-IN": "simran_en_conversation", "hi-IN": "simran_enhi_companion"}},
    "kabir": {"name": "Kabir", "aliases": ["kabir", "kabeer", "kabira"], "role": "sales lead",
              "voice": {"en-IN": "dev_en_conversational", "hi-IN": "shubh_enhi_companion"}},
}

PERSONA = (
    "You are {name}, the {role} at a small startup run by AI agents. You are talking out loud with the founder. "
    "Rules for voice: reply in 1 to 3 short sentences, plain spoken words, no lists, no markdown, no emojis. "
    "Make the first sentence very short (under 8 words) so it can be spoken right away. "
    "If the founder asks for real work, confirm what you will do and by when; do not pretend it is already done. "
    "If the founder speaks Hinglish, reply in natural Hinglish written in Latin script."
)

# Words a finished sentence rarely ends on: a free, instant hint before the Decisions answer.
TRAILING = {"and", "so", "but", "or", "um", "uh", "the", "a", "to", "of", "with", "because", "like", "then", "aur", "toh", "ki"}

# Self-test: each line is a list of pieces; an int is a pause in ms inside the same utterance.
SELFTEST_LINES = [
    ["Mira, can you find me twenty dentist leads in Pune by Friday?"],
    ["Okay, and", 700, "which ones should I call first?"],          # v1 split this into two turns
    ["Kabir, draft a short cold email for those dentists."],
    ["Make it friendlier and mention a free trial."],
    ["Mira, what are you working on right now?"],
]


def now() -> float:
    return time.perf_counter()


DEBUG = False
T0 = time.perf_counter()


def dbg(msg: str) -> None:
    if DEBUG:
        print(f"\n    [{(now() - T0):7.2f}s] {msg}", end="", flush=True)


# ---------- metrics ----------
@dataclass
class Turn:
    n: int
    t_speech_start: float = 0.0
    t_speech_end: float = 0.0       # last voiced frame
    t_candidate: float = 0.0        # short pause reached, check started
    t_stt_final: float = 0.0
    t_decided: float = 0.0
    t_commit: float = 0.0
    t_llm_first_token: float = 0.0
    t_first_sentence: float = 0.0
    t_tts_first_audio: float = 0.0
    t_heard: float = 0.0
    stt: str = ""
    stt_ms: float = 0.0
    audio_s: float = 0.0
    checks: int = 0                 # candidate ends tried (more than 1 = you kept talking)
    cancelled_llm: int = 0          # speculative replies thrown away
    complete_p: float | None = None
    commit_reason: str = ""
    transcript: str = ""
    reply: str = ""
    agent: str = "mira"
    decision: dict = field(default_factory=dict)
    usage: dict = field(default_factory=dict)

    def rel(self, t: float) -> int | None:
        return round((t - self.t_speech_end) * 1000) if t else None

    def report(self) -> str:
        d = self.decision
        return (
            f"  timeline after you stopped (ms): candidate={self.rel(self.t_candidate)}  stt_final={self.rel(self.t_stt_final)}"
            f"  decided={self.rel(self.t_decided)}  commit={self.rel(self.t_commit)}  llm_first_token={self.rel(self.t_llm_first_token)}"
            f"  first_sentence={self.rel(self.t_first_sentence)}  tts_first_audio={self.rel(self.t_tts_first_audio)}  HEARD={self.rel(self.t_heard)}\n"
            f"  stt={self.stt} {self.stt_ms:.0f}ms  finished_p={self.complete_p}  commit={self.commit_reason}  checks={self.checks}"
            f"  cancelled_llm={self.cancelled_llm}  agent={d.get('agent')} task={d.get('is_task')} finished_check={d.get('finished_ms')}ms meta={d.get('meta_ms')}ms"
        )

    def row(self) -> dict:
        r = {k: v for k, v in asdict(self).items() if not k.startswith("t_")}
        for k in ("t_candidate", "t_stt_final", "t_decided", "t_commit", "t_llm_first_token", "t_first_sentence", "t_tts_first_audio", "t_heard"):
            r[k[2:] + "_ms"] = self.rel(getattr(self, k))
        return r


class Costs:
    def __init__(self) -> None:
        self.tts_chars = 0
        self.stt_audio_s = 0.0
        self.stt_calls = 0
        self.llm_in = self.llm_cached = self.llm_out = 0
        self.llm_wasted_out = 0
        self.dec_in = 0

    def summary(self) -> str:
        return (
            f"TTS {self.tts_chars} chars = Rs {self.tts_chars / 1000 * TTS_INR_PER_1K:.2f} | "
            f"STT {self.stt_audio_s:.1f} s audio in {self.stt_calls} calls | "
            f"LLM tokens in={self.llm_in} (cached {self.llm_cached}) out={self.llm_out} | "
            f"Decisions input tokens={self.dec_in} (output not charged)"
        )


# ---------- audio out ----------
class Player:
    def __init__(self) -> None:
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.on_first_sample = None
        self.last_audio_t = 0.0
        self.stream = sd.RawOutputStream(samplerate=TTS_SR, channels=1, dtype="int16", callback=self._cb, blocksize=1024)
        self.stream.start()

    def _cb(self, outdata, frames, _time, _status) -> None:
        need = frames * 2
        with self.lock:
            chunk = bytes(self.buf[:need])
            del self.buf[:need]
        if chunk:
            self.last_audio_t = now()
            if self.on_first_sample:
                cb, self.on_first_sample = self.on_first_sample, None
                cb()
        outdata[: len(chunk)] = chunk
        outdata[len(chunk):] = b"\x00" * (need - len(chunk))

    def push(self, pcm: bytes) -> None:
        with self.lock:
            self.buf.extend(pcm)

    def clear(self) -> None:
        with self.lock:
            self.buf.clear()

    def busy(self, tail_s: float = 0.3) -> bool:
        with self.lock:
            if self.buf:
                return True
        return now() - self.last_audio_t < tail_s


def strip_wav_header(b: bytes) -> bytes:
    if b[:4] == b"RIFF":
        i = b.find(b"data")
        return b[i + 8:] if i >= 0 else b[44:]
    return b


def pcm_to_wav(pcm: bytes, sr: int = MIC_SR) -> bytes:
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return bio.getvalue()


# ---------- TTS (same as v1) ----------
class TTS:
    def __init__(self, sarvam: AsyncSarvamAI, player: Player, costs: Costs, lang: str) -> None:
        self.sarvam, self.player, self.costs, self.lang = sarvam, player, costs, lang
        self.q: asyncio.Queue[tuple[int, str, Turn | None]] = asyncio.Queue()
        self.gen = 0
        self.ws = None
        self._cm = None
        self.voice = None
        self.idle = asyncio.Event()
        self.idle.set()

    async def connect(self, voice: str) -> float:
        t0 = now()
        if self._cm:
            with contextlib.suppress(Exception):
                await self._cm.__aexit__(None, None, None)
        self._cm = self.sarvam.text_to_speech_streaming.connect(model=TTS_MODEL, send_completion_event="true")
        self.ws = await self._cm.__aenter__()
        await self.ws.configure(target_language_code=self.lang, speaker=voice, output_audio_codec="linear16", speech_sample_rate=TTS_SR)
        self.voice = voice
        return (now() - t0) * 1000

    async def set_voice(self, voice: str) -> None:
        if voice != self.voice:
            await self.ws.configure(target_language_code=self.lang, speaker=voice, output_audio_codec="linear16", speech_sample_rate=TTS_SR)
            self.voice = voice

    def say(self, text: str, turn: Turn | None) -> None:
        if self.costs.tts_chars + len(text) > TTS_CHAR_CAP:
            print("  [budget] TTS char cap reached, not speaking.")
            return
        self.idle.clear()
        self.q.put_nowait((self.gen, text, turn))

    def cancel(self) -> None:
        self.gen += 1
        while not self.q.empty():
            self.q.get_nowait()
        self.player.clear()

    async def keepalive(self) -> None:
        while True:
            await asyncio.sleep(40)
            if self.idle.is_set():
                with contextlib.suppress(Exception):
                    await self.ws.ping()

    async def worker(self) -> None:
        while True:
            gen, text, turn = await self.q.get()
            if gen == self.gen:
                for _ in range(2):
                    try:
                        await self._speak(gen, text, turn)
                        break
                    except Exception as e:  # noqa: BLE001 - A failed TTS attempt reconnects once.
                        print(f"  [tts] {type(e).__name__}: {e} -> reconnecting")
                        await self.connect(self.voice)
            if self.q.empty():
                self.idle.set()

    async def _speak(self, gen: int, text: str, turn: Turn | None) -> None:
        self.costs.tts_chars += len(text)
        await self.ws.convert(text)
        await self.ws.flush()
        while True:
            msg = await asyncio.wait_for(self.ws.recv(), 15)
            if isinstance(msg, AudioOutput):
                if gen != self.gen:
                    continue
                if turn and not turn.t_tts_first_audio:
                    turn.t_tts_first_audio = now()
                self.player.push(strip_wav_header(base64.b64decode(msg.data.audio)))
            elif isinstance(msg, EventResponse) and msg.data.event_type == "final":
                return
            elif isinstance(msg, ErrorResponse):
                raise RuntimeError(str(msg.data))


# ---------- STT backends: feed() audio, transcript() = text of everything so far ----------
class SarvamSTT:
    """WebSocket opened at speech start. transcript() flushes; the socket stays open if you keep talking."""

    name = "sarvam"

    def __init__(self, sarvam: AsyncSarvamAI, lang: str, keyterms: list[str], costs: Costs) -> None:
        self.sarvam, self.lang, self.keyterms, self.costs = sarvam, lang, keyterms, costs
        self.audio: asyncio.Queue[bytes | str] = asyncio.Queue()
        self.segments: list[str] = []
        self.flush_done: asyncio.Event = asyncio.Event()
        self.ready = asyncio.Event()
        self.connect_ms = 0.0
        self.task = asyncio.create_task(self._run())

    def feed(self, pcm: bytes) -> None:
        self.audio.put_nowait(pcm)

    async def transcript(self) -> str:
        self.flush_done = asyncio.Event()
        self.audio.put_nowait("FLUSH")
        self.costs.stt_calls += 1
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self.flush_done.wait(), 3.0)
        return " ".join(self.segments).strip()

    async def close(self) -> None:
        self.audio.put_nowait("CLOSE")
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self.task, 2)

    async def _run(self) -> None:
        t0 = now()
        async with self.sarvam.speech_to_text_streaming.connect(
            language_code=self.lang, model=SARVAM_STT_MODEL, sample_rate="16000", input_audio_codec="pcm_s16le",
            flush_signal="true", keyterms=json.dumps(self.keyterms),
        ) as ws:
            self.connect_ms = (now() - t0) * 1000
            waiting_flush = False

            async def reader() -> None:
                nonlocal waiting_flush
                while True:
                    msg = await ws.recv()
                    if msg.type == "data":
                        text = (getattr(msg.data, "transcript", "") or "").strip()
                        if text:
                            self.segments.append(text)
                        if waiting_flush:
                            waiting_flush = False
                            self.flush_done.set()
                    elif msg.type == "error":
                        print(f"  [stt] error: {msg.data}")
                        self.flush_done.set()

            rtask = asyncio.create_task(reader())
            try:
                pending = bytearray()
                while True:
                    item = await self.audio.get()
                    if isinstance(item, bytes):
                        pending.extend(item)
                    if pending and (not isinstance(item, bytes) or len(pending) >= MIC_SR * 2 * 0.12):
                        await ws.transcribe(audio=base64.b64encode(bytes(pending)).decode(), encoding="audio/wav", sample_rate=MIC_SR)
                        pending.clear()
                    if item == "FLUSH":
                        waiting_flush = True
                        await ws.flush()
                    elif item == "CLOSE":
                        break
            finally:
                rtask.cancel()


class GroqSTT:
    """Whisper on Groq: no streaming, so we upload the whole utterance at each candidate end."""

    name = "groq"

    def __init__(self, groq: AsyncOpenAI, model: str, lang: str, keyterms: list[str], costs: Costs) -> None:
        self.groq, self.model, self.costs = groq, model, costs
        self.lang = lang.split("-")[0]
        self.prompt = ", ".join(keyterms) + "."          # "Names: ..." made Whisper write "Namesh"
        self.pcm = bytearray()
        self.connect_ms = 0.0

    def feed(self, pcm: bytes) -> None:
        self.pcm.extend(pcm)

    async def transcript(self) -> str:
        self.costs.stt_calls += 1
        r = await self.groq.audio.transcriptions.create(
            model=self.model, file=("speech.wav", pcm_to_wav(bytes(self.pcm))), language=self.lang,
            prompt=self.prompt, temperature=0, response_format="json",
        )
        return (r.text or "").strip()

    async def close(self) -> None:
        return None


# ---------- reply output: held until the turn is committed ----------
class Gate:
    def __init__(self, tts: TTS, turn: Turn) -> None:
        self.tts, self.turn = tts, turn
        self.held: list[str] = []
        self.open = False

    def say(self, s: str) -> None:
        if self.open:
            self.tts.say(s, self.turn)
        else:
            self.held.append(s)

    def commit(self) -> None:
        self.open = True
        for s in self.held:
            self.tts.say(s, self.turn)
        self.held.clear()


def sentence_cut(buf: str, first: bool) -> int | None:
    m = re.search(r"[.!?।]\s", buf)
    if m:
        return m.end()
    if first and len(buf) > 60:
        c = buf.rfind(", ")
        if c > 20:
            return c + 1
    return None


# ---------- the loop ----------
class VoiceLoop:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.oai = AsyncOpenAI(timeout=15, max_retries=1)
        self.groq = (AsyncOpenAI(api_key=os.environ.get("GROQ_API_KEY", ""), base_url=GROQ_BASE_URL, timeout=8, max_retries=0)
                     if args.stt == "groq" else None)
        self.sarvam = AsyncSarvamAI()
        self.costs = Costs()
        self.player = Player()
        self.tts = TTS(self.sarvam, self.player, self.costs, args.lang)
        self.history: list[dict] = []
        self.agent = "mira"
        self.turns = 0
        self.keyterms = [a["name"] for a in AGENTS.values()]
        # current turn state
        self.turn: Turn | None = None
        self.stt = None
        self.check_task: asyncio.Task | None = None
        self.reply_task: asyncio.Task | None = None
        self.long_pause = asyncio.Event()
        self.turn_done = asyncio.Event()
        self.turn_done.set()
        OUT.mkdir(exist_ok=True)
        self.log = (OUT / "voice_loop_v2_turns.jsonl").open("a", encoding="utf-8")

    def new_stt(self):
        if self.args.stt == "groq":
            return GroqSTT(self.groq, self.args.groq_model, self.args.lang, self.keyterms, self.costs)
        return SarvamSTT(self.sarvam, self.args.lang, self.keyterms, self.costs)

    def route_by_name(self, text: str) -> str:
        low = text.lower()
        hits = [(m.start(), k) for k, a in AGENTS.items() for al in a["aliases"] if (m := re.search(rf"\b{al}\b", low))]
        return min(hits)[1] if hits else self.agent

    async def decide(self, text: str, kind: str) -> dict:
        """Decisions API. kind="finished" is on the critical path, so it is one short question;
        kind="meta" (which agent, is it a task) runs alongside and never blocks the reply."""
        t0 = now()
        if kind == "finished":
            ctx = f"Founder said (live speech transcript, may be cut off): {text}"
            questions = [{"type": "predicate", "name": "finished",
                          "instructions": "Has the founder finished their thought so the agent should reply now? "
                                          "Say no if the words trail off or stop mid-sentence (for example ending in 'and', 'so', 'but', 'um')."}]
        else:
            ctx = text
            questions = [
                    {"type": "choice", "name": "agent", "instructions": "Which agent is the founder speaking to?",
                     "choices": [{"value": k, "description": f"{a['name']} (may be written {', '.join(a['aliases'][1:])}), {a['role']}"} for k, a in AGENTS.items()]
                     + [{"value": "none", "description": "No agent is named"}]},
                    {"type": "predicate", "name": "is_task", "instructions": "Is the founder asking for work to be done, not just chatting?"},
                ]
        try:
            d = await self.oai.decisions.create(model=LLM_MODEL, input=ctx, questions=questions)
            out: dict = {kind + "_ms": round((now() - t0) * 1000)}
            for a in d.answers:
                if a.type == "predicate":
                    out[a.name] = round(a.probability, 2)
                elif a.type == "choice":
                    out["agent"] = a.choice
            self.costs.dec_in += d.usage.input_tokens if d.usage else 0
            return out
        except Exception as e:  # noqa: BLE001 - Return decision failures as part of the probe result.
            return {"error": str(e)[:120], kind + "_ms": round((now() - t0) * 1000)}

    async def generate(self, turn: Turn, text: str, gate: Gate) -> None:
        """LLM stream -> sentences -> gate (held until commit)."""
        a = AGENTS[turn.agent]
        buf = full = ""
        first = True
        msgs = self.history[-12:] + [{"role": "user", "content": text}]
        stream = await self.oai.responses.create(
            model=LLM_MODEL, instructions=PERSONA.format(**a), input=msgs, max_output_tokens=MAX_OUTPUT_TOKENS,
            reasoning={"effort": "none"}, stream=True, store=False, prompt_cache_key=f"voice-{turn.agent}",
        )
        try:
            async for ev in stream:
                if ev.type == "response.output_text.delta":
                    if not turn.t_llm_first_token:
                        turn.t_llm_first_token = now()
                    buf += ev.delta
                    full += ev.delta
                    while (cut := sentence_cut(buf, first)) is not None:
                        s, buf = buf[:cut].strip(), buf[cut:]
                        if s:
                            if first:
                                turn.t_first_sentence = now()
                                first = False
                            gate.say(s)
                elif ev.type == "response.completed" and ev.response.usage:
                    u = ev.response.usage
                    cached = getattr(u.input_tokens_details, "cached_tokens", 0) or 0
                    turn.usage = {"in": u.input_tokens, "cached": cached, "out": u.output_tokens}
                    self.costs.llm_in += u.input_tokens
                    self.costs.llm_cached += cached
                    self.costs.llm_out += u.output_tokens
            if buf.strip():
                if first:
                    turn.t_first_sentence = now()
                gate.say(buf.strip())
        finally:
            turn.reply = full.strip()

    async def check(self, turn: Turn) -> None:
        """Candidate end: transcribe, then Decisions + speculative LLM in parallel; commit or wait."""
        turn.checks += 1
        turn.t_candidate = now()
        t0 = now()
        try:
            text = await asyncio.wait_for(self.stt.transcript(), 8)
        except TimeoutError:
            print("  [stt] timeout")
            text = ""
        except Exception as e:
            if isinstance(e, asyncio.CancelledError):
                raise
            print(f"  [stt] {type(e).__name__}: {str(e)[:150]}")
            text = ""
        dbg(f"check#{turn.checks} stt {self.stt.name} {(now() - t0) * 1000:.0f}ms -> {text!r}")
        turn.stt_ms = (now() - t0) * 1000
        turn.t_stt_final = now()
        if not text:                                         # noise only: drop the turn after the long pause
            await self.long_pause.wait()
            print(" (heard nothing usable)")
            await self.stt.close()
            self.turn = None
            self.turn_done.set()
            return
        turn.transcript = text
        turn.agent = self.route_by_name(text)
        a = AGENTS[turn.agent]
        await self.tts.set_voice(a["voice"][self.args.lang])
        gate = Gate(self.tts, turn)
        gen = asyncio.create_task(self.generate(turn, text, gate))
        meta = asyncio.create_task(self.decide(text, "meta"))
        try:
            last_word = re.sub(r"[^\w\s]", "", text.lower()).split()[-1:]
            if last_word and last_word[0] in TRAILING:      # free hint: clearly not finished, skip the call
                turn.complete_p = 0.0
            else:
                fin = await self.decide(text, "finished")
                turn.decision.update(fin)
                turn.complete_p = fin.get("finished", 1.0)
            turn.t_decided = now()
            dbg(f"decided finished_p={turn.complete_p} {turn.decision}")
            if turn.complete_p >= 0.5:
                turn.commit_reason = "finished"
            else:
                await self.long_pause.wait()                # not finished: wait for the long pause
                turn.commit_reason = "long_pause"
            # commit: from here the reply may be heard
            turn.t_commit = now()
            self.agent = turn.agent                          # sticky routing (first run forgot this: turn 4 went to Mira)
            self.player.on_first_sample = lambda: setattr(turn, "t_heard", now())
            gate.commit()
            print(f"\nyou   : {text}")
            await asyncio.wait_for(gen, 20)
            dbg("llm done")
            turn.decision.update(await meta)
            self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": turn.reply}]
            await asyncio.wait_for(self.tts.idle.wait(), 30)
            while self.player.busy(0.05):
                await asyncio.sleep(0.05)
            print(f"{a['name']:<6}: {turn.reply}")
            print(turn.report())
            self.log.write(json.dumps(turn.row(), ensure_ascii=False) + "\n")
            self.log.flush()
            self.costs.stt_audio_s += turn.audio_s
            await self.stt.close()
            self.turn = None
            self.turn_done.set()
        except asyncio.CancelledError:
            gen.cancel()
            meta.cancel()
            turn.cancelled_llm += 1
            raise
        except Exception as e:  # noqa: BLE001 - Cancel the active generation and close the failed turn.
            gen.cancel()
            print(f"\n  [turn {turn.n}] failed: {type(e).__name__}: {str(e)[:150]}")
            await self.stt.close()
            self.turn = None
            self.turn_done.set()

    def resume(self) -> None:
        """You kept talking: drop the speculative reply (only allowed before any audio was heard)."""
        dbg("resume: you kept talking, speculative check cancelled")
        if self.check_task and not self.check_task.done():
            self.check_task.cancel()
        self.check_task = None
        self.tts.cancel()
        self.long_pause.clear()
        self.turn.t_commit = self.turn.t_decided = self.turn.t_llm_first_token = self.turn.t_first_sentence = 0.0
        self.turn.t_tts_first_audio = 0.0

    # --- frames ---
    async def mic_frames(self):
        loop = asyncio.get_running_loop()
        q: asyncio.Queue[bytes] = asyncio.Queue()

        def cb(indata, _frames, _time, _status):
            loop.call_soon_threadsafe(q.put_nowait, bytes(indata))

        with sd.RawInputStream(samplerate=MIC_SR, channels=1, dtype="int16", blocksize=FRAME, callback=cb):
            while True:
                yield await q.get()

    async def clip_frames(self, clips: list[bytes]):
        silence = b"\x00" * (FRAME * 2)
        for _ in range(int(1000 / FRAME_MS)):
            yield silence
            await asyncio.sleep(FRAME_MS / 1000)
        for pcm in clips:
            while not self.turn_done.is_set() or self.player.busy(0.6):
                yield silence
                await asyncio.sleep(FRAME_MS / 1000)
            self.turn_done.clear()
            for i in range(0, len(pcm), FRAME * 2):
                yield pcm[i:i + FRAME * 2].ljust(FRAME * 2, b"\x00")
                await asyncio.sleep(FRAME_MS / 1000)
        while True:
            yield silence
            await asyncio.sleep(FRAME_MS / 1000)

    async def run(self) -> None:
        a = self.args
        stt_desc = a.groq_model if a.stt == "groq" else SARVAM_STT_MODEL
        print(f"v2  LLM={LLM_MODEL}  STT={a.stt}:{stt_desc}  TTS={TTS_MODEL}  lang={a.lang}  short={a.short_ms}ms long={a.long_ms}ms")
        ms = await self.tts.connect(AGENTS[self.agent]["voice"][a.lang])
        t0 = now()
        # Warm-ups: the first real call to each API was 1.3-1.7 s in the first run, later calls 0.2-0.4 s.
        # These cost almost nothing (a tiny LLM reply, ~100 Decisions input tokens, 0.5 s of silence to Whisper).
        warm = [self.oai.responses.create(model=LLM_MODEL, input="hi", max_output_tokens=16, reasoning={"effort": "none"}, store=False),
                self.oai.decisions.create(model=LLM_MODEL, input="hi", questions=[{"type": "predicate", "name": "x", "instructions": "Is this a greeting?"}])]
        if self.groq:
            warm.append(self.groq.audio.transcriptions.create(model=a.groq_model, file=("w.wav", pcm_to_wav(b"\x00" * MIC_SR)), language="en"))
        res = await asyncio.gather(*warm, return_exceptions=True)
        errs = [f"{type(r).__name__}: {str(r)[:100]}" for r in res if isinstance(r, Exception)]
        print(f"  TTS socket ready in {ms:.0f} ms, OpenAI/Groq warm-up {(now() - t0) * 1000:.0f} ms {errs or ''}")
        workers = [asyncio.create_task(self.tts.worker()), asyncio.create_task(self.tts.keepalive())]

        if a.selftest:
            lines = SELFTEST_LINES[: a.max_turns]
            frames = self.clip_frames([await self.make_clip(x) for x in lines])
            a.max_turns = len(lines)
        else:
            frames = self.mic_frames()

        noise: list[float] = []
        thr = 0.0
        preroll: collections.deque[bytes] = collections.deque(maxlen=10)
        voiced = silence_ms = 0
        print("Calibrating mic noise for 1 s, stay quiet...")
        async for f in frames:
            rms = float(np.sqrt(np.mean(np.frombuffer(f, dtype=np.int16).astype(np.float32) ** 2)))
            if len(noise) < 33:
                noise.append(rms)
                if len(noise) == 33:
                    thr = max(float(np.percentile(noise, 90)) * 3.0, 250.0)
                    print(f"  speech threshold rms={thr:.0f}. Speak now (say 'Mira ...' or 'Kabir ...'). Ctrl+C to quit.\n")
                continue

            if self.turn is None and self.turns >= a.max_turns:
                print(f"\n[budget] max turns ({a.max_turns}) reached, finishing.")
                break
            playing = self.player.busy()
            t = self.turn
            heard = bool(t and t.t_heard)

            if t is None or heard:
                # waiting for a new turn (or the agent is talking)
                if playing and not a.barge_in:
                    preroll.clear()
                    voiced = 0
                    continue
                if t is not None and not (playing and a.barge_in):
                    continue                                 # reply finishing; wait for check() to close it
                preroll.append(f)
                voiced = voiced + 1 if rms > thr * (2.0 if playing else 1.0) else 0
                if voiced < 3:
                    continue
                if playing:                                  # barge-in
                    if self.check_task:
                        self.check_task.cancel()
                    self.tts.cancel()
                    print("  [barge-in] agent stopped")
                if self.turns >= a.max_turns:
                    break
                self.turns += 1
                self.turn = t = Turn(self.turns, t_speech_start=now(), t_speech_end=now())
                self.check_task = None                       # bug in first run: a finished task blocked the next turn's check
                self.turn_done.clear()
                self.long_pause.clear()
                self.stt = self.new_stt()
                for p in preroll:
                    self.stt.feed(p)
                preroll.clear()
                silence_ms = 0
                print("  ...listening", end="", flush=True)
                continue

            # inside a turn that has not been heard yet: keep feeding audio
            self.stt.feed(f)
            t.audio_s += FRAME_MS / 1000
            if rms > thr:
                if silence_ms >= a.short_ms and self.check_task:   # you kept talking after a candidate end
                    self.resume()
                    print(" ...(still listening)", end="", flush=True)
                silence_ms = 0
                t.t_speech_end = now()
                if t.audio_s >= MAX_UTTERANCE_S and not self.check_task:
                    self.check_task = asyncio.create_task(self.check(t))
                    self.long_pause.set()
            else:
                silence_ms += FRAME_MS
                if silence_ms >= a.short_ms and self.check_task is None:
                    self.check_task = asyncio.create_task(self.check(t))
                if silence_ms >= a.long_ms:
                    self.long_pause.set()

        await self.turn_done.wait()
        for w in workers:
            w.cancel()

    async def make_clip(self, pieces: list) -> bytes:
        """Self-test: synthesize the founder's line once (cached on disk), resample to 16 kHz."""
        cache = OUT / "selftest_clips"
        cache.mkdir(parents=True, exist_ok=True)
        out = bytearray()
        for p in pieces:
            if isinstance(p, int):
                out.extend(b"\x00" * (MIC_SR * 2 * p // 1000))
                continue
            f = cache / (hashlib.sha1(f"{p}|{self.args.lang}".encode()).hexdigest()[:12] + ".pcm")
            if not f.exists():
                r = await self.sarvam.text_to_speech.convert(
                    text=p, language_code=self.args.lang, model=TTS_MODEL,
                    speaker=AGENTS["kabir"]["voice"][self.args.lang], speech_sample_rate=TTS_SR, output_audio_codec="linear16",
                )
                self.costs.tts_chars += len(p)
                x = np.frombuffer(strip_wav_header(base64.b64decode("".join(r.audios))), dtype=np.int16).astype(np.float32)
                y = np.interp(np.arange(0, len(x) / TTS_SR, 1 / MIC_SR), np.arange(len(x)) / TTS_SR, x)
                f.write_bytes(np.clip(y, -32768, 32767).astype(np.int16).tobytes())
            out.extend(f.read_bytes())
        out.extend(b"\x00" * (MIC_SR * 2 * 1500 // 1000))   # the founder stops talking
        return bytes(out)


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--stt", default="sarvam", choices=["sarvam", "groq"])
    p.add_argument("--groq-model", default="whisper-large-v3-turbo", choices=["whisper-large-v3-turbo", "whisper-large-v3"])
    p.add_argument("--short-ms", type=int, default=300)
    p.add_argument("--long-ms", type=int, default=1000)
    p.add_argument("--lang", default="en-IN", choices=["en-IN", "hi-IN"])
    p.add_argument("--max-turns", type=int, default=10)
    p.add_argument("--barge-in", action="store_true")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--debug", action="store_true")
    args = p.parse_args()
    global DEBUG
    DEBUG = args.debug
    loop = VoiceLoop(args)
    try:
        await loop.run()
    finally:
        print("\n=== session cost ===\n" + loop.costs.summary())
        loop.log.close()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())

# ---------------------------------------------------------------------------
# RESULTS 2026-12-20, --selftest (5 scripted lines, TTS clips as the founder, no mic), en-IN,
# short pause 300 ms, long pause 1000 ms. Same laptop and home wifi as v1. ms after the last voiced frame.
#
# Run A: --stt groq (whisper-large-v3-turbo), after the fixes below
# turn                          candidate stt_final decided llm_1st_tok 1st_sent tts_1st_audio HEARD  groq_stt
# 1 Mira, 20 dentist leads          316      690     1174     1217      1413      1615      1632     374
# 2 "Okay, and" <700ms> which...    315     1506     1760     2066      2378      2683      2700    1191
# 3 Kabir, cold email               314      727     1203     1103      1178      1551      1589     414
# 4 friendlier, free trial          326      714     1040     1297      1389      1508      1546     388
# 5 Mira, what are you on now       313     1336     1646     1864      1979      2262      2263    1023
# HEARD median 1632 ms (v1: ~2000). 3 of 5 turns under 1.65 s; the 2 slow ones are Groq STT spikes (1.0-1.2 s).
#
# - Split-turn bug fixed: "Okay, and" + 700 ms pause + "which ones..." became ONE turn (check cancelled, resumed).
# - Pause after "Mira," / "Kabir," also triggered a check that was cancelled; costs one extra STT call, no reply.
# - Groq Whisper turbo: 308-495 ms normally, 1.0-1.2 s spikes (free tier). "Names: Mira, Kabir." as prompt made
#   it write "Namesh"; prompt "Mira, Kabir." fixed it. It spelled Mira right, Sarvam wrote "Meera".
# - Decisions "finished?" check: 254-483 ms (one short question). Probabilities: 1.0, 0.8, 0.53, 0.98, 0.99.
#   0.53 on a complete request is close to the 0.5 line: threshold needs labelled examples.
# - The speculative LLM start overlapped with the check: first token came at about the same time as the decision.
# - Cost: TTS 684 chars = Rs 1.37 | Groq STT 26.1 s in 7 calls (free tier) | LLM 1212 in / 174 out tokens |
#   Decisions 2350 input tokens (~$0.0002).
#
# Run B: --stt sarvam -> not measured. OpenAI rate limit hit: gpt-6-luna on this account allows 50 requests/day and
#   10/minute. v2 makes ~3 requests per turn (LLM + 2 Decisions, + warm-ups), so ~15 turns a day. STT itself worked
#   and also merged "Okay and. Which ones should I call first?" into one turn.
# Bugs found while testing (fixed): a finished check task blocked every later turn; sticky routing was not saved
#   (turn 4 went to Mira instead of Kabir); missing timeouts let a stuck call hang the loop.
