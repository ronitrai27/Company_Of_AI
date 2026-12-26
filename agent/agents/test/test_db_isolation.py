"""Phase 0 of docs/MEMORY.md: can anything cross tenants, or rewrite history?

    uv run pytest test_db_isolation.py

Needs the local database (docker compose -f infra/docker-compose.yml up -d --wait).
Builds a throwaway database, migrates it, attacks it as the real app role, then drops it.
Results are at the bottom of this file.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg import errors, sql
from psycopg.conninfo import make_conninfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "db"))
load_dotenv(ROOT / ".env")

from migrate import migrate, migration_files

OWNER_URL = os.environ["DATABASE_URL"]
APP_URL = os.environ["APP_DATABASE_URL"]
MODEL = "text-embedding-3-small"

TABLES = [
    "tenants", "users", "rooms", "agents", "episodes", "episode_summaries", "feedback", "dream_runs",
    "memories", "memory_versions", "memory_evidence", "memory_embeddings", "memory_uses",
    "office_settings", "company_settings",
]
APPEND_ONLY = ["episodes", "feedback", "memory_versions", "memory_evidence", "memory_uses"]


@pytest.fixture(scope="module")
def urls():
    host = psycopg.conninfo.conninfo_to_dict(OWNER_URL).get("host")
    if host not in ("localhost", "127.0.0.1"):
        pytest.exit("These tests create and drop databases: DATABASE_URL must be local.")
    name = f"ai_company_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(OWNER_URL, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        owner, app = make_conninfo(OWNER_URL, dbname=name), make_conninfo(APP_URL, dbname=name)
        migrate(owner, app)
        yield owner, app
    finally:
        with psycopg.connect(OWNER_URL, autocommit=True) as c:
            c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@contextmanager
def session(url, tenant=None, by="test", role=None):
    """One transaction as the app (or another role), for one tenant. Always rolled back unless committed."""
    with psycopg.connect(url) as c:
        if role:
            c.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
        if tenant:
            c.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
        c.execute("SELECT set_config('app.changed_by', %s, true)", (by,))
        yield c
        c.rollback()


def one(c, query, args=()):
    return c.execute(query, args).fetchone()[0]


def add_memory(c, t, scope_type="agent", scope_id=None, content="Check company size first", **kw):
    row = {"tenant_id": t["tenant"], "scope_type": scope_type, "scope_id": scope_id or t["agent"],
           "kind": "lesson", "content": content, "importance": 3, "confidence": 0.5, "trust": "agent",
           "status": "active", **kw}
    q = sql.SQL("INSERT INTO memories ({}) VALUES ({}) RETURNING id").format(
        sql.SQL(", ").join(map(sql.Identifier, row)), sql.SQL(", ").join(sql.Placeholder() * len(row)))
    return one(c, q, list(row.values()))


def add_episode(c, t, key):
    return one(c, "INSERT INTO episodes (tenant_id, agent_id, source_type, source_id, idempotency_key, goal, outcome)"
                  " VALUES (%s, %s, 'test', 't1', %s, 'Email Acme', 'failure') RETURNING id", (t["tenant"], t["agent"], key))


def seed_tenant(owner, app, name):
    """One row in every table, written by the app role except the tenant itself."""
    t = {}
    with psycopg.connect(owner) as c:
        t["tenant"] = one(c, "INSERT INTO tenants (name) VALUES (%s) RETURNING id", (name,))
    tid = t["tenant"]
    with session(app, tid) as c:
        t["user"] = one(c, "INSERT INTO users (tenant_id, name) VALUES (%s, 'Founder') RETURNING id", (tid,))
        t["room"] = one(c, "INSERT INTO rooms (tenant_id, name) VALUES (%s, 'Sales') RETURNING id", (tid,))
        t["agent"] = one(c, "INSERT INTO agents (tenant_id, room_id, name, role) VALUES (%s, %s, 'Arjun', 'gtm')"
                            " RETURNING id", (tid, t["room"]))
        t["episode"] = add_episode(c, t, "seed")
        c.execute("INSERT INTO episode_summaries VALUES (%s, %s, 'No reply', %s, '[1,0,0]')", (tid, t["episode"], MODEL))
        t["feedback"] = one(c, "INSERT INTO feedback (tenant_id, agent_id, episode_id, source, verdict, idempotency_key)"
                               " VALUES (%s, %s, %s, 'founder', 'edited', 'seed') RETURNING id", (tid, t["agent"], t["episode"]))
        t["dream"] = one(c, "INSERT INTO dream_runs (tenant_id, agent_id, level, input_window, idempotency_key)"
                            " VALUES (%s, %s, 'micro', '{}', 'seed') RETURNING id", (tid, t["agent"]))
        t["memory"] = add_memory(c, t)
        c.execute("INSERT INTO memory_evidence (tenant_id, memory_id, memory_version, episode_id, relation, quote)"
                  " VALUES (%s, %s, 1, %s, 'supports', 'No reply')", (tid, t["memory"], t["episode"]))
        c.execute("INSERT INTO memory_embeddings VALUES (%s, %s, %s, 1, '[1,0,0]')", (tid, t["memory"], MODEL))
        c.execute("INSERT INTO memory_uses VALUES (%s, %s, %s, 1, 1, 0.9)", (tid, t["episode"], t["memory"]))
        c.execute("INSERT INTO office_settings (tenant_id) VALUES (%s)", (tid,))
        c.execute("INSERT INTO company_settings (tenant_id) VALUES (%s)", (tid,))
        c.commit()
    return t


@pytest.fixture(scope="module")
def world(urls):
    owner, app = urls
    return {"owner": owner, "app": app, "a": seed_tenant(owner, app, "A"), "b": seed_tenant(owner, app, "B")}


# ------------------------------------------------------------------ the setup itself

def test_every_table_is_protected(world):
    """Also fails when a later migration adds a table and forgets app.protect()."""
    with psycopg.connect(world["owner"]) as c:
        rows = c.execute("""
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, p.polqual IS NOT NULL, p.polwithcheck IS NOT NULL,
                   p.polcmd = '*', (SELECT count(*) FROM pg_policy WHERE polrelid = c.oid)
            FROM pg_class c LEFT JOIN pg_policy p ON p.polrelid = c.oid
            WHERE c.relnamespace = 'public'::regnamespace AND c.relkind IN ('r', 'p') AND c.relname <> 'schema_migrations'
        """).fetchall()
    assert {r[0] for r in rows} == set(TABLES)
    assert [r for r in rows if r[1:] != (True, True, True, True, True, 1)] == []


def test_app_role_cannot_bypass(world):
    with session(world["app"]) as c:
        assert one(c, "SELECT current_user") == "app_user"
        assert c.execute("SELECT rolsuper, rolbypassrls, rolcreaterole FROM pg_roles WHERE rolname = current_user"
                         ).fetchone() == (False, False, False)
        assert one(c, "SELECT count(*) FROM pg_class WHERE pg_get_userbyid(relowner) = current_user") == 0
        assert one(c, "SELECT count(*) FROM pg_auth_members WHERE member = 'app_user'::regrole") == 0


def test_schema_enums_match_database(world):
    defs = json.loads((ROOT / "shared" / "memory.schema.json").read_text(encoding="utf-8"))["$defs"]
    pairs = {"ScopeType": ("memories", "scope_type"), "MemoryKind": ("memories", "kind"),
             "MemoryStatus": ("memories", "status"), "Trust": ("memories", "trust"),
             "EpisodeSource": ("episodes", "source_type"), "Outcome": ("episodes", "outcome"),
             "FeedbackSource": ("feedback", "source"), "Verdict": ("feedback", "verdict"),
             "Relation": ("memory_evidence", "relation"), "DreamLevel": ("dream_runs", "level")}
    with psycopg.connect(world["owner"]) as c:
        for name, (table, col) in pairs.items():
            found = one(c, "SELECT array_agg(m[1]) FROM pg_constraint,"
                           " regexp_matches(pg_get_constraintdef(oid), '''([a-z_]+)''::text', 'g') m"
                           " WHERE conrelid = %s::regclass AND conname = %s", (table, f"{table}_{col}_check"))
            assert set(found) == set(defs[name]["enum"]), name


# ------------------------------------------------------------------ tenants

@pytest.mark.parametrize("table", TABLES)
def test_read_only_own_rows(world, table):
    col = "id" if table == "tenants" else "tenant_id"
    q = sql.SQL("SELECT DISTINCT {} FROM {}").format(sql.Identifier(col), sql.Identifier(table))
    for me in ("a", "b"):
        with session(world["app"], world[me]["tenant"]) as c:
            assert c.execute(q).fetchall() == [(world[me]["tenant"],)]
    with session(world["app"]) as c:  # tenant never set
        assert c.execute(q).fetchall() == []


@pytest.mark.parametrize("table", [t for t in TABLES if t not in ("tenants", "memory_versions")])
def test_cannot_insert_for_another_tenant(world, table):
    """Copy one of B's real rows, but insert it while acting as A, and again with no tenant set."""
    with psycopg.connect(world["owner"]) as c:
        cols = [r[0] for r in c.execute("SELECT attname FROM pg_attribute WHERE attrelid = %s::regclass AND attnum > 0"
                                        " AND NOT attisdropped AND attgenerated = ''", (table,))]
        names = sql.SQL(", ").join(map(sql.Identifier, cols))
        row = c.execute(sql.SQL("SELECT {} FROM {} WHERE tenant_id = %s LIMIT 1").format(
            sql.SQL(", ").join(sql.SQL("{}::text").format(sql.Identifier(x)) for x in cols), sql.Identifier(table)),
            (world["b"]["tenant"],)).fetchone()
        types = dict(c.execute("SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute"
                               " WHERE attrelid = %s::regclass AND attnum > 0", (table,)).fetchall())
    q = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(sql.Identifier(table), names, sql.SQL(", ").join(
        sql.SQL("%s::text::" + types[x]) for x in cols))
    for tenant in (world["a"]["tenant"], None):
        with session(world["app"], tenant) as c, pytest.raises(errors.InsufficientPrivilege, match="row-level security"):
            c.execute(q, row)


