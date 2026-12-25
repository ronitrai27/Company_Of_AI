# SPECS — AI Company of Agents

Last updated: 2026-12-21 (one runtime + role configs, whiteboard, Composio tools, LangGraph + Temporal, persistent Manager plan). This is the source of truth for what we build and with what. Change this file before changing direction in code.

## 1. What the product is

A web app where a founder runs a **company of AI agents** inside a live 3D office.

- Each agent is a teammate with a **name, role, voice, look, memory, and its own computer** (browser, terminal, files in a sandbox).
- You give goals with deadlines ("Arzio, 50 qualified leads by Friday 9 AM"). The agent plans back from the deadline, works overnight, hands work to teammates, and warns you early if it will be late.
- Anything external or irreversible (send email, submit a form, post, spend, delete) waits for your **Approve** tap.
- In the morning, a **spoken standup** plays: each agent reports in its own voice, and drafts/PDFs are waiting.
- You talk to the office by voice. **The Manager is the front door**: give it a goal and it runs the team. **Saying another agent's name** talks to that specialist directly about its own area.
- Goals live on a shared **whiteboard** (on the office wall). Agents pick cards from it, work, and update it; the morning standup is the board read aloud.

What makes it different from single-agent products (Duet, Dots, Grok Bot, Muse) and from prompt-to-workflow tools (Claude/ChatGPT + Composio blueprints): **ownership over time**. Any single task can be done by those tools; here each agent owns a standing goal and a number, works on it every night without being prompted, remembers what it tried, hands off to teammates, and reports. Composio blueprints are our raw material, not our competition: the product is the management layer (goals, deadlines, hand-offs, approvals, budgets, accountability, standup).

## WHAT MUST 
1. Hours saved of user every week.
2. things automated and saves user time to ask for
3. users feels more productive, fast and in control always

## 2. MVP scope (solo, ~12 weeks)

In:
1. One office room with **Manager, Researcher and GTM** (the other roles show as "coming soon").
2. Agent creator: name, role/responsibility, voice (male/female, preset voices, preview), appearance (modular parts + colours).
3. Goals with deadlines on the whiteboard (§5.0b): Manager turns them into cards with owners, dependencies, checkpoints, early-late warning, budget per agent.
4. Tools through Composio (managed OAuth + MCP). Each agent's computer (E2B sandbox, browser + terminal, live screen in the inspector) is the fallback for sites with no API.
5. Hand-offs between agents with loop guards.
6. Approvals ("Needs you" bubble + web push), hash-chained audit log.
7. Voice: VAD, push-to-talk and name invocation, per-agent TTS, pre-rendered morning standup.
8. Memory (§5.6): episodes, versioned memories (facts, preferences, lessons) and learned skills; scopes agent / team / tenant / user; background formation and nightly dreaming.
9. 2D team view fallback.

Out (until evidence says otherwise): multiple rooms per tenant, Kubernetes, own Firecracker fleet, ClickHouse, knowledge graph, custom voice cloning, mobile native app.

Must not be skipped even in MVP: tenant isolation, per-agent budgets, approvals before anything external, durable execution.

## 3. Architecture

```
 Browser (client/)  ── HTTPS / WebSocket ──►  server/gateway (Rust)
   3D office, VAD,                               │ auth, rate limits, live stream
   inspector                                     ▼
                                   Temporal Cloud (durable workflows, timers, signals)
                                     │                         │
                         agent/agents (Python brains)  infra/workers (reflect, standup, usage)
                                     │ every tool call
                                     ▼
                          server/policy (Rust, Cedar)  ──► sandboxes (E2B) / Gmail / GitHub / web
                                     
 voice/ (Python): STT, name routing, TTS      shared/: event + message contracts
 Data: Postgres+pgvector · Valkey · NATS JetStream · S3
```

