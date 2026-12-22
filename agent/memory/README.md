# agent/memory

The memory every agent imports, as `agent_memory`. Design and reasons: [docs/MEMORY.md](../../docs/MEMORY.md).

| File | What it does |
|---|---|
| `store.py` | `MemoryStore`: save, version, undo, record what happened |
| `search.py` | Find memories and past events, and rank them |
| `formation.py` | `form()`: turn a finished task and its feedback into memories. Load → ask → check → save |
| `validator.py` | Plain-code rules for what may become a memory |
| `prompts.py` | What the learning model and the checking model are told |
| `middleware.py` | Plugs it all into a LangGraph agent |
| `embed.py` | Text to vectors: OpenAI, or a free local model |
| `models.py` | Types |

Start with `middleware.py`, then `formation.py`.

Not built yet: nightly dreaming, learned skills, the Temporal workflow around `form()`.

## Use it in an agent

Add it to the agent's project with `uv add --editable ../../memory` (add `[local]` for the free embedding model).

```python
store = MemoryStore(os.environ["APP_DATABASE_URL"], OpenAIEmbedder())  # one per process
ctx = Ctx(tenant_id=..., agent_id=..., user_id=...)  # from the login, never from the model

agent = create_agent(llm, tools, system_prompt=persona, middleware=[MemoryMiddleware(store, ctx)])
result = agent.invoke({"messages": [("user", task)]})  # recalls first, can remember and search

# When the task ends, then in a background job:
episode = store.record_episode(
    ctx,
    key=run_id,
    goal=task,
    outcome="success",
    recall=recalled(result),
    trace=[s.model_dump() for s in sources_from_messages(result["messages"])],
)
form(store, llm, ctx, episode)

# When the founder corrects the work:
note = store.add_feedback(
    ctx, key=edit_id, source="founder", verdict="edited", episode=episode, note="Too long."
)
form(store, llm, ctx, episode, [note])
```

`human` messages count as the founder's words. If an agent's task text comes from a card, an email or another agent, build
the sources yourself with the right `trust`, and pass `can_remember=False`.

## Rules the code enforces

- A tenant never sees another tenant's memory (database), and agent, team and user scopes are checked in one place (`VISIBLE` in `search.py`).
- Web pages and emails can only become unused candidate facts, never behaviour.
- Every learned memory needs an exact quote from its source.
- Memories about permissions, approvals, budgets or credentials are refused.
- Something the founder said stays active until it is replaced. Everything can be rolled back.
- Every write is safe to retry with the same key.
