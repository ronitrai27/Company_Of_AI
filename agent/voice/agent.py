"""Who is called, exactly as saved in the side panel at that moment. The web app sends it: shared/call.schema.json."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Agent(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: UUID
    name: str = Field(min_length=1, max_length=30)
    role: str = Field(min_length=1, max_length=60)
    voice: str = Field(pattern=r"^[a-z0-9_]{1,60}$")
    man: bool  # some languages have other words for a man and a woman
    model: str = Field(pattern=r"^(custom:[A-Za-z0-9._:/@-]{1,100}\|https?://[A-Za-z0-9._:/\[\]-]{1,200}|sarvam:[a-z0-9.-]{1,60}|[a-z0-9.-]{1,60})$")  # the conversational one of the agent's page


class Wish(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant: UUID
    user: UUID
    agent: Agent
