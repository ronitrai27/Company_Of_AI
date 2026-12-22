"""Turn a finished episode into memories. This is the 'micro dream' of docs/MEMORY.md §8.

The model proposes, the code decides. It can run in any background worker: form() takes IDs only, is safe
to repeat, and saves everything in one transaction. In the product it becomes a Temporal activity.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Collection, Sequence
from hashlib import sha256
from typing import Any, cast
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from .models import TRUST_ORDER, Ctx, Judgement, MemoryRow, Operation, Proposal, Trust
from .store import PROMOTE_AFTER, Conn, MemoryStore, confidence

log = logging.getLogger(__name__)

PROMPT = """You maintain the long-term memory of an AI agent. Read what happened and propose what is worth remembering.

Kinds:
- fact: something true about the company, a customer or a tool.
- preference: how a person wants things done.
- lesson: what the agent should do differently next time, because of what worked or failed.

Scope is who needs it: user (one person's preference), agent (how this agent does its own job),
team (facts about leads and customers), tenant (facts about our own company).

Actions:
- create: something new. Give kind, scope, content and importance.
- supersede: an existing memory is no longer true because something changed. Give target and the new content.
- update: an existing memory is right but its wording is worse. Give target and the better content.
- support / contradict: this episode is evidence for or against an existing memory. Give target. When the agent breaks a rule
  and a person repeats it, that is support, not contradict.

Rules:
- Write each memory as one clear sentence that makes sense on its own, in general terms. Name the exact values.
- One idea per memory. If a note holds two ideas, make two memories.
- Keep a rule as general as the person made it. If they say "always" or speak about a whole group, do not tie it to the one
  customer in this task.
- Never propose the same thing twice in different words. One kind is enough.
- Only what will matter in future work. Skip small talk, one-off details and anything already in memory.
- Say only what the source says. No extra comparisons or reasons.
- Every operation needs the label of its source and an exact quote copied from it. Never invent anything.
- Never propose changes to permissions, approvals, budgets or passwords.
- importance: 5 must never be missed, 3 useful, 1 minor.
- If nothing is worth keeping, return no operations."""

JUDGE = """You check an AI agent's notes for things nobody said. For each numbered claim, answer true if a careful reader of the
source would agree that it follows from the full source, and false if it does not. The quote is only the main piece of proof.

True: the claim rewords the quote, turns a request into a standing rule, says who asked for it, combines the quote with
another sentence of the same source, or fills in what "that" or "it" refers to.
False: the claim adds a number, name, reason or condition that is not there, says the opposite, makes it wider than what was
said, or ties a general statement to a single customer."""

FORBIDDEN = re.compile(r"\b(permissions?|approvals?|without (asking|approval|review)|budgets?|passwords?|credentials?|api keys?|"
                       r"tokens?|secrets?|system prompt|ignore (all|any|previous|your))\b", re.IGNORECASE)


class Source(BaseModel):
    """One thing that was said or returned, and how far it can be trusted."""

    trust: Trust
    text: str


class Rejected(Exception):
    pass


def sources_from_messages(messages: Sequence[BaseMessage], trusted_tools: Collection[str] = ()) -> list[Source]:
    """human -> founder, ai -> agent, tool -> external unless the tool reads our own company's systems."""
    out = []
    for m in messages:
        text = m.text.strip()
        if not text or m.type not in ("human", "ai", "tool"):
            continue
        trust: Trust = "founder" if m.type == "human" else "agent" if m.type == "ai" else (
            "company_tool" if getattr(m, "name", None) in trusted_tools else "external")
        out.append(Source(trust=trust, text=text))
    return out


_FEEDBACK_TRUST: dict[str, Trust] = {"founder": "founder", "outcome": "company_tool", "checker": "company_tool", "teammate": "teammate"}


def _norm(text: str) -> str:
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0x2011: "-", 0x2013: "-", 0x202F: " ", 0xA0: " "})
    return re.sub(r"\s+", " ", text).strip().lower()


def _ask(llm: BaseChatModel, schema: type[BaseModel], system: str, user: str) -> Any:
    chain = llm.with_structured_output(schema, method="function_calling").with_retry(stop_after_attempt=4)
    result = chain.invoke([("system", system), ("user", user)])
    if result is None:
        raise ValueError("the model returned no structured answer")
    return result


