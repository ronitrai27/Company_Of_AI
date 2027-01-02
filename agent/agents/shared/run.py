"""What the worker (infra/workers) and an agent tell each other. The worker calls `decide`, runs the tools it asks for with
`use`, and calls `decide` again, until there is an answer. Every step is saved in between.

An agent keeps nothing in memory: another process may do the next step. Whatever it has to remember goes into `notes`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from .live import SILENT, Live


@dataclass(frozen=True)
class ToolCall:
    title: str  # what the side panel shows: "Search the web"
    tool: str
    input: dict[str, Any]


@dataclass(frozen=True)
class Decision:
    """What the agent wants next: tools (they run at the same time) or, without any, its final answer."""

    summary: str  # one short line for the side panel. The reasoning goes to `live`
    tools: list[ToolCall] = field(default_factory=list)
    answer: str = ""
    notes: dict[str, Any] = field(default_factory=dict)  # comes back in PastStep.input of this decision
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_thinking: int = 0  # part of tokens_out
    usd: float = 0.0


@dataclass(frozen=True)
class ToolResult:
    output: str
    links: list[dict[str, str]] = field(default_factory=list)  # [{title, url}], every exact address
    tokens_in: int = 0  # of a tool that asks a model itself
    tokens_out: int = 0
    tokens_thinking: int = 0
    usd: float = 0.0


@dataclass(frozen=True)
class PastStep:
    turn: int
    place: int  # 0: a decision. 1, 2, ...: the tools it asked for
    tool: str | None
    status: str
    output: str | None
    title: str = ""
    input: dict[str, Any] | None = None  # of a tool: its arguments. Of a decision: its notes


@dataclass(frozen=True)
class Run:
    tenant_id: UUID
    id: UUID
    agent_id: UUID
    role: str
    task: str
    steps: list[PastStep]
    name: str = ""
    kind: str = "chat"  # chat: somebody waits for the answer. background: it has time
    depth: str = "neutral"  # or deep: how much a research looks at. Only the Researcher has it
    model: str = ""  # the conversational model of the agent's page: it answers and decides what a message needs. Empty: the default
    work_model: str = ""  # the execution model: it does the work. The same as `model` when none was chosen
    wishes: str = ""  # the instructions the founder wrote there
    apps: dict[str, list[str]] = field(default_factory=dict)  # app -> the tools that are on, see tools/__init__.py
    linked: dict[str, str] | None = None  # app -> connected or expired, looked up for every message. None: not known
    asked_at: datetime = datetime(2026, 1, 1, tzinfo=UTC)  # in the founder's time zone. Never "now": a step may be done again
    chat: list[str] = field(default_factory=list)  # what was said before in this chat, oldest first
    board: list[str] = field(default_factory=list)  # the whiteboard, one line per open card
    done: list[str] = field(default_factory=list)  # finished cards, which have left the whiteboard. The last one first
    counts: list[str] = field(default_factory=list)  # how many were done and added per period, counted by the database
    work: list[str] = field(default_factory=list)  # what this agent did in the background, the newest first
    going: dict[UUID, str] = field(default_factory=dict)  # background runs of this chat that have just started: title and task
    company: str = ""  # what the founder told us about the company
    vault: list[str] = field(default_factory=list)  # names of the files in the Vault, the newest first


@dataclass(frozen=True)
class Place:
    """Which step of the run a tool call belongs to. server/policy asks for it."""

    call_id: UUID  # the same when the step is tried again
    turn: int
    place: int


class ToolFailed(Exception):
    """The tool answered that it did not work. The agent sees the reason and decides what to do."""


class Waits(Exception):
    """The founder has to accept this action first. The worker calls `use` again after the answer, with the same `at`."""

    def __init__(self, seconds: float, about: str = "") -> None:
        super().__init__("waits for the founder")
        self.seconds = seconds  # after this long it is cancelled
        self.about = about  # what is behind the ids in it, for the founder to read


class MayNotGoOn(Exception):
    """server/policy said no before a model call: paused, laid off, or no money left. The run ends with this reason."""


class NoInternet(Exception):
    """The model can't be reached. Work in the background waits until it is back (infra/workers/workflow.py)."""


class Agent(Protocol):
    async def decide(self, run: Run, live: Live = SILENT) -> Decision:
        """live: shows the founder the thoughts and words while they come. Every model call in here goes through agent_runtime.shared.brain, which asks policy first. Raise MayNotGoOn when it
        says no: trying again would not help."""

    async def use(self, run: Run, tool: str, input: dict[str, Any], at: Place) -> ToolResult:
        """Can be called twice for the same step, then with the same `at`. Raise ToolFailed for what the agent should
        hear, Waits when the founder has to accept it first, and NoInternet when nothing can be reached. After any other error the worker tries the step again, for example when policy is down."""
