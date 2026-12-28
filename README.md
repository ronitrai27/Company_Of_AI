<div align="center">

<img src=".github/images/hero.jpg" width="900" alt="Clay AI agents on a flowery hill under the words Run a company of AI agents">

# Aikya

**The open-source company of AI agents.**<br>
Each one has a name, a voice, a job and a desk in your own 3D office.

[![CI](https://github.com/ronitrai27/Company_Of_AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ronitrai27/Company_Of_AI/actions/workflows/ci.yml)
[![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache_2.0-blue.svg)](LICENSE)
[![Pull requests welcome](https://img.shields.io/badge/pull_requests-welcome-brightgreen.svg)](CONTRIBUTING.md)

[Quick start](#quick-start) · [Good first issues](#good-first-issues) · [Where the project is](#where-the-project-is) · [How it fits together](#how-it-fits-together) · [Contributing](CONTRIBUTING.md)

</div>

## What we are building

You give your company a goal and a deadline in the evening. The Manager splits it into cards on a whiteboard, the other agents work through them overnight, and in the morning they tell you what got done in a spoken standup. Nothing is sent, posted or paid for until you approve it.

**It is early.** You can walk around the office and set up your team today. The engine that runs the agents is built, but no real AI model drives it yet, so the agents do not do real work. That is the part we are building now. [See exactly what works](#where-the-project-is).

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer. No API keys and no `.env` file.

```bash
git clone https://github.com/ronitrai27/Company_Of_AI.git
cd Company_Of_AI
docker compose up
```

Open <http://localhost:3000/auth> and enter your name. You are the owner of this office; a password is optional on your own computer. The first run downloads and builds, so it takes a few minutes. Stop it with `Ctrl+C`; your data is kept.

<details>
<summary>Optional keys, another port, and safety</summary>

- Voice previews need `SARVAM_API_KEY` in a `.env` file next to `compose.yaml`. See [.env.example](.env.example).
- Connecting apps (Gmail, Slack, Stripe and others) needs `COMPOSIO_API_KEY` in the same file. Get a project key at [platform.composio.dev](https://platform.composio.dev).
- Port 3000 taken? Set `WEB_PORT`, for example `WEB_PORT=3010 docker compose up` (PowerShell: `$env:WEB_PORT=3010; docker compose up`).
- This setup is for your own machine: the database passwords are public and the ports are bound to `localhost`. Do not expose it to the internet as it is; use the server setup below.
- Forgot your password? `docker compose exec web node scripts/reset-password.mjs`

</details>

<details>
<summary>Run it on a server, day and night</summary>

You need a Linux server with Docker, ports 80 and 443 open, and a domain name that points to it. In the cloned folder, with your own domain:

```bash
echo "AIKYA_DOMAIN=office.example.com" >> .env
echo "COMPOSE_FILE=compose.yaml:compose.server.yaml" >> .env
for name in DB_PASSWORD APP_DB_PASSWORD AUTH_DB_PASSWORD; do echo "$name=$(openssl rand -hex 32)" >> .env; done
docker compose up -d --build
docker compose logs web
```

The logs show a link to set up your office. It works once: choose a name and a password there. HTTPS is set up for you, and everything starts again after a reboot. Do this before the first start: a database made without these passwords keeps the public ones.

</details>

## Good first issues

New here? Each of these is small, needs no paid API key, and says when it is done.

| Issue | You will touch | Skills |
|---|---|---|
| [Say when the voice key is missing](https://github.com/ronitrai27/Company_Of_AI/issues/4) | Agent settings | TypeScript, React |

Want something bigger? These need some experience:

| Issue | You will touch | Skills |
|---|---|---|
| [Save a picture of your office](https://github.com/ronitrai27/Company_Of_AI/issues/11) | The 3D office | React, a little Three.js |
| [Add a new plant or painting](https://github.com/ronitrai27/Company_Of_AI/issues/12) | The 3D office | Blender, basic Python |
| [Read PowerPoint files](https://github.com/ronitrai27/Company_Of_AI/issues/13) | Company documents | TypeScript, a little XML |
| [Move through the toolbar with arrow keys](https://github.com/ronitrai27/Company_Of_AI/issues/6) | The 3D office | React, accessibility |
| [Check Python code with Ruff](https://github.com/ronitrai27/Company_Of_AI/issues/7) | CI | Python, GitHub Actions |
| [Shut down cleanly on SIGTERM](https://github.com/ronitrai27/Company_Of_AI/issues/8) | Gateway, sandbox controller | Rust |

On hold until our own model support is ready: [local models such as Ollama](https://github.com/ronitrai27/Company_Of_AI/issues/15). Your ideas are welcome there already.

Pick one, comment on it, and follow [CONTRIBUTING.md](CONTRIBUTING.md). See also [all open issues](https://github.com/ronitrai27/Company_Of_AI/issues). Questions are welcome in issues too.

## A look inside

<div align="center">
<img src=".github/images/demo.gif" width="800" alt="A tour of the office: background, furniture, an agent's settings, the plan board and the meeting room">
</div>

## Where the project is

| Works today | Not built yet |
|---|---|
| Set up your office and log in as its owner | Agents with a real AI model (a practice agent without one runs today) |
| The 3D office and meeting room | The plan board being written by agents (it shows a sample) |
| Change furniture and background, saved per company | Voice briefing and the spoken standup |
| Edit an agent's name, voice, model and instructions | Drafts, sending and approvals |
| Runs on Temporal: a run that crashes goes on from its last finished step | Agents using memory, the policy server and their own computer |
| Side panel that shows every step of a run, live | |
| Policy server that checks each tool call: permission, blocked sites and budget. Web search and reading Gmail and Notion so far | |
| Memory library, gateway login check and sandbox controller, each with tests | |

## How it fits together

Every box has code in this repo today. Solid lines are connected, dashed lines are still to come.

```mermaid
flowchart LR
  web["Web app and 3D office<br/>Next.js, React Three Fiber"]
  gateway["Gateway<br/>Rust"]
  db[("Postgres<br/>row-level security")]
  memory["Agent memory<br/>Python"]
  sandbox["Sandbox controller<br/>Rust"]
  computers["Agent computers<br/>E2B"]
  runtime["Agent runtime<br/>Python, Temporal"]
  policy["Policy: permissions, secrets, budgets<br/>Rust"]
  apps["Your apps<br/>Composio"]

  web --> db
  web -.-> gateway
  gateway --> db
  runtime --> db
  runtime -.-> memory
  memory --> db
  runtime -.-> policy
  policy --> db
  policy --> apps
  policy -.-> sandbox
  sandbox --> computers
```

Three ideas shape the design:

- **One runtime, many roles.** A Researcher and a Manager run the same code. A role is a config, not a new program.
- **Your company's data stays yours.** Every company table is protected by row-level security in Postgres, and [tests](agent/agents/test/test_db_isolation.py) try to break it.
- **Agents ask first.** Anything external or hard to undo will wait for your approval.

| Folder | What |
|---|---|
| [`client/`](client/) | Next.js web app, 3D office |
| [`server/`](server/) | Rust gateway, policy server and sandbox controller |
| [`agent/agents/`](agent/agents/) | The tools agents can use, and tests |
| [`agent/memory/`](agent/memory/) | Memory shared by all agents |
| [`agent/voice/`](agent/voice/) | Speech to text, name invocation, text to speech (experiments) |
| [`shared/`](shared/) | Contracts shared by all languages |
| [`db/`](db/) | Postgres migrations |
| [`infra/`](infra/) | Docker, Blender scripts, E2B template, and the [Temporal worker](infra/workers/) that runs the agents |

Want the details? Start with [how a request gets in](server/README.md), [how a run works](infra/workers/README.md), [how agents use memory](agent/memory/README.md) or [the database](db/README.md).

## Contributing

Code, docs, design, bug reports and ideas all help. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and please follow the [code of conduct](CODE_OF_CONDUCT.md). Found a security problem? Report it privately, as described in [SECURITY.md](SECURITY.md).

## Licence

[Apache 2.0](LICENSE): use it, change it and ship it, also commercially. See [NOTICE](NOTICE).

## Contributors

Thank you to everyone who builds Aikya. Merge your first pull request and your face goes here too.

<!-- .github/workflows/contributors.yml adds new people here by itself -->
<a href="https://github.com/ronitrai27"><img src="https://github.com/ronitrai27.png?size=128" width="64" height="64" alt="ronitrai27" title="ronitrai27"></a>
<a href="https://github.com/sapeya-dev"><img src="https://github.com/sapeya-dev.png?size=128" width="64" height="64" alt="sapeya-dev" title="sapeya-dev"></a>
<a href="https://github.com/flaviomartil"><img src="https://github.com/flaviomartil.png?size=128" width="64" height="64" alt="flaviomartil" title="flaviomartil"></a>
<a href="https://github.com/shi1720"><img src="https://github.com/shi1720.png?size=128" width="64" height="64" alt="shi1720" title="shi1720"></a>
<a href="https://github.com/riya9900"><img src="https://github.com/riya9900.png?size=128" width="64" height="64" alt="riya9900" title="riya9900"></a>
<!-- contributors:end -->