- **Brain vs hands:** the agent loop (Python) never runs inside the sandbox. The sandbox is only the computer.
- **One agent runtime, roles are configs:** every agent runs the same LangGraph loop (tools, limits, approvals, memory). A role is a config file (§5.0); adding a role is writing a config, not code.
- **Orchestrator + workers:** the Manager talks to the user and never waits on long work; Researcher and GTM work cards in the background. This keeps the Manager always reachable.
- **Two Temporal task queues:** `interactive` (user chat, approvals) and `background` (heartbeats, scheduled and long jobs), each with its own workers, so a user message never waits behind background work. Steering uses Temporal Signals/Updates into the agent's mailbox (§5.4).
- **Agent = actor:** one long-lived Temporal workflow per `agent_id` (entity workflow). Signals are its mailbox, Updates are approvals, durable timers are deadlines and check-ins, Continue-As-New keeps history small. Sleeps free between steps.
- **Streaming is decoupled from execution:** close the tab, the agent keeps working; reconnect from the phone and replay missed events from NATS.

### Services

| Folder | Language | Job |
|---|---|---|
| `client/` | TypeScript | Office UI (3D + 2D), agent creator, inspector, mic + VAD |
| `server/` | Rust | `gateway` (auth, WS, rate limits), `policy` (Cedar, approvals, secrets, egress), `sandbox` (tenant-aware controller over E2B) |
| `agent/agents/` | Python | One agent runtime: LangGraph agent loop run by Temporal workflows + activities; role configs, skills, Composio tools |
| `agent/memory/` | Python | Shared memory code every agent imports: store, search, formation, dreaming, validator, skills (§5.6) |
| `infra/workers/` | Python | Temporal workers for background and scheduled jobs: memory formation, reflect (dreaming), standup render, usage rollup |
| `agent/voice/` | Python | STT, name invocation, TTS, standup audio |
| `shared/` | JSON Schema | Contracts → generated Rust / Python / TS types |
| `db/` | SQL | Migrations, RLS policies |
| `infra/` | Terraform, Docker | Local compose, AWS, load tests |
| `docs/` | Markdown | ADRs, benchmark results |
| `.github/` | YAML | CI for pull requests (`compose.yaml` at the root runs the whole app) |

## 4. Tech stack (MVP → scale), on AWS

| Layer | MVP | Scale step |
|---|---|---|
| Web app | Next.js App Router, TS, Tailwind, Zustand; hosted on **Vercel** (UI only: no agents, no WebSockets, no long jobs there) | Same; everything else runs on AWS |
| 3D office | React Three Fiber + drei, orthographic isometric camera, glTF (see §7) | Baked lighting, LOD, OffscreenCanvas |
| Gateway | Rust: axum, tokio, tower, tower-governor | More ECS tasks behind ALB |
| Policy | Rust + cedar-policy | Same |
| Rust crates | sqlx, fred, async-nats, serde, tracing + opentelemetry, jsonwebtoken, reqwest | Same |
| Agent runtime | Python, **LangGraph** (`create_agent` + middleware: call limits, approvals via `interrupt()`, summarization) for the agent loop; Composio MCP tools. Pydantic models at boundaries | More workers (autoscale on queue depth) |
| Durable execution | **Temporal Cloud** (managed); Python workers on ECS Fargate | Same, more namespaces/workers |
| Live events | Valkey streams behind an `EventBus` trait | NATS JetStream cluster on ECS/EC2 |
| Database | Postgres 18 + pgvector: local Docker for dev and tests, Neon for the hosted demo, Amazon RDS + RDS Proxy once the backend runs on AWS | Aurora Postgres + read replicas, then shard by tenant |
| Cache / presence / budgets | Amazon ElastiCache for Valkey | Valkey cluster mode |
| Files | Amazon S3 (+ CloudFront for downloads) | Same |
| Compute | ECS Fargate, one service per folder | EKS + KEDA only if > ~6 services or need queue autoscaling |
| Agent computers | **E2B only** (no fallback provider for now), custom template `ai-company-agent-desktop` (2 vCPU / 2 GiB, Playwright + Chromium baked in), managed by `server/sandbox`; paused when idle | Bigger E2B plan; own fleet only if numbers say so |
| Browser in sandbox | Playwright over CDP, noVNC stream | Browserbase for specific sites |
| Models | Claude Sonnet 5.5 (planning, hard steps), Claude Haiku 5.5 (routine, summaries, memory, spoken replies) | LLM gateway with fallbacks; Amazon Bedrock as second route |
| Voice transport | LiveKit open source, self-hosted (WebRTC, no LiveKit Cloud account). Decided 2026-12-23, see `docs/Voice_Pipeline.md` | Same, more nodes |
| VAD | Silero VAD (ONNX) on the server, on the LiveKit mic audio | Same |
| Speech-to-text | Sarvam (Saarika/streaming) vs faster-whisper, decided by the Phase 1 voice spike | Winner of the spike; browser Web Speech API only as a no-cost fallback |
| Text-to-speech | **Sarvam `bulbul:v4-flash`, streamed** (₹2 / 1k chars, ~0.4 s first audio); `bulbul:v3` only for Malayalam/Odia. Kokoro tested and dropped for now (too slow on CPU) | Cartesia/ElevenLabs for non-Indian languages or premium voices |
| Auth | **Better Auth** in Next.js: Google, email + password, guests. The Rust gateway only checks its 10-minute token (decided 2026-12-23) | Amazon Cognito or WorkOS if SSO for teams |
| Connectors | **Composio** (managed OAuth + MCP + triggers) for every tool: Gmail, Calendar, Slack, Notion, GitHub, CRM (HubSpot), Apollo, SEO tools; later Meta Ads, Ashby. We do not build our own MCP servers or API clients for these | Own MCP gateway |
| Secrets | AWS KMS envelope encryption, per-tenant data key; Secrets Manager for service secrets | Same |
| Observability | OpenTelemetry → CloudWatch / Grafana, Langfuse (LLM traces), Sentry | Self-hosted Grafana stack |
| IaC / CI | Terraform, GitHub Actions, Docker | Same |
| Billing | Stripe usage credits | Same |

