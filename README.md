<div align="center">

<img src=".github/images/hero.jpg" width="900" alt="Clay AI agents on a flowery hill under the words Run a company of AI agents">

# Aikya

**The open-source company of AI agents.**<br>
Each one has a name, a voice, a job and a desk in your own 3D office.

[![CI](https://github.com/ronitrai27/Company_Of_AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ronitrai27/Company_Of_AI/actions/workflows/ci.yml)
[![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache_2.0-blue.svg)](LICENSE)
[![Pull requests welcome](https://img.shields.io/badge/pull_requests-welcome-brightgreen.svg)](CONTRIBUTING.md)

[Quick start](#quick-start) · [Setup guide](SETUP.md) · [Good first issues](#good-first-issues) · [How it fits together](#how-it-fits-together) · [Contributing](CONTRIBUTING.md)

</div>

## What we are building

You give your company a goal and a deadline in the evening. The Manager splits it into cards on a whiteboard, the other agents work through them overnight, and in the morning they tell you what got done in a spoken standup. Nothing is sent, posted or paid for until you approve it, unless you set that kind of action to Allow.

**Start with the Manager.** Type, or say "Hey" and its name. It reads your Gmail, Notion and Google Docs, searches the web, puts tasks on the whiteboard and asks before it sends anything. You see every step it took. The rest of the team is next.

## Meet the team

<div align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset=".github/images/team-dark.webp">
<img src=".github/images/team.webp" width="800" alt="The seven furry agents: ROX, Manager. Riya, Product manager. Sara, GTM. Karan, Researcher. Dev, Engineer (SRE). Maya, Customer success. Simran, RevOps and finance.">
</picture>
</div>

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer. No API keys and no `.env` file.

```bash
git clone https://github.com/ronitrai27/Company_Of_AI.git
cd Company_Of_AI
docker compose up
```

Open <http://localhost:3000/auth> and enter your name. You are the owner of this office; a password is optional on your own computer. To have the Manager answer, put `OPENAI_API_KEY` in a `.env` file; to talk to it, add `SARVAM_API_KEY` too. The first run downloads and builds, so it takes a few minutes. Stop it with `Ctrl+C`; your data is kept.

That one command starts six services: the web app, the worker that runs the agents, the policy server, the voice server, Temporal and Postgres. **[SETUP.md](SETUP.md) explains each one**, which key switches on what, and what to do when something is wrong.

<details>
<summary>Optional keys, another port, and safety</summary>

- Voice calls and voice previews need `SARVAM_API_KEY` in a `.env` file next to `compose.yaml`. See [.env.example](.env.example).
- The agents think with `OPENAI_API_KEY`, in the same file.
- Connecting apps: Aikya's own connectors are primary (Gmail, Calendar, Drive, Docs, Sheets, GitHub, Telegram, Notion, Slack, Discord; tokens stay on your server). Composio is additional/secondary for other apps and needs `COMPOSIO_API_KEY` in the same file. Get a project key at [platform.composio.dev](https://platform.composio.dev).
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
for name in DB_PASSWORD APP_DB_PASSWORD AUTH_DB_PASSWORD WORKER_DB_PASSWORD; do echo "$name=$(openssl rand -hex 32)" >> .env; done
docker compose up -d --build
docker compose logs web
```

The logs show a link to set up your office. It works once: choose a name and a password there. HTTPS is set up for you, and everything starts again after a reboot. Voice calls are not part of the server setup yet: they work on your own computer. Do this before the first start: a database made without these passwords keeps the public ones.

</details>

## Good first issues

New here? Each of these is small, needs no paid API key, and says when it is done.

| Issue | You will touch | Skills |
|---|---|---|
| [Add a "page not found" page](https://github.com/ronitrai27/Company_Of_AI/issues/30) | The web app | Basic React |
| [Add more cities to the time zone list](https://github.com/ronitrai27/Company_Of_AI/issues/32) | Settings | A little TypeScript |
| [Remove unused starter pictures](https://github.com/ronitrai27/Company_Of_AI/issues/33) | The web app | Git only |
| [Write a backup and restore guide](https://github.com/ronitrai27/Company_Of_AI/issues/34) | The README | A little Docker, clear writing |
| [Read CSV files](https://github.com/ronitrai27/Company_Of_AI/issues/41) | Company documents | TypeScript |
| [Check the links in our docs](https://github.com/ronitrai27/Company_Of_AI/issues/42) | CI | GitHub Actions, Markdown |
| [Keep dependencies up to date](https://github.com/ronitrai27/Company_Of_AI/issues/43) | CI | GitHub, a little YAML |

Want something bigger? These need some experience:

| Issue | You will touch | Skills |
|---|---|---|
| [Show a clear message when 3D cannot start](https://github.com/ronitrai27/Company_Of_AI/issues/35) | The 3D office | React, a little Three.js |
| [Change the plants in the meeting room](https://github.com/ronitrai27/Company_Of_AI/issues/36) | The meeting room | Blender, basic Python, React |
| [Save and share your office design](https://github.com/ronitrai27/Company_Of_AI/issues/37) | The 3D office | React, TypeScript |
| [Test the document reader](https://github.com/ronitrai27/Company_Of_AI/issues/38) | Company documents | TypeScript, testing |
| [Test the main screens in a real browser](https://github.com/ronitrai27/Company_Of_AI/issues/39) | CI | Playwright, GitHub Actions |
| [Add health checks for the web app and voice](https://github.com/ronitrai27/Company_Of_AI/issues/44) | Docker | Docker Compose |
| [Add keyboard shortcuts](https://github.com/ronitrai27/Company_Of_AI/issues/45) | The 3D office | React, accessibility |

On hold until our own model support is ready: [local models such as Ollama](https://github.com/ronitrai27/Company_Of_AI/issues/15). Your ideas are welcome there already.

Pick one, comment on it, and follow [CONTRIBUTING.md](CONTRIBUTING.md). See also [all open issues](https://github.com/ronitrai27/Company_Of_AI/issues). Questions are welcome in issues too.

## A look inside

<div align="center">
<img src=".github/images/demo.gif" width="800" alt="A tour of the office: the agents, backgrounds, furniture, company settings and a team meeting">
</div>

## How it fits together

We are building Aikya in three planes, so that the part that does the work can never change the rules it works under.

| Plane | What is in it | |
|---|---|---|
| **Control plane**<br>Agents cannot modify it | Identity · Policies · Approvals · Budgets | |
| **Execution plane** | Temporal · Models · Tools · Sandbox | |
| **Learning plane** | Traces · Memory · Feedback · Optimization | |

In the picture below, every box has code in this repo today. Solid lines are connected, dashed lines are still to come.

```mermaid
flowchart LR
  web["Web app and 3D office<br/>Next.js, React Three Fiber"]
  voice["Voice calls<br/>Python, LiveKit"]
  gateway["Gateway<br/>Rust"]
  db[("Postgres<br/>row-level security")]
  memory["Agent memory<br/>Python"]
  sandbox["Sandbox controller<br/>Rust"]
  computers["Agent computers<br/>E2B"]
  runtime["Agent runtime<br/>Python, Temporal"]
  policy["Policy: permissions, secrets, budgets<br/>Rust"]
  apps["Your apps<br/>Composio"]

  web --> db
  web --> voice
  voice --> db
  web -.-> gateway
  gateway --> db
  runtime --> db
  runtime -.-> memory
  memory --> db
  runtime --> policy
  policy --> db
  policy --> apps
  policy -.-> sandbox
  sandbox --> computers
```

Three ideas shape the design:

- **One runtime, many roles.** Every agent runs on the same worker, tools and rules. What only one agent does lives in its own folder.
- **Your company's data stays yours.** Every company table is protected by row-level security in Postgres.
- **Agents ask first.** Anything external or hard to undo waits for your yes, unless you set it to Allow. You see the exact email or change, and accept or reject it.

| Folder | What |
|---|---|
| [`client/`](client/) | Next.js web app, 3D office |
| [`server/`](server/) | Rust gateway, policy server and sandbox controller |
| [`agent/agents/`](agent/agents/) | The agents and the tools they can use |
| [`agent/memory/`](agent/memory/) | Memory shared by all agents |
| [`agent/voice/`](agent/voice/) | Voice calls with your agents: say "Hey" and a name, and talk |
| [`shared/`](shared/) | Contracts shared by all languages |
| [`db/`](db/) | Postgres migrations |
| [`infra/`](infra/) | Docker, Blender scripts, E2B template, and the [Temporal worker](infra/workers/) that runs the agents |

Want the details? Start with [what Docker starts](SETUP.md), [the rules agents work under](Controle_plane.md), [how a voice call works](Voice_pipeline.md), [how a request gets in](server/README.md), [how a run works](infra/workers/README.md), [how agents use memory](agent/memory/README.md) or [the database](db/README.md).

## Contributing

Code, docs, design, bug reports and ideas all help. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and please follow the [code of conduct](CODE_OF_CONDUCT.md). Found a security problem? Report it privately, as described in [SECURITY.md](SECURITY.md).

## Licence

[Apache 2.0](LICENSE): use it, change it and ship it, also commercially. See [NOTICE](NOTICE).

## Running the company

The execution plane is live: a goal in, cards on the whiteboard, six workers (Riya, Karan, Sara, Dev, Maya, Simran) carrying them out through the FireBull engine, and a standup out. See [Execution_plane.md](Execution_plane.md).

```
python -m company run "ship the landing page this week"
python -m company morning           # fresh standup, read out loud (voice/*.mp3)
```

After the first round of work the manager (ROX) reads the whiteboard: blocked work gets a
retry card when another approach could work, thin results get follow-ups, done cards stay
done. Every card line in the standup carries its effort: steps taken and seconds spent.

- **Plan flow** (`company/flows.py`): every goal gets a plan file whose steps track their
  state (`[ ]`, `[→]`, `[✓]`, `[!]`). The planner opens the plan, finished work marks its
  step, follow-up cards join as new steps, and the standup shows the plan's progress.
- **Shared memory** (`company/memory.py`): the company remembers decisions and learnings
  across runs in one JSON file, recalls what fits the next goal for the manager, and never
  keeps two copies of one line.
- **Cron schedule** (`company/schedule.py`): five-field cron jobs over goals.

```
python -m company schedule add "30 22 * * *" "clear the whiteboard overnight"
python -m company schedule list
python -m company daemon
```

- **Shell that always runs** (`vendor/firebull/sandbox.py`): on a machine where no sandbox
  can start and no unprivileged user exists (a hosted runner, for example), a safe shell
  command runs directly with a plain environment (no API keys), after the same risk check
  as everywhere else. The company runner turns this on itself; set
  `COMPANY_SHELL_DIRECT=0` to turn it off.

## Contributors

Thank you to everyone who builds Aikya. Merge your first pull request and your face goes here too.

<!-- .github/workflows/contributors.yml adds new people here by itself -->
<a href="https://github.com/ronitrai27"><img src="https://github.com/ronitrai27.png?size=128" width="64" height="64" alt="ronitrai27" title="ronitrai27"></a>
<a href="https://github.com/sapeya-dev"><img src="https://github.com/sapeya-dev.png?size=128" width="64" height="64" alt="sapeya-dev" title="sapeya-dev"></a>
<a href="https://github.com/flaviomartil"><img src="https://github.com/flaviomartil.png?size=128" width="64" height="64" alt="flaviomartil" title="flaviomartil"></a>
<a href="https://github.com/shi1720"><img src="https://github.com/shi1720.png?size=128" width="64" height="64" alt="shi1720" title="shi1720"></a>
<a href="https://github.com/riya9900"><img src="https://github.com/riya9900.png?size=128" width="64" height="64" alt="riya9900" title="riya9900"></a>
<a href="https://github.com/imanhaikal"><img src="https://github.com/imanhaikal.png?size=128" width="64" height="64" alt="imanhaikal" title="imanhaikal"></a>
<a href="https://github.com/ssmurfgg04-gif"><img src="https://github.com/ssmurfgg04-gif.png?size=128" width="64" height="64" alt="ssmurfgg04-gif" title="ssmurfgg04-gif"></a>
<a href="https://github.com/Vishalattri2110"><img src="https://github.com/Vishalattri2110.png?size=128" width="64" height="64" alt="Vishalattri2110" title="Vishalattri2110"></a>
<a href="https://github.com/cigdemsehitoglu"><img src="https://github.com/cigdemsehitoglu.png?size=128" width="64" height="64" alt="cigdemsehitoglu" title="cigdemsehitoglu"></a>
<a href="https://github.com/EricJunior1"><img src="https://github.com/EricJunior1.png?size=128" width="64" height="64" alt="EricJunior1" title="EricJunior1"></a>
<!-- contributors:end -->
