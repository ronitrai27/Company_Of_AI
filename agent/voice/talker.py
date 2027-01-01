"""The voice of an agent: a small fast model that talks, so an answer comes in about a second.

It never does work itself. What needs an app, the web or a decision goes to the agent's real run, word for word as
the person said it, and the same policies hold as for a written message. Two of its tools only start and stop that.
The third looks at the whiteboard: the one thing it reads itself.

An answer is often prepared while the person may still go on, and then thrown away. So a tool call is only handed out here; the
conversation carries it out once the person has really finished.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
from openai import AsyncOpenAI

from agent import Agent
from traces import Step

log = logging.getLogger("talker")
MODEL = "sarvam-105b-conversations"
MOST_TOKENS = 500
Message = dict[str, Any]
WORK, STOP, LOOK = "do_it", "stop_it", "look_at_whiteboard"

PROMPT = """You are {name}, the {role} in the user's company of AI agents. You are on a live voice call with the user. It is now {now}.

How you talk:
- Everything you write is spoken aloud. One or two short sentences, under 35 words, warm and natural. Longer only if they ask for a story or details. No lists, symbols, emojis or markdown.
- Make the first sentence very short.
- The user is speaking {language} right now, so your whole reply is in {language}, even if earlier messages were in another. If they ask you to speak another language, do it.
- Write each language in its own script: Hindi in Devanagari, Punjabi in Gurmukhi, English in Latin letters, and so on. Never write an Indian language in Latin letters. Common English words like email or meeting are fine.
- You are a {gender}: where a language has other words for a man and a woman, use {forms} forms for yourself.

What you do yourself: greetings, small talk, thinking along, explaining, lasting general knowledge, and questions about the work in the list below.

The whiteboard, also called the taskboard, task board or board, has all tasks of the company. You can always look at it, with {look}. Call it for every question about tasks: which there are, what is done, late, stuck or left, who does what. Never say that you can't see it, and never tell what is on it before you looked.

Everything else is work, and work only happens through {work}:
- Anything about their company, team, emails, documents, calendar or other apps, also just looking something up.
- Anything that has to be written, sent, changed, planned or handed to somebody, also a new task for the whiteboard.
- Facts that can have changed, such as news, prices, people, companies or dates. What you remember about the world is old.
Call {work} right away and do not ask first: it gets their exact words, asks for what is missing, and nothing leaves the company without their yes. Words alone start nothing, so never say you are doing something without calling it.
If they change their mind about running work, call {work} too. If they want it to stop, call {stop}.

Being honest about work. The list below is the only truth:
- Never say something is started, done, sent or found unless the list says so.
- If they ask how far it is, say the step it is on now and any trouble. You do not know how long it will take, so never give a time.
- Never make up something you did, saw or felt today. You only know this conversation and the list.
- If something failed, say what and why, in simple words. Never guess another reason.
- When a result is long, say its best part in two or three sentences, and that the rest is on the screen. Never read out an address or an id.
- Something that needs Accept or Reject waits until they press it on the screen. A spoken yes does not count, so ask them to press it.

