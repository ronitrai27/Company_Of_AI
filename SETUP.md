# Setup

**One command starts the whole office.** Pick the one you need:

| You want to | Command | What it starts |
|---|---|---|
| Use Aikya | `docker compose up` | All six services, with the web app |
| Change the code | `docker compose watch policy worker voice` | Five services that restart when you save. You run the web app yourself with `pnpm dev`: [how](#change-the-code) |

Both also set up the database. This page says what that command starts, what each part does, and which keys switch on what.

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
                 └──► policy ──┬──► voice
temporal ──────────────────────┴──► worker
```

And this is how they work together when you ask an agent for something:

```
you ──► web ──► db ◄── worker ──► policy ──► your apps, web search
 │               ▲        │         (voice asks it too: is there money?)
 └──► voice ─────┘        └──► temporal   "step 3 is done, step 4 is next"
```

**Why separate services?** Each has one job and only the rights it needs. The worker talks to AI models but has no key of your apps. Policy has those keys but no AI model. You can stop the worker in the middle of a task and start it again: the agent goes on where it was.

Every port is open to your own computer only.

## Keys

The office opens without any key. Each key switches something on. Put them in a file named `.env` next to `compose.yaml`; [.env.example](.env.example) has all the names.

| Key | Switches on | Get it at |
|---|---|---|
| `OPENAI_API_KEY` | The GPT models, also on a call | [platform.openai.com](https://platform.openai.com) |
| `ANTHROPIC_API_KEY` | The Claude models, also on a call | [platform.claude.com](https://platform.claude.com) |
| `OPENROUTER_API_KEY` | Models you add from OpenRouter, also on a call | [openrouter.ai](https://openrouter.ai/keys) |
| `COMPOSIO_API_KEY` | Connecting your apps: Gmail, Notion, Google Docs and more | [platform.composio.dev](https://platform.composio.dev) |
| `SARVAM_API_KEY` | Sarvam's models (GLM 5.3, DeepSeek V4.1 Flash, Sarvam 105B), calling an agent, and hearing a voice before you choose it | [dashboard.sarvam.ai](https://dashboard.sarvam.ai) |
| `TAVILY_API_KEY` | Searching the web and the news | [tavily.com](https://tavily.com) |
| `FIRECRAWL_API_KEY` | Reading web pages. Also the backup for search | [firecrawl.dev](https://www.firecrawl.dev) |
| `SERPAPI_API_KEY` | Searching patents, and businesses on Google Maps | [serpapi.com](https://serpapi.com) |

A small `.env` looks like this:

```bash
OPENAI_API_KEY=your-key
COMPOSIO_API_KEY=your-key
SARVAM_API_KEY=your-key
```

Agents need a model: an OpenAI, Anthropic or Sarvam key, or a model you add. Choose the model on an agent's page.

**Add custom model** (at the end of that list) takes the address of a server that speaks OpenAI's chat format and the model's name there, such as `https://openrouter.ai/api/v1` and `z-ai/glm-5.3:free`. It is added only if it can call a tool, answer in JSON and read a prompt of about 25,000 tokens. Only `openrouter.ai` gets a key, so another address must work without one; from Docker, a server on your computer is `http://host.docker.internal:<port>/v1`. Set `CUSTOM_MODEL_PRICE_IN` and `CUSTOM_MODEL_PRICE_OUT` for a paid model, or budgets count it as free.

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

Two terminals. The first starts `policy`, `worker` and `voice`, and with them `db`, `temporal` and `migrate`. That is everything but the web app. It restarts a service by itself when you save its code:

```bash
docker compose watch policy worker voice
```

The second runs the web app, which reloads when you save:

```bash
cd client
pnpm install
pnpm dev
```

If the `web` service still runs, stop it first (`docker compose stop web`): both use port 3000. `pnpm dev` needs a `.env`, see [CONTRIBUTING.md](CONTRIBUTING.md#run-it-for-development).

What happens when you save:

| You changed | What restarts |
|---|---|
| Python in `agent/agents`, `infra/workers` or `agent/voice` | That service, in seconds. Work that was running goes on; a call that was open ends |
| Rust in `server/policy`, or a contract in `shared/` | Policy is compiled again first, which takes longer. The old one keeps working until the new one is ready |
| `.env` | Nothing by itself. Run `docker compose up -d` with the names of the services again |
| A new file in `db/` | Nothing by itself, because an applied migration can't be edited any more. When it is finished: `docker compose up migrate` |

Ctrl+C only stops the restarts: the services keep running, and `docker compose stop` stops them. Your data stays. To see what they say: `docker compose logs -f worker`. To run them in the background without the restarts: `docker compose up -d --build policy worker voice`.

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
| "Hey ROX" does nothing | Use Chrome, allow the microphone, and look for the green dot on the mic below the office. No mic there? `SARVAM_API_KEY`, or the key of the agent's model, is missing |
| A service keeps restarting | `docker compose logs` with its name says why |

Still stuck? [Open an issue](https://github.com/ronitrai27/Company_Of_AI/issues) with the output of `docker compose ps` and the last lines of the logs. Look through them first, and take out anything private.
