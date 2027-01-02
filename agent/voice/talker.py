"""The voice of an agent: the model chosen on its page talks, thinking as little as it can, so an answer comes quickly.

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
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
import httpx2
import openai
from langchain_core.exceptions import ModelConnectionError, ModelError, ModelTimeoutError
from openai import AsyncOpenAI, OpenAIError

import claude
from agent import Agent
from bill import Bill, Used
from traces import Step

log = logging.getLogger("talker")
MOST_TOKENS = 500
# these can answer at once. The others refuse that, so they think a little (also in brain.py of the agents)
NO_THINKING = {"gpt-6-luna", "claude-haiku-5-5", "sarvam:deepseekv4.1-flash-1214", "sarvam:sarvam-105b"}
ROOM_TO_THINK = 1_000  # tokens on top of the answer
SARVAM_URL = "https://api.sarvam.ai/v2"
KEY_OF_HOST = {"openrouter.ai": "OPENROUTER_API_KEY", "api.sarvam.ai": "SARVAM_API_KEY"}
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

The whiteboard, also called the taskboard, task board or board, has all tasks of the company. You can always look at it, with {look}. Call it for every question about tasks: which there are, what is done, late, stuck or left, who does what, how many were done yesterday, last week or in any other time, and which need the user. Never say that you can't see it, and never tell what is on it before you looked.

Everything else is work, and work only happens through {work}:
- Anything about their company, team, emails, documents, calendar or other apps, also just looking something up.
- Anything that has to be written, sent, changed, planned or handed to somebody, also a new task for the whiteboard.
- Facts that can have changed, such as news, prices, people, companies or dates. What you remember about the world is old.
Call {work} right away and do not ask first: it gets their exact words, asks for what is missing, and nothing leaves the company without their yes. Words alone start nothing, so never say you are doing something without calling it.
If they answer a question that work in the list asked, or change their mind about running work, call {work} too. If they want it to stop, call {stop}.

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


def tool(name: str, description: str, more: dict[str, Any] | None = None) -> dict[str, Any]:
    say = {"type": "string", "description": "Up to eight words to speak right now, in the user's language, such as: On it, let me look."}
    parameters = {"type": "object", "properties": {"say": say, **(more or {})}, "required": ["say"]}
    return {"type": "function", "name": name, "description": description, "parameters": parameters, "strict": False}


TOOLS = [
    tool(
        WORK,
        "Start the real work on what the user just said. It gets their exact words and this whole conversation. "
        "Not for a question about the whiteboard or the tasks.",
    ),
    tool(
        LOOK,
        "Look at the whiteboard (taskboard) to answer a question about the tasks: which there are, what is done, late or stuck, and how many "
        "were done today, yesterday, this or last week, in the last 2 weeks, or this or last month.",
        {
            "since": {"type": "string", "description": "Only for another time than those: its first day, as 2026-01-31"},
            "until": {"type": "string", "description": "Together with since: the last day, as 2026-01-31"},
        },
    ),
    tool(STOP, "Stop all work in the list, because the user no longer wants it."),
]


class Talker:
    def __init__(self, agent: Agent, openai_key: str, anthropic_key: str, bill: Bill) -> None:
        self.agent, self.bill = agent, bill
        self.zone = ZoneInfo("UTC")  # the conversation puts the founder's here
        keep_open = httpx2.Limits(keepalive_expiry=600)  # a new connection takes about 0.4 s from India
        http = httpx2.AsyncClient(timeout=15, limits=keep_open)  # the library OpenAI and Anthropic use
        thinks = agent.model not in NO_THINKING
        self.effort = "low" if thinks else "none"
        self.most_out = MOST_TOKENS + (ROOM_TO_THINK if thinks else 0)
        self.claude = claude.model(agent.model, anthropic_key, self.most_out, thinks, http) if agent.model.startswith("claude-") else None
        # Sarvam's and the added models speak OpenAI's older format, chat completions
        self.chat = agent.model.startswith(("sarvam:", "custom:"))
        url, key = server(agent.model) if self.chat else (None, "")
        api_key = os.environ.get(key) if self.chat else openai_key
        # we try again ourselves: every try is a new bill
        self.ai = AsyncOpenAI(api_key=api_key or "none", base_url=url, max_retries=0, http_client=http)

    async def warm(self) -> None:
        """Asking what a model is called is free, and it opens the connections."""
        if self.claude is None and not self.chat:
            await asyncio.gather(*(self.ai.models.retrieve(self.agent.model) for _ in range(2)), return_exceptions=True)

    async def close(self) -> None:
        await self.ai.close()
        await self.bill.close()

    async def reply(self, messages: list[Message], now: Moment, step: Step) -> AsyncIterator[str | dict[str, str]]:
        """The words as they are written, then {tool, say, ...} for every tool it wants to use. `step` gets the tokens it took."""
        *earlier, last = messages
        question = f"{last['content']}\n[Reply in {now.language}, unless they just asked for another language]"
        asked = [*earlier, {"role": "user", "content": question}]
        if self.claude:
            tools = TOOLS if now.may_act else []
            wish = claude.request(self.prompt(now), asked, tools, now.may_act and now.must_act)
        elif self.chat:
            wish = self.chat_request(asked, now)
        else:
            wish = self.openai_request(asked, now)
        most_in = len(json.dumps(wish, ensure_ascii=False).encode()) // 2 + 500  # more than it will be: see brain.py of the agents
        for attempt in (1, 2):
            bill = await self.bill.reserve(self.agent.model, most_in, self.most_out)
            began = False
            try:
                if self.claude:
                    parts = claude.answer(self.claude, wish)
                else:
                    parts = self.chat_answer(wish) if self.chat else self.openai_answer(wish)
                async for part in parts:
                    if isinstance(part, Used):
                        step.count(part)
                        await self.bill.settle(bill, part)
                    else:
                        began = True
                        yield part
                return
            except (openai.APIConnectionError, ModelConnectionError, ModelTimeoutError):
                if attempt == 2 or began:
                    raise
            except (openai.APIStatusError, ModelError) as error:  # a clear no: nothing was made
                await self.bill.settle(bill)
                status = getattr(error, "status_code", 0)
                if attempt == 2 or status != 429 and status < 500:
                    raise

    def openai_request(self, asked: list[Message], now: Moment) -> dict[str, Any]:
        wish: dict[str, Any] = {
            "model": self.agent.model,
            "instructions": self.prompt(now),
            "input": asked,
            "reasoning": {"effort": self.effort},
            "max_output_tokens": self.most_out,
            "store": False,
        }
        if now.may_act:
            wish |= {"tools": TOOLS, "tool_choice": "required" if now.must_act else "auto"}
        return wish

    async def openai_answer(self, wish: dict[str, Any]) -> AsyncIterator[str | dict[str, str] | Used]:
        async for event in await self.ai.responses.create(**wish, stream=True):
            if event.type == "response.output_text.delta":
                yield event.delta
            elif event.type == "response.output_item.done" and event.item.type == "function_call":
                yield {"tool": event.item.name, **arguments_in(event.item.arguments)}
            elif event.type in ("response.completed", "response.incomplete"):
                usage = event.response.usage
                if usage:
                    more = usage.input_tokens_details
                    yield Used(usage.input_tokens, usage.output_tokens, more.cached_tokens, getattr(more, "cache_write_tokens", 0) or 0)
                else:
                    yield Used(0, 0)
            elif event.type == "response.failed":
                raise OpenAIError(str(event.response.error))

    def chat_request(self, asked: list[Message], now: Moment) -> dict[str, Any]:
        model = self.agent.model
        extra: dict[str, Any] = {"max_tokens": self.most_out}  # these know this name, not the one OpenAI has now
        if model.startswith("sarvam:"):  # without it GLM thinks as long as it can
            extra["reasoning_effort"] = self.effort
        system = self.prompt(now) + (claude.MUST_USE if now.may_act and now.must_act else "")  # not every server can be forced
        wish: dict[str, Any] = {
            "model": model.removeprefix("custom:").removeprefix("sarvam:").split("|")[0],
            "messages": [{"role": "system", "content": system}, *claude.turns(asked)],
            "stream_options": {"include_usage": True},
            "extra_body": extra,
        }
        if now.may_act:
            wish["tools"] = [{"type": "function", "function": {k: t[k] for k in ("name", "description", "parameters")}} for t in TOOLS]
        return wish

    async def chat_answer(self, wish: dict[str, Any]) -> AsyncIterator[str | dict[str, str] | Used]:
        calls: dict[int, list[str]] = {}  # the place of a tool call -> its name and arguments, which come in pieces
        used = Used(0, 0)
        async for chunk in await self.ai.chat.completions.create(**wish, stream=True):
            if usage := chunk.usage:
                details = usage.prompt_tokens_details
                used = Used(usage.prompt_tokens, usage.completion_tokens, (details and details.cached_tokens) or 0)
            for choice in chunk.choices:
                if choice.delta.content:
                    yield choice.delta.content
                for call in choice.delta.tool_calls or []:
                    found = calls.setdefault(call.index, ["", ""])
                    if call.function:
                        found[0] += call.function.name or ""
                        found[1] += call.function.arguments or ""
        for name, arguments in calls.values():
            yield {"tool": name, **arguments_in(arguments)}
        yield used

    def prompt(self, now: Moment) -> str:
        me = self.agent
        return PROMPT.format(
            name=me.name,
            role=me.role,
            gender="man" if me.man else "woman",
            forms="masculine" if me.man else "feminine",
            now=datetime.now(self.zone).strftime("%A, %d %B %Y, %H:%M"),
            language=now.language,
            board=now.board,
            extra=now.extra,
            work=WORK,
            stop=STOP,
            look=LOOK,
        )


def server(model: str) -> tuple[str, str]:
    """For a "sarvam:..." or "custom:<name>|<url>" model: the address, and which key of .env it gets. A key is only ever sent
    to its own maker, and only over https. Empty: no key. The same as agent/agents/shared/providers.py."""
    url = SARVAM_URL if model.startswith("sarvam:") else model.split("|", 1)[-1]
    at = urlsplit(url)
    return url, KEY_OF_HOST.get(at.hostname or "", "") if at.scheme == "https" else ""


def arguments_in(arguments: str) -> dict[str, str]:
    try:
        found = json.loads(arguments)
        return {name: str(found.get(name) or "") for name in ("say", "since", "until")}
    except (ValueError, AttributeError):
        return {"say": "", "since": "", "until": ""}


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
