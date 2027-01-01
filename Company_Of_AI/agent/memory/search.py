"""Find memories and past events. Only reads. Called through MemoryStore, which opens the transaction.

Memories are what was learned; events are what happened. Both are found by meaning (embeddings) and by
words (Postgres full-text), so search still works when embeddings are missing or down.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import psycopg
from pgvector import Vector

from .models import Ctx, Found, MemoryRow, PastEvent, Status

Conn = psycopg.Connection[dict[str, Any]]

COLUMNS = (
    "m.id, m.scope_type, m.scope_id, m.kind, m.content, m.entities, m.importance, m.confidence, m.trust, "
    "m.status, m.version, m.valid_from, m.valid_until, m.superseded_by, m.updated_at"
)

# The only place that decides which memories an agent may see inside its tenant.
VISIBLE = """(m.scope_type = 'tenant'
  OR (m.scope_type = 'agent' AND m.scope_id = %(agent)s)
  OR (m.scope_type = 'user' AND m.scope_id = %(user)s)
  OR (m.scope_type = 'team' AND m.scope_id = (SELECT room_id FROM agents WHERE id = %(agent)s)))"""
CURRENT = "m.status = 'active' AND m.valid_from <= now() AND (m.valid_until IS NULL OR m.valid_until > now())"

# Starting weights from docs/MEMORY.md §7. Not tuned yet.
W_SEMANTIC, W_MATCH, W_IMPORTANCE, W_RECENCY = 0.45, 0.25, 0.20, 0.10
RECENCY_DAYS = 30


def who(ctx: Ctx) -> dict[str, Any]:
    """The values VISIBLE needs."""
    return {"agent": ctx.agent_id, "user": ctx.user_id}


# ------------------------------------------------------------------ memories


def find_memories(
    c: Conn,
    ctx: Ctx,
    query: str,
    entities: Sequence[str],
    vector: list[float] | None,
    model: str,
    floor: float,
    statuses: Sequence[Status],
) -> list[Found]:
    """Every relevant memory, best first. `floor` is the similarity below which text counts as unrelated."""
    rows = _candidates(c, ctx, query, entities, vector, model, statuses)
    found = []
    for row in rows:
        sim, name_hit, overlap = row.pop("sim"), row.pop("name_hit"), row.pop("overlap")
        meaning = max(0.0, ((sim or 0.0) - floor) / (1 - floor))
        match = 1.0 if name_hit else overlap
        # Relevance first: an important but unrelated memory must not win on points.
        if meaning > 0 or match >= 0.5:
            memory = MemoryRow(**row)
            found.append(Found(memory=memory, score=_score(memory, meaning if vector else None, match)))
    return sorted(found, key=lambda f: -f.score)


def _score(m: MemoryRow, meaning: float | None, match: float) -> float:
    age_days = (datetime.now(UTC) - m.updated_at).total_seconds() / 86400
    parts = [
        (W_MATCH, match),
        (W_IMPORTANCE, (m.importance - 1) / 4),
        (W_RECENCY, math.exp(-age_days / RECENCY_DAYS)),
    ]
    if meaning is not None:
        parts.append((W_SEMANTIC, meaning))
    return sum(weight * value for weight, value in parts) / sum(weight for weight, _ in parts)


def _candidates(
    c: Conn,
    ctx: Ctx,
    query: str,
    entities: Sequence[str],
    vector: list[float] | None,
    model: str,
    statuses: Sequence[Status],
) -> list[dict[str, Any]]:
    """Up to 30 memories each by meaning, by words and by name."""
    allowed = CURRENT if tuple(statuses) == ("active",) else "m.status = ANY(%(statuses)s)"
    where = f"{VISIBLE} AND {allowed}"
    by_meaning = f"""
        SELECT m.id, 1 - (e.embedding <=> %(vector)s) AS sim
        FROM memories m
        JOIN memory_embeddings e ON e.memory_id = m.id AND e.memory_version = m.version AND e.embed_model = %(model)s
        WHERE {where}
        ORDER BY e.embedding <=> %(vector)s LIMIT 30"""
    if not vector:
        by_meaning = "SELECT NULL::uuid AS id, NULL::float AS sim WHERE false"
    # plainto_tsquery wants every word to match; a task description never does, so any word counts.
    sql = f"""
        WITH q AS (
          SELECT replace(plainto_tsquery('english', %(query)s)::text, '&', '|')::tsquery AS ts,
                 tsvector_to_array(to_tsvector('english', %(query)s)) AS words
        ),
        meaning AS ({by_meaning}),
        words AS (
          SELECT m.id FROM memories m, q WHERE m.search_tsv @@ q.ts AND {where}
          ORDER BY ts_rank(m.search_tsv, q.ts) DESC LIMIT 30
        ),
        names AS (
          SELECT m.id FROM memories m WHERE {where} AND EXISTS (
            SELECT 1 FROM unnest(m.entities) name
            WHERE lower(name) = ANY(%(entities)s)
               OR (length(name) > 2 AND position(lower(name) IN lower(%(query)s)) > 0)
          ) LIMIT 30
        )
        SELECT {COLUMNS}, meaning.sim, names.id IS NOT NULL AS name_hit,
               {_overlap("m.search_tsv")} AS overlap
        FROM memories m CROSS JOIN q
        LEFT JOIN meaning ON meaning.id = m.id
        LEFT JOIN names ON names.id = m.id
        WHERE m.id IN (SELECT id FROM meaning UNION SELECT id FROM words UNION SELECT id FROM names)"""
    args = {
        **who(ctx),
        "query": query,
        "entities": [e.lower() for e in entities],
        "statuses": list(statuses),
        "model": model,
        "vector": Vector(vector) if vector else None,
    }
    return c.execute(sql, args).fetchall()


def _overlap(tsv: str) -> str:
    """SQL for the share of the question's words found in a text, 0 to 1. Four shared words are enough for 1."""
    return f"""least(1.0, (SELECT count(*) FROM unnest(q.words) w WHERE w = ANY(tsvector_to_array({tsv})))
               / greatest(1, least(cardinality(q.words), 4))::float)"""


