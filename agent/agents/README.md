# agent/agents

The agents. **One folder per agent, and `shared/` for everything they have in common.**

| Folder or file | What is in it |
|---|---|
| `manager/` | The Manager. The only agent that works today |
| `shared/` | Used by every agent: `brain.py` (every model call, word by word), `live.py` (how words get out), `tools/` (Gmail, Notion, Google Docs, web), `loop.py` (working with tools), `run.py` (what the worker and an agent tell each other) |
| `team.py` | Which agent does the work of which role |

An agent's folder never imports from another agent's folder. Two agents need the same thing? It moves to `shared/`.

## The Manager

| File | What it does |
|---|---|
| `agent.py` | One step at a time: what to do next. Start reading here |
| `route.py` | Decides the way of a message: answer, ask back, quick job or card |
| `prompts.py` | Every word the model is told |
| `card.py` | The `add_card` tool: checks what the model wrote, and says what happened |

```
message -> route -> answer     from the chat, the company and the whiteboard. Not clear at all? Then it asks
                 -> quick job  a few look-ups, or ONE change. More than that becomes a card
                 -> card       add_card(title, goal, done when, deadline, role)
                                 | from here on no model, only code
                                 v
                               saved in Postgres -> the Manager walks to the whiteboard and writes it -> says so
```

- Three things start at the same moment: which apps are connected, the route, and an answer. The answer is held back until the
  route says that one is needed (`Held`), so nobody waits for the route first. When it is not needed, it is thrown away: that
  costs some tokens and no time.
- "In detail, please" is judged together with the chat, not alone.
- An answer comes without thinking first (fastest). Quick jobs and cards think a little, and their summary is shown.
- A question gets no tool that can change something, and never becomes a card.
- A card waits on the whiteboard until an agent can take it. The Manager never says that it has begun.
- For every message it is told which apps are connected **at that moment**: policy asks Composio (`Policy.linked`). No prompt names an app. A new app
  with tools: one line in `GOOD_FOR` in `shared/tools/__init__.py`.
- A part that needs an app which is not connected stays out of the card, and the founder hears it.

An agent has no access to the database. `infra/workers/context.py` puts together what it has to know, and saves the card.
It also keeps nothing in memory: every step is built again from the saved ones, so a crash loses nothing.

## A new agent

1. A folder with its name, for example `gtm/`, with a class that has `decide` and `use` (`shared/run.py`).
2. Its line in `make_team` in `infra/workers/worker.py`, and its package in `pyproject.toml`.
3. Its tools in `shared/tools.json`.