Why Temporal Cloud: managed, so the usual objection (running 4 services + a DB) disappears; most proven durable engine, widely known in interviews; schedules for nightly jobs built in. One engine for both agents and workers, never two. Open question: the Rust gateway has no stable official Temporal client, so it starts workflows/sends signals through a thin Python API in `agent/` (revisit later).

Why Rust (honest version): LLM latency is seconds, so Rust does not make agents faster. It is used where it actually wins: many long-lived sockets with small memory and no GC pauses, and the security-critical policy proxy in front of every tool call. We prove it with a measured Node vs Rust gateway benchmark (results in `docs/`).

## 5. Key features in detail

### 5.0 Roles
Ten role templates. **MVP ships the first three**; the rest show as "coming soon" and are added later as configs.
1. **Manager** (MVP): the front door. Turns goals into whiteboard cards, assigns and sequences them, checks the board on a heartbeat, unblocks or reassigns, warns early when a goal will be late, batches approvals for the founder, runs the morning standup, suggests new roles. Tools: whiteboard, calendar, messages to teammates; rarely needs a sandbox.
2. **Researcher** (MVP): finds and verifies information (markets, companies, people, competitors, SEO keyword gaps and content plans), writes sourced briefs. Read-only, so no approvals needed.
3. **GTM** (MVP): lead lists, enrichment (Apollo), CRM updates, outreach drafts and follow-ups. Every send and CRM delete is an approval.
4. RevOps (incl. finance), 5. Product manager, 6. CTO, 7. Customer success engineer, 8. Legal advocate, 9. Performance marketing manager (campaigns, ads, social funnel), 10. HR (recruiting via Ashby, job posts): later.

Agents are specialists ("motions": one job done across many accounts), not separate systems. A role config holds:

| Field | Example (GTM) |
|---|---|
| Persona + voice | "Arjun, direct, numbers-first", voice id |
| Playbook / skills (loaded only when a task needs them) | how to qualify a lead, outreach rules, follow-up timing |
| Composio toolkits enabled | HubSpot, Gmail, Apollo (+ browser for sites without API) |
| Standing goal + KPI | keep 50 qualified leads in pipeline, 10 personalised drafts a night |
| Approval rules | any send or CRM delete |
| Schedule | heartbeat, nightly run, standup slot |

Each agent has its own memory, KPI, card queue and budget, and its own long-lived workflow, so it can work all night on its own.

