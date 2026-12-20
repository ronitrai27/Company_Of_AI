# SPECS — AI Company of Agents

Last updated: 2026-12-19. This is the source of truth for what we build and with what. Change this file before changing direction in code.

## 1. What the product is

A web app where a founder runs a **company of AI agents** inside a live 3D office.

- Each agent is a teammate with a **name, role, voice, look, memory, and its own computer** (browser, terminal, files in a sandbox).
- You give goals with deadlines ("Arzio, 50 qualified leads by Friday 9 AM"). The agent plans back from the deadline, works overnight, hands work to teammates, and warns you early if it will be late.
- Anything external or irreversible (send email, submit a form, post, spend, delete) waits for your **Approve** tap.
- In the morning, a **spoken standup** plays: each agent reports in its own voice, and drafts/PDFs are waiting.
- You talk to the office by voice. **Saying an agent's name makes that agent answer.**

What makes it different from single-agent products (Dots, Grok Bot, Muse): an organization — roles, deadlines, hand-offs, shared memory, one place to see who is stuck.

## WHAT MUST 
1. Hours saved of user every week.
2. things automated and saves user time to ask for
3. users feels more productive, fast and in control always

## 2. MVP scope (solo, ~12 weeks)

In:
1. One office room, up to 5 agents.
2. Agent creator: name, role/responsibility, voice (male/female, preset voices, preview), appearance (modular parts + colours).
3. Goals with deadlines, plan DAG, checkpoints, early-late warning, budget per agent.
4. Each agent's computer: E2B sandbox with browser (Playwright) and terminal, live screen in the inspector.
5. Hand-offs between agents with loop guards.
6. Approvals ("Needs you" bubble + web push), hash-chained audit log.
7. Voice: VAD, push-to-talk and name invocation, per-agent TTS, pre-rendered morning standup.
8. Memory: working, episodic, semantic, procedural; scopes user / agent / room / company; nightly reflect.
9. 2D team view fallback.

Out (until evidence says otherwise): multiple rooms per tenant, Kubernetes, own Firecracker fleet, ClickHouse, knowledge graph, live two-way voice with LiveKit, custom voice cloning, mobile native app.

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
- **Agent = actor:** one long-lived Temporal workflow per `agent_id` (entity workflow). Signals are its mailbox, Updates are approvals, durable timers are deadlines and check-ins, Continue-As-New keeps history small. Sleeps free between steps.
- **Streaming is decoupled from execution:** close the tab, the agent keeps working; reconnect from the phone and replay missed events from NATS.

### Services

| Folder | Language | Job |
|---|---|---|
| `client/` | TypeScript | Office UI (3D + 2D), agent creator, inspector, mic + VAD |
| `server/` | Rust | `gateway` (auth, WS, rate limits), `policy` (Cedar, approvals, secrets, egress), later `sandbox` |
| `agent/agents/` | Python | Agent brains as Temporal workflows + activities, Pydantic AI, tools, skills |
| `infra/workers/` | Python | Temporal workers for scheduled jobs: reflect, standup render, usage rollup |
| `agent/voice/` | Python | STT, name invocation, TTS, standup audio |
| `shared/` | JSON Schema | Contracts → generated Rust / Python / TS types |
| `db/` | SQL | Migrations, RLS policies |
| `infra/` | Terraform, Docker | Local compose, AWS, load tests |
| `docs/` | Markdown | ADRs, benchmark results |

## 4. Tech stack (MVP → scale), on AWS