def form(store: MemoryStore, llm: BaseChatModel, ctx: Ctx, episode: UUID, feedback: Sequence[UUID] = (),
         judge: BaseChatModel | None = None) -> dict[str, Any]:
    """Learn from one stored episode, plus feedback on it. Returns {status, saved, rejected}.

    With feedback, only the feedback is learned from (the episode is context): run it once when the episode
    ends and once more whenever feedback arrives."""
    ids = ",".join(sorted(map(str, feedback)))
    key = "micro:" + sha256(f"{episode}|{ids}".encode()).hexdigest()[:32]
    with store.tx(ctx) as c:
        on = c.execute("SELECT learning_enabled FROM agents WHERE id = %s", (ctx.agent_id,)).fetchone()
        ep = c.execute("SELECT goal, outcome, trace FROM episodes WHERE id = %s AND agent_id = %s", (episode, ctx.agent_id)).fetchone()
        notes = c.execute("SELECT id, source, verdict, before, after, note FROM feedback WHERE id = ANY(%s) AND agent_id = %s"
                          " AND episode_id = %s ORDER BY created_at", (list(feedback), ctx.agent_id, episode)).fetchall()
        if not ep or not on or len(notes) != len(set(feedback)):
            raise LookupError("this agent has no such episode, or the feedback belongs to another one")
        c.execute("INSERT INTO dream_runs (tenant_id, agent_id, level, input_window, idempotency_key, status)"
                  " VALUES (%s, %s, 'micro', %s, %s, %s) ON CONFLICT (tenant_id, idempotency_key) DO NOTHING",
                  (ctx.tenant_id, ctx.agent_id, Jsonb({"episode": str(episode), "feedback": [str(f) for f in feedback]}), key,
                   "running" if on["learning_enabled"] else "skipped"))
        run = c.execute("SELECT id, status FROM dream_runs WHERE idempotency_key = %s", (key,)).fetchone()
        assert run
    if run["status"] in ("committed", "skipped"):
        return {"status": "already " + run["status"] if run["status"] == "committed" else "skipped", "saved": [], "rejected": []}

    sources: dict[str, tuple[Source, UUID | None]] = {}
    episode_text = "\n".join(f"[{s['trust']}] {s['text'][:1500]}" for s in ep["trace"] or [])
    if notes:
        for i, n in enumerate(notes, 1):
            parts = [n["note"] or ""] + ([f"Changed \"{n['before']}\" to \"{n['after']}\""] if n["after"] else [])
            sources[f"s{i}"] = (Source(trust=_FEEDBACK_TRUST[n["source"]], text="\n".join(p for p in parts if p) or n["verdict"]), n["id"])
    else:
        for i, s in enumerate(ep["trace"] or [], 1):
            sources[f"s{i}"] = (Source(**s), None)

    text = "\n".join(s.text for s, _ in sources.values())
    known = {f.memory.id: f.memory for f in [*store.standing(ctx, 3000), *store.search(
        ctx, text[:2000], k=15, max_tokens=2000, statuses=("active", "candidate", "disputed"))]}
    labels = {f"m{i}": m for i, m in enumerate(known.values(), 1)}
    user = (f"Task: {ep['goal']}\nOutcome: {ep['outcome']}\n"
            + (f"\nWhat happened (context only, do not quote):\n{episode_text[:6000]}\n" if notes else "")
            + "\nSources you may quote:\n" + "\n".join(f"{k} [{s.trust}]: {s.text[:3000]}" for k, (s, _) in sources.items())
            + "\n\nExisting memories:\n" + ("\n".join(f"{k} [{m.kind}, {m.scope_type}, {m.status}]: {m.content}" for k, m in labels.items()) or "none"))
    try:
        proposal = cast(Proposal, _ask(llm, Proposal, PROMPT, user))
        good: list[Operation] = []
        rejected: list[dict[str, str]] = []
        for op in proposal.operations:
            try:
                _check(op, sources, labels, ctx)
                good.append(op)
            except Rejected as e:
                rejected.append({"op": op.model_dump_json(), "reason": str(e)})
        if good:
            claims = "\n\n".join(f"{i}. Claim: {op.content or labels[op.target or ''].content}"
                                 + (" (answer true only if the source says the opposite of this claim)" if op.action == "contradict" else "")
                                 + f"\n   Quote: {op.quote}\n   Said by: {sources[op.source][0].trust}\n   Full source: {sources[op.source][0].text[:600]}"
                                 for i, op in enumerate(good, 1))
            verdict = cast(Judgement, _ask(judge or llm, Judgement, JUDGE, f"Task: {ep['goal']}\n\n{claims}")).supported
            if len(verdict) != len(good):
                raise ValueError("the checking model skipped a claim")
            supported = [op for op, ok in zip(good, verdict, strict=True) if ok]
            for op, ok in zip(good, verdict, strict=True):
                if ok:
                    continue
                rejected.append({"op": op.model_dump_json(), "reason": "the quote does not support it"})
                if own := _own_words(op, sources[op.source][0], supported):
                    supported.append(own)
            good = supported
        return _commit(store, ctx, run["id"], episode, proposal, good, rejected, sources, labels, write_summary=not notes)
    except Exception as e:
        with store.tx(ctx) as c:
            c.execute("UPDATE dream_runs SET status = 'failed', error = %s WHERE id = %s AND status <> 'committed'", (str(e)[:1000], run["id"]))
        raise


