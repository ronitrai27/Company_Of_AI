# Aikya - AI Company of Agents

Run a company of AI agents in a live 3D office. Each agent has a name, role, voice, look, memory and its own sandboxed computer. Brief them by voice at night; hear the standup in the morning.

![A tour of the office: background, furniture, an agent's settings, the plan board and the meeting room](docs/demo.gif)

## Where the project is

It is early. This is what you can and cannot do today.

| Works | Not built yet |
|---|---|
| Sign up, log in or continue as a guest | Agents doing work (the runtime is still experiments) |
| The 3D office and meeting room | The plan board being written by agents (it shows a sample) |
| Change furniture and background, saved per company | Connected apps (Composio) |
| Edit an agent's name, voice, model and instructions | Voice briefing and the spoken standup |
| Memory library, gateway login check and sandbox controller, each with tests | Approvals and budgets |

The design we are building towards is in [docs/SPECS.md](docs/SPECS.md).

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer.

```bash
git clone https://github.com/ronitrai27/Company_Of_AI.git
cd Company_Of_AI
docker compose up
```

Then open <http://localhost:3000/auth> and choose **Continue as Guest**. The first run downloads and builds, so it takes a few minutes.

This starts Postgres, applies the migrations and runs the web app. No `.env` file is needed. Stop it with `Ctrl+C`; your data is kept.

- A guest login is one browser session. Sign up to keep your company if you clear cookies.
- Voice previews need `SARVAM_API_KEY` in a `.env` file next to `compose.yaml`. Google login needs `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. See [.env.example](.env.example).
- Port 3000 taken? Set `WEB_PORT`, for example `WEB_PORT=3010 docker compose up` (PowerShell: `$env:WEB_PORT=3010; docker compose up`).
- This setup is for your own machine: the database passwords are public and the ports are bound to `localhost`. Do not expose it to the internet as it is.

To work on the code, see [CONTRIBUTING.md](CONTRIBUTING.md).

## What is in the repo

| Folder | What |
|---|---|
| `client/` | Next.js web app, 3D office |
| `server/` | Rust gateway and sandbox controller |
| `agent/agents/` | Python agent runtime (experiments and tests for now) |
| `agent/memory/` | Memory shared by all agents |
| `agent/voice/` | Speech to text, name invocation, text to speech |
| `shared/` | Contracts shared by all languages |
| `db/` | Postgres migrations |
| `infra/` | Docker, Blender scripts, E2B template, workers |
| `docs/` | Specs, design notes and results |

- What and why: [docs/SPECS.md](docs/SPECS.md)
- What we learned, measured and chose: [docs/LEARNING.md](docs/LEARNING.md)
- How to work in this repo: [CLAUDE.md](CLAUDE.md)

## Security

Please report problems privately, as described in [SECURITY.md](SECURITY.md).

## Licence

[Apache 2.0](LICENSE). See [NOTICE](NOTICE).