| Layer | MVP | Scale step |
|---|---|---|
| Web app | Next.js App Router, TS, Tailwind, Zustand; hosted on **Vercel** (UI only: no agents, no WebSockets, no long jobs there) | Same; everything else runs on AWS |
| 3D office | React Three Fiber + drei, orthographic isometric camera, glTF (see §7) | Baked lighting, LOD, OffscreenCanvas |
| Gateway | Rust: axum, tokio, tower, tower-governor | More ECS tasks behind ALB |
| Policy | Rust + cedar-policy | Same |
| Rust crates | sqlx, fred, async-nats, serde, tracing + opentelemetry, jsonwebtoken, reqwest | Same |
| Agent runtime | Python, Pydantic AI, MCP clients | More workers (autoscale on queue depth) |
| Durable execution | **Temporal Cloud** (managed); Python workers on ECS Fargate | Same, more namespaces/workers |
| Live events | Valkey streams behind an `EventBus` trait | NATS JetStream cluster on ECS/EC2 |
| Database | Amazon RDS Postgres 18 + pgvector, RDS Proxy | Aurora Postgres + read replicas, then shard by tenant |
| Cache / presence / budgets | Amazon ElastiCache for Valkey | Valkey cluster mode |
| Files | Amazon S3 (+ CloudFront for downloads) | Same |
| Compute | ECS Fargate, one service per folder | EKS + KEDA only if > ~6 services or need queue autoscaling |
| Agent computers | E2B sandboxes, paused when idle, behind a `SandboxProvider` trait | Own Firecracker pool on EC2 bare metal |
| Browser in sandbox | Playwright over CDP, noVNC stream | Browserbase for specific sites |
| Models | Claude Sonnet 5.5 (planning, hard steps), Claude Haiku 5.5 (routine, summaries, memory, spoken replies) | LLM gateway with fallbacks; Amazon Bedrock as second route |
| VAD | Silero VAD in the browser (ONNX) | Same |
| Speech-to-text | Sarvam (Saarika/streaming) vs faster-whisper, decided by the Phase 1 voice spike | Winner of the spike; browser Web Speech API only as a no-cost fallback |
| Text-to-speech | **Sarvam `bulbul:v4-flash`, streamed** (₹2 / 1k chars, ~0.4 s first audio); `bulbul:v3` only for Malayalam/Odia. Kokoro tested and dropped for now (too slow on CPU) | Cartesia/ElevenLabs for non-Indian languages or premium voices |
| Auth | Clerk (Rust verifies JWT) | Amazon Cognito or WorkOS if SSO for teams |
| Connectors | Composio (managed OAuth + MCP) for Gmail, GitHub, Calendar, Slack | Own MCP gateway |
| Secrets | AWS KMS envelope encryption, per-tenant data key; Secrets Manager for service secrets | Same |
| Observability | OpenTelemetry → CloudWatch / Grafana, Langfuse (LLM traces), Sentry | Self-hosted Grafana stack |
| IaC / CI | Terraform, GitHub Actions, Docker | Same |
| Billing | Stripe usage credits | Same |

Why Temporal Cloud: managed, so the usual objection (running 4 services + a DB) disappears; most proven durable engine, widely known in interviews; schedules for nightly jobs built in. One engine for both agents and workers, never two. Open question: the Rust gateway has no stable official Temporal client, so it starts workflows/sends signals through a thin Python API in `agent/` (revisit later).

Why Rust (honest version): LLM latency is seconds, so Rust does not make agents faster. It is used where it actually wins: many long-lived sockets with small memory and no GC pauses, and the security-critical policy proxy in front of every tool call. We prove it with a measured Node vs Rust gateway benchmark (results in `docs/`).

## 5. Key features in detail

### 5.1 Agent creator
- Fields: `name`, `role` (template), `responsibility` (free text → persona prompt), `voice` (filter by gender/accent, preview), `appearance` (JSON of modular parts: body, hair, skin tone, outfit, colours), `model_tier`, `budget_usd`, `skills[]`.
- Role template fills defaults: persona prompt, skills, tools, Cedar policy, budget. All editable.

### 5.2 Voice and name invocation
Pipeline: mic → Silero VAD (browser) → streaming STT → name detection → route to agent actor → LLM stream → TTS per sentence → playback.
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
- One E2B sandbox per agent, paused after ~2 idle min, resumed in ~1 s (estimates).
- Leased only for steps that browse or run code; plain model steps run in a normal worker.
- Can search, read, fill forms, edit files, run code. **Submitting / sending / buying is an approval.**
- Credentials never enter the sandbox; `policy` injects them on the way out. Default-deny egress to private IPs and cloud metadata.
- CAPTCHAs and bot checks are not bypassed: the step goes back to the user.

