# workers

Runs the agents. Every piece of work is a **run**: one row in `runs`, one Temporal workflow, a line in `run_steps` for every step.
Three agents or thousands: each run is on its own. One can crash, wait or be stopped, and the others don't notice.

| File | What it does |
|---|---|
| `worker.py` | Starts everything. Two queues: `interactive` for chat, `background` for the rest, so a reply never waits behind long work |
| `dispatcher.py` | Sees new rows in `runs` and starts their workflow. Passes on Stop and the founder's Accept or Reject |
| `workflow.py` | The loop of one run: decide, use tools, decide again, answer. Only ids, no data |
| `steps.py` | What the loop does, saved in Postgres when it starts and when it ends |
| `live.py` | Brings every word and thought of a model to the screen the moment it comes |
| `context.py` | What an agent gets to know before it decides (chat, whiteboard, company), and where `add_card` saves a card |
| `ask.py` | Ask the Manager something from the terminal |
| `database.py` | Postgres, always as one company, as `worker_user`: it can save work, not change what agents may do |

The agents themselves are in `agent/agents/`, one folder each. What an agent is to the worker: `agent/agents/shared/run.py`.
`MayNotGoOn` (policy says no, or OpenAI has no money left) ends the run at once, and the founder reads why.

Who owns what: Temporal knows **where** a run is, Postgres holds **everything else**. Temporal never sees a message or an email.

## Run it

Everything behind the web app with one command, from the repo root: Postgres, migrations, Temporal, the policy server and
this worker. `OPENAI_API_KEY` and the app keys come from `.env`.

```
docker compose up -d --build worker voice
docker compose logs -f worker
```

Then `cd client; pnpm dev`. Changed something in `agent/`, `infra/workers/` or `server/`? The same command again.

Without Docker for the worker: `docker compose stop worker`, then `cd infra/workers; uv run worker.py`.
Kill it in the middle and start it again: each run goes on from its last finished step.

Temporal Cloud instead of local: `TEMPORAL_ADDRESS`, `TEMPORAL_NAMESPACE` and `TEMPORAL_API_KEY` in `.env`.

## Every word at once

```
model -> brain.py (stream) -> live.py -> Postgres NOTIFY `words` -> web app -> browser
                                 \-> once a second the text so far, into the row of the step
```

NOTIFY is fast but forgets: who is not listening misses it. The row is slow but stays. Together a page that opens in the
middle of an answer starts from the row and goes on with the live words. Every piece says at which character it belongs, so a
lost or doubled piece never shows as wrong text (`withWords` in `client/src/modules/activity/story.ts`).

What stays of every step: the reasoning summary, the tools with what came back, tokens (and how many of them were thinking), the
time to the first word and the time it took. OpenAI never gives out the reasoning itself, only a summary, and not for every thought.

## Waiting for the founder

Policy answers `needs_approval`, LangGraph's `interrupt` stops the tool in the middle, and `use_tool` returns how long it may
wait. The step and the run are now `waiting`. The workflow sleeps: no worker is busy, for days if it has to, and a restart
changes nothing. An answer in `approvals` wakes it (`decided`), and the same step runs again from its beginning with the same
`call_id`. Policy then lets it through, or says why not, and the agent reads that like any other answer.

The next chat message does not wait for it. That run is told what still waits, so nothing is asked twice.

## A step can run twice

If the worker dies after a tool did its work but before that was saved, the tool runs again. So every tool must be safe to repeat:
it gets the same `call_id` each time, and `server/policy` answers a repeated call from what it saved.

Later here: nightly memory work (`reflect`), the morning standup, cost totals.
