# db

Postgres 18 + pgvector. Plain SQL migrations, numbered (`0001_init.sql`, ...).

- Every table has `tenant_id`; row-level security on every table. The `auth` schema is the one exception.
- Work lives in `0009_work.sql`: goals, cards, messages, the ledger, `usage` (money), `web_calls` (every search and page) and `audit_log`. Since `0015_tools_and_audit.sql`, `agent_permissions` holds the tools an agent has in each app.
- Chats and runs live in `0010_runs.sql`: `sessions`, `runs`, `run_steps`. Changes are announced with NOTIFY (`activity` for the side panel, `dispatch` for the worker), ids only.
- The worker connects with `WORKER_DATABASE_URL` (role `worker_user`, `0011_worker_role.sql`). It saves runs, steps and replies, and can't change permissions, settings or budgets, or make a run.
- `app_dispatch` is the only role that sees across tenants: ids of unfinished runs, nothing else.
- Not done yet: `events` and `usage` partitioned by day.

Start the database and apply migrations (needs `DATABASE_URL`, `APP_DATABASE_URL`, `AUTH_DATABASE_URL` and `WORKER_DATABASE_URL`, see `.env.example`):

```
docker compose -f infra/docker-compose.yml up -d --wait
uv run db/migrate.py
```

- `DATABASE_URL` is the owner, for migrations only. The app connects with `APP_DATABASE_URL` (role `app_user`).
- Login connects with `AUTH_DATABASE_URL` (role `auth_user`), which can only open the `auth` schema. A new login gets its tenant and user from a trigger in `0003_auth.sql`.
- Every transaction starts with `SELECT set_config('app.tenant_id', '<uuid>', true)`. Without it, queries return nothing.
- Changing a memory also needs `app.changed_by` set the same way. Optional: `app.change_op`, `app.change_reason`, `app.dream_run_id`.
- Every new table ends with `SELECT app.protect('table');`.
- Applied files are never edited; `migrate.py` refuses if one changed.