### 5.4 Goals, deadlines, scheduling
Goal states: brief → plan (DAG with estimates, checkpoints) → work → hand off / wait → check in (confidence) → deliver → reflect.
Scheduling: earliest-deadline-first inside a tenant, weighted fair queuing across tenants, budget gates (ask at 80%, stop at 100%), per-provider token buckets, overnight batching.

### 5.5 Hand-off protocol
Kinds: `request`, `handoff`, `reply`, `question`, `escalate`. Each carries `goal_id`, `correlation_id`, contract (inputs, acceptance criteria, deadline, budget), `hop`, `idempotency_key`. Guards: max 8 hops, cycle detection, per-pair rate limit, receiver may reject.

### 5.6 Memory
Layers: working (workflow state), episodic (events), semantic (facts with source + validity window, pgvector), procedural (playbooks). Scopes: **user, agent, room, company**. Retrieval: keyword + vector + recency + importance, always filtered by tenant and scope first. Nightly reflect merges, closes stale facts (`valid_to`), writes playbooks.

### 5.7 Permissions and audit
Risk classes: read (run + log), reversible write (run + log + standup), external/irreversible (approval). Approval stores a payload hash; the agent cannot send something different from what was approved. Audit log is hash-chained.

## 6. Data model (summary)

Every table has `tenant_id` with Postgres RLS. Tables: `tenants`, `users`, `rooms`, `agents` (+ `voice_provider`, `voice_id`, `appearance` JSONB, `skills[]`), `agent_permissions`, `goals`, `plan_steps`, `messages`, `approvals`, `artifacts`, `memories`, `events` (partitioned by day), `usage`, `audit_log`. Fast-changing agent state lives in the agent's Temporal workflow; Postgres holds the browsable record.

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
3. **VAD in the browser:** Silero VAD (ONNX). Tune the end-of-turn silence (300 / 500 / 800 ms); echo cancellation on; barge-in (user speaks → stop playback, cancel LLM + TTS).
4. **Full loop:** mic → VAD → streaming STT → name detection → LLM stream → sentence chunker → TTS stream → playback, sentence N+1 synthesised while N plays. Prefetch the agent's context as soon as its name is heard. Pre-rendered per-agent filler ("Hmm, let me check") if TTFT is slow.
5. **Voice catalogue:** `voices.json` (provider, id, gender, language, style, sample) for the voice picker.
- **Gate:** end of speech → first audio < 1.5 s p50 (stretch 1.2 s) over 20+ turns, per-stage table; name routing ≥ 90%; barge-in stops audio < 200 ms. Record a 20-second clip.

### Phase 3 — The spine (≈2 weeks). Make one agent real and durable.
1. `db/0001_init.sql`: tenants, users, agents (with `voice_id`, `appearance`), goals, events, usage; RLS on all.
2. `server/gateway` (Rust): JWT check (Clerk), `/health`, one WebSocket per office streaming events; local Postgres + Valkey via `infra/docker-compose.yml`.
3. Temporal Cloud namespace; `agent/agents`: one agent workflow per `agent_id` with a signal mailbox; a goal → plan → one LLM step → report to S3 as an activity.
4. Events from the workflow → Valkey stream → gateway → browser (plain 2D list, no 3D yet).
5. Connect Phase 2 voice: the voice front answers instantly; real work is handed to the agent's workflow, which reports back by voice when done.
- **Gate:** kill the Python worker mid-task; the agent finishes with no duplicate side effects. Close the tab, reopen, the event list catches up.

### Later phases
4. **Real work:** E2B sandbox, Composio Gmail drafts, policy proxy + approvals. Gate: 10 outreach drafts overnight, nothing sent without a tap.
5. **Company:** agent creator (voice picker from the Phase 2 catalogue), roles, hand-offs with loop guards, deadlines + early warning, budgets. Gate: a two-agent hand-off meets its deadline.
6. **Office:** Blender → glb → R3F room within §7 budget, characters bound to agent state, inspector + noVNC, "Needs you", 2D view. Gate: 60 fps on an integrated-GPU laptop.
7. **Standup + memory:** pre-rendered standup, nightly reflect (Temporal Schedules in `infra/workers`), web push. Gate: standup plays at 8 AM with no wait.
8. **After launch:** AWS Terraform hardening, load tests, Stripe credits, more rooms, NATS, own sandbox fleet when numbers say so.
