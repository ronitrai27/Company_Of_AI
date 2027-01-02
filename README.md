<div align="center">

<img src=".github/images/hero.jpg" width="900" alt="Clay AI agents on a flowery hill under the words Run a company of AI agents">

# Aikya

**The open-source company of AI agents.**<br>
Each one has a name, a voice, a job and a desk in your own 3D office.

[![CI](https://github.com/ronitrai27/Company_Of_AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ronitrai27/Company_Of_AI/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ronitrai27/Company_Of_AI)](https://github.com/ronitrai27/Company_Of_AI/releases/latest)
[![Licence: Apache 2.0](https://img.shields.io/badge/licence-Apache_2.0-blue.svg)](LICENSE)
[![Pull requests welcome](https://img.shields.io/badge/pull_requests-welcome-brightgreen.svg)](CONTRIBUTING.md)

<p>Aikya would not be possible without
<a href="https://github.com/sarvamai"><img src="https://github.com/sarvamai.png?size=48" width="20" height="20" align="top" alt=""> Sarvam</a>,
<a href="https://github.com/temporalio/temporal"><img src="https://github.com/temporalio.png?size=48" width="20" height="20" align="top" alt=""> Temporal</a>,
<a href="https://github.com/langchain-ai/langgraph"><img src="https://github.com/langchain-ai.png?size=48" width="20" height="20" align="top" alt=""> LangGraph</a>,
<a href="https://github.com/blender/blender"><img src="https://github.com/blender.png?size=48" width="20" height="20" align="top" alt=""> Blender</a>,
<a href="https://github.com/firecrawl/firecrawl"><img src="https://github.com/firecrawl.png?size=48" width="20" height="20" align="top" alt=""> Firecrawl</a> and
<a href="https://github.com/ComposioHQ/composio"><img src="https://github.com/ComposioHQ.png?size=48" width="20" height="20" align="top" alt=""> Composio</a>. Thank you!</p>

[Quick start](#quick-start) · [Make it yours](#make-the-office-yours) · [Setup guide](SETUP.md) · [Good first issues](#good-first-issues) · [How it fits together](#how-it-fits-together) · [Contributing](CONTRIBUTING.md)

<img src=".github/images/demo.gif" width="800" alt="A tour of the office: the agents, backgrounds, furniture, company settings and a team meeting">

</div>

## What's new

- **The Researcher is here:** real questions in, a report with its sources in your Vault.
- **The GTM tools are connected:** Gmail, Google Sheets, Notion, Google Calendar, Calendly, HubSpot, Apollo, Hunter, Fathom and Reddit.
- **Sarvam Token Factory:** GLM 5.3, DeepSeek V4.1 Flash and Sarvam 105B, next to the OpenAI and Claude models. A few checks remain.
- **OpenRouter:** add its models from any agent's page with **Add custom model**.

## What's next

- **GTM agent:** building it out.
- **Local models:** [Ollama](https://github.com/ronitrai27/Company_Of_AI/issues/15), LM Studio and vLLM.
- **Researcher:** fixes and the remaining phases.

## What we are building

You give your company a goal and a deadline in the evening. The Manager splits it into cards on a whiteboard, the other agents work through them overnight, and in the morning they tell you what got done in a spoken standup. Nothing is sent, posted or paid for until you approve it, unless you set that kind of action to Allow.

**Start with the Manager.** Type, or say "Hey" and its name. It reads your Gmail, Notion and Google Docs, searches the web, puts tasks on the whiteboard and asks before it sends anything. You see every step it took.

**Then give the Researcher a real question.** It splits the question into smaller ones, searches the web, papers, patents and laws, and keeps looking while something is missing. Every fact needs an exact quote from its page, and code checks that the quote is really there. You get a report with its sources, and what could not be proven says so. Ask for a PDF, Word, Markdown or text file, and it lands in your Vault. Choose neutral mode for a fast answer, or deep mode for a big decision.

**Ask the GTM agent to find leads.** It searches Google Maps, Apollo, Hunter, the web and Reddit at the same time, merges the doubles and saves the list as a CSV file in your Vault. It adds the ready ones to HubSpot, Google Sheets or Notion by itself, unless you set that to Never.

## Meet the team

<div align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset=".github/images/team-dark.webp">
<img src=".github/images/team.webp" width="800" alt="The seven furry agents: Manager, Product manager, GTM, Researcher, Engineer (SRE), Customer success, and RevOps and finance.">
</picture>
</div>

## Make the office yours

<div align="center">
<img src=".github/images/looks.webp" width="900" alt="The same office in four looks: Cozy with brick walls, Night with navy panels and a marble floor, Jungle with wood and plants, Minimal with grey tiles">
</div>

Put on a ready-made look with one click: **Cozy, Night, Minimal or Jungle**. Or build your own: walls, floor, sofas, plants, paintings, drinks, the vault and the background, also with your own picture.

**Share it.** Your office becomes a short code that starts with `AIKYA-`, or a file. Whoever pastes it in **Import design** gets an office that looks like yours. Made a good one? Post the code in [Discussions](https://github.com/ronitrai27/Company_Of_AI/discussions).

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer. No API keys and no `.env` file.

```bash
git clone https://github.com/ronitrai27/Company_Of_AI.git
cd Company_Of_AI
docker compose up
```

Open <http://localhost:3000/auth> and enter your name. You are the owner of this office; a password is optional on your own computer. To have the Manager answer, put `OPENAI_API_KEY` in a `.env` file; to talk to it, add `SARVAM_API_KEY` too. The first run downloads and builds, so it takes a few minutes. Stop it with `Ctrl+C`; your data is kept.

That one command starts six services: the web app, the worker that runs the agents, the policy server, the voice server, Temporal and Postgres. **[SETUP.md](SETUP.md) explains each one**, which key switches on what, and what to do when something is wrong.

**Don't want to build?** This runs the ready-made images of the [newest release](https://github.com/ronitrai27/Company_Of_AI/releases/latest) instead:

```bash
docker compose -f compose.yaml -f compose.images.yaml up
```

**Changing the code?** Use this one instead. It starts five services (the worker, the policy server, the voice server, Temporal and Postgres), sets up the database, and restarts a service by itself when you save its code:

```bash
docker compose watch policy worker voice
```

Then start the web app in a second terminal: `cd client`, `pnpm install`, `pnpm dev`. The first time it needs a `.env`: [CONTRIBUTING.md](CONTRIBUTING.md#run-it-for-development) has the steps.

<details>
<summary>Optional keys, another port, and safety</summary>

- Voice calls and voice previews need `SARVAM_API_KEY` in a `.env` file next to `compose.yaml`. See [.env.example](.env.example).
- The agents think with `OPENAI_API_KEY`, in the same file.
- The Claude models need `ANTHROPIC_API_KEY`, there too. Sarvam's GLM 5.3, DeepSeek V4.1 Flash and Sarvam 105B need `SARVAM_API_KEY`, and you can add models from OpenRouter with `OPENROUTER_API_KEY`.
- The Researcher needs `TAVILY_API_KEY` to search and `FIRECRAWL_API_KEY` to read pages, and `SERPAPI_API_KEY` for a full patent search.
- The GTM agent's Google Maps search needs `SERPAPI_API_KEY`, and its web search `TAVILY_API_KEY`. Apollo, Hunter and HubSpot are connected like other apps.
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
for name in DB_PASSWORD APP_DB_PASSWORD AUTH_DB_PASSWORD WORKER_DB_PASSWORD; do echo "$name=$(openssl rand -hex 32)" >> .env; done
docker compose up -d --build
docker compose logs web
```

The logs show a link to set up your office. It works once: choose a name and a password there. HTTPS is set up for you, and everything starts again after a reboot. Voice calls run on your own computer. Do this before the first start: a database made without these passwords keeps the public ones.

</details>

## Good first issues

New here? Each of these is small, needs no paid API key, and says when it is done.

| Issue | You will touch | Skills |
|---|---|---|
| [Write a backup and restore guide](https://github.com/ronitrai27/Company_Of_AI/issues/34) | The README | A little Docker, clear writing |
| [Keep dependencies up to date](https://github.com/ronitrai27/Company_Of_AI/issues/43) | CI | GitHub, a little YAML |

Want something bigger? These need some experience:

| Issue | You will touch | Skills |
|---|---|---|
| [Show a clear message when 3D cannot start](https://github.com/ronitrai27/Company_Of_AI/issues/35) | The 3D office | React, a little Three.js |
| [Change the plants in the meeting room](https://github.com/ronitrai27/Company_Of_AI/issues/36) | The meeting room | Blender, basic Python, React |
| [Test the document reader](https://github.com/ronitrai27/Company_Of_AI/issues/38) | Company documents | TypeScript, testing |
| [Test the main screens in a real browser](https://github.com/ronitrai27/Company_Of_AI/issues/39) | CI | Playwright, GitHub Actions |
| [Add health checks for the web app and voice](https://github.com/ronitrai27/Company_Of_AI/issues/44) | Docker | Docker Compose |
| [Add keyboard shortcuts](https://github.com/ronitrai27/Company_Of_AI/issues/45) | The 3D office | React, accessibility |

Pick one, comment on it, and follow [CONTRIBUTING.md](CONTRIBUTING.md). See also [all open issues](https://github.com/ronitrai27/Company_Of_AI/issues). Questions are welcome in issues too.

## How it fits together

We are building Aikya in three planes, so that the part that does the work can never change the rules it works under.

| Plane | What is in it | |
|---|---|---|
| **Control plane**<br>Agents cannot modify it | Identity · Policies · Approvals · Budgets | |
| **Execution plane** | Temporal · Models · Tools · Sandbox | |
| **Learning plane** | Traces · Memory · Feedback · Optimization | |

In the picture below, every box has code in this repo today. Solid lines are connected, dashed lines come next.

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

Want the details? Start with [what Docker starts](SETUP.md), [the rules agents work under](Controle_plane.md), [how a voice call works](Voice_pipeline.md), [how a request gets in](server/README.md), [how a run works](infra/workers/README.md), [how the Researcher works](agent/agents/README.md#the-researcher), [how agents use memory](agent/memory/README.md) or [the database](db/README.md).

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
<a href="https://github.com/imanhaikal"><img src="https://github.com/imanhaikal.png?size=128" width="64" height="64" alt="imanhaikal" title="imanhaikal"></a>
<a href="https://github.com/ssmurfgg04-gif"><img src="https://github.com/ssmurfgg04-gif.png?size=128" width="64" height="64" alt="ssmurfgg04-gif" title="ssmurfgg04-gif"></a>
<a href="https://github.com/Vishalattri2110"><img src="https://github.com/Vishalattri2110.png?size=128" width="64" height="64" alt="Vishalattri2110" title="Vishalattri2110"></a>
<a href="https://github.com/cigdemsehitoglu"><img src="https://github.com/cigdemsehitoglu.png?size=128" width="64" height="64" alt="cigdemsehitoglu" title="cigdemsehitoglu"></a>
<a href="https://github.com/EricJunior1"><img src="https://github.com/EricJunior1.png?size=128" width="64" height="64" alt="EricJunior1" title="EricJunior1"></a>
<a href="https://github.com/aaravmalik128"><img src="https://github.com/aaravmalik128.png?size=128" width="64" height="64" alt="aaravmalik128" title="aaravmalik128"></a>
<!-- contributors:end -->
