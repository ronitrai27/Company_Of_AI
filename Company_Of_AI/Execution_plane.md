# The execution plane

**How the work actually happens.** The control plane says who may do what ([Controle_plane.md](Controle_plane.md)). This plane is the doing: a goal comes in, the company plans it into cards, six workers carry the cards out, and the founder reads what happened.

## The pipeline

```
goal ──▶ plan ──▶ cards on the whiteboard ──▶ workers (one per card) ──▶ results ──▶ standup
```

**The plan.** `company/planner.py` turns the founder's goal into at most three cards, each with a role, a goal, and done-when conditions. The same shape the Manager writes through `add_card` ([agent/agents/manager/card.py](agent/agents/manager/card.py)), decided here by the engine's model so the company runs without the policy server.

**The whiteboard.** `company/board.py` keeps the cards and their states (`open`, `working`, `done`, `blocked`, `cancelled`) in a file under `workspace/company/`. The schema matches the database table, so the server can adopt it.

**The workers.** `company/personas.py` holds the six: **Riya** (product), **Karan** (research), **Sara** (go-to-market), **Dev** (engineering), **Maya** (customer success), **Simran** (finance). `company/bridge.py` runs each card through the engine, `vendor/firebull/loop.py`, in one decide: the engine plans, uses its tools, and comes back with the answer. Every card gets its own crash-safe state file, so a killed worker continues where it stopped.

## What each worker may touch

Nobody picks their own tools. Each persona carries a list, and the **engine enforces it**: a tool outside the list returns a `FAILED` result, so a role keeps to its own work ([vendor/firebull/loop.py](vendor/firebull/loop.py), the `allow` list). Researchers browse and write findings; GTM drafts outreach and waits for approval to send; engineering gets the sandbox and the repo; finance reads, reports, and never moves money.

## Governance

Every task carries the control-plane rules with it (`company/personas.py`): no spending, no subscribing, no signing, no commitment without the owner's yes; private details stay private; what could not be verified is said so. The engine's approval gate stays on top of all of it.

## Running it

```
python -m company run "ship the landing page this week"   # plan, work, standup
python -m company overnight                               # another try on every open card, then the standup
python -m company status                                  # the whiteboard
python -m company standup                                 # the report of what the team did
```

Without the server: the board is a file, the engine reads its own `.env` (`LLM_API_KEY`). With the server up, the same workers register in [infra/workers/worker.py](infra/workers/worker.py) (`COMPANY_WORKERS`, on by default), and the whiteboard is the Postgres one.

## What still belongs to the server

Linked apps (Gmail, Google Docs, Notion) stay behind the policy server and the worker role ([db/0011_worker_role.sql](db/0011_worker_role.sql)). The spoken standup has its hook in [agent/voice/](agent/voice); today the standup is a written report in `workspace/company/standups/`.
