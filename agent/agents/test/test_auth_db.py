"""db/0003_auth.sql and 0008_owner.sql: is there one owner, who keeps earlier work, and is login walled off?

    uv run pytest test_auth_db.py

Needs the local database, like test_db_isolation.py. Results are at the bottom of this file.
"""

from __future__ import annotations

import uuid

import psycopg
import pytest
from psycopg import errors
from psycopg.conninfo import make_conninfo
from test_db_isolation import one, session, urls  # noqa: F401  (urls is a fixture)


@pytest.fixture
def db(urls):  # noqa: F811
    """An installation without logins, as auth_user. Rolled back after each test."""
    with psycopg.connect(urls[0]) as c:
        c.execute('DELETE FROM auth."user"')
        c.execute("SET ROLE auth_user")
        yield c
        c.rollback()


def old_login(c, name="Asha", guest=False, used="1 day"):
    """A login from before there was one owner. auth_user cannot make these any more."""
    c.execute("RESET ROLE")
    row = c.execute(
        'INSERT INTO auth."user" (name, email, "emailVerified", "isAnonymous") VALUES (%s, %s, false, %s)'
        ' RETURNING id, "tenantId", "memberId"', (name, f"{uuid.uuid4()}@test.dev", guest or None)).fetchone()
    c.execute('INSERT INTO auth."session" ("expiresAt", token, "updatedAt", "userId")'
              " VALUES (now(), %s, now() - %s::interval, %s)", (str(uuid.uuid4()), used, row[0]))
    c.execute("SET ROLE auth_user")
    return row


def claim(c, name="Asha"):
    owner = one(c, "SELECT auth.claim_owner(%s)", (name,))
    return c.execute('SELECT id, "tenantId", "memberId", email, "isOwner", "isAnonymous" FROM auth."user"'
                     " WHERE id = %s", (owner,)).fetchone()


def as_owner(c, query, args=()):
    c.execute("RESET ROLE")
    rows = c.execute(query, args).fetchall()
    c.execute("SET ROLE auth_user")
    return rows


def test_first_owner_gets_a_workspace(db):
    _, tenant, member, email, is_owner, guest = claim(db)
    assert (email, is_owner, guest) == ("owner@localhost", True, False)
    assert as_owner(db, "SELECT name FROM tenants WHERE id = %s", (tenant,)) == [("Asha's company",)]
    assert as_owner(db, "SELECT name FROM users WHERE tenant_id = %s AND id = %s", (tenant, member)) == [("Asha",)]


def test_there_is_only_ever_one_owner(db):
    assert claim(db)[0] == claim(db, "Ravi")[0]
    assert one(db, 'SELECT count(*) FROM auth."user"') == 1


def test_a_guest_from_before_keeps_their_workspace(db):
    guest = old_login(db, "Guest", guest=True)
    owner = claim(db)
    assert owner[:3] == guest and owner[3:] == ("owner@localhost", True, False)
    assert as_owner(db, "SELECT u.name, t.name FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE t.id = %s",
                    (owner[1],)) == [("Asha", "Asha's company")]


def test_the_login_with_a_company_wins_over_a_newer_one(db):
    working = old_login(db, "Asha", used="30 days")
    db.execute("RESET ROLE")
    db.execute("INSERT INTO vault_files (tenant_id, user_id, name, content) VALUES (%s, %s, 'company-info.md', 'x')",
               working[1:])
    db.execute("SET ROLE auth_user")
    old_login(db, "Guest", guest=True, used="1 minute")
    assert claim(db)[:3] == working


def test_otherwise_the_login_used_last_wins(db):
    last = old_login(db, "Asha", used="1 minute")
    old_login(db, "Ravi", used="2 days")
    assert claim(db)[:3] == last


@pytest.mark.parametrize("query", [
    'INSERT INTO auth."user" (name, email, "emailVerified") VALUES (\'Eve\', \'eve@test.dev\', false)',
    'UPDATE auth."user" SET "isOwner" = true',
    'UPDATE auth."user" SET "tenantId" = gen_random_uuid()',
])
def test_login_role_cannot_make_logins_or_move_them(db, query):
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute(query)


@pytest.mark.parametrize("table", ["tenants", "users", "rooms", "agents", "memories"])
def test_login_role_cannot_read_app_data(db, table):
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute(f"SELECT 1 FROM public.{table}")


@pytest.mark.parametrize("table", ["user", "session", "account", "verification", "jwks"])
def test_app_role_cannot_read_logins(urls, table):  # noqa: F811
    with session(make_conninfo(urls[1])) as c, pytest.raises(errors.InsufficientPrivilege):
        c.execute(f'SELECT 1 FROM auth."{table}"')


# =====================================================================================
# RESULTS (newest last)
# =====================================================================================
#
# 2026-12-23  Windows laptop, Docker, Postgres 18. 17 passed here (73 with test_db_isolation.py) in 4.4 s.
#   Guests keep their workspace on sign-up; auth_user cannot read app tables; app_user cannot read logins.
#
# 2026-12-27  Same laptop, after 0008_owner.sql (one owner, no sign-up). 80 passed with test_db_isolation.py in 7.5 s.
#   The login with a company file becomes the owner; there is never a second one; auth_user cannot make logins.
