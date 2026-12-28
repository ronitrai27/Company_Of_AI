"""Phase 2 test: talk to an agent and hear it answer, with every stage streamed.

    you speak -> local VAD -> Sarvam STT (saaras:v4, WebSocket, opened when you START talking)
              -> gpt-6-luna (Responses API, streamed, reasoning effort "none")
              -> sentence chunker -> Sarvam TTS (bulbul:v4-flash, one warm WebSocket)
              -> speakers (sentence 2 is generated while sentence 1 plays)
    In parallel: Decisions API (gpt-6-luna) checks which agent you addressed and whether it is a task.

Run (from agent/voice/tests):
    uv run --env-file ../../../.env python voice_loop.py              # talk with the mic
    uv run --env-file ../../../.env python voice_loop.py --selftest   # no mic: feeds TTS clips of 5 founder lines as "you"
Options: --silence-ms 500  --lang en-IN|hi-IN  --max-turns 10  --barge-in (headphones only)

Budget guards: max turns, 15 s max per utterance, 120 output tokens per reply, TTS char cap.
Audio is only sent to STT while you are speaking (local VAD), so silence is not billed.
Say "Mira ..." or "Kabir ..." to pick an agent. Ctrl+C to quit; the cost summary prints at exit.
Each turn is appended to out/voice_loop_turns.jsonl.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import collections
import contextlib
import json
import re
import threading
import time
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
FRAME = MIC_SR * FRAME_MS // 1000          # samples per VAD frame
TTS_SR = 22_050
LLM_MODEL = "gpt-6-luna"
STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"
TTS_INR_PER_1K = 2.0                        # Sarvam pay-as-you-go, measured price page
MAX_OUTPUT_TOKENS = 120
MAX_UTTERANCE_S = 15
TTS_CHAR_CAP = 4000                         # about Rs 8 of TTS per session
OUT = Path(__file__).parent / "out"

AGENTS = {
    "mira": {"name": "Mira", "aliases": ["mira", "meera", "myra"], "role": "research lead", "voice": {"en-IN": "simran_en_conversation", "hi-IN": "simran_enhi_companion"}},
    "kabir": {"name": "Kabir", "aliases": ["kabir", "kabeer", "kabira"], "role": "sales lead", "voice": {"en-IN": "dev_en_conversational", "hi-IN": "shubh_enhi_companion"}},
}

PERSONA = (
    "You are {name}, the {role} at a small startup run by AI agents. You are talking out loud with the founder. "
    "Rules for voice: reply in 1 to 3 short sentences, plain spoken words, no lists, no markdown, no emojis. "
    "Make the first sentence very short (under 8 words) so it can be spoken right away. "
    "If the founder asks for real work, confirm what you will do and by when; do not pretend it is already done. "
    "If the founder speaks Hinglish, reply in natural Hinglish written in Latin script."
)


SELFTEST_LINES = [
    "Mira, can you find me twenty dentist leads in Pune by Friday?",
    "Okay. And which ones should I call first?",
    "Kabir, draft a short cold email for those dentists.",
    "Make it friendlier and mention a free trial.",
    "Mira, what are you working on right now?",
]


def now() -> float:
    return time.perf_counter()


# ---------- metrics ----------
@dataclass
class Turn:
    n: int
    t_speech_start: float = 0.0
    t_speech_end: float = 0.0       # last voiced frame
    t_vad_end: float = 0.0          # VAD decided the turn is over
    t_stt_final: float = 0.0
    t_llm_first_token: float = 0.0
    t_first_sentence: float = 0.0
    t_tts_first_audio: float = 0.0  # first audio bytes back from TTS
    t_heard: float = 0.0            # first audio sample actually played
    stt_connect_ms: float = 0.0
    audio_s: float = 0.0
    transcript: str = ""
    reply: str = ""
    agent: str = "mira"
    decision: dict = field(default_factory=dict)
    usage: dict = field(default_factory=dict)
    interrupted: bool = False

    def rel(self, t: float) -> float | None:
        return round((t - self.t_speech_end) * 1000) if t else None

    def report(self) -> str:
        d = self.decision
        dec = f"decision={d.get('agent')}({d.get('agent_p', 0):.2f}) task={d.get('is_task', 0):.2f} in {d.get('ms')}ms" if d else "decision=n/a"
        return (
            f"  timeline after you stopped (ms): vad_end={self.rel(self.t_vad_end)}  stt_final={self.rel(self.t_stt_final)}"
            f"  llm_first_token={self.rel(self.t_llm_first_token)}  first_sentence={self.rel(self.t_first_sentence)}"
            f"  tts_first_audio={self.rel(self.t_tts_first_audio)}  HEARD={self.rel(self.t_heard)}\n"
            f"  stt_connect={self.stt_connect_ms:.0f}ms (hidden while you talk)  audio={self.audio_s:.1f}s  {dec}"
        )

    def row(self) -> dict:
        r = {k: v for k, v in asdict(self).items() if not k.startswith("t_")}
        for k in ("t_vad_end", "t_stt_final", "t_llm_first_token", "t_first_sentence", "t_tts_first_audio", "t_heard"):
            r[k[2:] + "_ms"] = self.rel(getattr(self, k))
        return r


class Costs:
    def __init__(self) -> None:
        self.tts_chars = 0
        self.stt_audio_s = 0.0
        self.llm_in = self.llm_cached = self.llm_out = 0
        self.dec_in = 0

    def summary(self) -> str:
        return (
            f"TTS {self.tts_chars} chars = Rs {self.tts_chars / 1000 * TTS_INR_PER_1K:.2f} | "
            f"STT {self.stt_audio_s:.1f} s of audio sent | "
            f"LLM tokens in={self.llm_in} (cached {self.llm_cached}) out={self.llm_out} | "
            f"Decisions input tokens={self.dec_in} (output not charged)"
        )


# ---------- audio out ----------
class Player:
    """Plays int16 PCM from a buffer; clear() stops instantly (barge-in)."""

    def __init__(self) -> None:
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.on_first_sample = None   # callable set per turn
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


# ---------- TTS: one warm socket, sentences in order ----------
class TTS:
    def __init__(self, sarvam: AsyncSarvamAI, player: Player, costs: Costs, lang: str) -> None:
        self.sarvam, self.player, self.costs, self.lang = sarvam, player, costs, lang
        self.q: asyncio.Queue[tuple[int, str, Turn | None]] = asyncio.Queue()
        self.gen = 0          # bumped on barge-in: stale audio is dropped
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
            await asyncio.sleep(40)          # Sarvam closes idle sockets after ~60 s
            if self.idle.is_set():
                with contextlib.suppress(Exception):
                    await self.ws.ping()

    async def worker(self) -> None:
        while True:
            gen, text, turn = await self.q.get()
            if gen == self.gen:
                for attempt in range(2):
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


# ---------- STT: one socket per utterance, opened at speech start ----------
class STTTurn:
    def __init__(self, sarvam: AsyncSarvamAI, lang: str, turn: Turn, keyterms: list[str]) -> None:
        self.sarvam, self.lang, self.turn, self.keyterms = sarvam, lang, turn, keyterms
        self.audio: asyncio.Queue[bytes | None] = asyncio.Queue()
        self.segments: list[str] = []
        self.task = asyncio.create_task(self._run())

    def feed(self, pcm: bytes) -> None:
        self.audio.put_nowait(pcm)

    def finish(self) -> None:
        self.audio.put_nowait(None)

    async def result(self) -> str:
        return await self.task

    async def _run(self) -> str:
        t0 = now()
        async with self.sarvam.speech_to_text_streaming.connect(
            language_code=self.lang, model=STT_MODEL, sample_rate="16000", input_audio_codec="pcm_s16le",
            flush_signal="true", keyterms=json.dumps(self.keyterms),
        ) as ws:
            self.turn.stt_connect_ms = (now() - t0) * 1000
            got_after_flush = asyncio.Event()
            flushed = False

            async def reader() -> None:
                while True:
                    msg = await ws.recv()
                    if msg.type == "data":
                        text = (getattr(msg.data, "transcript", "") or "").strip()
                        if text:
                            self.segments.append(text)
                        if flushed:
                            got_after_flush.set()
                    elif msg.type == "error":
                        print(f"  [stt] error: {msg.data}")
                        got_after_flush.set()

            rtask = asyncio.create_task(reader())
            try:
                pending = bytearray()
                while True:
                    chunk = await self.audio.get()
                    if chunk is not None:
                        pending.extend(chunk)
                    # send ~120 ms at a time (fewer messages), and everything at the end
                    if pending and (chunk is None or len(pending) >= MIC_SR * 2 * 0.12):
                        await ws.transcribe(audio=base64.b64encode(bytes(pending)).decode(), encoding="audio/wav", sample_rate=MIC_SR)
                        pending.clear()
                    if chunk is None:
                        break
                flushed = True
                await ws.flush()
                with contextlib.suppress(asyncio.TimeoutError):
                    await asyncio.wait_for(got_after_flush.wait(), 3.0)
            finally:
                rtask.cancel()
        self.turn.t_stt_final = now()
        return " ".join(self.segments).strip()


# ---------- the loop ----------
class VoiceLoop:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.oai = AsyncOpenAI()
        self.sarvam = AsyncSarvamAI()
        self.costs = Costs()
        self.player = Player()
        self.tts = TTS(self.sarvam, self.player, self.costs, args.lang)
        self.history: list[dict] = []
        self.agent = "mira"
        self.turns = 0
        self.reply_task: asyncio.Task | None = None
        OUT.mkdir(exist_ok=True)
        self.log = (OUT / "voice_loop_turns.jsonl").open("a", encoding="utf-8")

    # --- routing: free name match first, Decisions API in parallel as a check ---
    def route_by_name(self, text: str) -> str:
        low = text.lower()
        # STT spells names its own way ("Mira" came back as "Meera"), so match aliases on word boundaries
        hits = [(m.start(), k) for k, a in AGENTS.items() for al in a["aliases"] if (m := re.search(rf"\b{al}\b", low))]
        return min(hits)[1] if hits else self.agent   # sticky: keep talking to the same agent

    async def decide(self, turn: Turn, text: str) -> None:
        t0 = now()
        try:
            d = await self.oai.decisions.create(
                model=LLM_MODEL,
                input=text,
                questions=[
                    {"type": "choice", "name": "agent", "instructions": "Which agent is the founder speaking to?",
                     "choices": [{"value": k, "description": f"{a['name']} (may be written {', '.join(a['aliases'][1:])}), {a['role']}"} for k, a in AGENTS.items()]
                     + [{"value": "none", "description": "No agent is named"}]},
                    {"type": "predicate", "name": "is_task", "instructions": "Is the founder asking for work to be done, not just chatting?"},
                ],
            )
            out = {"ms": round((now() - t0) * 1000)}
            for a in d.answers:
                if a.type == "choice":
                    out["agent"], out["agent_p"] = a.choice, a.confidence
                elif a.type == "predicate":
                    out["is_task"] = a.probability
            turn.decision = out
            self.costs.dec_in += d.usage.input_tokens if d.usage else 0
        except Exception as e:  # noqa: BLE001 - Record decision failures in the measured turn.
            turn.decision = {"error": str(e)[:120], "ms": round((now() - t0) * 1000)}

    async def reply(self, turn: Turn, text: str) -> None:
        a = AGENTS[turn.agent]
        await self.tts.set_voice(a["voice"][self.args.lang])
        self.player.on_first_sample = lambda: setattr(turn, "t_heard", now())
        self.history.append({"role": "user", "content": text})
        buf = full = ""
        first = True
        try:
            stream = await self.oai.responses.create(
                model=LLM_MODEL, instructions=PERSONA.format(**a), input=self.history[-12:],
                max_output_tokens=MAX_OUTPUT_TOKENS, reasoning={"effort": "none"}, stream=True, store=False,
                prompt_cache_key=f"voice-{turn.agent}",
            )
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
                            self.tts.say(s, turn)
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
                self.tts.say(buf.strip(), turn)
        except asyncio.CancelledError:
            turn.interrupted = True
            full += " (interrupted)"
            raise
        finally:
            turn.reply = full.strip()
            self.history.append({"role": "assistant", "content": turn.reply})

    async def handle_turn(self, turn: Turn, stt: STTTurn) -> None:
        try:
            text = await asyncio.wait_for(stt.result(), 10)
        except Exception as e:  # noqa: BLE001 - Log and skip the failed STT turn.
            print(f"  [stt] failed: {type(e).__name__}: {e}")
            return
        if not text:
            print("  (heard nothing usable)")
            return
        turn.transcript = text
        turn.agent = self.agent = self.route_by_name(text)
        print(f"\nyou   : {text}")
        dec = asyncio.create_task(self.decide(turn, text))
        await self.reply(turn, text)
        await self.tts.idle.wait()
        while self.player.busy(0.05):
            await asyncio.sleep(0.05)
        await dec
        name = AGENTS[turn.agent]["name"]
        print(f"{name:<6}: {turn.reply}")
        print(turn.report())
        self.log.write(json.dumps(turn.row(), ensure_ascii=False) + "\n")
        self.log.flush()

    # --- frames from mic or from a clip (self-test) ---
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
        for _ in range(int(1000 / FRAME_MS)):          # 1 s silence for calibration
            yield silence
            await asyncio.sleep(FRAME_MS / 1000)
        for pcm16k in clips:
            # like a person: wait until the agent has finished speaking, then talk
            while (self.reply_task and not self.reply_task.done()) or self.player.busy(0.6):
                yield silence
                await asyncio.sleep(FRAME_MS / 1000)
            for i in range(0, len(pcm16k), FRAME * 2):
                yield pcm16k[i:i + FRAME * 2].ljust(FRAME * 2, b"\x00")
                await asyncio.sleep(FRAME_MS / 1000)
            for _ in range(int(1200 / FRAME_MS)):      # pause so the VAD ends the turn
                yield silence
                await asyncio.sleep(FRAME_MS / 1000)
        while True:
            yield silence
            await asyncio.sleep(FRAME_MS / 1000)

    async def run(self) -> None:
        a = self.args
        print(f"Connecting... LLM={LLM_MODEL} STT={STT_MODEL} TTS={TTS_MODEL} lang={a.lang} silence={a.silence_ms}ms")
        ms = await self.tts.connect(AGENTS[self.agent]["voice"][a.lang])
        t0 = now()
        await self.oai.models.retrieve(LLM_MODEL)                 # warm the TLS connection
        print(f"  TTS socket ready in {ms:.0f} ms, OpenAI warm in {(now() - t0) * 1000:.0f} ms")
        workers = [asyncio.create_task(self.tts.worker()), asyncio.create_task(self.tts.keepalive())]

        if a.selftest:
            lines = SELFTEST_LINES[: a.max_turns]
            frames = self.clip_frames([await self.make_clip(t) for t in lines])
            a.max_turns = len(lines)
        else:
            frames = self.mic_frames()

        noise: list[float] = []
        thr = 0.0
        preroll: collections.deque[bytes] = collections.deque(maxlen=10)   # 300 ms kept before speech
        voiced = silence_ms = 0
        turn: Turn | None = None
        stt: STTTurn | None = None
        pending: set[asyncio.Task] = set()
        keyterms = [x["name"] for x in AGENTS.values()]
        print("Calibrating mic noise for 1 s, stay quiet...")
        async for f in frames:
            rms = float(np.sqrt(np.mean(np.frombuffer(f, dtype=np.int16).astype(np.float32) ** 2)))
            if len(noise) < 33:
                noise.append(rms)
                if len(noise) == 33:
                    thr = max(float(np.percentile(noise, 90)) * 3.0, 250.0)
                    print(f"  speech threshold rms={thr:.0f}. Speak now (say 'Mira ...' or 'Kabir ...'). Ctrl+C to quit.\n")
                continue

            speaking_agent = self.player.busy() or not self.tts.idle.is_set()
            if turn is None:
                if speaking_agent and not a.barge_in:
                    preroll.clear()
                    continue                                   # no AEC in this test: ignore the mic while the agent talks
                gate = thr * (2.0 if speaking_agent else 1.0)
                preroll.append(f)
                voiced = voiced + 1 if rms > gate else 0
                if voiced >= 3:                                # 90 ms of speech starts a turn
                    if speaking_agent:                         # barge-in: stop the agent now
                        t_b = now()
                        if self.reply_task:
                            self.reply_task.cancel()
                        self.tts.cancel()
                        print(f"  [barge-in] agent stopped in {(now() - t_b) * 1000:.0f} ms")
                    self.turns += 1
                    turn = Turn(self.turns, t_speech_start=now(), t_speech_end=now())
                    stt = STTTurn(self.sarvam, a.lang, turn, keyterms)
                    for p in preroll:
                        stt.feed(p)
                    preroll.clear()
                    silence_ms = 0
                    print("  ...listening", end="", flush=True)
                continue

            stt.feed(f)
            turn.audio_s += FRAME_MS / 1000
            if rms > thr:
                silence_ms = 0
                turn.t_speech_end = now()
            else:
                silence_ms += FRAME_MS
            if silence_ms >= a.silence_ms or turn.audio_s >= MAX_UTTERANCE_S:
                turn.t_vad_end = now()
                self.costs.stt_audio_s += turn.audio_s
                stt.finish()
                self.reply_task = asyncio.create_task(self.handle_turn(turn, stt))
                pending.add(self.reply_task)
                self.reply_task.add_done_callback(pending.discard)
                turn, stt, voiced = None, None, 0
                if self.turns >= a.max_turns:
                    print(f"\n[budget] max turns ({a.max_turns}) reached, finishing.")
                    break
        for t in list(pending):
            with contextlib.suppress(asyncio.CancelledError):
                await t
        for w in workers:
            w.cancel()

    async def make_clip(self, text: str) -> bytes:
        """Self-test: synthesize the founder's line with TTS and resample to 16 kHz mic audio."""
        print(f"  self-test line: {text!r}")
        r = await self.sarvam.text_to_speech.convert(
            text=text, language_code=self.args.lang, model=TTS_MODEL,
            speaker=AGENTS["kabir"]["voice"][self.args.lang], speech_sample_rate=TTS_SR, output_audio_codec="linear16",
        )
        self.costs.tts_chars += len(text)
        pcm = strip_wav_header(base64.b64decode("".join(r.audios)))
        x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        t_new = np.arange(0, len(x) / TTS_SR, 1 / MIC_SR)
        y = np.interp(t_new, np.arange(len(x)) / TTS_SR, x)
        return np.clip(y, -32768, 32767).astype(np.int16).tobytes()


