"""The only way out: every tool call goes to server/policy. Contract: shared/policy.schema.json."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid5

import httpx
from pydantic import BaseModel

LONGEST_WAIT = 100  # seconds. Policy gives up on a provider before this
ASK_AGAIN = 2  # seconds, while the same call is still running


@dataclass
class Spent:
    """What the model calls of one step took. The side panel shows it."""

    tokens_in: int = 0
    tokens_out: int = 0
    tokens_thinking: int = 0  # part of tokens_out
    usd: float = 0.0


@dataclass(frozen=True)
class Caller:
    """For which step of which run. Comes from our own code, never from a model. Policy reads from the run which agent that is."""

    tenant_id: UUID
    run_id: UUID
    turn: int
    place: int
    spent: Spent = field(default_factory=Spent, compare=False)


class Page(BaseModel):
    url: str
    title: str
    text: str
    date: str | None = None


class Answer(BaseModel):
    call_id: UUID
    provider: str | None = None
    usd: float
    pages: list[Page] = []
    data: Any = None


class NotDone(Exception):
    """The call was refused or failed. The text is written for the model. code: `Error` in the contract."""

    def __init__(self, why: str, code: str = "refused", seconds: float = 0) -> None:
        super().__init__(why)
        self.code = code
        self.seconds = seconds  # with needs_approval: how long the founder has


class NoAnswer(Exception):
    """Policy is down or broken, so nothing was decided. Not for the model, so tools let it through: the worker tries
    the step again, with the same call ids, and nothing is paid twice."""


class Policy:
    """One per process. Close it when the process ends."""

    def __init__(self, url: str, token: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            base_url=url, headers={"authorization": f"Bearer {token}"}, timeout=LONGEST_WAIT, transport=transport
        )

    async def close(self) -> None:
        await self.http.aclose()

    async def call(self, caller: Caller, tool: str, args: dict[str, Any], tool_call_id: str, part: int = 0) -> Answer:
        """tool_call_id is the model's id for this tool call, and part counts the calls inside it. With the step they
        give the same call_id on a retry, so policy answers from what it saved and nothing is paid twice.
        The step is in it because some models start again at "call_1" every turn."""
        call_id = uuid5(caller.run_id, f"{caller.turn}:{caller.place}:{tool_call_id}:{part}")
        ids = {"call_id": str(call_id), "tenant_id": str(caller.tenant_id), "run_id": str(caller.run_id)}
        step = {"turn": caller.turn, "place": caller.place}
        while True:
            try:
                reply = await self.post("/v1/call", {**ids, **step, "tool": tool, "args": args})
                return Answer.model_validate_json(reply)
            except NotDone as no:
                if no.code != "in_progress":
                    raise
            # The worker before us died during this call. Its answer is saved when it is ready
            await asyncio.sleep(ASK_AGAIN)

    async def linked(self, tenant_id: UUID) -> dict[str, str] | None:
        """The apps this company has at this moment: name -> "connected" or "expired". None: it could not be looked up."""
        try:
            found = json.loads(await self.post("/v1/apps", {"tenant_id": str(tenant_id)}))
        except NotDone:
            return None
        return {app: state for state in ("connected", "expired") for app in found[state]}

    async def reserve(self, at: Caller, bill: UUID, model: str, most_in: int, most_out: int) -> None:
        """Before a model call. NotDone: this agent may not go on, or there is no money left. Used by brain.py only."""
        ids = {"call_id": str(bill), "tenant_id": str(at.tenant_id), "run_id": str(at.run_id), "turn": at.turn}
        await self.post("/v1/model/reserve", {**ids, "model": model, "most_in": most_in, "most_out": most_out})

    async def settle(self, at: Caller, bill: UUID, tokens_in: int = 0, cached: int = 0, cache_write: int = 0, tokens_out: int = 0) -> None:
        """After it, with what was really used."""
        ids = {"call_id": str(bill), "tenant_id": str(at.tenant_id), "run_id": str(at.run_id)}
        used = {"tokens_in": tokens_in, "cached": cached, "cache_write": cache_write, "tokens_out": tokens_out}
        cost = json.loads(await self.post("/v1/model/settle", {**ids, **used}))
        at.spent.tokens_in += tokens_in
        at.spent.tokens_out += tokens_out
        at.spent.usd += cost["usd"]

    async def post(self, path: str, body: dict[str, Any]) -> bytes:
        try:
            reply = await self.http.post(path, json=body)
        except httpx.HTTPError as e:
            raise NoAnswer(f"the policy server can't be reached ({type(e).__name__})") from e
        if reply.is_success:
            return reply.content
        error, why, seconds = read_error(reply)
        if error in ("internal", "unauthorized"):
            raise NoAnswer(why)
        raise NotDone(why, error, seconds)


def read_error(reply: httpx.Response) -> tuple[str, str, float]:
    """The name, the message and how long it waits (`Error` in the contract). Anything else does not come from policy itself."""
    try:
        body = reply.json()
        return body["error"], body["message"], body.get("wait_seconds") or 0
    except (ValueError, KeyError, TypeError):
        return "internal", f"error {reply.status_code}", 0
