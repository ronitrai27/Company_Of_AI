"""Plug memory into any LangGraph agent:

    agent = create_agent(llm, tools, system_prompt=..., middleware=[MemoryMiddleware(store, ctx)])

Before each run it recalls what is relevant. During the run the agent gets two tools: memory_search, and
remember for things the founder says directly. Learning from finished work is form(), run in the background.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from hashlib import sha256
from typing import Any, NotRequired
from uuid import UUID

from langchain.agents.middleware import AgentMiddleware, AgentState, ModelRequest, ModelResponse
from langchain.tools import ToolRuntime
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool

from .formation import FORBIDDEN, _norm
from .models import Ctx, Kind, Recall
from .store import MemoryStore


class MemoryState(AgentState[Any]):
    recall: NotRequired[dict[str, Any]]  # a Recall, as JSON so any checkpointer can store it


class MemoryMiddleware(AgentMiddleware[MemoryState]):
    state_schema = MemoryState

    def __init__(self, store: MemoryStore, ctx: Ctx, can_remember: bool = True):
        super().__init__()
        self.store, self.ctx = store, ctx

        # In the product these two are called through server/policy, like every other tool (CLAUDE.md rule 3).
        @tool
        def memory_search(query: str) -> str:
            """Search your long-term memory for facts, preferences and lessons from earlier work."""
            found = store.search(ctx, query)
            return "\n".join(f"- [{f.memory.id}] {f.memory.content}" for f in found) or "Nothing in memory about that."

        @tool
        def remember(content: str, kind: Kind, founder_quote: str, runtime: ToolRuntime, replaces: str | None = None) -> str:
            """Save something the founder just told you directly, so you know it in every later conversation.
            content: one clear sentence. kind: 'fact', 'preference' or 'lesson'. founder_quote: their exact words.
            replaces: the [id] of the memory this corrects, if there is one."""
            said = [_norm(m.text) for m in runtime.state["messages"] if m.type == "human"]
            if len(_norm(founder_quote)) < 3 or not any(_norm(founder_quote) in s for s in said):
                return "Not saved: founder_quote must be the founder's exact words from this conversation."
            if FORBIDDEN.search(content):
                return "Not saved: memory cannot change permissions, approvals, budgets or credentials."
            try:
                m = store.remember(ctx, content, kind, founder_quote, key=f"remember:{runtime.tool_call_id}:{sha256(content.encode()).hexdigest()[:16]}",  # some models reuse call IDs
                                  
                                   scope="tenant" if kind == "fact" else "user" if ctx.user_id else "agent",
                                   replaces=UUID(replaces) if replaces else None)
            except (LookupError, ValueError) as e:
                return f"Not saved: {e}"
            return f"Saved as [{m.id}]."

        self.tools = [memory_search, remember] if can_remember else [memory_search]

    def before_agent(self, state: MemoryState, runtime: Any) -> dict[str, Any]:
        asked = next((m.text for m in reversed(state["messages"]) if m.type == "human"), "")
        return {"recall": self.store.recall(self.ctx, asked).model_dump(mode="json")}

    @staticmethod
    def _with_memory(request: ModelRequest[Any]) -> ModelRequest[Any]:
        text = (request.state.get("recall") or {}).get("text")  # type: ignore[attr-defined]
        if not text:
            return request
        fixed = request.system_message.text if request.system_message else ""
        return request.override(system_message=SystemMessage(f"{fixed}\n\n{text}".strip()))

    def wrap_model_call(self, request: ModelRequest[Any], handler: Callable[[ModelRequest[Any]], ModelResponse[Any]]) -> ModelResponse[Any]:
        return handler(self._with_memory(request))

    async def awrap_model_call(self, request: ModelRequest[Any],
                               handler: Callable[[ModelRequest[Any]], Awaitable[ModelResponse[Any]]]) -> ModelResponse[Any]:
        return await handler(self._with_memory(request))


def recalled(result: dict[str, Any]) -> Recall | None:
    """The memories an agent run was given, for store.record_episode(recall=...)."""
    return Recall(**result["recall"]) if result.get("recall") else None
