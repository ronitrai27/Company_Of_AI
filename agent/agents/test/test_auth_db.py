"""db/0003_auth.sql: does sign-up make a workspace, do guests keep theirs, and is login walled off?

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
    """The owner connection acting as auth_user, rolled back after each test."""
    with psycopg.connect(urls[0]) as c:
        c.execute("SET ROLE auth_user")
        yield c
        c.rollback()


def sign_up(c, name="Asha", guest=False):
    return c.execute(
        'INSERT INTO auth."user" (name, email, "emailVerified", "isAnonymous") VALUES (%s, %s, false, %s)'
        ' RETURNING id, "tenantId", "memberId"', (name, f"{uuid.uuid4()}@test.dev", guest or None)).fetchone()


def as_owner(c, query, args=()):
    c.execute("RESET ROLE")
    rows = c.execute(query, args).fetchall()
    c.execute("SET ROLE auth_user")
    return rows


def add_room(c, tenant):
    c.execute("RESET ROLE")
    c.execute("INSERT INTO rooms (tenant_id, name) VALUES (%s, 'Sales')", (tenant,))
    c.execute("SET ROLE auth_user")


def test_sign_up_creates_a_workspace(db):
    _, tenant, member = sign_up(db)
    assert as_owner(db, "SELECT name FROM tenants WHERE id = %s", (tenant,)) == [("Asha's company",)]
    assert as_owner(db, "SELECT name FROM users WHERE tenant_id = %s AND id = %s", (tenant, member)) == [("Asha",)]


def test_two_sign_ups_never_share_a_workspace(db):
    assert sign_up(db)[1] != sign_up(db)[1]


def test_browser_cannot_choose_a_workspace(db):
    victim = sign_up(db)[1]
    tenant = one(db, 'INSERT INTO auth."user" (name, email, "emailVerified", "tenantId") VALUES (%s, %s, false, %s)'
                     ' RETURNING "tenantId"', ("Eve", "eve@test.dev", victim))
    assert tenant != victim


def test_login_role_cannot_move_someone_to_another_workspace(db):
    user, victim = sign_up(db)[0], sign_up(db)[1]
    with pytest.raises(errors.InsufficientPrivilege):
        db.execute('UPDATE auth."user" SET "tenantId" = %s WHERE id = %s', (victim, user))


def test_guest_keeps_their_work_after_signing_up(db):
    guest, guest_tenant, guest_member = sign_up(db, "Guest", guest=True)
    add_room(db, guest_tenant)
    account, empty_tenant, _ = sign_up(db)
    for _ in range(2):  # safe to run twice
        db.execute("SELECT auth.keep_guest_workspace(%s, %s)", (guest, account))
    assert db.execute('SELECT "tenantId", "memberId" FROM auth."user" WHERE id = %s', (account,)).fetchone() == (
        guest_tenant, guest_member)
    assert as_owner(db, "SELECT u.name, t.name FROM users u JOIN tenants t ON t.id = u.tenant_id WHERE t.id = %s",
                    (guest_tenant,)) == [("Asha", "Asha's company")]
    assert as_owner(db, "SELECT 1 FROM tenants WHERE id = %s", (empty_tenant,)) == []


def test_existing_account_keeps_its_own_work(db):
    account, tenant, _ = sign_up(db)
    add_room(db, tenant)
    guest = sign_up(db, "Guest", guest=True)[0]
    db.execute("SELECT auth.keep_guest_workspace(%s, %s)", (guest, account))
    assert one(db, 'SELECT "tenantId" FROM auth."user" WHERE id = %s', (account,)) == tenant


def test_only_guests_can_be_taken_over(db):
    victim, account = sign_up(db), sign_up(db)
    db.execute("SELECT auth.keep_guest_workspace(%s, %s)", (victim[0], account[0]))
    assert one(db, 'SELECT "tenantId" FROM auth."user" WHERE id = %s', (account[0],)) == account[1]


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
