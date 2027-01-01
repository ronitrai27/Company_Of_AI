# Setup

**One command starts the whole office.** This page says what that command starts, what each part does, and which keys switch on what.

[Start](#start) · [What starts](#what-starts) · [Keys](#keys) · [Every day](#every-day) · [Change the code](#change-the-code) · [Something is wrong](#something-is-wrong)

## Start

You need [Docker](https://docs.docker.com/get-docker/) with Compose 2.24 or newer. Nothing else: Node, Python and Rust run inside Docker.

```bash
git clone https://github.com/ronitrai27/Company_Of_AI.git
cd Company_Of_AI
docker compose up
```

Open <http://localhost:3000/auth> and enter your name. The first start downloads and builds everything, so it takes a few minutes. Later starts are quick.

## What starts

Six services keep running, and one helper runs first and exits.

| Service | What it does | Built with | On your computer |
|---|---|---|---|
| `web` | The app you see: login, the 3D office, settings, the side panel | Next.js, React Three Fiber | <http://localhost:3000> |
| `worker` | Runs the agents, step by step | Python, LangGraph | no port |
| `policy` | The only way out for an agent. Holds the keys of your apps, and checks every call: allowed, within budget, accepted by you? | Rust | port 8090 |
| `voice` | Lets you call an agent and talk. [How it works](Voice_pipeline.md) | Python, LiveKit | ports 8091, 7880 to 7882 |
| `temporal` | Remembers where every run is, so work goes on after a crash | Temporal | <http://localhost:8233> shows every run |
| `db` | All your data: chats, runs, the whiteboard, settings, the audit log | Postgres 18, pgvector | port 5434 |
| `migrate` | Creates and updates the tables, then exits. "Exited (0)" is right | Python | |

They start in this order, each one when the ones it needs are ready:

```
db ──► migrate ──┬──► web
                 ├──► voice
                 └──► policy ──┐
temporal ──────────────────────┴──► worker
```

And this is how they work together when you ask an agent for something:

```
you ──► web ──► db ◄── worker ──► policy ──► your apps, web search
 │               ▲        │
 └──► voice ─────┘        └──► temporal   "step 3 is done, step 4 is next"
```

**Why separate services?** Each has one job and only the rights it needs. The worker talks to AI models but has no key of your apps. Policy has those keys but no AI model. You can stop the worker in the middle of a task and start it again: the agent goes on where it was.

Every port is open to your own computer only.

## Keys

The office opens without any key. Each key switches something on. Put them in a file named `.env` next to `compose.yaml`; [.env.example](.env.example) has all the names.

| Key | Switches on | Get it at |
|---|---|---|
| `OPENAI_API_KEY` | The agents can think. Without it they answer that it is missing | [platform.openai.com](https://platform.openai.com) |
| `COMPOSIO_API_KEY` | Connecting your apps: Gmail, Notion, Google Docs and more | [platform.composio.dev](https://platform.composio.dev) |
| `SARVAM_API_KEY` | Voices: calling an agent, and hearing a voice before you choose it | [dashboard.sarvam.ai](https://dashboard.sarvam.ai) |
| `TAVILY_API_KEY` | Searching the web and the news | [tavily.com](https://tavily.com) |
| `FIRECRAWL_API_KEY` | Reading web pages. Also the backup for search | [firecrawl.dev](https://www.firecrawl.dev) |
| `SERPAPI_API_KEY` | Searching patents | [serpapi.com](https://serpapi.com) |

A small `.env` looks like this:

```bash
OPENAI_API_KEY=your-key
COMPOSIO_API_KEY=your-key
SARVAM_API_KEY=your-key
```

Run `docker compose up -d` after a change, so the services read it. The file is in `.gitignore`; never commit it.

## Every day

| You want to | Command |
|---|---|
| Start in the background | `docker compose up -d` |
| See what is running | `docker compose ps` |
| Read what one service says | `docker compose logs -f worker` |
| Stop, and keep your data | `docker compose stop` |
| Get the newest version | `git pull`, then `docker compose up -d --build` |
| Set a new password | `docker compose exec web node scripts/reset-password.mjs` |
| **Delete everything**, also your data | `docker compose down -v` (there is no way back) |

## Change the code

Working on the web app? Start everything else in Docker, and the web app yourself, so it reloads when you save:

```bash
docker compose up -d --build worker voice
cd client
pnpm install
pnpm dev
```

`worker` and `voice` bring the services they need with them. If the `web` service still runs, stop it first (`docker compose stop web`): both use port 3000. `pnpm dev` needs a `.env`, see [CONTRIBUTING.md](CONTRIBUTING.md#run-it-for-development).

Changed the code of the worker, policy or voice? Run the first line again.

| Part | Read |
|---|---|
| Agents and their tools | [agent/agents](agent/agents/README.md) |
| Worker and Temporal | [infra/workers](infra/workers/README.md) |
| Policy server and gateway | [server](server/README.md) |
| Voice | [agent/voice](agent/voice/README.md) |
| Database | [db](db/README.md) |

## On a server

To run it day and night on your own domain with HTTPS, see [Run it on a server](README.md#quick-start) in the README. It adds `compose.server.yaml`: your own passwords, and one more service, `https`, the only one the internet can reach. Voice calls stay off there for now.

## Something is wrong

| What you see | What to do |
|---|---|
| "port is already allocated" for 3000 | Use another one: `WEB_PORT=3010 docker compose up` (PowerShell: `$env:WEB_PORT=3010; docker compose up`) |
| The same for 8090 | Set `POLICY_PORT` in the same way |
| The same for another port | Another program uses it. Stop that program and start again |
| An agent says a key is missing | Add it to `.env`, then `docker compose up -d` |
| "Hey ROX" does nothing | Use Chrome, allow the microphone, and look for the green dot on the mic below the office. No mic there? `SARVAM_API_KEY` is missing |
| A service keeps restarting | `docker compose logs` with its name says why |

Still stuck? [Open an issue](https://github.com/ronitrai27/Company_Of_AI/issues) with the output of `docker compose ps` and the last lines of the logs. Look through them first, and take out anything private.
