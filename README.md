# AI Company of Agents

Run a company of AI agents in a live 3D office. Each agent has a name, role, voice, look, memory and its own sandboxed computer. Brief them by voice at night; hear the standup in the morning.

- What and why: [docs/SPECS.md](docs/SPECS.md)
- What we learned, measured and chose: [LEARNING.md](LEARNING.md)
- How to work in this repo: [CLAUDE.md](CLAUDE.md)

| Folder | What |
|---|---|
| `client/` | Next.js web app, 3D office |
| `server/` | Rust gateway + policy proxy |
| `agent/agents/` | Python agent brains (Temporal workflows) |
| `agent/voice/` | STT, name invocation, TTS |
| `shared/` | Contracts shared by all languages |
| `db/` | Postgres migrations |
| `infra/` | Docker, Terraform (AWS), load tests |
| `infra/workers/` | Temporal workers: reflect, standup, usage |
| `docs/` | Decisions and benchmark results |
