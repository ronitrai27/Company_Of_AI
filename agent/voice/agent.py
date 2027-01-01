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


class Wish(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant: UUID
    user: UUID
    agent: Agent
