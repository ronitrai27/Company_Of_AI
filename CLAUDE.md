# CLAUDE.md

Guidance for Claude (and any contributor) working in this repo. Read `docs/SPECS.md` first. Write what you learn, measure or decide in `LEARNING.md`: it is the source of truth for what we build and with what.
for making agent or using sandbox - always read docs/langgraph/*.md and docs/daytona/*.md

## Project in one line
A web app where a founder runs a company of AI agents in a live 3D office. Each agent has a name, role, voice, look, memory and its own sandboxed computer; agents work overnight toward deadlines, hand work to each other, ask for approval before anything external, and give a spoken morning standup. Hosted on AWS, designed for 1M users.

## Layout (keep it flat)
| Folder | Language | What lives there |
|---|---|---|
| `client/` | TypeScript | Next.js app, 3D office (R3F), 2D team view, agent creator, inspector, mic + VAD |
| `server/` | Rust | One Cargo workspace: `gateway`, `policy`, later `sandbox` |
| `agent/agents/` | Python | Agent brains as Temporal workflows (one long-lived workflow per agent), Pydantic AI |
| `agent/voice/` | Python | VAD-side server pieces, STT, name invocation, TTS (Sarvam bulbul:v4-flash) |
| `shared/` | JSON Schema | Event and message contracts, generated into each language |
| `db/` | SQL | Numbered migrations + RLS |
| `infra/` | Terraform, Docker, Blender Python | Local compose, AWS, k6 load tests; `infra/blender/` builds and bakes the 3D office into `client/public/models/office.glb` |
| `infra/workers/` | Python | Temporal workers for scheduled jobs: reflect, standup, usage |
| `docs/` | Markdown | SPECS.md, ADRs, benchmark results |
| `LEARNING.md` | Markdown | Learning log: what failed, what we measured, why we chose it |

Do not add new top-level folders or deep nesting without updating this table and SPECS.md. Prefer one more file over one more folder.

## Rules that must not be broken
1. **Tenant isolation:** every table has `tenant_id` with RLS; every NATS/Valkey key and subject includes the tenant; every message type carries `tenant_id`.
2. **No secrets in sandboxes or prompts.** Only `server/policy` unwraps tokens and injects them on the way out.
3. **Every agent tool call goes through `server/policy`.** No direct calls from `agent/` to Gmail, the web or a sandbox.
4. **External or irreversible actions need an approval** (send, submit, post, merge, spend, delete). Approvals store a payload hash.
5. **Every side effect has an idempotency key.** Temporal replays workflow code, and activities can retry.
6. **Budgets are enforced before a step runs**, not reported after.
7. **Contracts first:** change `shared/` schemas, regenerate types, then change code.
8. **3D stays inside the budget in docs/SPECS.md §7** (triangles, MB, draw calls, `frameloop="demand"`, baked lighting). Check before adding any model.
9. **Numbers are measured or labelled as estimates.** Never write a performance or scale number into README/resume text unless it comes from a result in `docs/`.

## Language boundaries
- Rust only for the hot, always-on, security-critical path (gateway, policy, sandbox controller). Keep it small.
- Python for anything that changes weekly or needs the AI ecosystem.
- TypeScript for UI.

## Conventions
- Rust: axum + tokio, sqlx (compile-checked SQL), `tracing` for logs, `thiserror` for errors, no `unwrap()` outside tests.
- Python: 3.12+, `uv` for deps, Pydantic models for every boundary, `ruff` + `mypy`.
- TS: strict mode, Zustand for client state, zod for parsing server events.
- SQL: plain numbered migrations in `db/`, never edit an applied migration.
- Commit messages: imperative, scoped (`gateway: add ws replay`).
- Temporal: workflow code is deterministic (no I/O, no `datetime.now()`, no random); all I/O lives in activities. Long-lived agent workflows use Continue-As-New.
- Secrets only in `.env` (gitignored) locally and Secrets Manager on AWS. Never paste keys into chat, code or docs.

## Learning log
`docs/LEARNING.md` is ROX's log. **Never write to it without asking first.** Only propose an entry when we discovered something, built something, or ROX asks for one. Then show the draft in chat and write it only after ROX says yes.

Benchmark and test results go at the bottom of the test file that produced them (in `agent/voice/tests/` etc.), not in LEARNING.md.

## Commands
Not set up yet. Fill this in as each part is scaffolded (local stack: `docker compose -f infra/docker-compose.yml up`).

