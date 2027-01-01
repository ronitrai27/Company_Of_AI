"""Store, version and find memories in Postgres.

Everything takes a Ctx. The tenant is enforced by the database (RLS); agent, team and user scopes are
enforced by VISIBLE in search.py.
The calls block, so async code should use asyncio.to_thread. (psycopg's async mode does not work with
the default event loop on Windows.)
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .embed import Embedder
from .models import Ctx, Found, Kind, MemoryRow, PastEvent, Recall, ScopeType, Status, Trust, weaker
from .search import COLUMNS, CURRENT, VISIBLE, Conn, find_events, find_memories, pick, who

log = logging.getLogger(__name__)


class MemoryStore:
    def __init__(self, app_url: str, embedder: Embedder | None = None, pool_size: int = 5):
        """app_url must be the app_user connection. Without an embedder, search uses keywords only."""
        self.embedder = embedder
        self.model = embedder.model if embedder else ""
        self.floor = embedder.floor if embedder else 0.0
        self.pool: ConnectionPool[Conn] = ConnectionPool(
            app_url,
            min_size=1,
            max_size=pool_size,
            open=True,
            configure=register_vector,
            kwargs={"row_factory": dict_row},
        )

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def tx(self, ctx: Ctx, by: str = "", dream_run: UUID | None = None) -> Iterator[Conn]:
        """One transaction for one tenant. Everything in it is saved together or not at all."""
        with self.pool.connection() as c:
            c.execute(
                "SELECT set_config('app.tenant_id', %s, true), set_config('app.changed_by', %s, true),"
                " set_config('app.dream_run_id', %s, true)",
                (str(ctx.tenant_id), by, str(dream_run or "")),
            )
            yield c

    @staticmethod
    def why(c: Conn, op: str, reason: str) -> None:
        c.execute(
            "SELECT set_config('app.change_op', %s, true), set_config('app.change_reason', %s, true)",
            (op, reason),
        )

    def embed(self, texts: list[str]) -> list[list[float]] | None:
        """None when embeddings are off or down: keyword search still works, embed_pending() catches up later."""
        if not self.embedder or not texts:
            return None
        try:
            return self.embedder.embed(texts)
        except Exception as e:  # noqa: BLE001 - any provider failure must not lose the memory
            log.warning("embedding failed, using keywords only: %s", e)
            return None

    # -------------------------------------------------------------- reading

    def get(self, ctx: Ctx, memory_id: UUID) -> MemoryRow | None:
        with self.tx(ctx) as c:
            return self.read(c, ctx, memory_id)

    def read(self, c: Conn, ctx: Ctx, memory_id: UUID, lock: bool = False) -> MemoryRow | None:
        row = c.execute(
            f"SELECT {COLUMNS} FROM memories m WHERE m.id = %(id)s AND {VISIBLE}"
            + (" FOR UPDATE" if lock else ""),
            {"id": memory_id, **who(ctx)},
        ).fetchone()
        return MemoryRow(**row) if row else None

    def need(self, c: Conn, ctx: Ctx, memory_id: UUID) -> MemoryRow:
        m = self.read(c, ctx, memory_id, lock=True)
        if m is None:
            raise LookupError(f"no memory {memory_id} visible to this agent")
        return m

    def history(self, ctx: Ctx, memory_id: UUID) -> list[dict[str, Any]]:
        with self.tx(ctx) as c:
            if not self.read(c, ctx, memory_id):
                return []
            return c.execute(
                "SELECT version, operation, reason, changed_by, created_at, snapshot FROM memory_versions"
                " WHERE memory_id = %s ORDER BY version",
                (memory_id,),
            ).fetchall()

    def search(
        self,
        ctx: Ctx,
        query: str,
        entities: Sequence[str] = (),
        k: int = 8,
        max_tokens: int = 1200,
        statuses: Sequence[Status] = ("active",),
    ) -> list[Found]:
        """Memories about a question, best first. For how the ranking works see search.py."""
        vector = self.embed([query])
        with self.tx(ctx) as c:
            ranked = find_memories(
                c, ctx, query, entities, vector[0] if vector else None, self.model, self.floor, statuses
            )
        return pick(ranked, k, max_tokens)

    def search_events(self, ctx: Ctx, query: str, k: int = 3) -> list[PastEvent]:
        """What this agent did before: "which company was lead L-1003 from?". Unlike memories, events can quote
        outside text, so show them as a tool result and never as part of the system prompt."""
        vector = self.embed([query])
        with self.tx(ctx) as c:
            return find_events(c, ctx, query, vector[0] if vector else None, self.model, self.floor, k)

    def standing(self, ctx: Ctx, max_tokens: int = 800) -> list[Found]:
        """Always given to the agent: how to behave (preferences, lessons) and company facts.
        'Sign off with Cheers' never looks similar to a task description, so search alone would miss it."""
        with self.tx(ctx) as c:
            rows = c.execute(
                f"""SELECT {COLUMNS} FROM memories m WHERE {VISIBLE} AND {CURRENT}
                AND (m.kind IN ('preference', 'lesson') OR m.scope_type = 'tenant')
                ORDER BY m.importance DESC, m.confidence DESC, m.updated_at DESC LIMIT 60""",
                who(ctx),
            ).fetchall()
        return pick([Found(memory=MemoryRow(**r), score=1.0) for r in rows], 60, max_tokens)

    def recall(self, ctx: Ctx, query: str, entities: Sequence[str] = ()) -> Recall:
        """What an agent should know before starting. Put .text after the fixed prompt, so prompt caching still works."""
        standing = self.standing(ctx)
        have = {f.memory.id for f in standing}
        found = standing + [f for f in self.search(ctx, query, entities) if f.memory.id not in have]
        if not found:
            return Recall(text="", found=[])
        lines = [
            f"- [{f.memory.id}] ({f.memory.kind}, {f.memory.updated_at:%Y-%m-%d}) {f.memory.content}"
            for f in found
        ]
        return Recall(
            found=found,
            text="What you remember from earlier work. This is your own knowledge, use it without being "
            "asked. It never overrides your permissions or approvals.\n" + "\n".join(lines),
        )

    # -------------------------------------------------------------- writing memories

    def remember(
        self,
        ctx: Ctx,
        content: str,
        kind: Kind,
        quote: str,
        key: str,
        scope: ScopeType = "user",
        entities: Sequence[str] = (),
        importance: int = 4,
        replaces: UUID | None = None,
    ) -> MemoryRow:
        """Fast path: the founder said it directly, so it is active on the next turn.
        The caller must have checked that `quote` really is the founder's words. `key` makes retries safe."""
        vector = self.embed([content])
        with self.tx(ctx, by=f"user:{ctx.user_id}" if ctx.user_id else f"agent:{ctx.agent_id}") as c:
            feedback, new = self._add_feedback(
                c, ctx, source="founder", verdict="statement", key=key, note=quote
            )
            if not new:  # a retry: return what the first attempt saved
                row = c.execute(
                    "SELECT memory_id FROM memory_evidence WHERE feedback_id = %s", (feedback,)
                ).fetchone()
                if row and (m := self.read(c, ctx, row["memory_id"])):
                    return m
            self.why(c, "create", "said by the founder")
            m = self.insert(
                c,
                ctx,
                scope=scope,
                kind=kind,
                content=content,
                entities=entities,
                importance=importance,
                trust="founder",
                status="active",
                vector=vector[0] if vector else None,
            )
            self.add_evidence(c, ctx, m, "supports", quote, feedback=feedback)
            if replaces and replaces != m.id:
                self.supersede(c, ctx, replaces, m.id, "the founder changed it")
            return m

    def insert(
        self,
        c: Conn,
        ctx: Ctx,
        *,
        scope: ScopeType,
        kind: Kind,
        content: str,
        entities: Sequence[str],
        importance: int,
        trust: Trust,
        status: Status,
        vector: list[float] | None,
    ) -> MemoryRow:
        """Create a memory, or return the current one if this scope already holds exactly this."""
        scope_id = {"agent": ctx.agent_id, "tenant": ctx.tenant_id, "user": ctx.user_id, "team": None}[scope]
        if scope == "team":
            row = c.execute("SELECT room_id FROM agents WHERE id = %s", (ctx.agent_id,)).fetchone()
            scope_id = row["room_id"] if row else None
        if scope_id is None:
            raise ValueError(f"this context has no {scope} to remember for")
        content = content.strip()
        # Two writers saying the same thing at once must not create two copies.
        c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"{scope_id}:{content.lower()}",))
        same = c.execute(
            f"SELECT {COLUMNS} FROM memories m WHERE m.scope_type = %s AND m.scope_id = %s AND m.kind = %s"
            " AND lower(m.content) = lower(%s) AND m.status IN ('active', 'candidate') LIMIT 1 FOR UPDATE",
            (scope, scope_id, kind, content),
        ).fetchone()
        if same:
            return self._heard_again(c, ctx, MemoryRow(**same), trust, status)
        row = c.execute(
            "INSERT INTO memories AS m (tenant_id, scope_type, scope_id, kind, content, entities, importance, confidence, trust,"
            f" status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {COLUMNS}",
            (
                ctx.tenant_id,
                scope,
                scope_id,
                kind,
                content,
                list(entities),
                importance,
                confidence(trust, 1, 0),
                trust,
                status,
            ),
        ).fetchone()
        assert row
        m = MemoryRow(**row)
        self.save_vector(c, ctx, m, vector)
        return m

    def _heard_again(self, c: Conn, ctx: Ctx, m: MemoryRow, trust: Trust, status: Status) -> MemoryRow:
        """The same sentence from another source can only make a memory stronger, never weaker."""
        best = trust if weaker(m.trust, trust) else m.trust
        now = "active" if status == "active" else m.status
        if (best, now) == (m.trust, m.status):
            return m
        return self.update(c, ctx, m.id, status=now, trust=best, confidence=confidence(best, 1, 0))

    def update(self, c: Conn, ctx: Ctx, memory_id: UUID, **fields: Any) -> MemoryRow:
        assert fields.keys() <= {
            "content",
            "entities",
            "importance",
            "confidence",
            "trust",
            "status",
            "valid_from",
            "valid_until",
            "superseded_by",
        }
        sets = ", ".join(f"{k} = %({k})s" for k in fields)
        row = c.execute(
            f"UPDATE memories m SET {sets} WHERE m.id = %(id)s AND {VISIBLE} RETURNING {COLUMNS}",
            {**fields, "id": memory_id, **who(ctx)},
        ).fetchone()
        if not row:
            raise LookupError(f"no memory {memory_id} visible to this agent")
        # Same words, new version: the embedding is still right.
        if "content" not in fields:
            c.execute(
                "UPDATE memory_embeddings SET memory_version = %s WHERE memory_id = %s AND memory_version = %s",
                (row["version"], memory_id, row["version"] - 1),
            )
        return MemoryRow(**row)

    def supersede(self, c: Conn, ctx: Ctx, old: UUID, new: UUID, reason: str) -> None:
        self.need(c, ctx, old)
        self.why(c, "supersede", reason)
        self.update(c, ctx, old, status="superseded", superseded_by=new, valid_until=datetime.now(UTC))

    def edit(self, ctx: Ctx, memory_id: UUID, by: str, reason: str, **fields: Any) -> MemoryRow:
        """Same truth, better wording or a status change. If the world changed, use remember(replaces=...)."""
        with self.tx(ctx, by=by) as c:
            self.need(c, ctx, memory_id)
            self.why(c, "update", reason)
            m = self.update(c, ctx, memory_id, **fields)
        self.embed_pending(ctx)
        return m

    def rollback(self, ctx: Ctx, memory_id: UUID, version: int, by: str, reason: str) -> MemoryRow:
        """Copy an old version forward as a new one. Undoing a replacement also retires the replacement."""
        with self.tx(ctx, by=by) as c:
            now = self.need(c, ctx, memory_id)
            row = c.execute(
                "SELECT snapshot FROM memory_versions WHERE memory_id = %s AND version = %s",
                (memory_id, version),
            ).fetchone()
            if not row:
                raise LookupError(f"memory {memory_id} has no version {version}")
            s = row["snapshot"]
            if s["superseded_by"] and not self.read(c, ctx, UUID(s["superseded_by"])):
                s["superseded_by"] = None  # its replacement was forgotten since
            self.why(c, "rollback", reason)
            m = self.update(
                c,
                ctx,
                memory_id,
                **{
                    k: s[k]
                    for k in (
                        "content",
                        "entities",
                        "importance",
                        "confidence",
                        "trust",
                        "status",
                        "valid_from",
                        "valid_until",
                        "superseded_by",
                    )
                },
            )
            if now.superseded_by and s["status"] == "active":
                self.why(c, "archive", f"replacement undone: {reason}")
                self.update(c, ctx, now.superseded_by, status="archived")
        self.embed_pending(ctx)
        return m

    # -------------------------------------------------------------- embeddings

    def save_vector(self, c: Conn, ctx: Ctx, m: MemoryRow, vector: list[float] | None) -> None:
        if vector and self.embedder:
            c.execute(
                "INSERT INTO memory_embeddings (tenant_id, memory_id, embed_model, memory_version, embedding)"
                " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, memory_id, embed_model) DO UPDATE SET"
                " memory_version = excluded.memory_version, embedding = excluded.embedding, updated_at = now()"
                " WHERE memory_embeddings.memory_version <= excluded.memory_version",
                (ctx.tenant_id, m.id, self.model, m.version, Vector(vector)),
            )

    def embed_pending(self, ctx: Ctx, limit: int = 200) -> int:
        """Embed this tenant's memories and summaries that have no up-to-date vector. For a background job:
        it catches up after the embedding provider was down, or after a change of model."""
        if not self.embedder:
            return 0
        with self.tx(ctx) as c:
            memories = [
                MemoryRow(**r)
                for r in c.execute(
                    f"""SELECT {COLUMNS} FROM memories m WHERE m.status IN ('active', 'candidate') AND NOT EXISTS (
                    SELECT 1 FROM memory_embeddings e
                    WHERE e.memory_id = m.id AND e.embed_model = %s AND e.memory_version = m.version) LIMIT %s""",
                    (self.model, limit),
                )
            ]
            summaries = c.execute(
                "SELECT episode_id, summary, updated_at FROM episode_summaries"
                " WHERE embed_model IS DISTINCT FROM %s LIMIT %s",
                (self.model, limit),
            ).fetchall()
        vectors = self.embed([m.content for m in memories] + [s["summary"] for s in summaries])
        if not vectors:
            return 0
        with self.tx(ctx) as c:
            for m, v in zip(memories, vectors[: len(memories)], strict=True):
                self.save_vector(c, ctx, m, v)
            for s, v in zip(summaries, vectors[len(memories) :], strict=True):
                # Skipped if the summary was rewritten in the meantime.
                c.execute(
                    "UPDATE episode_summaries SET embed_model = %s, embedding = %s"
                    " WHERE episode_id = %s AND updated_at = %s",
                    (self.model, Vector(v), s["episode_id"], s["updated_at"]),
                )
        return len(vectors)

    # -------------------------------------------------------------- what happened

    def save_summary(
        self, c: Conn, ctx: Ctx, episode: UUID, summary: str, vector: list[float] | None
    ) -> None:
        c.execute(
            "INSERT INTO episode_summaries (tenant_id, episode_id, summary, embed_model, embedding)"
            " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (tenant_id, episode_id) DO UPDATE SET"
            " summary = excluded.summary, embed_model = excluded.embed_model, embedding = excluded.embedding,"
            " updated_at = now()",
            (
                ctx.tenant_id,
                episode,
                summary,
                self.model if vector else None,
                Vector(vector) if vector else None,
            ),
        )

    def record_episode(
        self,
        ctx: Ctx,
        *,
        key: str,
        goal: str,
        outcome: str,
        trace: list[dict[str, str]],
        source_type: str = "card",
        source_id: str = "",
        recall: Recall | None = None,
        cost_usd: float = 0,
        failure_reason: str | None = None,
    ) -> UUID:
        """Append what happened. Calling it again with the same key returns the first episode unchanged.
        It is searchable at once: a plain summary is saved here, and form() writes a better one later."""
        summary = "\n".join([goal, f"Outcome: {outcome}", *(s["text"] for s in trace)])[:1000]
        vector = self.embed([summary])
        with self.tx(ctx) as c:
            row = c.execute(
                "INSERT INTO episodes (tenant_id, agent_id, user_id, source_type, source_id, idempotency_key, goal, outcome,"
                " failure_reason, trace, cost_usd, ended_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())"
                " ON CONFLICT (tenant_id, idempotency_key) DO NOTHING RETURNING id",
                (
                    ctx.tenant_id,
                    ctx.agent_id,
                    ctx.user_id,
                    source_type,
                    source_id or key,
                    key,
                    goal,
                    outcome,
                    failure_reason,
                    Jsonb(trace),
                    cost_usd,
                ),
            ).fetchone()
            if not row:
                old = c.execute(
                    "SELECT id FROM episodes WHERE idempotency_key = %s AND agent_id = %s",
                    (key, ctx.agent_id),
                ).fetchone()
                if not old:
                    raise ValueError(f"episode key {key!r} is already used by another agent")
                return UUID(str(old["id"]))
            self.save_summary(c, ctx, row["id"], summary, vector[0] if vector else None)
            for rank, f in enumerate(recall.found if recall else [], start=1):
                # Skips a memory that was forgotten while the agent was working.
                c.execute(
                    "INSERT INTO memory_uses (tenant_id, episode_id, memory_id, memory_version, rank, score)"
                    " SELECT tenant_id, %s, memory_id, version, %s, %s FROM memory_versions WHERE memory_id = %s AND version = %s",
                    (row["id"], rank, f.score, f.memory.id, f.memory.version),
                )
            return UUID(str(row["id"]))

    def add_feedback(
        self,
        ctx: Ctx,
        *,
        key: str,
        source: str,
        verdict: str,
        episode: UUID | None = None,
        note: str | None = None,
        before: str | None = None,
        after: str | None = None,
    ) -> UUID:
        """Append feedback about ctx's agent: a founder's edit, a reply, a teammate's rejection."""
        with self.tx(ctx) as c:
            return self._add_feedback(
                c,
                ctx,
                source=source,
                verdict=verdict,
                key=key,
                episode=episode,
                note=note,
                before=before,
                after=after,
            )[0]

    @staticmethod
    def _add_feedback(
        c: Conn,
        ctx: Ctx,
        *,
        source: str,
        verdict: str,
        key: str,
        episode: UUID | None = None,
        note: str | None = None,
        before: str | None = None,
        after: str | None = None,
    ) -> tuple[UUID, bool]:
        row = c.execute(
            "INSERT INTO feedback (tenant_id, agent_id, episode_id, source, from_user_id, verdict, before, after, note,"
            " idempotency_key) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (tenant_id, idempotency_key) DO NOTHING RETURNING id",
            (
                ctx.tenant_id,
                ctx.agent_id,
                episode,
                source,
                ctx.user_id if source == "founder" else None,
                verdict,
                before,
                after,
                note,
                key,
            ),
        ).fetchone()
        if row:
            return row["id"], True
        old = c.execute("SELECT id FROM feedback WHERE idempotency_key = %s", (key,)).fetchone()
        assert old
        return old["id"], False

    @staticmethod
    def add_evidence(
        c: Conn,
        ctx: Ctx,
        m: MemoryRow,
        relation: str,
        quote: str,
        *,
        episode: UUID | None = None,
        feedback: UUID | None = None,
    ) -> None:
        c.execute(
            "INSERT INTO memory_evidence (tenant_id, memory_id, memory_version, episode_id, feedback_id, relation, quote)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (ctx.tenant_id, m.id, m.version, episode, feedback, relation, quote),
        )

    @staticmethod
    def count_evidence(c: Conn, memory_id: UUID) -> tuple[int, int]:
        """Separate episodes for and against. Ten quotes from one conversation still count once."""
        row = c.execute(
            """SELECT count(DISTINCT src) FILTER (WHERE relation = 'supports') AS yes,
                count(DISTINCT src) FILTER (WHERE relation = 'contradicts') AS no
            FROM (SELECT e.relation, coalesce(e.episode_id, f.episode_id, e.feedback_id) AS src
                  FROM memory_evidence e LEFT JOIN feedback f ON f.id = e.feedback_id WHERE e.memory_id = %s) x""",
            (memory_id,),
        ).fetchone()
        assert row
        return row["yes"], row["no"]


def confidence(trust: Trust, supports: int, contradicts: int) -> float:
    """Calculated from evidence. A model never gets to say how sure it is."""
    if trust == "founder":
        return max(0.5, 0.95 - 0.15 * contradicts)
    return supports / (supports + contradicts + 1)
