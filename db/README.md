# db

Postgres 18 + pgvector. Plain SQL migrations, numbered (`0001_init.sql`, ...).

- Every table has `tenant_id`; row-level security on every table.
- `events` and `usage` partitioned by day.
