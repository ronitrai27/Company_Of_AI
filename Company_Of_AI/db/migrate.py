# /// script
# requires-python = ">=3.12"
# dependencies = ["psycopg[binary]>=3.2", "python-dotenv>=1.2"]
# ///
"""Apply db/NNNN_*.sql in order, each in its own transaction. Safe to run again.

    uv run db/migrate.py

DATABASE_URL     owner connection (direct, not through a pooler)
APP_DATABASE_URL what the app uses; its password is set on the app_user role
AUTH_DATABASE_URL what login (Better Auth) uses; its password is set on the auth_user role
WORKER_DATABASE_URL what the worker (infra/workers) uses; its password is set on the worker_user role
All are read from the environment or the repo's .env.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

DB_DIR = Path(__file__).resolve().parent
LOCK_ID = 7_201_412  # only one migration run at a time


def migration_files(folder: Path = DB_DIR) -> list[Path]:
    return sorted(p for p in folder.glob("*.sql") if re.match(r"\d{4}_", p.name))


def migrate(owner_url: str, app_url: str | None = None, auth_url: str | None = None,
            worker_url: str | None = None, folder: Path = DB_DIR) -> list[str]:
    """Returns the names of the migrations applied by this call."""
    applied: list[str] = []
    with psycopg.connect(owner_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "name text PRIMARY KEY, checksum text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        done: dict[str, str] = dict(conn.execute("SELECT name, checksum FROM schema_migrations").fetchall())
        for path in migration_files(folder):
            text = path.read_text(encoding="utf-8")  # newlines normalised, so git's CRLF does not matter
            checksum = hashlib.sha256(text.encode()).hexdigest()
            if path.name in done:
                if done[path.name] != checksum:
                    raise RuntimeError(f"{path.name} was edited after it was applied. Add a new migration instead.")
                continue
            with conn.transaction():
                conn.execute(text)
                conn.execute("INSERT INTO schema_migrations (name, checksum) VALUES (%s, %s)", (path.name, checksum))
            applied.append(path.name)
        for role, url in (("app_user", app_url), ("auth_user", auth_url), ("worker_user", worker_url)):
            if not url:
                continue
            login = conninfo_to_dict(url)
            if login.get("user") != role or not login.get("password"):
                raise RuntimeError(f"The {role} connection must use the {role} role and include a password")
            conn.execute(sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(role), sql.Literal(login["password"])))
    return applied


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv(DB_DIR.parent / ".env")
    urls = (os.environ.get(f"{name}_DATABASE_URL") for name in ("APP", "AUTH", "WORKER"))
    names = migrate(os.environ["DATABASE_URL"], *urls)
    print("applied: " + ", ".join(names) if names else "already up to date")
