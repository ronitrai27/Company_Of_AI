# CLAUDE.md

Guidance for Claude (and any contributor) working in this repo. Read `docs/SPECS.md` first. Write what you learn, measure or decide in `LEARNING.md`: it is the source of truth for what we build and with what.
For making agents or using sandboxes, always read `docs/langgraph/*.md`, `docs/e2b/*.md` (live docs: https://docs.e2b.dev/llms.txt) and `docs/langcain_persistent_agent.md`.
Sandbox provider is **E2B only** (decided 2026-12-21, see LEARNING.md). No fallback provider for now; `docs/daytona/` is kept only as history.

## Project in one line
A web app where a founder runs a company of AI agents in a live 3D office. Each agent has a name, role, voice, look, memory and its own sandboxed computer; agents work overnight toward deadlines, hand work to each other, ask for approval before anything external, and give a spoken morning standup. Hosted on AWS, designed for 1M users.

## This repo is the product only, no website (decided 2026-12-27)
- **Here:** what someone needs to host Aikya themselves: login (`/auth`), the office (`/home`), settings, the agents, the server and the database. `/` only sends people to `/home`. All of it is open source.
- **Not here:** the marketing website. It is in its own **private** repo, `aikya-website` (on ROX's computer: `R:\aikya-website`), hosted on AWS Amplify. ROX hosts only that website; users host the product.
- `docs/` here is gitignored and is the copy we write in. `aikya-website/docs/` is its private backup: copy it over (`robocopy docs R:\aikya-website\docs /E`) when ROX asks to push docs.
- Never add landing pages, marketing pictures, pricing, waitlists or analytics to this repo. If ROX asks for a change to "the website", "the landing page" or "web", it belongs in `aikya-website`.
- Never mention what is inside the private repo in public docs, beyond that it exists.

## Agent architecture (decided 2026-12-21, details in SPECS §3 and §5.0–5.0c)
- **One runtime, one folder per agent** (changed 2026-12-30, before: roles are only configs). The worker, the steps, the brain and the tools are the same for all and live in `agent/agents/shared/` and `infra/workers/`. What only one agent does is in its own folder.
- **MVP roles: Manager, Researcher, GTM.** Seven more later as configs. The Manager is the front door (orchestrator, always reachable); specialists work in the background. Users may also talk to a specialist directly.
- **Whiteboard** (Postgres `goals`/`cards`) is how agents coordinate: Manager makes cards, agents claim one at a time (lock), update status, hand off through dependencies. Standup = board read aloud.
- **Tools via Composio** (OAuth + MCP + triggers). Do not build our own MCP servers or API clients for SaaS tools. The E2B computer is the fallback for sites with no API.
- **Persistent = Temporal + LangGraph:** one long-lived Temporal workflow per agent (durability, timers, heartbeat, mailbox via Signals/Updates); `interactive` and `background` task queues; LangGraph is the agent loop inside activities.

## Layout (keep it flat)
| Folder | Language | What lives there |
|---|---|---|
| `client/` | TypeScript | Next.js app, 3D office (R3F), 2D team view, agent creator, inspector, mic + VAD |
| `server/` | Rust | One Cargo workspace: `gateway`, `policy`, `sandbox` (thin tenant-aware controller over E2B: lease, pause, resume, kill, reap) |
| `agent/agents/` | Python | One folder per agent (`manager/`, `researcher/`; later `gtm/`, `sre/` and so on) and `shared/` for everything they have in common: brain, tools, loop. An agent's folder never imports from another agent's. `test/` = experiments, not in git. Start with its `README.md` |
| `agent/memory/` | Python | Shared memory code every agent imports: store, search, formation, dreaming, validator, skills (design: `docs/MEMORY.md`) |
| `agent/voice/` | Python | The voice server: a call with an agent (LiveKit, Silero VAD, Sarvam STT and TTS; the agent's own model talks). Real work becomes a normal run. The browser listens for the names (`client/src/modules/voice/`). Start with its `README.md` |
| `shared/` | JSON Schema | Event and message contracts, generated into each language |
| `db/` | SQL | Numbered migrations + RLS |
| `infra/` | Terraform, Docker, Blender Python | Local compose, AWS, k6 load tests; `infra/blender/` builds and bakes the 3D office into `client/public/models/office.glb` |
| `infra/workers/` | Python | The Temporal worker that runs every agent, one workflow per run. Later also scheduled jobs: reflect, standup, usage |
| `infra/e2b/` | Python | E2B template for agent computers (`template.py`: desktop + Playwright + Chromium, 2 vCPU / 2 GiB) and the browser scripts baked into it |
| `docs/` | Markdown | SPECS.md, ADRs, benchmark results |
| `.github/` | YAML | CI for pull requests. `compose.yaml` at the root runs the whole app with `docker compose up` |
| `Controle_plane.md`, `Execution_plane.md`, `Learnings_plane.md` | Markdown | Public answers about our harness, one file per plane. A new or changed policy also goes into `Controle_plane.md`: files, what it does, the reason, before and after for the agent |
| `SETUP.md` | Markdown | Public guide: what `docker compose up` starts, the keys, everyday commands. Update it when a service, port or key changes |
| `Voice_pipeline.md` | Markdown | Public page about the voice calls: how one sentence travels, why it is fast, what is missing. Update it when the pipeline changes |
| `LEARNING.md` | Markdown | Learning log: what failed, what we measured, why we chose it |

Do not add new top-level folders or deep nesting without updating this table and SPECS.md. Prefer one more file over one more folder.

## Do only what is asked
- Do exactly what ROX asked, nothing extra. No added text, labels, features, files or behaviour that ROX did not ask for. If something extra seems useful, say it in one line and wait for a yes.
- Text in the app says only what a thing does. Never who it is for or how we built it ("for the Researcher").
- In a README, call an agent only by its role (Manager, Researcher, GTM, Customer success and so on), never by its name: names can change. This counts for the text, the alt text and the pictures the README shows.

## Rules that must not be broken
1. **Tenant isolation:** every table has `tenant_id` with RLS (only exception: the `auth` schema, which holds logins and can be opened only by the `auth_user` role); every NATS/Valkey key and subject includes the tenant; every message type carries `tenant_id`.
2. **No secrets in sandboxes or prompts.** Only `server/policy` unwraps tokens and injects them on the way out.
3. **Every agent tool call goes through `server/policy`.** No direct calls from `agent/` to Gmail, the web or a sandbox.
4. **External or irreversible actions need an approval** (send, submit, post, merge, spend, delete), unless the founder set that kind of action to Allow in Settings (decided 2026-12-30). Everything starts on Ask me. On Allow nobody is asked, and the audit log still shows it. Approvals store a payload hash. How: `Controle_plane.md` rule 16. Only the web app can accept, never the worker.
5. **Every side effect has an idempotency key.** Temporal replays workflow code, and activities can retry.
6. **Budgets are enforced before a step runs**, not reported after.
7. **Contracts first:** change `shared/` schemas, regenerate types, then change code.
8. **3D stays inside the budget in docs/SPECS.md §7** (triangles, MB, draw calls, `frameloop="demand"`, baked lighting). Check before adding any model.
9. **Numbers are measured or labelled as estimates.** Never write a performance or scale number into README/resume text unless it comes from a result in `docs/`.

## Language boundaries
- Use Rust for the security-critical path, for hot paths, and wherever speed matters and Rust gives us a real edge (gateway, policy, sandbox controller today). Keep it small.
- **Rust must be small, maintainable and easy for a new developer.** Only code that is needed now. One clear job per file, with a comment at the top saying what it does. Plain names, short functions, simple types; no clever generics, macros or lifetimes when a plain struct or function works. If a new developer cannot follow a file in a few minutes, simplify it.
- Python for anything that changes weekly or needs the AI ecosystem.
- TypeScript for UI, and for login (Better Auth in Next.js). Rust only checks the login token.

## Conventions
- Rust: axum + tokio, sqlx (compile-checked SQL), `tracing` for logs, `thiserror` for errors, no `unwrap()` outside tests.
- Python: 3.12+, `uv` for deps, Pydantic models for every boundary, `ruff` + `mypy`.
- TS: strict mode, Zustand for client state, zod for parsing server events.
- UI colours (light pages): borders and dividers are always `border-neutral-300`, never lighter. The lightest text, icon or placeholder is `text-neutral-600`. The sidebar drawings (`shell/icons.tsx`) are the exception: dark grey outline (`#475569`), lighter grey lines inside.
- Pictures in the app are small WebP files (logos of apps: SVG), shown with `shell/Picture.tsx`, which has the spinner. Nothing resizes them on the way.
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
- Everything but the web app (database, migrations, Temporal, policy server, worker with the agents, voice server), restarting a service when its code is saved: `docker compose watch policy worker voice`, then `cd client; pnpm dev` in a second terminal. In the background without the restarts: `docker compose up -d --build policy worker voice`. A new migration: `docker compose up migrate`. Look: `docker compose logs -f worker`.
- Whole app (all that and the web app): `docker compose up`. CI (`.github/workflows/ci.yml`) runs it plus lint, build and tests.
- Local database (Postgres 18 + pgvector, port 5434): `docker compose -f infra/docker-compose.yml up -d --wait`, stop with `... stop` (data stays).
- Login: one owner per installation, no sign-up (`client/src/modules/auth/owner.ts`). On localhost the password is optional; on any other address it needs https and the one-time link from the logs. On a server: `compose.server.yaml`, see README.
- Apply migrations: `uv run db/migrate.py` (needs `DATABASE_URL`, `APP_DATABASE_URL`, `AUTH_DATABASE_URL` and `WORKER_DATABASE_URL`, see `.env.example`).
- A new table must call `app.protect()`.
- Memory: how to use it is in `agent/memory/README.md`. Watch an agent learn with a real model: `cd agent/agents/test; uv run memory_demo.py` (about 40 Groq calls, `--quick` about 20).
- Sandbox controller tests (Windows has no MSVC linker here, so build in Docker):
  `docker run --rm -v "${PWD}\server:/work" -v ai-company-cargo:/usr/local/cargo/registry -w /work -e CARGO_TARGET_DIR=/work/target-linux rust:1-bookworm cargo test -p sandbox`
  (add `--env-file .env` and `-- --ignored live_` for the real-E2B test).
- Gateway: how to run, test and change its SQL is in `server/README.md`.
- Policy server (holds the search and app keys, every tool call goes through it): how to run and test is in `server/README.md`.
- Agent runs (Temporal and the worker): `docker compose -f infra/docker-compose.yml up -d --wait` also starts Temporal (its page: http://localhost:8233). How it works: `infra/workers/README.md`. Three real agents against the policies (under a cent, ask first): `policy_agents.py`, how to run it is at its top. The side panel is `client/src/modules/activity/`, its contract `shared/activity.schema.json`.
- **No tests in git** (decided 2026-12-31): `test/`, `tests/`, `test_*.py`, `*.test.ts` and `server/policy/examples/` are in `.gitignore` and stay on ROX's computer. Don't add test or practice files unless ROX asks. Public docs never point to them. Only the small tests inside the Rust files run in CI. The policy server for the harness: `docker run --rm -v "${PWD}:/repo" -v ai-company-cargo:/usr/local/cargo/registry -v aikya-policy-target:/target -w /repo/server -e CARGO_TARGET_DIR=/target -e SQLX_OFFLINE=true rust:1-bookworm cargo build -p policy --example fake_internet`.
- Voice calls: `agent/voice/README.md`, contract `shared/call.schema.json`. `agent/voice/tests/call_live.py` makes one real call with a recorded voice, `chrome_live.py` the same from a real Chrome (about 2 rupees each, ask first).
- Live words: how a token gets from the model to the screen is in `infra/workers/README.md` ("Every word at once").
- Agent tools: who has which is in `shared/tools.json`, how they work in `agent/agents/shared/tools/README.md`. `agent/agents/test/search_live.py` costs money, ask first.
- The Manager: `agent/agents/README.md`. Ask it something from the terminal: `cd infra/workers; uv run ask.py "..."` (real model). Whiteboard: `client/src/modules/board/`, the walk is `client/src/modules/office/boardWalk.ts`.
- The Researcher: `agent/agents/README.md`, plan and phases in `docs/Researcher_plan.md`. Contract `shared/research.schema.json`, tables `db/0022_research.sql`, `db/0023_research_pages.sql`, `db/0025_research_verdicts.sql` and `db/0026_research_deep.sql`.
- The Manager's harness: `agent/agents/test/agent_harness/`. Build the policy server first (the command above). `queries.py` asks the real Manager through the real worker (about half a cent, ask first; `queries.py free` uses a scripted model), `routing.py` and `checking.py` test the decisions, `apps_live.py` calls all 42 Gmail and Notion tools (free). `cards.py` and `hands.py` do the work of a card: in tests only, no agent uses them yet. Never run two that use Notion at the same time: they see each other's boards.
- Release: `git tag -a v0.2.0 --cleanup=verbatim` with what is new (Markdown), then `git push origin v0.2.0`. `.github/workflows/release.yml` publishes the images that `compose.images.yaml` runs and the GitHub release.
- Rebuild the E2B template: `uv run --no-project --with e2b --with python-dotenv infra/e2b/template.py`