### 5.0b Whiteboard (shared task board)
The core of the product and of the UI (a real board on the office wall). Blackboard pattern: agents coordinate through the board instead of messaging each other constantly.
1. The founder adds goals (voice or text), each with a measurable target and deadline.
2. The Manager splits a goal into cards: owner, deadline, "done when", dependencies.
3. Agents pull their next ready card, **claim it (one owner; a lock so two agents never do the same card)**, work, and set status: in progress → blocked / needs approval / done, with notes and outputs attached.
4. A card waits until the cards it depends on are done: hand-offs happen through the board.
5. The Manager checks the board on its heartbeat: unblocks, reassigns, warns. Hop and re-plan limits stop loops.
6. The morning standup is the board read aloud: what moved, what is blocked, what needs approval.
Postgres is the source of truth (`goals`, `cards`); agents and the UI read the same rows; changes stream to the office as events.

### 5.0c Persistent agents: requirements → how we build them
From `docs/langcain_persistent_agent.md` (LangChain, "Building persistent agents"):

| Requirement | How |
|---|---|
| Goal-oriented | Goals with a target metric on the whiteboard; agents measure progress and self-correct |
| Event-driven | Composio triggers (new email, new CRM lead) + developer schedules |
| Highly available | Manager = orchestrator, specialists = background workers; `interactive` task queue |
| Proactive | Heartbeat every ~30 min (read board, act or stay quiet) + a tool to schedule its own next check-in (durable Temporal timer) |
| Improves over time | Memory from seed knowledge, feedback (founder edits), outcomes (replies, results), discovery; formed in the background after each episode, consolidated by nightly "dreaming" (§5.6) |
| Harness / context | Summarization near the context limit, large tool outputs offloaded to files, skills and tools disclosed only when needed |
| Queues and steering | `interactive` vs `background` task queues; mid-run messages via Signals/Updates with an interrupt / queue / merge rule (never kill a half-done send) |
| Durable execution | One Temporal workflow per agent, Continue-As-New, capped retries |
| Streaming decoupled | Events to a stream; UI replays missed events on reconnect |
| Sandbox | E2B via `server/sandbox` (§5.3) |
| Governed | `server/policy` + approvals with payload hash (§5.7) |
| Observed | Langfuse traces + a fixed scored task set (evals) |

### 5.1 Agent creator
- Fields: `name`, `role` (template), `responsibility` (free text → persona prompt), `voice` (filter by gender/accent, preview), `appearance` (JSON of modular parts: body, hair, skin tone, outfit, colours), `model_tier`, `budget_usd`, `skills[]`.
- Role template fills defaults: persona prompt, skills, tools, Cedar policy, budget. All editable.

### 5.2 Voice and name invocation
Pipeline: mic → LiveKit (WebRTC) → Silero VAD (server) → streaming STT → name detection → route to agent actor → LLM stream → TTS per sentence → playback.
- Name detection: phonetic + fuzzy match against the tenant's agent names ("Meera" → Mira), keyword boosting in STT. No name → the last agent addressed keeps the floor. `@Mira` in text is the fallback.
- Barge-in: VAD fires while an agent speaks → stop playback, new turn.
- Latency target: **< 1.2 s from end of speech to first audio** (estimates, to be measured):

| Stage | Budget |
|---|---|
| End-of-speech detect | 200–300 ms |
| Final transcript | 100–300 ms |
| First LLM token (Haiku) | 300–600 ms |
| First TTS audio | 100–300 ms |

- Standup is pre-rendered overnight → no latency pressure → free CPU TTS works.

