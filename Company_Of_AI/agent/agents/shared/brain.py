"""Every model call of an agent goes through here. Before it, server/policy is asked: may this agent go on, and is there
money left today and this month? After it, policy hears what it really cost. So no agent can think for free, and a
paused or laid-off agent stops at its next thought.

`think`  writes: an answer, or the tools it wants to use. Every word goes to `live` the moment it comes.
`judge`  decides: yes or no, or one of a few choices, with a probability (docs/openAI/decisionApi.md). It can't write,
         costs about as little as reading, and code can act on its number. For "is this a quick job?" or "is this done?".
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import httpx
from langchain_core.messages import AIMessage, AIMessageChunk, AnyMessage, convert_to_messages
from langchain_core.tools import BaseTool
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI
from langchain_openai.chat_models.base import OpenAIResponsesServerError, OpenAIStreamServerError
from openai import APIConnectionError, APIStatusError, AsyncOpenAI, BadRequestError

from .live import SILENT, Live
from .tools.policy import Caller, NotDone, Policy

MODEL = "gpt-6-luna"
TRIES = 2
NO_THINKING = {"gpt-6-luna"}  # these can answer at once. The others refuse effort "none", so they think a little
NONE, LOW = "none", "low"  # how much it thinks first. OpenAI never gives out the reasoning itself, only a summary of it
IDLE = 600  # seconds an unused connection stays open. httpx closes it after 5, and a new one takes about 0.4 s from India
KEEP_WARM = 240  # seconds
ROOM_TO_THINK = 2_000  # tokens on top of the answer, because the reasoning is counted in the same limit


class MayNotThink(Exception):
    """Policy or OpenAI said no: paused, laid off, stopped, or out of money. The run ends here, and the text says why."""


@dataclass(frozen=True)
class Tokens:
    all_in: int = 0  # with the next two inside
    cached: int = 0
    cache_write: int = 0
    out: int = 0
    thinking: int = 0  # part of out


@dataclass(frozen=True)
class Choice:
    value: str
    probabilities: dict[str, float] = field(default_factory=dict)

    @property
    def sure(self) -> float:
        return self.probabilities.get(self.value, 0.0)


class Brain:
    """One per process. `at` always says for which run and turn, so the cost is booked on the right work."""

    def __init__(self, policy: Policy, key: str, model: str = MODEL) -> None:
        self.policy, self.model = policy, model
        limits = httpx.Limits(max_connections=1_000, max_keepalive_connections=100, keepalive_expiry=IDLE)
        self.http = httpx.AsyncClient(limits=limits, timeout=60, follow_redirects=True)  # one for everything: see IDLE
        self.openai = AsyncOpenAI(api_key=key, max_retries=0, timeout=60, http_client=self.http)  # we try again ourselves: every try is a new bill
        self.llms: dict[tuple[str, str], ChatOpenAI] = {}
        self.summaries = True  # until OpenAI says that this account may not have them
        self.key = key

    def llm(self, model: str, effort: str) -> ChatOpenAI:
        reasoning = {"effort": effort} | ({"summary": "auto"} if effort != NONE and self.summaries else {})
        kind = (model, json.dumps(reasoning))
        if kind not in self.llms:
            self.llms[kind] = ChatOpenAI(
                model=model, api_key=self.key, use_responses_api=True, reasoning=reasoning, timeout=60, max_retries=0,
                http_async_client=self.http,
            )  # fmt: skip
        return self.llms[kind]

    async def keep_warm(self) -> None:
        """Runs beside the work. Asking what a model is called is free, and it keeps three connections open: a message
        needs that many at the same time."""
        self.llm(self.model, NONE)  # making the first one takes a moment too
        while True:
            asks = (self.openai.models.retrieve(self.model) for _ in range(3))
            await asyncio.gather(*asks, return_exceptions=True)  # a wrong key is reported by the first message
            await asyncio.sleep(KEEP_WARM)

    async def close(self) -> None:
        await self.openai.close()

    async def think(
        self, at: Caller, messages: Sequence[Any], tools: Sequence[BaseTool | dict[str, Any]] = (), most_out: int = 2_000,
        schema: dict[str, Any] | None = None, model: str = "", effort: str = NONE, live: Live = SILENT,
    ) -> AIMessage:  # fmt: skip
        """schema: a JSON schema the answer must follow. model: the one the founder chose for this agent.
        With a schema only the thoughts go to `live`: the answer is for our code."""
        name = model or self.model
        effort = effort if effort != NONE or name in NO_THINKING else LOW
        most_out += 0 if effort == NONE else ROOM_TO_THINK
        asked: list[AnyMessage] = convert_to_messages(messages)
        given = [t if isinstance(t, dict) else convert_to_openai_tool(t) for t in tools]
        limits: dict[str, Any] = {"max_tokens": most_out}
        if schema:
            limits["response_format"] = {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema, "strict": True}}
        size = "".join(json.dumps(m.content, ensure_ascii=False) + str(getattr(m, "tool_calls", "")) for m in asked)

        async def stream() -> AIMessageChunk:
            llm: Any = self.llm(name, effort)
            llm = llm.bind_tools(given, **limits) if given else llm.bind(**limits)
            live.again()
            whole: AIMessageChunk | None = None
            async for part in llm.astream(asked):
                if thought := thought_in(part):
                    live.thought(thought)
                if part.text and not schema:
                    live.said(part.text)
                whole = part if whole is None else whole + part
            if whole is None:
                raise OpenAIResponsesServerError("OpenAI sent nothing")
            return whole

        async def call() -> tuple[AIMessage, Tokens]:
            try:
                reply = await stream()
            except BadRequestError as error:
                if not (self.summaries and "summar" in str(error)):
                    raise
                self.summaries = False  # this account must be verified first. It thinks as well without telling
                reply = await stream()
            used: Any = reply.usage_metadata or {}
            more = used.get("input_token_details") or {}
            thinking = (used.get("output_token_details") or {}).get("reasoning", 0)
            return reply, Tokens(used.get("input_tokens", 0), more.get("cache_read", 0), more.get("cache_creation", 0), used.get("output_tokens", 0), thinking)

        return await self.paid(at, name, most_tokens(size + json.dumps([given, schema])), most_out, call)

    async def judge(self, at: Caller, about: str | dict[str, Any], questions: list[dict[str, Any]]) -> dict[str, Any]:
        """name -> a probability for a predicate, a Choice for a choice. None when the model would not answer: then the
        caller must do the careful thing."""
        text = about if isinstance(about, str) else json.dumps(about, ensure_ascii=False)

        async def call() -> tuple[dict[str, Any], Tokens]:
            reply = await self.openai.decisions.create(model=self.model, input=text, questions=questions)
            used, more = reply.usage, reply.usage.input_tokens_details
            tokens = Tokens(used.input_tokens, more.cached_tokens, getattr(more, "cache_write_tokens", 0) or 0)
            return {a.name: answer_of(a) for a in reply.answers}, tokens

        found = await self.paid(at, self.model, most_tokens(text + json.dumps(questions)), 0, call)
        return {q["name"]: found.get(q["name"]) for q in questions}

    async def paid[T](self, at: Caller, model: str, most_in: int, most_out: int, call: Callable[[], Awaitable[tuple[T, Tokens]]]) -> T:
        for attempt in range(1, TRIES + 1):
            bill = uuid4()
            try:
                await self.policy.reserve(at, bill, model, most_in, most_out)
            except NotDone as no:
                raise MayNotThink(str(no)) from no
            try:
                answer, tokens = await call()
            except APIStatusError as error:  # a clear no from OpenAI: nothing was made, so nothing is paid
                await self.policy.settle(at, bill)
                if why := final_no(error):
                    raise MayNotThink(why) from error
                if attempt == TRIES or error.status_code not in (408, 409, 429) and error.status_code < 500:
                    raise
            except (APIConnectionError, httpx.TransportError, OpenAIResponsesServerError, OpenAIStreamServerError):  # also a timeout, or cut off in the middle. It may have been made, so the reserved money stays counted
                if attempt == TRIES:
                    raise
            else:
                await self.policy.settle(at, bill, tokens.all_in, tokens.cached, tokens.cache_write, tokens.out)
                at.spent.tokens_thinking += tokens.thinking
                return answer
        raise AssertionError("unreachable")


def thought_in(part: AIMessageChunk) -> str:
    """The piece of the reasoning summary in this piece of the stream. A new paragraph starts on its own line."""
    blocks = [b for b in part.content if isinstance(b, dict) and b.get("type") == "reasoning"] if isinstance(part.content, list) else []
    return "".join(("\n\n" if s.get("index", 0) and not s.get("text") else "") + (s.get("text") or "") for b in blocks for s in b.get("summary") or [])


def final_no(error: APIStatusError) -> str:
    """Why trying again can't help until the founder does something. Empty: it may."""
    if error.status_code == 401:
        return "OpenAI does not accept the key in OPENAI_API_KEY"
    if error.status_code == 429 and any(words in str(error).lower() for words in ("spend limit", "quota", "billing")):
        return "the OpenAI account has no money left or reached its own spend limit, see platform.openai.com/settings/organization/limits"
    return ""


def answer_of(answer: Any) -> Any:
    if answer.type == "predicate":
        return answer.probability
    if answer.type == "choice":
        chances = answer.probabilities
        if not isinstance(chances, dict):
            chances = {c.value: c.probability for c in chances}
        return Choice(answer.choice, chances)
    return None  # a refusal


def most_tokens(text: str) -> int:
    """More than it will be. A token is about 4 letters of English, and 2 bytes is safe for other languages too."""
    return len(text.encode()) // 2 + 500
