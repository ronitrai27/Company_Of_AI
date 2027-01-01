"""Postgres, always as one company: row-level security (db/0001_core.sql) hides all the others."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

Connection = AsyncConnection[dict[str, Any]]
Pool = AsyncConnectionPool[Connection]


def make_pool(url: str, size: int = 20) -> Pool:
    return AsyncConnectionPool(url, min_size=2, max_size=size, open=False, timeout=60, kwargs={"row_factory": dict_row})


@asynccontextmanager
async def as_tenant(pool: Pool, tenant: UUID | str) -> AsyncIterator[Connection]:
    """One transaction as one company."""
    async with pool.connection() as db:
        # `true` = only for this transaction, so the next user of this connection starts clean
        await db.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant),))
        yield db


@asynccontextmanager
async def as_dispatcher(pool: Pool) -> AsyncIterator[Connection]:
    """One transaction that sees the ids of every company's unfinished runs, and nothing else (db/0010_runs.sql)."""
    async with pool.connection() as db:
        await db.execute("SET LOCAL ROLE app_dispatch")
        yield db