def pick(ranked: list[Found], k: int, max_tokens: int) -> list[Found]:
    """Best first, within the limits, skipping exact repeats (same words from another scope)."""
    out: list[Found] = []
    seen: set[str] = set()
    for f in ranked:
        if len(out) >= k:
            break
        text, cost = " ".join(re.findall(r"\w+", f.memory.content.lower())), tokens(f.memory.content)
        if cost <= max_tokens and text not in seen:
            out.append(f)
            seen.add(text)
            max_tokens -= cost
    return out


def tokens(text: str) -> int:
    return len(text) // 4 + 1  # rough, only used for limits


# ------------------------------------------------------------------ past events


def find_events(
    c: Conn, ctx: Ctx, query: str, vector: list[float] | None, model: str, floor: float, k: int
) -> list[PastEvent]:
    """This agent's own past work, best first. Work done with another user stays private to that user.

    Reads all of the agent's episodes. That is fine for thousands; add a stored tsvector when it gets slow."""
    # An ID like L-1003 names one exact event, so it beats everything else.
    ids = [w.lower() for w in re.findall(r"[\w-]*\d[\w-]*", query) if len(w) >= 4]
    sim = (
        "CASE WHEN s.embed_model = %(model)s THEN 1 - (s.embedding <=> %(vector)s) END"
        if vector
        else "NULL::float"
    )
    sql = f"""
        WITH q AS (SELECT tsvector_to_array(to_tsvector('english', %(query)s)) AS words),
        texts AS (
          SELECT e.id, e.created_at, e.goal, e.outcome, coalesce(s.summary, '') AS summary, {sim} AS sim,
                 ARRAY(SELECT f.note FROM feedback f WHERE f.episode_id = e.id AND f.note IS NOT NULL
                       ORDER BY f.created_at) AS notes,
                 ARRAY(SELECT step ->> 'text' FROM jsonb_array_elements(coalesce(e.trace, '[]')) step
                       WHERE step ->> 'trust' = 'agent') AS did,
                 concat_ws(' ', e.goal, s.summary, e.trace::text) AS full_text
          FROM episodes e LEFT JOIN episode_summaries s ON s.episode_id = e.id
          WHERE e.agent_id = %(agent)s AND (e.user_id IS NULL OR e.user_id = %(user)s)
        ),
        scored AS (
          SELECT texts.*,
                 EXISTS (SELECT 1 FROM unnest(%(ids)s::text[]) i WHERE position(i IN lower(full_text)) > 0) AS id_hit,
                 greatest(0, (coalesce(sim, 0) - %(floor)s) / (1 - %(floor)s)) AS meaning,
                 {_overlap("to_tsvector('english', full_text || ' ' || array_to_string(notes, ' '))")} AS overlap
          FROM texts CROSS JOIN q
        )
        SELECT id, created_at, goal, outcome, summary, did, notes FROM scored
        WHERE id_hit OR meaning > 0 OR overlap >= 0.5
        ORDER BY id_hit DESC, meaning + overlap DESC, created_at DESC LIMIT %(k)s"""
    args = {
        **who(ctx),
        "query": query,
        "ids": ids,
        "model": model,
        "floor": floor,
        "k": k,
        "vector": Vector(vector) if vector else None,
    }
    return [PastEvent(**row) for row in c.execute(sql, args)]