def test_cannot_change_another_tenants_rows(world):
    a, b = world["a"], world["b"]
    with session(world["app"], a["tenant"]) as c:
        assert c.execute("UPDATE memories SET content = 'hacked' WHERE id = %s", (b["memory"],)).rowcount == 0
        assert c.execute("UPDATE agents SET name = 'hacked' WHERE id = %s", (b["agent"],)).rowcount == 0
        with pytest.raises(errors.InsufficientPrivilege):  # cannot push a row into another tenant either
            c.execute("UPDATE memories SET tenant_id = %s", (b["tenant"],))


def test_links_cannot_cross_tenants(world):
    a, b = world["a"], world["b"]
    for scope_type, target in (("agent", "agent"), ("team", "room"), ("user", "user")):
        with session(world["app"], a["tenant"]) as c, pytest.raises(errors.ForeignKeyViolation):
            add_memory(c, a, scope_type, b[target])
    with session(world["app"], a["tenant"]) as c, pytest.raises(errors.CheckViolation):
        add_memory(c, a, "tenant", b["tenant"])
    with session(world["app"], a["tenant"]) as c, pytest.raises(errors.ForeignKeyViolation):
        c.execute("INSERT INTO memory_evidence (tenant_id, memory_id, memory_version, episode_id, relation, quote)"
                  " VALUES (%s, %s, 1, %s, 'supports', 'x')", (a["tenant"], a["memory"], b["episode"]))


