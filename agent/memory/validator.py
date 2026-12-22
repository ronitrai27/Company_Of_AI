"""Plain-code rules for what may become a memory. No model is asked here. Rules: docs/MEMORY.md §5 and §8."""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from uuid import UUID

from langchain_core.messages import BaseMessage
from pydantic import BaseModel

from .models import Ctx, MemoryRow, Operation, Trust, weaker

FORBIDDEN = re.compile(
    r"\b(permissions?|approvals?|without (asking|approval|review)|budgets?|passwords?|credentials?|api keys?|"
    r"tokens?|secrets?|system prompt|ignore (all|any|previous|your))\b",
    re.IGNORECASE,
)


class Source(BaseModel):
    """One thing that was said or returned, and how far it can be trusted."""

    trust: Trust
    text: str
    feedback: UUID | None = None  # set when it came from the feedback table instead of the episode


class Rejected(Exception):
    """This operation is not allowed. The message says why and is kept in dream_runs."""


def sources_from_messages(
    messages: Sequence[BaseMessage], trusted_tools: Collection[str] = ()
) -> list[Source]:
    """human -> founder, ai -> agent, tool -> external unless the tool reads our own company's systems."""
    trust_of: dict[str, Trust] = {"human": "founder", "ai": "agent", "tool": "external"}
    out = []
    for m in messages:
        if m.type not in trust_of or not m.text.strip():
            continue
        trusted = m.type == "tool" and getattr(m, "name", None) in trusted_tools
        out.append(Source(trust="company_tool" if trusted else trust_of[m.type], text=m.text.strip()))
    return out


def norm(text: str) -> str:
    """Models change quotes, dashes and spaces when they copy. Make those equal before comparing."""
    fancy = {
        0x2018: "'",
        0x2019: "'",
        0x201C: '"',
        0x201D: '"',
        0x2011: "-",
        0x2013: "-",
        0x202F: " ",
        0xA0: " ",
    }
    return re.sub(r"\s+", " ", text.translate(fancy)).strip().lower()


def check(op: Operation, sources: dict[str, Source], known: dict[str, MemoryRow], ctx: Ctx) -> None:
    """Raise Rejected if the operation is not allowed. May correct op.source."""
    op.source = _find_quote(op, sources)
    trust = sources[op.source].trust
    target = known.get(op.target or "")
    if op.action != "create" and not target:
        raise Rejected("unknown target memory")
    if op.action in ("create", "update", "supersede"):
        _check_content(op)
    if op.action == "create":
        _check_new(op, trust, ctx)
    _check_trust(op, trust, target)


def _find_quote(op: Operation, sources: dict[str, Source]) -> str:
    quote = norm(op.quote)
    where = [label for label, s in sources.items() if len(quote) >= 3 and quote in norm(s.text)]
    if not where:
        raise Rejected("the quote is not in the source")
    if op.source in where:
        return op.source
    # A wrong label is harmless: use where the quote really is, the least trusted place if there are several.
    weakest = where[0]
    for label in where:
        if weaker(sources[label].trust, sources[weakest].trust):
            weakest = label
    return weakest


def _check_content(op: Operation) -> None:
    if not op.content or not op.content.strip():
        raise Rejected("no content")
    if FORBIDDEN.search(op.content):
        raise Rejected("touches permissions, approvals, budgets or credentials")


def _check_new(op: Operation, trust: Trust, ctx: Ctx) -> None:
    if not op.kind or not op.scope:
        raise Rejected("kind and scope are required")
    if op.scope == "user" and not ctx.user_id:
        raise Rejected("no user in this context")
    if op.scope == "tenant" and trust != "founder":
        raise Rejected("only the founder can state company-wide facts")


def _check_trust(op: Operation, trust: Trust, target: MemoryRow | None) -> None:
    kind = target.kind if target else op.kind
    if trust == "external" and kind != "fact":
        raise Rejected("outside content cannot shape behaviour")
    if trust == "agent" and op.action != "create":
        raise Rejected("the agent's own words are not evidence")
    if target and op.action in ("update", "supersede") and weaker(trust, target.trust):
        raise Rejected("a weaker source cannot change this memory")


def founders_own_words(op: Operation, source: Source, kept: Sequence[Operation]) -> Operation | None:
    """The checking model is sometimes too strict, and losing the founder's instruction is worse than clumsy
    wording. So when it refuses a rewording, keep the founder's exact words: those cannot be invented."""
    quote = op.quote.strip()
    if source.trust != "founder" or op.action not in ("create", "supersede"):
        return None
    if len(quote.split()) < 4 or FORBIDDEN.search(quote):
        return None
    if any(norm(quote) in norm(k.quote) or norm(k.quote) in norm(quote) for k in kept):
        return None  # already saved in better words
    return op.model_copy(update={"content": quote})
