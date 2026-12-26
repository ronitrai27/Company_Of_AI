# CLAUDE.md

Guidance for Claude (and any contributor) working in this repo. Read `docs/SPECS.md` first. Write what you learn, measure or decide in `LEARNING.md`: it is the source of truth for what we build and with what.
For making agents or using sandboxes, always read `docs/langgraph/*.md`, `docs/e2b/*.md` (live docs: https://docs.e2b.dev/llms.txt) and `docs/langcain_persistent_agent.md`.
Sandbox provider is **E2B only** (decided 2026-12-21, see LEARNING.md). No fallback provider for now; `docs/daytona/` is kept only as history.

## Project in one line
A web app where a founder runs a company of AI agents in a live 3D office. Each agent has a name, role, voice, look, memory and its own sandboxed computer; agents work overnight toward deadlines, hand work to each other, ask for approval before anything external, and give a spoken morning standup. Hosted on AWS, designed for 1M users.

## Agent architecture (decided 2026-12-21, details in SPECS §3 and §5.0–5.0c)
- **One agent runtime, roles are configs.** Every agent runs the same LangGraph loop; a role = persona + voice + playbook/skills + Composio toolkits + KPI + approval rules + schedule. Never write per-role agent code.
- **MVP roles: Manager, Researcher, GTM.** Seven more later as configs. The Manager is the front door (orchestrator, always reachable); specialists work in the background. Users may also talk to a specialist directly.
- **Whiteboard** (Postgres `goals`/`cards`) is how agents coordinate: Manager makes cards, agents claim one at a time (lock), update status, hand off through dependencies. Standup = board read aloud.
- **Tools via Composio** (OAuth + MCP + triggers). Do not build our own MCP servers or API clients for SaaS tools. The E2B computer is the fallback for sites with no API.
- **Persistent = Temporal + LangGraph:** one long-lived Temporal workflow per agent (durability, timers, heartbeat, mailbox via Signals/Updates); `interactive` and `background` task queues; LangGraph is the agent loop inside activities.

## Layout (keep it flat)
| Folder | Language | What lives there |
|---|---|---|
| `client/` | TypeScript | Next.js app, 3D office (R3F), 2D team view, agent creator, inspector, mic + VAD |
| `server/` | Rust | One Cargo workspace: `gateway`, `policy`, `sandbox` (thin tenant-aware controller over E2B: lease, pause, resume, kill, reap) |
| `agent/agents/` | Python | One agent runtime: LangGraph loop inside Temporal (one long-lived workflow per agent), role configs, skills; `test/` = sandbox + browser experiments |
| `agent/memory/` | Python | Shared memory code every agent imports: store, search, formation, dreaming, validator, skills (design: `docs/MEMORY.md`) |
| `agent/voice/` | Python | VAD-side server pieces, STT, name invocation, TTS (Sarvam bulbul:v4-flash) |
| `shared/` | JSON Schema | Event and message contracts, generated into each language |
| `db/` | SQL | Numbered migrations + RLS |
| `infra/` | Terraform, Docker, Blender Python | Local compose, AWS, k6 load tests; `infra/blender/` builds and bakes the 3D office into `client/public/models/office.glb` |
| `infra/workers/` | Python | Temporal workers for scheduled jobs: reflect, standup, usage |
| `infra/e2b/` | Python | E2B template for agent computers (`template.py`: desktop + Playwright + Chromium, 2 vCPU / 2 GiB) and the browser scripts baked into it |
| `docs/` | Markdown | SPECS.md, ADRs, benchmark results |
| `.github/` | YAML | CI for pull requests. `compose.yaml` at the root runs the whole app with `docker compose up` |
| `LEARNING.md` | Markdown | Learning log: what failed, what we measured, why we chose it |

Do not add new top-level folders or deep nesting without updating this table and SPECS.md. Prefer one more file over one more folder.

## Rules that must not be broken
1. **Tenant isolation:** every table has `tenant_id` with RLS (only exception: the `auth` schema, which holds logins and can be opened only by the `auth_user` role); every NATS/Valkey key and subject includes the tenant; every message type carries `tenant_id`.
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
- **Rust must be small, maintainable and easy for a new developer.** Only code that is needed now. One clear job per file, with a comment at the top saying what it does. Plain names, short functions, simple types; no clever generics, macros or lifetimes when a plain struct or function works. If a new developer cannot follow a file in a few minutes, simplify it.
- Python for anything that changes weekly or needs the AI ecosystem.
- TypeScript for UI, and for login (Better Auth in Next.js). Rust only checks the login token.

## Conventions
- Rust: axum + tokio, sqlx (compile-checked SQL), `tracing` for logs, `thiserror` for errors, no `unwrap()` outside tests.
- Python: 3.12+, `uv` for deps, Pydantic models for every boundary, `ruff` + `mypy`.
- TS: strict mode, Zustand for client state, zod for parsing server events.
- UI colours (light pages): borders and dividers are always `border-neutral-300`, never lighter. The lightest text, icon or placeholder is `text-neutral-600`. The sidebar drawings (`shell/icons.tsx`) are the exception: soft grey lines, never dark.
- SQL: plain numbered migrations in `db/`, never edit an applied migration.
- Commit messages: imperative, scoped (`gateway: add ws replay`).
- Temporal: workflow code is deterministic (no I/O, no `datetime.now()`, no random); all I/O lives in activities. Long-lived agent workflows use Continue-As-New.
- Secrets only in `.env` (gitignored) locally and Secrets Manager on AWS. Never paste keys into chat, code or docs.

## Learning log
`docs/LEARNING.md` is ROX's log. **Never write to it without asking first.** Only propose an entry when we discovered something, built something, or ROX asks for one. Then show the draft in chat and write it only after ROX says yes.

**Every draft must teach engineering.** ROX reads these to learn and to answer interview questions. Test before showing it: could ROX explain the design to a senior engineer from this entry alone, and survive the follow-up questions? If not, rewrite it. A decision, experiment or architecture entry must have:
1. **The problem:** what makes it hard, not "we built X".
2. **The architecture:** a small diagram or the data flow from end to end.
3. **The engineering decisions:** for each one, what we do, why, the simpler option we rejected, and what it costs us. Name the real practice (idempotency, event sourcing, hybrid search, backpressure) and explain it in plain words.
4. **Evidence:** numbers with their setup, then what they prove and what they do not. Say so if a simpler option did as well or better.
5. **What broke:** the root cause and the general lesson, not only the fix.
6. **What it still lacks:** real gaps in the current code, why each matters, and the next step. Never skip or soften this.
7. **Likely interview questions** with short, honest answers, then the interview line.

Small entries (one measurement, one bug) can be short, but still need the why, the trade-off and the limits. Not allowed: lists of files or things we did, numbers without meaning, praise, filler. Check every claim against the code or the results before showing the draft. Keep the English simple; the content must be technical.

Benchmark and test results go at the bottom of the test file that produced them (in `agent/voice/tests/` etc.), not in LEARNING.md.

## Commands
Fill this in as each part is scaffolded.
- Whole app (database, migrations, web): `docker compose up`. CI (`.github/workflows/ci.yml`) runs it plus lint, build and tests.
- Local database (Postgres 18 + pgvector, port 5434): `docker compose -f infra/docker-compose.yml up -d --wait`, stop with `... stop` (data stays).
- Apply migrations: `uv run db/migrate.py` (needs `DATABASE_URL`, `APP_DATABASE_URL` and `AUTH_DATABASE_URL`, see `.env.example`).
- Database isolation tests: `cd agent/agents/test; uv run pytest test_db_isolation.py`. A new table must call `app.protect()` and be added to `TABLES` there.
- Login tests (database side): `cd agent/agents/test; uv run pytest test_auth_db.py`.
- Memory tests (free, no LLM): `cd agent/agents/test; uv run pytest test_memory.py`. Watch an agent learn with a real model: `uv run memory_demo.py` (about 40 Groq calls, `--quick` about 20). How to use the memory: `agent/memory/README.md`.
- Sandbox controller tests (Windows has no MSVC linker here, so build in Docker):
  `docker run --rm -v "${PWD}\server:/work" -v ai-company-cargo:/usr/local/cargo/registry -w /work -e CARGO_TARGET_DIR=/work/target-linux rust:1-bookworm cargo test -p sandbox`
  (add `--env-file .env` and `-- --ignored live_` for the real-E2B test).
- Gateway: how to run, test and change its SQL is in `server/README.md`.
- Landing page pictures (hill, clouds, flowers): `blender -b --factory-startup --python infra/blender/build_landing_scene.py -- meadow` (other layers and `--preview` are in the file's top comment).
- Rebuild the E2B template: `cd agent/agents/test; uv run python ../../../infra/e2b/template.py`