def test_scope_must_match_its_type(world):
    a = world["a"]
    for scope_type, target in (("agent", "agent"), ("team", "room"), ("user", "user"), ("tenant", "tenant")):
        with session(world["app"], a["tenant"]) as c:
            add_memory(c, a, scope_type, a[target])
    with session(world["app"], a["tenant"]) as c, pytest.raises(errors.ForeignKeyViolation):
        add_memory(c, a, "agent", a["user"])  # a user is not an agent


def test_tenant_setting_does_not_leak_through_a_reused_connection(world):
    with psycopg.connect(world["app"]) as c:
        c.execute("SELECT set_config('app.tenant_id', %s, true)", (str(world["a"]["tenant"]),))
        assert one(c, "SELECT count(*) FROM episodes") == 1
        c.commit()
        assert one(c, "SELECT count(*) FROM episodes") == 0


# ------------------------------------------------------------------ history

@pytest.mark.parametrize("table", APPEND_ONLY)
@pytest.mark.parametrize("statement", ["UPDATE {} SET created_at = now()", "DELETE FROM {}", "TRUNCATE {} CASCADE"])
def test_history_cannot_be_rewritten(world, table, statement):
    with session(world["app"], world["a"]["tenant"]) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute(sql.SQL(statement).format(sql.Identifier(table)))


def test_same_event_is_stored_once(world):
    with session(world["app"], world["a"]["tenant"]) as c, pytest.raises(errors.UniqueViolation):
        add_episode(c, world["a"], "seed")


def test_every_memory_change_makes_a_version(world):
    a = world["a"]
    with session(world["app"], a["tenant"], by="validator") as c:
        m = add_memory(c, a, content="Minimum 20 staff", version=99)
        c.execute("SELECT set_config('app.change_reason', 'founder raised it', true)")
        c.execute("UPDATE memories SET content = 'Minimum 50 staff' WHERE id = %s", (m,))
        c.execute("UPDATE memories SET last_accessed_at = now() WHERE id = %s", (m,))  # reading is not a change
        assert c.execute("SELECT version, operation, snapshot->>'content', reason, changed_by FROM memory_versions"
                         " WHERE memory_id = %s ORDER BY version", (m,)).fetchall() == [
            (1, "create", "Minimum 20 staff", None, "validator"),
            (2, "update", "Minimum 50 staff", "founder raised it", "validator")]
        assert one(c, "SELECT version FROM memories WHERE id = %s", (m,)) == 2


