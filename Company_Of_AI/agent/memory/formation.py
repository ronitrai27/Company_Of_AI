"""Turn a finished episode into memories. This is the 'micro dream' of docs/MEMORY.md §8.

    load what happened → ask the model for proposals → check them (code, then a second model call) → save

The model proposes, the code decides. form() takes IDs only, is safe to repeat, and saves everything in one
transaction, so it can run in any background worker. In the product it becomes a Temporal activity.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Any
from uuid import UUID

from langchain_core.language_models import BaseChatModel
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from .models import Ctx, Judgement, MemoryRow, Operation, Proposal, Trust, weaker
from .prompts import JUDGE, PROMPT
from .search import Conn
from .store import MemoryStore, confidence
from .validator import Rejected, Source, check, founders_own_words

PROMOTE_AFTER = 3  # separate episodes a self-learned memory needs before agents may use it
FEEDBACK_TRUST: dict[str, Trust] = {
    "founder": "founder",
    "outcome": "company_tool",
    "checker": "company_tool",
    "teammate": "teammate",
}


@dataclass
class Job:
    """One learning run and everything it reads."""

    ctx: Ctx
    run_id: UUID
    episode_id: UUID
    goal: str
    outcome: str
    background: str  # what happened, when the lesson is in the feedback
    sources: dict[str, Source]  # s1, s2, ...: the only text that may be quoted
    known: dict[str, MemoryRow] = field(default_factory=dict)  # m1, m2, ...: memories that may be changed


def form(
    store: MemoryStore,
    llm: BaseChatModel,
    ctx: Ctx,
    episode: UUID,
    feedback: Sequence[UUID] = (),
    judge: BaseChatModel | None = None,
) -> dict[str, Any]:
    """Learn from one stored episode, plus feedback on it. Returns {status, saved, rejected}.

    With feedback, only the feedback is learned from (the episode is context): run it once when the episode
    ends and once more whenever feedback arrives."""
    job, status = _start(store, ctx, episode, feedback)
    if job is None:
        return {"status": status, "saved": [], "rejected": []}
    try:
        job.known = _related_memories(store, job)
        proposal: Proposal = _ask(llm, Proposal, PROMPT, _describe(job))
        allowed, rejected = _check_all(proposal.operations, job)
        accepted = _second_opinion(judge or llm, allowed, rejected, job)
        return _save(store, job, proposal, accepted, rejected)
    except Exception as e:
        _mark_failed(store, job, e)
        raise


# ------------------------------------------------------------------ 1. load


def _start(store: MemoryStore, ctx: Ctx, episode: UUID, feedback: Sequence[UUID]) -> tuple[Job | None, str]:
    """Register the run and read the episode. No job means there is nothing to do, and the status says why."""
    ids = ",".join(sorted(map(str, feedback)))
    key = "micro:" + sha256(f"{episode}|{ids}".encode()).hexdigest()[:32]
    with store.tx(ctx) as c:
        agent = c.execute("SELECT learning_enabled FROM agents WHERE id = %s", (ctx.agent_id,)).fetchone()
        ep = c.execute(
            "SELECT goal, outcome, trace FROM episodes WHERE id = %s AND agent_id = %s",
            (episode, ctx.agent_id),
        ).fetchone()
        notes = c.execute(
            "SELECT id, source, verdict, before, after, note FROM feedback"
            " WHERE id = ANY(%s) AND agent_id = %s AND episode_id = %s ORDER BY created_at",
            (list(feedback), ctx.agent_id, episode),
        ).fetchall()
        if not agent or not ep or len(notes) != len(set(feedback)):
            raise LookupError("this agent has no such episode, or the feedback belongs to another one")
        c.execute(
            "INSERT INTO dream_runs (tenant_id, agent_id, level, input_window, idempotency_key, status)"
            " VALUES (%s, %s, 'micro', %s, %s, %s) ON CONFLICT (tenant_id, idempotency_key) DO NOTHING",
            (
                ctx.tenant_id,
                ctx.agent_id,
                Jsonb({"episode": str(episode), "feedback": [str(f) for f in feedback]}),
                key,
                "running" if agent["learning_enabled"] else "skipped",
            ),
        )
        run = c.execute("SELECT id, status FROM dream_runs WHERE idempotency_key = %s", (key,)).fetchone()
        assert run
    if run["status"] == "committed":
        return None, "already committed"
    if run["status"] == "skipped":
        return None, "skipped"

    happened = [Source(**s) for s in ep["trace"] or []]
    sources = [_feedback_source(n) for n in notes] or happened
    return Job(
        ctx=ctx,
        run_id=run["id"],
        episode_id=episode,
        goal=ep["goal"],
        outcome=ep["outcome"],
        background="\n".join(f"[{s.trust}] {s.text[:1500]}" for s in happened)[:6000] if notes else "",
        sources={f"s{i}": s for i, s in enumerate(sources, 1)},
    ), "running"


def _feedback_source(note: dict[str, Any]) -> Source:
    lines = [note["note"]] if note["note"] else []
    if note["after"]:
        lines.append(f'Changed "{note["before"]}" to "{note["after"]}"')
    return Source(
        trust=FEEDBACK_TRUST[note["source"]], text="\n".join(lines) or note["verdict"], feedback=note["id"]
    )


def _related_memories(store: MemoryStore, job: Job) -> dict[str, MemoryRow]:
    text = "\n".join(s.text for s in job.sources.values())
    found = [
        *store.standing(job.ctx, max_tokens=3000),
        *store.search(
            job.ctx, text[:2000], k=15, max_tokens=2000, statuses=("active", "candidate", "disputed")
        ),
    ]
    unique = {f.memory.id: f.memory for f in found}
    return {f"m{i}": m for i, m in enumerate(unique.values(), 1)}


# ------------------------------------------------------------------ 2. ask


def _ask(llm: BaseChatModel, schema: type[BaseModel], system: str, user: str) -> Any:
    chain = llm.with_structured_output(schema, method="function_calling").with_retry(stop_after_attempt=4)
    result = chain.invoke([("system", system), ("user", user)])
    if result is None:
        raise ValueError("the model returned no structured answer")
    return result


def _describe(job: Job) -> str:
    """The episode as the learning model sees it."""
    parts = [f"Task: {job.goal}\nOutcome: {job.outcome}"]
    if job.background:
        parts.append(f"What happened (context only, do not quote):\n{job.background}")
    quotable = [f"{label} [{s.trust}]: {s.text[:3000]}" for label, s in job.sources.items()]
    parts.append("Sources you may quote:\n" + "\n".join(quotable))
    known = [f"{label} [{m.kind}, {m.scope_type}, {m.status}]: {m.content}" for label, m in job.known.items()]
    parts.append("Existing memories:\n" + ("\n".join(known) or "none"))
    return "\n\n".join(parts)


# ------------------------------------------------------------------ 3. check


def _check_all(ops: Sequence[Operation], job: Job) -> tuple[list[Operation], list[dict[str, str]]]:
    allowed: list[Operation] = []
    rejected: list[dict[str, str]] = []
    for op in ops:
        try:
            check(op, job.sources, job.known, job.ctx)
            allowed.append(op)
        except Rejected as e:
            rejected.append(_refusal(op, str(e)))
    return allowed, rejected


def _second_opinion(
    judge: BaseChatModel, ops: list[Operation], rejected: list[dict[str, str]], job: Job
) -> list[Operation]:
    """A separate model call: does each quote really support its claim? Adds refusals to `rejected`."""
    if not ops:
        return []
    claims = "\n\n".join(f"{i}. {_claim(op, job)}" for i, op in enumerate(ops, 1))
    answer: Judgement = _ask(judge, Judgement, JUDGE, f"Task: {job.goal}\n\n{claims}")
    if len(answer.supported) != len(ops):
        raise ValueError("the checking model skipped a claim")
    accepted = [op for op, ok in zip(ops, answer.supported, strict=True) if ok]
    for op, ok in zip(ops, answer.supported, strict=True):
        if ok:
            continue
        rejected.append(_refusal(op, "the quote does not support it"))
        own_words = founders_own_words(op, job.sources[op.source], accepted)
        if own_words:
            accepted.append(own_words)
    return accepted


def _claim(op: Operation, job: Job) -> str:
    source = job.sources[op.source]
    claim = op.content or job.known[op.target or ""].content
    if op.action == "contradict":
        claim += " (answer true only if the source says the opposite of this claim)"
    return f"Claim: {claim}\n   Quote: {op.quote}\n   Said by: {source.trust}\n   Full source: {source.text[:600]}"


def _refusal(op: Operation, reason: str) -> dict[str, str]:
    return {"op": op.model_dump_json(), "reason": reason}


# ------------------------------------------------------------------ 4. save


def _save(
    store: MemoryStore, job: Job, proposal: Proposal, ops: list[Operation], rejected: list[dict[str, str]]
) -> dict[str, Any]:
    # Embed first: no network calls while the transaction is open.
    texts = [proposal.summary, *(op.content for op in ops if op.content)]
    vectors = dict(zip(texts, store.embed(texts) or [], strict=False))
    saved: list[dict[str, str]] = []
    with store.tx(job.ctx, by="validator", dream_run=job.run_id) as c:
        run = c.execute("SELECT status FROM dream_runs WHERE id = %s FOR UPDATE", (job.run_id,)).fetchone()
        if not run or run["status"] == "committed":  # another worker finished first
            return {"status": "already committed", "saved": [], "rejected": []}
        for op in ops:
            try:
                with c.transaction():  # one bad operation must not lose the others
                    m = _apply(store, c, job, op, vectors.get(op.content or ""))
                saved.append({"action": op.action, "id": str(m.id), "status": m.status, "content": m.content})
            except (LookupError, ValueError, Rejected) as e:
                rejected.append(_refusal(op, str(e)))
        store.save_summary(c, job.ctx, job.episode_id, proposal.summary, vectors.get(proposal.summary))
        c.execute(
            "UPDATE dream_runs SET status = 'committed', error = NULL, proposal = %s, decisions = %s,"
            " finished_at = now() WHERE id = %s",
            (Jsonb(proposal.model_dump()), Jsonb({"saved": saved, "rejected": rejected}), job.run_id),
        )
    return {"status": "committed", "saved": saved, "rejected": rejected}


def _mark_failed(store: MemoryStore, job: Job, error: Exception) -> None:
    with store.tx(job.ctx) as c:
        c.execute(
            "UPDATE dream_runs SET status = 'failed', error = %s WHERE id = %s AND status <> 'committed'",
            (str(error)[:1000], job.run_id),
        )


def _apply(store: MemoryStore, c: Conn, job: Job, op: Operation, vector: list[float] | None) -> MemoryRow:
    if op.action == "create":
        return _create(store, c, job, op, vector)
    target = store.need(c, job.ctx, job.known[op.target or ""].id)
    if target.status in ("superseded", "archived"):
        raise Rejected("the target memory is no longer in use")
    if op.action == "supersede":
        return _supersede(store, c, job, op, target, vector)
    if op.action == "update":
        store.why(c, "update", "clearer wording")
        m = store.update(c, job.ctx, target.id, content=op.content)
        store.save_vector(c, job.ctx, m, vector)
        _add_proof(store, c, job, op, m)
        return m
    return _weigh(store, c, job, op, target)


def _create(store: MemoryStore, c: Conn, job: Job, op: Operation, vector: list[float] | None) -> MemoryRow:
    assert op.content and op.kind and op.scope
    trust = job.sources[op.source].trust
    ready = trust == "founder" or (trust == "company_tool" and op.kind == "fact")
    store.why(c, "create", f"learned from {trust}")
    m = store.insert(
        c,
        job.ctx,
        scope=op.scope,
        kind=op.kind,
        content=op.content,
        entities=op.entities,
        importance=op.importance,
        trust=trust,
        status="active" if ready else "candidate",
        vector=vector,
    )
    _add_proof(store, c, job, op, m)
    return _reconsider(store, c, job.ctx, m)


def _supersede(
    store: MemoryStore, c: Conn, job: Job, op: Operation, target: MemoryRow, vector: list[float] | None
) -> MemoryRow:
    assert op.content
    if op.content.strip().lower() == target.content.lower():
        raise Rejected("nothing changed")
    trust = job.sources[op.source].trust
    store.why(c, "create", f"replaces an older memory, learned from {trust}")
    m = store.insert(
        c,
        job.ctx,
        scope=target.scope_type,
        kind=target.kind,
        content=op.content,
        entities=op.entities or target.entities,
        importance=max(op.importance, target.importance),
        trust=trust,
        status="active" if trust == "founder" else target.status,
        vector=vector,
    )
    _add_proof(store, c, job, op, m)
    store.supersede(c, job.ctx, target.id, m.id, "changed: " + op.quote[:300])
    return m


def _weigh(store: MemoryStore, c: Conn, job: Job, op: Operation, target: MemoryRow) -> MemoryRow:
    """Evidence for or against a memory we already have."""
    trust = job.sources[op.source].trust
    _add_proof(store, c, job, op, target)
    if op.action == "support" and trust == "founder" and target.status != "active":
        store.why(c, "promote", "confirmed by the founder")
        sure = confidence("founder", 1, 0)
        return store.update(c, job.ctx, target.id, status="active", trust="founder", confidence=sure)
    # A founder's rule stays in use until it is replaced. Seen live: the agent broke a rule, Maya repeated it, and
    # the model called that a contradiction. Switching the rule off would have been the worst possible outcome.
    disputable = target.status == "active" and target.trust != "founder" and not weaker(trust, target.trust)
    if op.action == "contradict" and disputable:
        store.why(c, "dispute", op.quote[:300])
        return store.update(c, job.ctx, target.id, status="disputed")
    return _reconsider(store, c, job.ctx, target)


def _add_proof(store: MemoryStore, c: Conn, job: Job, op: Operation, m: MemoryRow) -> None:
    relation = "contradicts" if op.action == "contradict" else "supports"
    feedback = job.sources[op.source].feedback
    store.add_evidence(
        c, job.ctx, m, relation, op.quote, episode=None if feedback else job.episode_id, feedback=feedback
    )


def _reconsider(store: MemoryStore, c: Conn, ctx: Ctx, m: MemoryRow) -> MemoryRow:
    """Recalculate confidence, and promote a self-learned memory once enough separate episodes agree."""
    yes, no = store.count_evidence(c, m.id)
    sure = confidence(m.trust, yes, no)
    # Text from outside or from the agent itself never gets promoted by repetition alone.
    if (
        m.status == "candidate"
        and m.trust in ("company_tool", "teammate")
        and yes >= PROMOTE_AFTER
        and yes > 2 * no
    ):
        store.why(c, "promote", f"{yes} episodes for, {no} against")
        return store.update(c, ctx, m.id, confidence=sure, status="active")
    if abs(sure - m.confidence) >= 0.01:
        store.why(c, "evidence", f"{yes} episodes for, {no} against")
        return store.update(c, ctx, m.id, confidence=sure)
    return m
