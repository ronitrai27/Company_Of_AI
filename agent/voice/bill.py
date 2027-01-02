"""Before every thought of the talking model, server/policy is asked: may this agent go on, and is there money left today and this
month? After it, policy hears what it really cost. Contract: TalkReserve and ModelSettle in shared/policy.schema.json."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from uuid import UUID, uuid4

import httpx

from agent import Wish


class MayNotTalk(Exception):
    """Paused, laid off or out of money. The text says which."""


@dataclass
class Used:
    """The tokens an answer took. tokens_in counts what was read from and written to the model's cache too."""

    tokens_in: int
    tokens_out: int
    cached: int = 0
    cache_write: int = 0


class Bill:
    def __init__(self, url: str, token: str, wish: Wish) -> None:
        self.http = httpx.AsyncClient(base_url=url, headers={"authorization": f"Bearer {token}"}, timeout=5)
        self.tenant, self.agent = str(wish.tenant), str(wish.agent.id)

    async def reserve(self, model: str, most_in: int, most_out: int) -> UUID:
        id = uuid4()
        who = {"call_id": str(id), "tenant_id": self.tenant, "agent_id": self.agent}
        answer = await self.http.post("/v1/talk/reserve", json={**who, "model": model, "most_in": most_in, "most_out": most_out})
        if answer.status_code in (403, 429):
            raise MayNotTalk(answer.json()["message"])
        answer.raise_for_status()
        return id

    async def settle(self, id: UUID, used: Used | None = None) -> None:
        """used: what the answer took. None: nothing was made, so nothing is paid. An answer that was cut off is never settled, so
        it stays counted with the most it could cost, like in agent/agents/shared/brain.py."""
        tokens = asdict(used) if used else {"tokens_in": 0, "tokens_out": 0}
        answer = await self.http.post("/v1/model/settle", json={"call_id": str(id), "tenant_id": self.tenant, **tokens})
        answer.raise_for_status()

    async def close(self) -> None:
        await self.http.aclose()