def sentence_cut(buf: str, first: bool) -> int | None:
    """Where to cut the next speakable chunk, or None to keep waiting for tokens."""
    m = re.search(r"[.!?।]\s", buf)                  # needs the following space, so "3.5" is not cut
    if m:
        return m.end()
    if first and len(buf) > 60:                       # long first clause: cut at a comma to start audio sooner
        c = buf.rfind(", ")
        if c > 20:
            return c + 1
    return None


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--silence-ms", type=int, default=500)
    p.add_argument("--lang", default="en-IN", choices=["en-IN", "hi-IN"])
    p.add_argument("--max-turns", type=int, default=10)
    p.add_argument("--barge-in", action="store_true", help="use with headphones; on speakers the agent hears itself")
    p.add_argument("--selftest", action="store_true", help="no mic: feed a synthesized line as the founder")
    loop = VoiceLoop(p.parse_args())
    try:
        await loop.run()
    finally:
        print("\n=== session cost ===\n" + loop.costs.summary())
        loop.log.close()


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())

# ---------------------------------------------------------------------------
# RESULTS 2026-12-20, --selftest (5 founder lines fed as TTS clips, no mic), en-IN, silence 500 ms
# Laptop: Core Ultra 5 125H, home wifi, India. ms measured from the founder's last voiced frame.
#
# turn                       vad_end  stt_final  llm_1st_tok  1st_sent  tts_1st_audio  HEARD
# 1 Mira, 20 dentist leads     609     1076       2482        2599       2746        2787  (cold LLM)
# 2 "Okay and." (split turn)   563     1301       1923        1985       2142        2156
# 3 which ones to call first   592      803       1388        1474       1587        (bad: overlapped turn 2)
# 4 Kabir, cold email          578      948       1336        1457       1607        1616
# 5 friendlier, free trial     625      988       1751        1753       1946        1975
#
# Stage cost (median of valid turns): VAD silence wait ~590 | STT final after VAD ~370 |
#   LLM first token after transcript ~620 (cold first call 1400) | first sentence +~100 |
#   TTS first audio +~150 (warm socket) | playback start +~20.  HEARD median ~2.0 s (target 1.5 s).
# STT socket connect 218-1100 ms, fully hidden because it opens when speech starts.
# Decisions API (gpt-6-luna): 171-378 ms warm, 1386 ms cold; routed Mira/Kabir right when named,
#   "none" when no name (sticky routing handled it).
# Cost for the session: TTS 821 chars = Rs 1.64 | STT 16.8 s audio | LLM 1127 in / 151 out tokens,
#   0 cached (prompt under 1,024 tokens) | Decisions 1584 input tokens (~$0.0002, output free).
# Bugs seen: STT wrote "Mira" as "Meera" (fixed with aliases); a 500 ms pause after "Okay and."
#   split one sentence into two turns, two replies ran at once and the HEARD timer for turn 3 was wrong.