### 5.3 Each agent's computer
- One E2B sandbox per agent, paused after ~2 idle min, resumed in ~1 s (estimates). Daytona was tested and dropped (its Tier 1/2 blocks the open web; LEARNING.md 2026-12-20).
- Template `infra/e2b/template.py`: E2B `desktop` + Playwright + Chromium + our browser scripts, 2 vCPU / 2 GiB. The 8 vCPU / 8 GiB default made the sandbox 90%+ of task cost.
- `server/sandbox` (Rust) is the only code that creates or destroys sandboxes. It is a thin wrapper over the E2B API, not a VM runner: tags each sandbox with `tenant_id`/`agent_id`, refuses another tenant's sandbox, enforces max running sandboxes per tenant and a running-time budget per lease across pause/resume (before acting), forwards idempotency keys, and reaps sandboxes past their budget. Contract: `shared/sandbox.schema.json`.
- E2B Hobby plan limits (docs/e2b/billing.md): 1 h continuous runtime per sandbox (pause/resume resets it), 10 concurrent sandboxes, 1 create/s. All-night work = run in ≤1 h slices with pause/resume.
- Leased only for steps that browse or run code; plain model steps run in a normal worker.
- Can search, read, fill forms, edit files, run code. **Submitting / sending / buying is an approval.**
- Credentials never enter the sandbox; `policy` injects them on the way out. Default-deny egress to private IPs and cloud metadata.
- CAPTCHAs and bot checks are not bypassed: the step goes back to the user.

### 5.4 Goals, deadlines, scheduling
Goal states: brief → plan (DAG with estimates, checkpoints) → work → hand off / wait → check in (confidence) → deliver → reflect.
Scheduling: earliest-deadline-first inside a tenant, weighted fair queuing across tenants, budget gates (ask at 80%, stop at 100%), per-provider token buckets, overnight batching.
Wake-ups: user message (interactive queue, highest priority), Composio trigger, heartbeat (~30 min), self-scheduled check-in, nightly jobs. Steering a running task: a mid-run message interrupts planning steps, queues behind an in-flight external action, or merges into the current card.

### 5.5 Hand-off protocol
Kinds: `request`, `handoff`, `reply`, `question`, `escalate`. Each carries `goal_id`, `correlation_id`, contract (inputs, acceptance criteria, deadline, budget), `hop`, `idempotency_key`. Guards: max 8 hops, cycle detection, per-pair rate limit, receiver may reject.

### 5.6 Memory
Full design, tables, benchmark and phases: **`docs/MEMORY.md`**. Postgres stores the knowledge, Temporal runs the learning jobs, LangGraph does the reasoning.

- **Kinds:** working (workflow and thread state), episodic (what happened), facts / preferences / lessons (what was learned), skills (tested procedures), prospective (cards + timers).
- **Episodes are append-only.** Dreaming never edits them. Learned memories are stored separately, and each one points to its evidence. Only an authorised privacy deletion removes history.
- **Scopes:** `agent`, `team` (= room), `tenant`, `user`, stored as `scope_type` + `scope_id`. Scope follows who needs the memory. Lessons and skills default to the agent that learned them.
- **Versioned:** every change writes `memory_versions` and can be rolled back. States: `candidate`, `active`, `disputed`, `superseded`, `archived`.
- **Learns from** seed knowledge, founder feedback (draft edits are diffed), outcomes (replies, results) and discovery. Self-reflection alone never activates a memory.
- **Writing:** direct corrections and "remember this" save immediately. Everything else forms in a Temporal workflow after a card or conversation ends, so the user never waits.
- **Dreaming:** micro (per episode), consolidation (nightly), deep (weekly, proposes skills). It only proposes; a validator commits.
- **Skills:** tested on unseen tasks, then approved by the founder. They can never add tools or skip approvals.
- **Retrieval:** filter by tenant, scope and validity first, then rank by meaning, task/entity match, importance and recency, within a token budget.
- **Isolation:** RLS on reads and writes, tenant set per transaction from the authenticated context, app role that cannot bypass RLS.

### 5.7 Permissions and audit
Risk classes: read (run + log), reversible write (run + log + standup), external/irreversible (approval). Approval stores a payload hash; the agent cannot send something different from what was approved. Audit log is hash-chained.

## 6. Data model (summary)

Every table has `tenant_id` with Postgres RLS. Tables: `tenants`, `users`, `rooms`, `agents` (+ `voice_provider`, `voice_id`, `appearance` JSONB, `skills[]`), `agent_permissions`, `goals`, `cards` (whiteboard: owner, status, depends_on, claimed_by, claim lease), `plan_steps`, `messages`, `approvals`, `artifacts`, `events` (partitioned by day), `usage`, `audit_log`. Fast-changing agent state lives in the agent's Temporal workflow; Postgres holds the browsable record.