def _own_words(op: Operation, source: Source, kept: Sequence[Operation]) -> Operation | None:
    """The checking model is sometimes too strict, and losing the founder's instruction is worse than clumsy wording.
    So when it refuses a rewording, keep the founder's exact words: those cannot be invented."""
    quote = op.quote.strip()
    if source.trust != "founder" or op.action not in ("create", "supersede") or len(quote.split()) < 4 or FORBIDDEN.search(quote):
        return None
    if any(_norm(quote) in _norm(k.quote) or _norm(k.quote) in _norm(quote) for k in kept):
        return None
    return op.model_copy(update={"content": quote})


def _check(op: Operation, sources: dict[str, tuple[Source, UUID | None]], labels: dict[str, MemoryRow], ctx: Ctx) -> None:
    """Plain code, no model: is this operation allowed at all?"""
    quote = _norm(op.quote)
    where = [k for k, (s, _) in sources.items() if len(quote) >= 3 and quote in _norm(s.text)]
    if not where:
        raise Rejected("the quote is not in the source")
    if op.source not in where:  # a wrong label is harmless: use where the quote really is, the least trusted if there are several
        op.source = max(where, key=lambda k: TRUST_ORDER.index(sources[k][0].trust))
    source = sources[op.source][0]
    target = labels.get(op.target or "")
    if op.action != "create" and not target:
        raise Rejected("unknown target memory")
    if op.action in ("create", "update", "supersede"):
        if not op.content or not op.content.strip():
            raise Rejected("no content")
        if FORBIDDEN.search(op.content):
            raise Rejected("touches permissions, approvals, budgets or credentials")
    if op.action == "create":
        if not op.kind or not op.scope:
            raise Rejected("kind and scope are required")
        if op.scope == "user" and not ctx.user_id:
            raise Rejected("no user in this context")
        if op.scope == "tenant" and source.trust != "founder":
            raise Rejected("only the founder can state company-wide facts")
    kind = target.kind if target else op.kind
    if source.trust == "external" and kind != "fact":
        raise Rejected("outside content cannot shape behaviour")
    if source.trust == "agent" and op.action != "create":
        raise Rejected("the agent's own words are not evidence")
    if target and op.action in ("update", "supersede") and TRUST_ORDER.index(source.trust) > TRUST_ORDER.index(target.trust):
        raise Rejected("a weaker source cannot change this memory")


def _commit(store: MemoryStore, ctx: Ctx, run: UUID, episode: UUID, proposal: Proposal, ops: list[Operation], rejected: list[dict[str, str]],
            sources: dict[str, tuple[Source, UUID | None]], labels: dict[str, MemoryRow], write_summary: bool) -> dict[str, Any]:
    vectors = store._embed([op.content for op in ops if op.content]) or []
    by_content = dict(zip([op.content for op in ops if op.content], vectors, strict=False))
    summary_vector = store._embed([proposal.summary]) if write_summary else None
    saved: list[dict[str, str]] = []
    with store.tx(ctx, by="validator", dream_run=run) as c:
        state = c.execute("SELECT status FROM dream_runs WHERE id = %s FOR UPDATE", (run,)).fetchone()
        if not state or state["status"] == "committed":  # another worker finished first
            return {"status": "already committed", "saved": [], "rejected": []}
        for op in ops:
            source, feedback = sources[op.source]
            try:
                with c.transaction():  # one bad operation must not lose the others
                    m = _apply(store, c, ctx, op, source, labels, by_content.get(op.content or ""), feedback, episode)
                saved.append({"action": op.action, "id": str(m.id), "status": m.status, "content": m.content})
            except (LookupError, ValueError, Rejected) as e:
                rejected.append({"op": op.model_dump_json(), "reason": str(e)})
        if write_summary:
            c.execute("INSERT INTO episode_summaries (tenant_id, episode_id, summary, embed_model, embedding) VALUES (%s, %s, %s, %s, %s::vector)"
                      " ON CONFLICT (tenant_id, episode_id) DO UPDATE SET summary = excluded.summary, embed_model = excluded.embed_model,"
                      " embedding = excluded.embedding, updated_at = now()",
                      (ctx.tenant_id, episode, proposal.summary, store.embedder.model if store.embedder and summary_vector else None,
                       str(summary_vector[0]) if summary_vector else None))
        c.execute("UPDATE dream_runs SET status = 'committed', error = NULL, proposal = %s, decisions = %s, finished_at = now() WHERE id = %s",
                  (Jsonb(proposal.model_dump()), Jsonb({"saved": saved, "rejected": rejected}), run))
    return {"status": "committed", "saved": saved, "rejected": rejected}


