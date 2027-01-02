"""One live conversation: joins the ears, the talking model, the voice and the work.

Fast answers   An answer is prepared during the person's first short pause and held back. If they go on, it is thrown away.
               If they were done, it plays the moment the turn is over.
Interrupting   Their voice pauses the agent at once. A cough or "haan" lets it go on from the same spot. Real words stop it,
               and it remembers only what was actually heard.
No silence     If nothing is ready 1 s after the last word, it says a short "hmm".
Work           It starts only when the person has really finished speaking. While it goes on and nobody talks, the agent says every
               5 s what is happening. A result, a failure or something to accept is told as soon as it is quiet.
The whiteboard It says "let me look", the agent in the office walks there, and it tells what it saw when the page says it is back.
               The answer is prepared on the way.
Saved          Work is a run like that of a written message. Everything else that was said is saved as it was heard (chat.py),
               with what was decided and looked up on the way, as the trace of the side panel (traces.py).
Silence        After 6 s with no work going on it speaks up, once: who it is and what it can do, or later "Anything else?".
               Only real words count. A cough, a "hmm" or a "haan" nobody asked for gets no answer and keeps no call open.
The end        "Bye", 25 s of silence with no work going on, or 3 minutes without a word from the person. A call in which
               the person never said a word ends after 60 s, and the page says why.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import httpx
import psycopg
from langchain_core.exceptions import ModelError
from openai import OpenAIError

from bill import MayNotTalk
from chat import Chat
from desk import Desk
from ears import Ears, sounds_unfinished
from language import LanguageCheck
from mouth import Line, Mouth, Sentence, Speaker
from talker import LOOK, STOP, WORK, Intent, Message, Moment, Talker
from traces import Trace
from tts import SarvamTTS
from words import NAMES, clean, cut_sentences, is_goodbye, is_listening_noise, written_language

log = logging.getLogger("conversation")

HUM_AFTER_S = 1.0
FIRST_WORD_LIMIT_S = 10  # the bigger models think a little first
UPDATE_EVERY_S = 5
WRITING_S = 1  # writing and speaking an update takes about this long, so it starts earlier and is heard on time
NEWS_AFTER_S = 0.6
BACK_AFTER_S = 12  # from the whiteboard, if the page never says so
SPEAK_UP_S = 6  # of silence
SILENT_S, ALONE_S = 25, 180  # then the call ends
NO_WORDS_S = 60  # from the start of a call, when the person never said a word
WORDS_BY_S = 5  # a sound that has brought no words by then is only noise
REMEMBERED = 40  # messages
HELLO = "Hey, I'm listening."
CAN_DO = {
    "Manager": "I can plan your work, give tasks to the team and tell you how far they are.",
    "Researcher": "I can research companies, prices or patents for you.",
    "Product manager": "I can help you decide what to build and in which order.",
    "GTM": "I can help you find customers and decide what to say to them.",
}
ANYTHING_ELSE = {
    "en-IN": "Anything else?",
    "hi-IN": "और कुछ?",
    "pa-IN": "ਹੋਰ ਕੁਝ?",
    "ur-IN": "और कुछ?",
    "gu-IN": "બીજું કંઈ?",
    "te-IN": "ఇంకేమైనా?",
    "ta-IN": "வேறு ஏதாவது?",
    "bn-IN": "আর কিছু?",
    "mr-IN": "आणखी काही?",
    "kn-IN": "ಇನ್ನೇನಾದರೂ?",
    "ml-IN": "വേറെ എന്തെങ്കിലും?",
}
NOTE = "[Note from the system, not from the user] "
NEWS = NOTE + "Tell the user this news now, in one to three short sentences, only from the list of work: {what}"
UPDATE = (
    NOTE
    + "It is quiet and work is going on. In one sentence under fourteen words, say what is happening right now: the step from the list. "
    'Do not greet, ask or promise. You just said: "{before}". Say it differently or say what is new.'
)
SEEN = (
    NOTE
    + "You walked to the whiteboard, read it, and are back with the user. Answer what they asked, from this only, in one to three short "
    "sentences. If nothing fits, say so. Say titles naturally, never as a list. Do not say that you will look.\n"
    'They asked: "{question}"\nThe whiteboard:\n{cards}'
)
HUMS = {"en-IN": "Hmm...", "hi-IN": "हम्म...", "pa-IN": "ਹੰਮ..."}
TROUBLE = {
    "en-IN": "Sorry, I lost my connection for a second. Say that again?",
    "hi-IN": "माफ़ कीजिए, कनेक्शन में दिक्कत आई। फिर से बोलिए?",
    "pa-IN": "ਮਾਫ਼ ਕਰਨਾ, ਕਨੈਕਸ਼ਨ ਵਿੱਚ ਦਿੱਕਤ ਆਈ। ਫਿਰ ਤੋਂ ਬੋਲੋ?",
    "ur-IN": "माफ़ कीजिए, कनेक्शन में दिक़्क़त आई। फिर से कहिए?",
    "gu-IN": "માફ કરશો, કનેક્શનમાં તકલીફ આવી. ફરીથી બોલશો?",
    "te-IN": "క్షమించండి, కనెక్షన్ సమస్య వచ్చింది. మళ్ళీ చెప్పండి?",
    "ta-IN": "மன்னிக்கவும், இணைப்பில் சிக்கல். மறுபடியும் சொல்லுங்கள்?",
    "bn-IN": "দুঃখিত, কানেকশনে সমস্যা হয়েছিল। আবার বলবেন?",
    "mr-IN": "माफ करा, कनेक्शनमध्ये अडचण आली. पुन्हा सांगाल का?",
    "kn-IN": "ಕ್ಷಮಿಸಿ, ಕನೆಕ್ಷನ್ ಸಮಸ್ಯೆ ಆಯಿತು. ಮತ್ತೆ ಹೇಳುತ್ತೀರಾ?",
    "ml-IN": "ക്ഷമിക്കണം, കണക്ഷനിൽ പ്രശ്നം വന്നു. ഒന്നുകൂടി പറയാമോ?",
}


@dataclass
class Reply:
    question: str
    line: Line = field(default_factory=Line)
    task: asyncio.Task[None] | None = None
    voice_ended: float | None = None
    tools: list[str] = field(default_factory=list)
    days: tuple[str, str] = ("", "")  # which days of the whiteboard, when they asked about a time
    accepted: bool = False
    asked_at: datetime | None = None
    news: list[str] = field(default_factory=list)
    is_update: bool = False
    is_nudge: bool = False
    trace: Trace = field(default_factory=Trace)


@dataclass
class Look:
    """On the way to the whiteboard and back."""

    answer: Reply
    asked_at: datetime
    back: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task[None] | None = None


class Conversation:
    def __init__(
        self,
        ears: Ears,
        speaker: Speaker,
        tts: SarvamTTS,
        talker: Talker,
        languages: LanguageCheck,
        intent: Intent,
        desk: Desk,
        chat: Chat,
        tell_page: Callable[[dict[str, Any]], None],
        hang_up: Callable[[], None],
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.ears, self.tts, self.talker, self.chat = ears, tts, talker, chat
        self.languages, self.intent, self.desk = languages, intent, desk
        self.tell_page, self.hang_up, self.clock = tell_page, hang_up, clock
        self.mouth = Mouth(speaker, self._started, lambda text: tell_page({"type": "agent", "text": text}), self._ended)
        self.language = "en-IN"
        self.knows_language = False
        self.messages: list[Message] = []
        self.greeted = self.leaving = False
        self.has_spoken = self.spoke_up = False  # the person, in this call; the agent, in this silence
        self.opened: float | None = None  # when the person came into the room
        self.current: Reply | None = None
        self.early: Reply | None = None
        self.looking: Look | None = None
        self.user_talking = False
        self.quiet_since = self.last_word = self.sound_began = clock()
        self.last_update = ""
        self.hums: dict[str, bytes] = {}
        self.tasks: set[asyncio.Task[None]] = set()
        self.saves: set[asyncio.Task[None]] = set()

    async def run(self) -> None:
        with contextlib.suppress(psycopg.Error):
            self.messages = [*await self.chat.earlier(), *self.messages]
            self.desk.zone = self.talker.zone = await self.chat.zone()
        following = asyncio.create_task(self.desk.run())
        try:
            self._spawn(self._prepare_hum(self.language))
            self._spawn(self.talker.warm())
            self._spawn(self.languages.warm())
            self._spawn(self.intent.warm())
            self._spawn(self._keep_informed())
            await self.mouth.run()
        finally:
            self._stop()
            self._drop_look()
            following.cancel()
            for task in self.tasks - self.saves:
                task.cancel()
            await asyncio.gather(*self.tasks, following, return_exceptions=True)

    def begin(self, said: str) -> None:
        """The person is in the room. Said something right after the name? Then that is the first question."""
        if self.greeted:
            return
        self.greeted, self.opened = True, self.clock()
        if said:
            self.tell_page({"type": "turn", "text": said})
            self._answer(said, self.clock())
        else:
            reply = Reply("")
            reply.task = self._spawn(self._say(reply, HELLO))
            self.current = reply
            self.mouth.play(reply.line)

    def looked(self) -> None:
        """The agent in the office is back from the whiteboard."""
        if self.looking:
            self.looking.back.set()

    def on_ears(self, event: dict[str, Any]) -> None:
        match event["type"]:
            case "speech":
                self.user_talking = True
                self.sound_began = self.clock()
                self.mouth.hold()
            case "resume":
                self._drop_early()
            case "text":
                if not is_listening_noise(event["text"]):
                    self._heard_words()
                if event["final"]:
                    self._prepare_early(event["text"])
            case "noise":
                self.user_talking = False
                self._drop_early()
                self._carry_on()
            case "turn":
                self.user_talking = False
                self._answer(event["text"], event["voice_ended"])

    def _heard_words(self) -> None:
        """Only this starts the silence again."""
        self.quiet_since = self.last_word = self.clock()
        self.has_spoken, self.spoke_up = True, False

    def _prepare_early(self, text: str) -> None:
        if self.early and self.early.question == text:
            return
        self._drop_early()
        if is_listening_noise(text) or sounds_unfinished(text):
            return
        line = self.current.line if self.current else Line()
        just_heard = [{"role": "assistant", "content": line.heard()}] if line.heard() else []
        self.early = self._think(text, just_heard, self._cut_off(line))

    def _drop_early(self) -> None:
        if self.early and self.early.task:
            self.early.task.cancel()
        self.early = None

    def _answer(self, text: str, voice_ended: float) -> None:
        if is_listening_noise(text) and not self._was_asked():
            self._drop_early()
            self._carry_on()
            return
        cut_off = self._cut_off(self.current.line) if self.current else ""
        self._stop()
        self._drop_look()
        if not self.early or self.early.question != text:
            self._drop_early()
            self.early = self._think(text, extra=cut_off)
        reply, self.early = self.early, None
        self._keep("user", text)
        self._heard_words()
        self.leaving = is_goodbye(text)
        reply.voice_ended = voice_ended
        reply.accepted, reply.asked_at = True, datetime.now(UTC)
        self._act(reply)
        self.current = reply
        self.mouth.play(reply.line)
        self.tell_page({"type": "thinking"})
        self._spawn(self._hum_if_slow(reply, voice_ended))

    def _act(self, reply: Reply) -> None:
        if not reply.accepted:
            return
        if STOP in reply.tools:
            reply.trace.tool(STOP, "Stopped the work").end()
            self._save(self.desk.stop())
        elif WORK in reply.tools and reply.asked_at:
            reply.asked_at = None  # the run of the work saves these words
            self._save(self.desk.give(reply.question))
        elif LOOK in reply.tools and reply.asked_at:
            self.looking = Look(Reply(reply.question, asked_at=reply.asked_at, trace=reply.trace, days=reply.days), reply.asked_at)
            reply.asked_at = None  # saved together with what it saw
            self.looking.task = self._spawn(self._look(self.looking))
        reply.tools = []

    async def _look(self, look: Look) -> None:
        self.tell_page({"type": "look"})
        step = look.answer.trace.tool(LOOK, "Looked at the whiteboard", {"question": look.answer.question})
        step.output = cards = await self.desk.whiteboard(*look.answer.days)
        note = SEEN.format(question=look.answer.question, cards=cards)
        messages = [*self.messages, {"role": "user", "content": note}]
        look.answer.task = self._spawn(self._write(look.answer, messages, may_act=False))
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(BACK_AFTER_S):
                await look.back.wait()
        step.end()
        while self.current or self.early or self.user_talking:
            await asyncio.sleep(0.05)
        self.looking, self.current = None, look.answer
        self.mouth.play(look.answer.line)

    def _drop_look(self) -> None:
        """They said something else on the way."""
        look, self.looking = self.looking, None
        if not look:
            return
        for task in (look.task, look.answer.task):
            if task:
                task.cancel()
        self._save(self.chat.talked(look.answer.question, "", look.asked_at, look.answer.trace.steps))

    async def _keep_informed(self) -> None:
        while True:
            await asyncio.sleep(0.2)
            now = self.clock()
            if self.looking or (self.current and not self.current.is_nudge):
                self.quiet_since = now
            sound = self.user_talking and now - self.sound_began < WORDS_BY_S  # words may still come
            if not self.has_spoken and not sound and self.opened is not None and now - self.opened >= NO_WORDS_S:
                self.tell_page({"type": "silent"})
                await asyncio.sleep(0.5)  # the message leaves before the room closes
                self.hang_up()
                return
            if self.current or self.early or self.looking or sound:
                continue
            quiet, alone = now - self.quiet_since, now - self.last_word
            if alone > ALONE_S or (self.has_spoken and quiet > SILENT_S and not self.desk.working()):
                self.hang_up()
            elif self.user_talking:  # a noise that goes on
                continue
            elif quiet >= NEWS_AFTER_S and (self.desk.problems or self.desk.news()):
                self._tell_news()
            elif quiet >= UPDATE_EVERY_S - WRITING_S and self.desk.working():
                self._speak_up(UPDATE.format(before=self.last_update), [], is_update=True)
            elif quiet >= SPEAK_UP_S and self.greeted and not self.spoke_up and not self.desk.open() and not self._was_asked():
                self._nudge()

    def _nudge(self) -> None:
        """Fixed words, so no model is asked."""
        self.spoke_up = True
        agent = self.talker.agent
        text = f"Hi, I'm {agent.name}. {CAN_DO.get(agent.role, f'I am your {agent.role}.')} What do you need?"
        if self.has_spoken:
            text = ANYTHING_ELSE.get(self.language, ANYTHING_ELSE["en-IN"])
        reply = Reply("", is_nudge=True)
        reply.task = self._spawn(self._say(reply, text))
        self.current = reply
        self.mouth.play(reply.line)

    def _tell_news(self) -> None:
        problems, self.desk.problems = self.desk.problems, []
        news = self.desk.news()
        self._speak_up(NEWS.format(what=" ".join([*problems, *(text for _, text in news)])), [key for key, _ in news])

    def _speak_up(self, note: str, news: list[str], is_update: bool = False) -> None:
        reply = Reply(note, news=news, is_update=is_update)
        messages = [*self.messages, {"role": "user", "content": note}]
        reply.task = self._spawn(self._write(reply, messages, may_act=False))
        self.current = reply
        self.mouth.play(reply.line)

    def _carry_on(self) -> None:
        self.mouth.release()
        if self.current and self.current.line.played:
            self.tell_page({"type": "speaking"})

    @staticmethod
    def _just_asked(line: Line) -> bool:
        return line.almost_over() and bool(line.sentences) and line.sentences[-1].text.endswith("?")

    def _was_asked(self) -> bool:
        """Then "haan" is an answer."""
        if self.looking:
            return False
        if self.current:
            return self._just_asked(self.current.line)
        last = self.messages[-1] if self.messages else {}
        return self.greeted and last.get("role") == "assistant" and last["content"].rstrip(" \"'”").endswith("?")

    async def _learn_language(self, text: str) -> None:
        self.language = await self.languages.find(text, self.language if self.knows_language else None)
        self.knows_language = True
        self._spawn(self._prepare_hum(self.language))

    def _think(self, question: str, just_heard: list[Message] | None = None, extra: str = "") -> Reply:
        messages = [*self.messages, *(just_heard or []), {"role": "user", "content": question}]
        reply = Reply(question)
        reply.task = self._spawn(self._write(reply, messages, extra))
        return reply

    async def _write(self, reply: Reply, messages: list[Message], extra: str = "", may_act: bool = True) -> None:
        board, must_act = self.desk.board(), False
        if may_act:
            check = reply.trace.decision("Checking if this needs a tool")
            _, must_act = await asyncio.gather(self._learn_language(reply.question), self.intent.is_work(messages, board, check))
        moment = Moment(NAMES[self.language], board, extra, may_act, must_act)
        sentences: asyncio.Queue[str | None] = asyncio.Queue()
        speaking = asyncio.create_task(self._speak(reply.line, sentences))
        try:
            await self._write_sentences(reply, messages, moment, sentences)
            sentences.put_nowait(None)
            await speaking
        except RuntimeError as error:
            log.error("no voice: %s", error)
            self.tell_page({"type": "error", "message": "The voice stopped for a moment. Try again."})
        finally:
            speaking.cancel()
        reply.line.complete = True
        self.mouth.wake.set()

    async def _write_sentences(self, reply: Reply, messages: list[Message], moment: Moment, sentences: asyncio.Queue[str | None]) -> None:
        rest, written, says = "", False, []
        step = reply.trace.decision("Answering")
        try:
            async with asyncio.timeout(FIRST_WORD_LIMIT_S) as limit:
                async for text in self.talker.reply(messages, moment, step):
                    limit.reschedule(None)
                    if isinstance(text, dict):
                        reply.tools.append(text["tool"])
                        says.append(clean(text["say"]))
                        if text["tool"] == LOOK:
                            reply.days = (text["since"], text["until"])
                        continue
                    ready, rest = cut_sentences(rest + text)
                    for sentence in ready:
                        written = True
                        sentences.put_nowait(sentence)
            if last := clean(rest):
                written = True
                sentences.put_nowait(last)
            if not written and (say := next(filter(None, says), "On it." if says else "")):
                written = True
                sentences.put_nowait(say)
            step.end(self._decided(reply.tools, moment))
            self._act(reply)
        except MayNotTalk as why:
            step.end(f"Could not answer: {why}"[:300], "failed")
            if not reply.is_update:
                sentences.put_nowait(f"Sorry, I can't answer: {why}.")
            return
        except (TimeoutError, OpenAIError, ModelError, httpx.HTTPError, LookupError) as error:
            log.error("the talking model failed: %s: %s", type(error).__name__, str(error)[:300])
            step.end("The voice model did not answer", "failed")
        if not written and not reply.is_update:
            sentences.put_nowait(TROUBLE.get(self.language, TROUBLE["en-IN"]))

    @staticmethod
    def _decided(tools: list[str], moment: Moment) -> str:
        """The line of the trace for what the talking model chose."""
        if STOP in tools:
            return "Decided to stop the work"
        if LOOK in tools:
            return "Decided to look at the whiteboard"
        return "Answered without a tool" if moment.may_act else "Answered from what it saw"

    async def _say(self, reply: Reply, text: str) -> None:
        sentences: asyncio.Queue[str | None] = asyncio.Queue()
        sentences.put_nowait(text)
        sentences.put_nowait(None)
        with contextlib.suppress(RuntimeError):
            await self._speak(reply.line, sentences)
        reply.line.complete = True
        self.mouth.wake.set()

    async def _speak(self, line: Line, sentences: asyncio.Queue[str | None]) -> None:
        while (text := await sentences.get()) is not None:
            sentence = Sentence(text, start=len(line.audio))
            line.sentences.append(sentence)
            async with contextlib.aclosing(self.tts.say(text, written_language(text, self.language))) as audio:
                async for pcm in audio:
                    line.audio.extend(pcm)
                    self.mouth.wake.set()
            sentence.end = len(line.audio)

    async def _prepare_hum(self, code: str) -> None:
        if code in HUMS and code not in self.hums:
            self.hums[code] = b""
            with contextlib.suppress(RuntimeError):
                self.hums[code] = b"".join([pcm async for pcm in self.tts.say(HUMS[code], code)])

    async def _hum_if_slow(self, reply: Reply, voice_ended: float) -> None:
        await asyncio.sleep(max(0, voice_ended + HUM_AFTER_S - self.clock()))
        hum = self.hums.get(self.language) or self.hums.get("en-IN")
        if self.current is reply and not reply.line.audio and not self.user_talking and hum:
            reply.line.audio.extend(hum)
            for sentence in reply.line.sentences:
                sentence.start = len(hum)
            self.mouth.wake.set()

    def _started(self) -> None:
        self.ears.agent_talking = True
        if self.current and self.current.line.sentences:
            self.language = written_language(self.current.line.sentences[0].text, self.language)
        self.tell_page({"type": "speaking"})
        if self.current and self.current.voice_ended is not None:
            ms = round((self.clock() - self.current.voice_ended) * 1000)
            self.current.voice_ended = None
            log.info("first sound %d ms after the last word", ms)
            self.tell_page({"type": "latency", "ms": ms})

    def _ended(self) -> None:
        self._remember()
        self.tell_page({"type": "thinking" if self.looking else "quiet"})
        if self.leaving and not self.looking:
            self.hang_up()

    def _stop(self) -> None:
        self.mouth.stop()
        if self.current and self.current.task:
            self.current.task.cancel()
        self._remember()

    def _remember(self) -> None:
        reply, self.current = self.current, None
        self.ears.agent_talking = False
        if not reply:
            return
        heard = reply.line.heard()
        if reply.asked_at:
            self._save(self.chat.talked(reply.question, heard, reply.asked_at, reply.trace.steps))
        if not heard:
            return
        self.desk.told.update(reply.news)
        if reply.is_update:
            self.last_update = heard
        else:
            self._keep("assistant", heard)

    def _keep(self, role: str, text: str) -> None:
        self.messages = [*self.messages, {"role": role, "content": text}][-REMEMBERED:]

    @staticmethod
    def _cut_off(line: Line) -> str:
        if line.played and line.unheard():
            return f'The user interrupted you before you could say: "{line.unheard()}"'
        return ""

    def _save(self, work: Coroutine[Any, Any, None]) -> None:
        """Also finished when the call ends in the middle of it."""
        task = self._spawn(work)
        self.saves.add(task)
        task.add_done_callback(self.saves.discard)

    def _spawn(self, work: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task[None]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and (error := task.exception()):
            log.error("a task failed", exc_info=error)
