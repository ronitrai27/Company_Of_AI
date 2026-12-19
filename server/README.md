# server

Rust (axum + tokio) — the hot path only. One Cargo workspace, one binary per service.

- `gateway`: auth (JWT), REST, WebSockets to the office, rate limits, fan-out from NATS.
- `policy`: every agent tool call passes here. Cedar rules, approvals, secret injection, egress allowlist.
- `sandbox` (later): lease, pause, snapshot and destroy agent computers.

Keep this surface small. Product logic belongs in `agents/` (Python) or `client/` (TS).
