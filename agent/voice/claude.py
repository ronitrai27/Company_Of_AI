"""The talking model when it is Claude, through LangChain's ChatAnthropic: the same instructions, words and tools as in talker.py."""
from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

import httpx2
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessageChunk

from bill import MayNotTalk, Used

MUST_USE = "\n\nRight now you must call one of your tools."  # Claude can't be forced to by the request itself


def model(name: str, key: str, most_out: int, thinks: bool, http: httpx2.AsyncClient) -> ChatAnthropic:
    """http: keeps the connection open between answers."""
    more: dict[str, Any] = {} if thinks else {"thinking": {"type": "disabled"}}
    return ChatAnthropic(
        model=name, api_key=key, max_tokens=most_out, effort="low", max_retries=0, timeout=15, http_async_client=http, **more
    )  # fmt: skip


def request(instructions: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], must_act: bool) -> dict[str, Any]:
    system = {"role": "system", "content": instructions + (MUST_USE if must_act else "")}
    return {
        "messages": [system, *turns(messages)],
        "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools],
    }


def turns(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Claude wants words in every message, and the first one from the person."""
    kept = [{"role": m["role"], "content": m["content"]} for m in messages if m["content"].strip()]
    if kept and kept[0]["role"] != "user":
        kept.insert(0, {"role": "user", "content": "(The call starts.)"})
    return kept


async def answer(llm: ChatAnthropic, wanted: dict[str, Any]) -> AsyncIterator[str | dict[str, str] | Used]:
    """The words as they are written, then every tool it wants to use and the tokens it took."""
    asked: Any = llm.bind_tools(wanted["tools"]) if wanted["tools"] else llm
    whole: AIMessageChunk | None = None
    async for part in asked.astream(wanted["messages"]):
        if part.text:
            yield str(part.text)
        whole = part if whole is None else whole + part
    if whole is None:
        return
    for call in whole.tool_calls:
        yield {"tool": call["name"], **{name: str(call["args"].get(name) or "") for name in ("say", "since", "until")}}
    used: Any = whole.usage_metadata or {}
    more = used.get("input_token_details") or {}
    written = more.get("cache_creation") or (more.get("ephemeral_5m_input_tokens") or 0) + (more.get("ephemeral_1h_input_tokens") or 0)
    yield Used(used.get("input_tokens", 0), used.get("output_tokens", 0), more.get("cache_read") or 0, written)
    if whole.response_metadata.get("stop_reason") == "refusal":
        raise MayNotTalk("Claude declined to answer that")
