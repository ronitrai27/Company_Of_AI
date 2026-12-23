# server

Rust (axum + tokio), only for the parts that are always on and security-critical. One Cargo workspace, one binary per service.

- `gateway`: the front door for the browser. Checks the login token, then reads the database as that user's tenant. Next: one WebSocket per office.
- `policy` (not built yet): every agent tool call passes here. Cedar rules, approvals, secret injection, egress allowlist.
- `sandbox`: lease, pause, resume and kill agent computers (E2B).

Keep this small. Product logic belongs in `agent/` (Python) or `client/` (TypeScript).

## Gateway: how a request gets in

1. The browser logs in through Next.js (Better Auth) and asks `/api/auth/token` for a 10-minute token.
2. It calls the gateway with `Authorization: Bearer <token>`.
3. `auth.rs` checks the signature with Better Auth's public keys and turns the token into a `User`.
4. `db.rs` opens a transaction as that user's tenant, so Postgres hides everyone else's rows.

Start reading at `gateway/src/lib.rs`.

## Commands

Windows has no MSVC linker here, so Rust runs in Docker. Run from the repo root; the database must be up.

Test:

```
docker run --rm -v "${PWD}\server:/work" -v ai-company-cargo:/usr/local/cargo/registry -w /work -e CARGO_TARGET_DIR=/work/target-linux rust:1-bookworm cargo test -p gateway
```

Run on http://localhost:8080 (needs `pnpm dev` running in `client/`):

```
docker compose -f infra/docker-compose.yml up gateway
```

sqlx checks every SQL query against the real tables while compiling. The answers are saved in `.sqlx/`, so a normal build needs no database. After changing a query or a migration, refresh them:

```
docker run --rm -v "${PWD}\server:/work" -v ai-company-cargo:/usr/local/cargo/registry -w /work -e CARGO_TARGET_DIR=/work/target-linux -e SQLX_OFFLINE_DIR=/work/.sqlx -e DATABASE_URL=postgresql://postgres:localdev@host.docker.internal:5434/ai_company rust:1-bookworm sh -c "touch gateway/src/lib.rs && cargo build -p gateway"
```
