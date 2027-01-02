"""One call: joins the LiveKit room as the agent that was called, hears the one person in it, and tells the page what is happening.
The messages both ways are in shared/call.schema.json."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Coroutine
from dataclasses import dataclass
from typing import Any

from livekit import rtc

from agent import Wish
from bill import Bill
from chat import Chat, Pool
from conversation import Conversation
from desk import Desk
from ears import FRAME_MS, Ears
from language import LanguageCheck
from mouth import SAMPLE_RATE
from stt import SarvamSTT
from talker import Intent, Talker
from tts import SarvamTTS
from vad import SileroVAD

log = logging.getLogger("call")

FRAME_BYTES = SAMPLE_RATE * FRAME_MS // 1000 * 2
MAX_CALL_S = 15 * 60
NOBODY_CAME_S = 30
LONGEST_FIRST = 2000  # characters


@dataclass(frozen=True)
class Keys:
    sarvam: str  # hears and speaks
    openai: str  # thinks, with a GPT model. Empty if there is none
    anthropic: str  # thinks, with a Claude model. Empty if there is none
    policy: str  # proves to server/policy that we are our own runtime
    policy_url: str


class Call:
    def __init__(self, url: str, token: str, keys: Keys, wish: Wish, pool: Pool, database_url: str) -> None:
        self.url, self.token = url, token
        self.room = rtc.Room()
        self.joined = asyncio.Event()
        self.speaker = rtc.AudioSource(SAMPLE_RATE, 1, queue_size_ms=200)
        key = keys.sarvam
        self.stt = SarvamSTT(key, self._on_text, self._on_problem, keyterms=[wish.agent.name])
        self.tts = SarvamTTS(key, wish.agent.voice)
        self.languages, self.intent, self.talker = LanguageCheck(key), Intent(key), Talker(wish.agent, keys.openai, keys.anthropic, Bill(keys.policy_url, keys.policy, wish))
        self.ears = Ears(self.stt, self._on_ears)
        chat = Chat(pool, wish)
        self.over = asyncio.Event()
        self.conversation = Conversation(
            self.ears,
            self.speaker,
            self.tts,
            self.talker,
            self.languages,
            self.intent,
            Desk(chat, database_url),
            chat,
            self.tell_page,
            self.over.set,
        )
        self.events: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.tasks: set[asyncio.Task[None]] = set()
        self.listening: asyncio.Task[None] | None = None

    async def run(self) -> None:
        self.room.on("track_subscribed", self._on_track)
        self.room.on("data_received", self._on_message)
        self.room.on("participant_disconnected", lambda *_: self.over.set())
        self.room.on("disconnected", lambda *_: self.over.set())
        try:
            await self.room.connect(self.url, self.token)
            voice = rtc.LocalAudioTrack.create_audio_track("agent", self.speaker)
            await self.room.local_participant.publish_track(voice)
            self.tts.open()
            self.joined.set()
            for work in (self._send_events(), self.stt.run(), self.conversation.run(), self._leave_if_empty()):
                self._spawn(work)
            async with asyncio.timeout(MAX_CALL_S):
                await self.over.wait()
        except TimeoutError:
            log.info("the call reached its time limit")
        finally:
            for task in self.tasks:
                task.cancel()
            await asyncio.gather(*self.tasks, return_exceptions=True)
            await self.tts.close()
            await self.languages.close()
            await self.intent.close()
            await self.talker.close()
            await self.room.disconnect()
            log.info("call over: %d turns, %.0f s heard, %d letters spoken", self.ears.turns, self.stt.seconds, self.tts.letters)

    def tell_page(self, event: dict[str, Any]) -> None:
        self.events.put_nowait(event)

    def _on_ears(self, event: dict[str, Any]) -> None:
        self.tell_page(event)
        self.conversation.on_ears(event)

    def _on_text(self, segment: int, text: str, final: bool, language: str | None) -> None:
        self.ears.on_text(segment, text, final, language)

    def _on_problem(self, message: str) -> None:
        log.error("speech-to-text stopped: %s", message)
        self.tell_page({"type": "error", "message": "I can't hear right now. Try again in a little while."})

    def _on_track(self, track: rtc.Track, *_: Any) -> None:
        if track.kind == rtc.TrackKind.KIND_AUDIO:
            if self.listening:
                self.listening.cancel()
            self.listening = self._spawn(self._listen(track))

    def _on_message(self, packet: rtc.DataPacket) -> None:
        try:
            message = json.loads(packet.data)
        except ValueError:
            return
        if isinstance(message, dict) and message.get("type") == "looked":
            self.conversation.looked()
        elif isinstance(message, dict) and message.get("type") == "ready":
            said = message.get("said")
            self.conversation.begin(said.strip()[:LONGEST_FIRST] if isinstance(said, str) else "")

    async def _listen(self, track: rtc.Track) -> None:
        vad = SileroVAD()
        stream = rtc.AudioStream(track, sample_rate=SAMPLE_RATE, num_channels=1, frame_size_ms=FRAME_MS)
        waiting = bytearray()
        try:
            async for event in stream:
                waiting.extend(event.frame.data.tobytes())
                while len(waiting) >= FRAME_BYTES:
                    pcm = bytes(waiting[:FRAME_BYTES])
                    del waiting[:FRAME_BYTES]
                    self.ears.frame(pcm, vad(pcm))
        finally:
            await stream.aclose()

    async def _send_events(self) -> None:
        while True:
            event = json.dumps(await self.events.get(), ensure_ascii=False)
            await self.room.local_participant.publish_data(event, topic="call")

    async def _leave_if_empty(self) -> None:
        await asyncio.sleep(NOBODY_CAME_S)
        if not self.room.remote_participants:
            self.over.set()

    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.error("the call failed", exc_info=error)
            self.over.set()