def test_versions_cannot_be_skipped_or_forged(world):
    a = world["a"]
    with session(world["app"], a["tenant"], by="") as c, pytest.raises(errors.RaiseException, match="changed_by"):
        add_memory(c, a)
    with session(world["app"], a["tenant"]) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute("INSERT INTO memory_versions (tenant_id, memory_id, version, operation, snapshot, changed_by)"
                  " VALUES (%s, %s, 2, 'update', '{}', 'me')", (a["tenant"], a["memory"]))
    with session(world["app"], a["tenant"]) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute("UPDATE memories SET version = 7")


@pytest.mark.parametrize("kind", ["lesson", "preference"])
def test_outside_content_cannot_become_behaviour(world, kind):
    with session(world["app"], world["a"]["tenant"]) as c, pytest.raises(errors.CheckViolation):
        add_memory(c, world["a"], kind=kind, trust="external")


# ------------------------------------------------------------------ forgetting

def test_privacy_role_forgets_everything_attached_but_only_its_tenant(world):
    a, b = world["a"], world["b"]
    with session(world["owner"], a["tenant"], role="app_privacy") as c:
        assert c.execute("DELETE FROM episodes WHERE id = %s", (b["episode"],)).rowcount == 0
        assert c.execute("DELETE FROM memories WHERE id = %s", (a["memory"],)).rowcount == 1
        assert c.execute("DELETE FROM episodes WHERE id = %s", (a["episode"],)).rowcount == 1
        for table in ("episodes", "episode_summaries", "feedback", "memories", "memory_versions",
                      "memory_evidence", "memory_embeddings", "memory_uses"):
            assert one(c, sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))) == 0, table


def test_app_role_cannot_forget(world):
    with session(world["app"], world["a"]["tenant"]) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute("DELETE FROM memories")
    with session(world["app"], world["a"]["tenant"]) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute("SET ROLE app_privacy")


def test_forgetting_the_newer_memory_keeps_the_older_one(world):
    a = world["a"]
    with session(world["owner"], a["tenant"]) as c:
        old, new = add_memory(c, a), add_memory(c, a)
        c.execute("UPDATE memories SET status = 'superseded', superseded_by = %s WHERE id = %s", (new, old))
        c.execute("SET LOCAL ROLE app_privacy")
        c.execute("DELETE FROM memories WHERE id = %s", (new,))
        assert c.execute("SELECT status, superseded_by FROM memories WHERE id = %s", (old,)).fetchone() == ("superseded", None)


# ------------------------------------------------------------------ search and migrations

def test_vector_and_keyword_search_work_as_the_app(world):
    a = world["a"]
    with session(world["app"], a["tenant"]) as c:
        assert c.execute("SELECT memory_id, embedding <=> '[1,0,0]' FROM memory_embeddings WHERE embed_model = %s"
                         " ORDER BY 2 LIMIT 5", (MODEL,)).fetchall() == [(a["memory"], 0.0)]
        assert one(c, "SELECT id FROM memories WHERE search_tsv @@ websearch_to_tsquery('english', 'companies')") == a["memory"]


def test_migrations_run_once_and_cannot_be_edited(world):
    assert migrate(world["owner"]) == []
    with tempfile.TemporaryDirectory() as folder:  # not tmp_path: its shared temp folder is unreadable on this laptop
        for f in migration_files():
            (Path(folder) / f.name).write_text(f.read_text(encoding="utf-8") + "-- edited\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="edited after"):
            migrate(world["owner"], folder=Path(folder))


# =====================================================================================
# RESULTS (newest last)
# =====================================================================================
#
# 2026-12-22  Phase 0. Windows laptop, Docker, Postgres 18.7, pgvector 1.0.0, psycopg 3.3.10.
#   56 passed in 3.2 s. 13 tables. Rows leaked across tenants: 0. History rewrites allowed: 0.
#   Do the tests notice broken security? Three deliberately broken copies of the migrations:
#     memory_uses without app.protect()      -> 4 failed
#     write policy changed to CHECK (true)   -> 11 failed
#     app_user allowed to UPDATE episodes... -> 4 failed
#   Not covered: Neon and RDS, connection poolers, agent/user/team scope filtering (Phase 2).