Memory tables (details in `docs/MEMORY.md` §4): `episodes`, `episode_summaries`, `feedback`, `memories`, `memory_versions`, `memory_evidence`, `memory_embeddings`, `memory_uses`, `dream_runs`; later `skills`, `skill_versions`, `skill_evals`.

## 7. 3D office performance budget

Goal: runs smoothly on an average laptop with integrated graphics, and the laptop stays cool when nothing moves.

**Tools**
- Runtime: **React Three Fiber (three.js)**. Small bundle, lives in React state. Not Unity WebGL (20+ MB) or Babylon.
- Modelling: **Blender** (free). Low-poly, soft "clay" style like the reference. AI 3D generators (Meshy, Tripo) are fine for drafts, but always clean up and decimate in Blender.
- Characters: **one rigged base character** with swappable parts (hair, outfit, accessories) and shared animations (idle, walk, type, talk, raise hand). Rig/animations via Mixamo or Blender.
- Pipeline: export `.glb` → `gltf-transform` (meshopt/Draco geometry, KTX2 textures) → `client/public/models/`.

**Budgets**

| Item | Limit |
|---|---|
| One character | ≤ 8k triangles, one 512–1024 px texture atlas |
| Whole room incl. 5 agents | ≤ 150k triangles |
| Total 3D download | ≤ 8 MB compressed |
| Draw calls | ≤ 100 (instanced furniture, merged static meshes) |
| Lights | Lighting and soft shadows **baked** into textures; 1 ambient + 1 directional, no realtime shadows |
| Pixel ratio | capped at 1.5 |

**Runtime rules**
- `frameloop="demand"`: render only when something changes (agent moves, camera zoom). Static office = ~0 GPU.
- Fixed isometric camera: no free orbit, so no need for heavy culling or far detail.
- Pause rendering when the tab is hidden.
- Only the current room is 3D; the room list is plain HTML cards.
- drei `PerformanceMonitor`: if FPS stays < 30, lower quality; if still slow, switch to the 2D team view automatically.
- Name tags, speech bubbles and "Needs you" are HTML overlays, not 3D text.

Lighter fallback if ever needed: render the same Blender scene to isometric sprite sheets (2.5D) and draw with Canvas/PixiJS.

## 8. Scale targets and how we prove them

Design target: **1M registered users**. Assumptions: 10% daily active (100k), 3 agents each overnight, 60 model steps per agent per night, 1 sandbox-hour per agent per night, 20% of DAU online at peak.

| Load | Estimate | Handled by |
|---|---|---|
| API requests | ~60/s avg, ~300/s peak | 2–3 gateway tasks |
| Live sockets | ~20k sockets, ~40k msgs/s out | 3 gateway tasks behind ALB |
| Model calls | ~18M/night, ~625/s | Provider rate limits are the wall: token buckets, batch pricing, Bedrock as second route |
| Sandboxes | ~37k concurrent | Beyond E2B caps → enterprise plan or own Firecracker fleet |
| DB writes | ~2k/s | One primary + batched inserts; traces to ClickHouse later |

Real limits are LLM tokens and sandbox hours (~$2–5 per heavy user per day, estimate), so per-agent budgets are a core feature.

**Proof, not claims** (results go in `docs/` with date and setup):
- k6 WebSocket load test on the gateway (sockets, p99, memory per socket).
- Node vs Rust gateway benchmark.
- Chaos test: kill a worker mid-task, agent finishes with no duplicate side effects.
- Voice latency measured per stage.
- Cost per agent per night from the `usage` table.

## 9. Build order

### Phase 1 — TTS bake-off ✅ done (2026-12-19)
Sarvam REST vs HTTP stream vs WebSocket, `v3` vs `v4-flash`, Kokoro. Result: Sarvam `v4-flash`, streamed, one warm WebSocket per session. Details in `agent/voice/tests/*_bench.py` and `docs/LEARNING.md`.

