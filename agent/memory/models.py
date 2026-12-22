"""Types at the edges of the memory engine. Contracts: shared/memory.schema.json and shared/dream.schema.json."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ScopeType = Literal["agent", "team", "tenant", "user"]
Kind = Literal["fact", "preference", "lesson"]
Status = Literal["candidate", "active", "disputed", "superseded", "archived"]
Trust = Literal["founder", "company_tool", "teammate", "agent", "external"]
TRUST_ORDER: tuple[Trust, ...] = ("founder", "company_tool", "teammate", "agent", "external")  # strongest first


class Ctx(BaseModel):
    """Who is asking. Build it from the authenticated request or workflow, never from model output."""

    model_config = ConfigDict(frozen=True)
    tenant_id: UUID
    agent_id: UUID
    user_id: UUID | None = None


class MemoryRow(BaseModel):
    id: UUID
    scope_type: ScopeType
    scope_id: UUID
    kind: Kind
    content: str
    entities: list[str]
    importance: int
    confidence: float
    trust: Trust
    status: Status
    version: int
    valid_from: datetime
    valid_until: datetime | None
    superseded_by: UUID | None
    updated_at: datetime


class Found(BaseModel):
    memory: MemoryRow
    score: float


class Recall(BaseModel):
    """What an agent is given before a task."""

    text: str
    found: list[Found]


class Operation(BaseModel):
    """One change the dreaming model proposes."""

    action: Literal["create", "update", "supersede", "support", "contradict"]
    target: str | None = Field(None, description="Label of an existing memory, like m2. Needed for everything except create.")
    kind: Kind | None = None
    scope: ScopeType | None = None
    content: str | None = Field(None, max_length=2000, description="One self-contained sentence.")
    entities: list[str] = Field(default_factory=list, description="Names this is about: people, companies, tools.")
    importance: int = Field(3, ge=1, le=5)
    source: str = Field(description="Label of the source, like s3.")
    quote: str = Field(description="Exact words copied from that source that prove this.")


class Proposal(BaseModel):
    summary: str = Field(description="What happened, in one or two sentences.")
    operations: list[Operation]


class Judgement(BaseModel):
    supported: list[bool] = Field(description="One value per claim, in order: does the quote really support the claim?")