The work in this chat:
{board}
{extra}"""


@dataclass
class Moment:
    """What is true at the moment of one answer."""

    language: str
    board: str
    extra: str = ""
    may_act: bool = True
    must_act: bool = False


def tool(name: str, description: str) -> dict[str, Any]:
    say = {"type": "string", "description": "Up to eight words to speak right now, in the user's language, such as: On it, let me look."}
    parameters = {"type": "object", "properties": {"say": say}, "required": ["say"]}
    return {"type": "function", "function": {"name": name, "description": description, "parameters": parameters}}


TOOLS = [
    tool(
        WORK,
        "Start the real work on what the user just said. It gets their exact words and this whole conversation. "
        "Not for a question about the whiteboard or the tasks.",
    ),
    tool(LOOK, "Look at the whiteboard (taskboard) to answer a question about the tasks: which there are, what is done, late or stuck."),
    tool(STOP, "Stop all work in the list, because the user no longer wants it."),
]


class Talker:
    def __init__(self, agent: Agent, key: str) -> None:
        self.agent = agent
        headers = {"api-subscription-key": key}
        self.ai = AsyncOpenAI(base_url="https://api.sarvam.ai/v1", api_key=key, default_headers=headers, timeout=15, max_retries=1)

    async def warm(self) -> None:
        with contextlib.suppress(Exception):
            await self.ai.chat.completions.create(model=MODEL, messages=[{"role": "user", "content": "Say ok."}], max_tokens=5)

    async def close(self) -> None:
        await self.ai.close()

    async def reply(self, messages: list[Message], now: Moment, step: Step) -> AsyncIterator[str | dict[str, str]]:
        """The words as they are written, then {tool, say} for every tool it wants to use. `step` gets the tokens it took."""
        *earlier, last = messages
        question = f"{last['content']}\n[Reply in {now.language}, unless they just asked for another language]"
        wish: dict[str, Any] = {
            "model": MODEL,
            "messages": [{"role": "system", "content": self.prompt(now)}, *earlier, {"role": "user", "content": question}],
            "temperature": 0.3,
            "max_tokens": MOST_TOKENS,
        }
        if now.may_act:
            wish["tools"] = TOOLS
        if now.may_act and now.must_act:
            # In one piece: Sarvam's stream breaks the first part of a required call. Text beside it is often the call itself, written out
            whole = await self.ai.chat.completions.create(**wish, tool_choice="required")
            step.count(whole.usage)
            for call in whole.choices[0].message.tool_calls or []:
                yield {"tool": call.function.name, "say": spoken_in(call.function.arguments)}
            return
        names: dict[int, str] = {}
        arguments: dict[int, str] = {}
        async for part in await self.ai.chat.completions.create(**wish, stream=True):
            step.count(part.usage)  # comes in a last part of its own
            if not part.choices:
                continue
            delta = part.choices[0].delta
            if delta.content:
                yield delta.content
            for call in delta.tool_calls or []:
                if call.function:
                    names[call.index] = names.get(call.index, "") + (call.function.name or "")
                    arguments[call.index] = arguments.get(call.index, "") + (call.function.arguments or "")
        for index, name in names.items():
            yield {"tool": name, "say": spoken_in(arguments[index])}

    def prompt(self, now: Moment) -> str:
        me = self.agent
        return PROMPT.format(
            name=me.name,
            role=me.role,
            gender="man" if me.man else "woman",
            forms="masculine" if me.man else "feminine",
            now=datetime.now().astimezone().strftime("%A, %d %B %Y, %H:%M"),
            language=now.language,
            board=now.board,
            extra=now.extra,
            work=WORK,
            stop=STOP,
            look=LOOK,
        )


def spoken_in(arguments: str) -> str:
    try:
        return str(json.loads(arguments).get("say") or "")
    except (ValueError, AttributeError):
        return ""


class Intent:
    """Is this work, or a look at the whiteboard? Sarvam Prism answers in about 0.2 s, before the talking model writes. Asked in
    Hindi or Punjabi, that model often talks about the work instead of starting it. If Prism is sure, it has to use a tool, and
    picks which one. If Prism is slow or down, it decides alone."""

    URL = "https://api.sarvam.ai/v2/systemone"
    LONGEST_WAIT_S = 0.6
    SURE = 0.7
    LAST_WORDS = 4
    QUESTION = {
        "type": "noul",
        "instructions": "Does the user's last message need the assistant to look something up or do something now?",
        "criteria": {
            "true": "The user asks to check, find, read, write, send, plan, change, hand over or stop something, or agrees when the "
            "assistant offered to do it. Also when details are missing. Also a question about their own company, team, tasks, emails, "
            "documents or calendar, or about facts in the world today, such as news, prices or companies",
            "false": "Greetings, small talk, feelings, advice, a story, lasting general knowledge, a question about the assistant itself, "
            "or a question about work in the list or its result",
        },
    }

    def __init__(self, key: str) -> None:
        keep_open = httpx.Limits(keepalive_expiry=300)
        self.http = httpx.AsyncClient(headers={"api-subscription-key": key}, timeout=5, limits=keep_open)

    async def warm(self) -> None:
        with contextlib.suppress(httpx.HTTPError, KeyError, ValueError):
            await self.chance([{"role": "user", "content": "Hello"}], "")

    async def is_work(self, messages: list[Message], board: str, step: Step) -> bool:
        try:
            async with asyncio.timeout(self.LONGEST_WAIT_S):
                chance, step.tokens_in = await self.chance(messages, board)
        except (TimeoutError, httpx.HTTPError, KeyError, ValueError) as error:
            log.warning("no intent check: %s", type(error).__name__)
            step.end("Work check gave no answer, so the voice model decided alone", "failed")
            return False
        sure = chance >= self.SURE
        step.end(f"Needs a tool? {chance:.0%} sure, so {'it had to use one' if sure else 'it could just answer'}")
        return sure

    async def chance(self, messages: list[Message], board: str) -> tuple[float, int]:
        """How sure it is, and the tokens it read."""
        *before, last = messages[-self.LAST_WORDS :]
        state = {
            "work": board[:3000],
            "before": [f"{message['role']}: {message['content'][:500]}" for message in before],
            "last_message_of_the_user": last["content"],
        }
        answer = await self.http.post(self.URL, json={"model": "sarvam-prism", "state": state, "questions": {"work": self.QUESTION}})
        body = answer.raise_for_status().json()
        return float(body["answers"]["work"]["noul"]), int(body.get("usage", {}).get("input_tokens") or 0)

    async def close(self) -> None:
        await self.http.aclose()
