# The learning plane

**How the company keeps what it learns.** Three flows, all from work that already happened.

1. **Worker memory.** Every worker remembers and recalls through the engine (`remember`, `recall`), scoped to its own work. What a researcher found this week is what it recalls next week.
2. **The standups.** Every run writes one to `workspace/company/standups/<date>.md`: what got done, what is blocked and why. They are the archive; nothing is invented there, every line comes from a card's own result.
3. **The engine's self-review.** The engine keeps its failed and successful calls (`_remember_failure`, `_remember_success`) and checks its final answer against them, so a step that did not work cannot be dressed up as a win.

## Seeded entries

What the building of this plane itself taught, kept here the way the standups will be.

- **One engine, one copy.** The FireBull engine is vendored once under `vendor/firebull`, with its imports renamed and its workspace pointed at the repo root. It boots clean with all 53 tools; nothing was rebuilt from scratch.
- **A sync engine inside an async runtime.** One decide is one whole card: the engine's loop runs in a thread behind `asyncio.to_thread`, and the runtime's step model sees one finished step with a real answer.
- **Role limits live in the engine, not in prompts.** The `allow` list in the loop makes a persona's tool list real; a test proves a researcher's tools and an engineer's tools do not overlap into each other's hands.