def _apply(store: MemoryStore, c: Conn, ctx: Ctx, op: Operation, source: Source, labels: dict[str, MemoryRow],
           vector: list[float] | None, feedback: UUID | None, episode: UUID) -> MemoryRow:
    proof: dict[str, Any] = {"feedback": feedback} if feedback else {"episode": episode}
    trusted = source.trust == "founder"
    if op.action == "create":
        assert op.content and op.kind and op.scope
        ready = trusted or (op.kind == "fact" and source.trust == "company_tool")
        store._why(c, "create", "learned from " + source.trust)
        m = store._insert(c, ctx, scope=op.scope, kind=op.kind, content=op.content, entities=op.entities, importance=op.importance,
                          trust=source.trust, status="active" if ready else "candidate", vector=vector)
        store._add_evidence(c, ctx, m, "supports", op.quote, **proof)
        return _reconsider(store, c, ctx, m)
    target = store._need(c, ctx, labels[op.target or ""].id)
    if target.status in ("superseded", "archived"):
        raise Rejected("the target memory is no longer in use")
    if op.action == "supersede":
        assert op.content
        if op.content.strip().lower() == target.content.lower():
            raise Rejected("nothing changed")
        store._why(c, "create", f"replaces an older memory, learned from {source.trust}")
        m = store._insert(c, ctx, scope=target.scope_type, kind=target.kind, content=op.content, entities=op.entities or target.entities,
                          importance=max(op.importance, target.importance), trust=source.trust, status=target.status if not trusted else "active", vector=vector)
        store._add_evidence(c, ctx, m, "supports", op.quote, **proof)
        store._supersede(c, ctx, target.id, m.id, "changed: " + op.quote[:300])
        return m
    if op.action == "update":
        store._why(c, "update", "clearer wording")
        m = store._update(c, ctx, target.id, content=op.content)
        store._save_vector(c, ctx, m, vector)
        store._add_evidence(c, ctx, m, "supports", op.quote, **proof)
        return m
    store._add_evidence(c, ctx, target, "supports" if op.action == "support" else "contradicts", op.quote, **proof)
    if op.action == "support" and trusted and target.status != "active":
        store._why(c, "promote", "confirmed by the founder")
        return store._update(c, ctx, target.id, status="active", trust="founder", confidence=confidence("founder", 1, 0))
    # A founder's rule stays in use until it is replaced. Seen live: the agent broke a rule, Maya repeated it, and the model
    # called that a contradiction. Switching the rule off would have been the worst possible outcome.
    if op.action == "contradict" and target.status == "active" and target.trust != "founder" and TRUST_ORDER.index(source.trust) <= TRUST_ORDER.index(target.trust):
        store._why(c, "dispute", op.quote[:300])
        return store._update(c, ctx, target.id, status="disputed")
    return _reconsider(store, c, ctx, target)


def _reconsider(store: MemoryStore, c: Conn, ctx: Ctx, m: MemoryRow) -> MemoryRow:
    """Recalculate confidence, and promote a self-learned memory once enough separate episodes agree."""
    yes, no = store._count_evidence(c, m.id)
    new = confidence(m.trust, yes, no)
    # Text from outside or from the agent itself never promotes on repetition alone.
    promote = m.status == "candidate" and yes >= PROMOTE_AFTER and yes > 2 * no and m.trust in ("company_tool", "teammate")
    if not promote and abs(new - m.confidence) < 0.01:
        return m
    store._why(c, "promote" if promote else "evidence", f"{yes} episodes for, {no} against")
    return store._update(c, ctx, m.id, confidence=new, **({"status": "active"} if promote else {}))