### Phase 2 — Real-time voice loop (≈1 week). Tests in `agent/voice/tests/`, one test page in `client/`.
Goal: talk to an agent and hear it reply, with every stage measured.
1. **LLM time-to-first-token bench:** Haiku 5.5 vs Sonnet 5.5, with and without prompt caching, short voice system prompt. Measure TTFT and time to first full sentence.
2. **STT bench:** Sarvam streaming STT. Measure time from end of speech to final transcript; accuracy on Indian-English names and Hinglish (30-line test set).
3. **VAD on the server:** Silero VAD (ONNX) on the LiveKit audio. Tune the end-of-turn silence (300 / 500 / 800 ms); echo cancellation on; barge-in (user speaks → stop playback, cancel LLM + TTS).
4. **Full loop:** mic → VAD → streaming STT → name detection → LLM stream → sentence chunker → TTS stream → playback, sentence N+1 synthesised while N plays. Prefetch the agent's context as soon as its name is heard. Pre-rendered per-agent filler ("Hmm, let me check") if TTFT is slow.
5. **Voice catalogue:** `voices.json` (provider, id, gender, language, style, sample) for the voice picker.
- **Gate:** end of speech → first audio < 1.5 s p50 (stretch 1.2 s) over 20+ turns, per-stage table; name routing ≥ 90%; barge-in stops audio < 200 ms. Record a 20-second clip.

### Phase 3 — Persistent Manager (the demo). Four milestones, each with a live demo and a measured number.
Test agent done (2026-12-20/21): LangGraph ReAct agent driving its own E2B computer, approvals via `interrupt()`, call limits; Rust sandbox controller + 2 vCPU E2B template (`agent/agents/test/`, `server/sandbox`, `infra/e2b`).
- **M1 Durable:** Manager as a Temporal workflow (LangGraph loop in activities), whiteboard in Postgres, chat. Demo: kill the worker mid-task; it resumes with no duplicate cards or emails.
- **M2 Always-on:** heartbeat, self-scheduling, one real Composio trigger (new CRM lead). Demo: a lead arrives at 3 AM, the Manager wakes, adds a card, hands it to GTM.
- **M3 Team:** Researcher and GTM pull cards in the background; Manager stays reachable. Demo: steer the Manager mid-task and get an instant answer.
- **M4 Learns:** connect `agent/memory/` to the real agents (`docs/MEMORY.md` Phase 6; its Phases 0–5 are built and benchmarked separately and do not wait for M1–M3). Demo: one edit changes the next draft; score before vs after.
- Approvals and Langfuse traces run through all four. Output: 2-min video (goal → sleep → standup → approve), architecture diagram, LEARNING entries with numbers.

### Phase 3b — The spine pieces M1 needs
1. Done (2026-12-22): `db/0001_core.sql` (tenants, users, rooms, agents) and `db/0002_memory.sql` (§5.6), RLS on all. Next migration: goals, cards, events, usage.
2. `server/gateway` (Rust): JWT check (Better Auth) and `/health` done 2026-12-23; next: one WebSocket per office streaming events; local Postgres + Valkey via `infra/docker-compose.yml`.
3. Temporal Cloud namespace; `agent/agents`: one agent workflow per `agent_id` with a signal mailbox; a goal → plan → one LLM step → report to S3 as an activity.
4. Events from the workflow → Valkey stream → gateway → browser (plain 2D list, no 3D yet).
5. Connect Phase 2 voice: the voice front answers instantly; real work is handed to the agent's workflow, which reports back by voice when done.
- **Gate:** kill the Python worker mid-task; the agent finishes with no duplicate side effects. Close the tab, reopen, the event list catches up.

### Later phases
4. **Real work:** E2B sandbox, Composio Gmail drafts, policy proxy + approvals. Gate: 10 outreach drafts overnight, nothing sent without a tap.
5. **Company:** agent creator (voice picker from the Phase 2 catalogue), roles, hand-offs with loop guards, deadlines + early warning, budgets. Gate: a two-agent hand-off meets its deadline.
6. **Office:** Blender → glb → R3F room within §7 budget, characters bound to agent state, inspector + noVNC, "Needs you", 2D view. Gate: 60 fps on an integrated-GPU laptop.
7. **Standup + memory controls:** pre-rendered standup with "what I learned", memory view / edit / undo / forget, web push. Gate: standup plays at 8 AM with no wait.
8. **After launch:** AWS Terraform hardening, load tests, Stripe credits, more rooms, NATS, own sandbox fleet when numbers say so.
