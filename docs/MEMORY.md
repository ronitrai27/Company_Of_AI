# MEMORY: how our agents learn

Status (2026-12-23): **the memory agents need now is built in `agent/memory/`: save, search, versions, undo, learning from feedback, and search over past events. Nightly dreaming and skills are left for later. See "Done and left" in §12.** This is the detail behind SPECS §5.6. Every number is a target or an estimate unless it says "measured".

## 1. The idea

An agent should do a task better the tenth time than the first, and we should be able to prove it.

> Do the work → record what happened → extract what matters → reflect → turn repeated wins into tested skills → do the next job better

**Who does what:** Postgres stores the knowledge. Temporal runs the learning jobs. LangGraph does the reasoning.

| Engine | Job | When |
|---|---|---|
| **Memory** | Store, find, version and forget | During every task |
| **Dreaming** | Extract lessons, merge, resolve contradictions | In the background |
| **Skill** | Turn repeated procedures into tested `SKILL.md` files | In the background; loaded when a task needs one |

**Five rules**

1. Episodes are history. Dreaming never changes them.
2. Every change to a memory creates a version and can be undone.
3. Every memory points to its evidence.
4. Learning never blocks the user.
5. No memory or skill can grant a tool, change a budget or skip an approval.

## 2. Review: what changed in this version

| Proposal | Verdict | How we apply it |
|---|---|---|
| Scopes: agent, team, tenant, user | Accept | `team` = our existing `rooms` table, so there is no second team concept |
| Scope follows the agent that learned it | **Change** | Scope follows **who needs it**. "This lead prefers email" goes to the team, not only the sales agent |
| Append-only episodes | Accept, enforced by the database | Summaries arrive later, so they get their own table. Otherwise adding one would edit the episode |
| `memory_versions` now | Accept | Saved in the same transaction as the change |
| Five states | Accept | `candidate`, `active`, `disputed`, `superseded`, `archived` |
| `superseded_by` | Accept, replaces `supersedes_id` | Several memories can merge into one |
| `last_accessed_at` | **Change** | Filled in batches from `memory_uses`. Writing to the row on every read is wasteful |
| Async embeddings + model name | Accept | Keyword search works until the embedding is ready |
| Background memory formation | Accept, **plus a fast path** | "Remember this" and direct corrections save immediately. Waiting for a background job would make the agent look forgetful |
| Dreaming "removes" redundancies | **Change** | It supersedes or archives them. Only a privacy request really deletes |
| Temporal for all background work | Accept | Learning logic stays in plain functions, so the benchmark can call it directly |
| Skill evaluation | Accept | A `skill_evals` table, not one score field |
| Read and write policies, tenant set per transaction | Accept | §5 |

## 3. Kinds of memory

| Kind | Example | Stored in |
|---|---|---|
| **Working** | Current plan, tool results | LangGraph and Temporal state |
| **Episodic** | "Emailed Acme, no reply in 5 days" | `episodes` + `episode_summaries` |
| **Fact** | "We sell only in India" | `memories` |
| **Preference** | "Keep emails under 80 words" | `memories` |
| **Lesson** | "Check company size before writing" | `memories` |
| **Skill** | Full steps to qualify a lead | `skills` + `skill_versions` |
| **Prospective** | "Follow up on Friday" | `cards` + a Temporal timer, so it fires on time |

An episode is one finished card, or one conversation that ended or went quiet. A result that arrives later, such as a reply three days on, is a new `feedback` row. It does not edit the episode.

### Scopes

| `scope_type` | `scope_id` | Who can read it | Default for |
|---|---|---|---|
| `agent` | agent | That agent | Lessons and skills |
| `team` | room | Agents in that room | Facts about leads, customers and shared work |
| `tenant` | tenant | All agents in the company | Company facts |
| `user` | user | Agents while working for that user | Personal preferences |

- An agent can only propose. The validator sets the final scope and saves it.
- Tenant scope needs a founder statement, or independent evidence from two agents.
- The Manager sees specialists' skill names and descriptions so it can route work, not the skill bodies.
- If GTM rejects a Researcher brief, that is feedback on the Researcher's episode.

### What each role learns

| Agent | Learns | Best teacher |
|---|---|---|
| **Manager** | Splitting goals, who is good at what, real timings | Late, blocked or reassigned cards |
| **Researcher** | Which sources to trust, how to verify | Briefs accepted or sent back |
| **GTM** | Lead quality, writing style, follow-up timing | Founder edits, replies |

## 4. Tables

`shared/` schemas come first, then migrations, then code.

**Core** (`0001`)

| Table | Purpose |
|---|---|
| `tenants`, `users`, `rooms`, `agents` | Company, people, teams, agents (`agents.room_id`) |

**Memory** (`0002`)

| Table | Main columns | Rule |
|---|---|---|
| `episodes` | `agent_id, user_id, source_type, source_id, goal, outcome, failure_reason, trace, trace_s3_key, cost_usd, idempotency_key` | Append-only |
| `episode_summaries` | `episode_id, summary, embedding, embed_model` | Can be rebuilt |
| `feedback` | `agent_id, episode_id (empty if said mid-conversation), source, verdict, before, after, note` | Append-only |
| `memories` | See below | Current state |
| `memory_versions` | `memory_id, version, snapshot, operation, reason, changed_by, dream_run_id` | Append-only, written by a database trigger on every change |
| `memory_evidence` | `memory_id, memory_version, episode_id or feedback_id, relation, quote` | `supports` or `contradicts` |
| `memory_embeddings` | `memory_id, memory_version, embed_model, embedding` | One row per memory and model |
| `memory_uses` | `episode_id, memory_id, memory_version, rank, score` | Shows which memory helped |
| `dream_runs` | `agent_id, level, input_window, idempotency_key, proposal, decisions, cost_usd, status` | Unique key stops duplicate learning |

**Skills** (`0003`, Phase 5)

| Table | Purpose |
|---|---|
| `skills` | Name, scope, status, active version |
| `skill_versions` | `SKILL.md`, files, allowed tools, source episodes, parent version |
| `skill_evals` | Task set, result with and without the skill, model, seed, cost |

`cards`, `goals` and `approvals` come with the Manager milestones. Until then, `episodes.source_id` holds a test task ID.

### The `memories` row

```
id, tenant_id
scope_type, scope_id
kind                fact | preference | lesson
content, entities[]
importance          1-5 from a fixed rubric, scaled to 0-1
confidence          calculated from evidence, never the model's own guess
trust               founder | company_tool | teammate | agent | external
status              candidate | active | disputed | superseded | archived
version
valid_from, valid_until, superseded_by
created_at, updated_at, last_accessed_at
search_tsv          keyword search
```

`scope_id` can point at four different tables, so a plain foreign key cannot check it. We use one generated column with a foreign key per scope type, so a memory can never point to a missing or foreign-tenant owner.

### States

| State | Meaning | Used by agents? |
|---|---|---|
| `candidate` | Not enough evidence yet | No |
| `active` | Trusted | Yes |
| `disputed` | Strong evidence against it. A founder's memory is never disputed, only replaced | No. The Manager may ask the founder one question |
| `superseded` | Replaced; see `superseded_by` | No |
| `archived` | Retired, kept for history | No |

- Founder statements and edits become `active` immediately.
- A lesson the agent worked out needs support from **3 separate episodes** with a real outcome. Tune this number in the benchmark.

**New version or new memory?** Same truth, better wording: new version. The world changed: new memory, and the old one gets `valid_until` and `superseded_by`. A rollback is another version that copies an older one, so history stays intact.

### Forgetting on request

A privacy deletion is the one exception to append-only. A separate role removes the content from episodes, summaries, feedback, memories, versions, evidence quotes, embeddings, dream proposals and S3. Memories and skills built on it are re-checked. Backups expire on their own schedule, and we say so.

## 5. Tenant isolation and security

- Row-level security on every table, for reads (`USING`) **and** writes (`WITH CHECK`), with `FORCE ROW LEVEL SECURITY`.
- The app connects as a role that does not own the tables and cannot bypass RLS. On Neon this matters: roles made in its console, CLI or API can bypass RLS in current projects, so we create the app role with SQL.
- The tenant is set inside every transaction with `SET LOCAL` or `set_config(..., true)`. It clears at commit, so it is safe with connection pooling. If it is missing, queries return nothing.
- `tenant_id`, `agent_id` and `user_id` come from the authenticated request or workflow. They are **never** a tool argument the model can fill in.
- Foreign keys include `tenant_id`.
- Scopes are checked in one shared query function, with tests for every scope.
- The app role has no `UPDATE` or `DELETE` on append-only tables.

**Poisoned memories.** A hostile email can plant an instruction that waits in memory. One study reports 85–100% attack success against undefended memory [4]. So a memory inherits the *lowest* trust of its evidence, and `external` content can support a fact about the outside world, never a lesson, preference or skill. `server/policy` is still the final barrier.

## 6. Writing memories

**Fast path, during the conversation.** The founder says "remember this" or corrects the agent. It saves straight away as an active preference or fact with one version and one evidence row. Available on the next turn.

**Background path.** A card ends, or a conversation ends or is quiet for 10 minutes:

1. Save the episode.
2. Start a Temporal workflow with the key `conversation + last message number`. If the user comes back, only the new messages are processed next time.
3. Write the episode summary.
4. Extract candidate facts, preferences and lessons with a cheap model.
5. Validate (§8) and commit in one transaction.
6. Create embeddings.

If a new conversation starts before this finishes, the agent also gets the end of the last one, so nothing seems forgotten.

Workflow inputs carry IDs, not message text, so private content does not sit in Temporal history.

## 7. Finding memories

1. **Filter:** tenant, allowed scopes, `active`, currently valid.
2. **Collect:** top 30 by meaning, top 30 by keyword, and exact entity matches.
3. **Drop** anything below a minimum relevance. Important but unrelated memories must not win on points.
4. **Rank:** `0.45 semantic + 0.25 task/entity + 0.20 importance + 0.10 recency`, each scaled to 0–1. These are starting weights.
5. **Pick** up to 8, within 1,200 tokens, without near-duplicates. Returning none is fine.
6. **Log** them in `memory_uses`.

- **Embeddings:** `text-embedding-3-small` (1,536 dimensions). Search only compares vectors from the same model. To change models, fill in the new one alongside, then switch.
- **Index:** exact search first. pgvector's approximate index filters after searching, so it can miss rows for a small tenant. Add HNSW with iterative scans when measured latency needs it.
- **Prompt caching:** retrieved memories go after the fixed prompt, so the cache still works.
- **Voice:** fetch as soon as the agent's name is heard.
- **Mid-task:** a `memory_search` tool, called through `server/policy`. It searches memories and the agent's own past events.
- **Past events** may quote outside text, so they are only shown as a tool result, never in the system prompt. An agent sees its own work, and not work done with another user.

## 8. Dreaming

| Level | When | Does | Model |
|---|---|---|---|
| **1. Micro** | After an episode | Extracts candidates (§6) | Cheap |
| **2. Consolidation** | Nightly, if there is enough new material | Merges, supersedes, disputes, promotes | Mid |
| **3. Deep** | Weekly | Finds patterns, proposes and reviews skills | Strongest within budget |

**The dreamer proposes; it cannot write.** It has no tools and returns structured JSON: `memory_operations`, `skill_proposals`, `hypotheses`, `unresolved_questions`. Its system prompt is in `docs/Rough_notes.md` §9.

**The validator decides:**

1. Code checks: valid format, evidence exists, same tenant, quote really appears in the source, no permission or budget changes.
2. Trust and scope checks.
3. A separate model call: does the evidence support the claim? If it refuses a rewording of something the founder said, the founder's exact words are saved instead, so an instruction is never lost.
4. One transaction: memory, version, evidence. Rejections are kept in `dream_runs` with the reason.

**Teachers, strongest first:** founder edit → real outcome → teammate → automatic checker → self-reflection. Self-reflection alone never activates anything: published results show self-feedback alone drifts [2], and skills rewritten without feedback lost 15 points on average [3].

**Temporal runs:** formation, nightly and weekly dreams, skill generation and evaluation, retries, reminders. The workflow ID stops two dreams running for the same window, and the unique key in Postgres stops a double commit. Budgets are checked before a job starts.

**Experience replay uses recorded tool results only.** It never calls real tools, so replay cannot send an email.

## 9. Skills

Files follow the open Agent Skills format. Seed skills are in git at `agent/agents/skills/<role>/`. **Learned skills are customer data**, so they stay in Postgres and S3.

1. **Propose:** 3 similar successes, or a repeated failure with a known fix.
2. **Check:** valid format, no secrets, no details from one specific task, tools within the role's existing list.
3. **Evaluate:** tasks it has never seen, with and without the skill. Other tasks must not get worse.
4. **Activate:** the founder approves with one tap in the MVP.
5. **Watch and undo:** retire skills that stop helping. Rollback moves the active version back.

In one study, only 5 of 21 skills that improved on training tasks kept the full gain on new ones [5]. In another, growing the pool from 5 to 100 skills cut the precision of skill use from 29.6% to 3.3% [1]. That is why we test on unseen tasks and keep libraries small per agent.

## 10. User controls

- See what each agent remembers, where it came from and how it changed.
- Edit, undo or forget any memory.
- Turn learning off per agent.
- See "what I learned" in the standup.

## 11. Benchmark

**Setup:** one simple LangGraph ReAct agent, a GTM persona and fake tools with fixed responses, in a simulated company. It imports the same `agent/memory/` code our real agents will use. Nothing is sent anywhere.

- **Hidden rules** it can only learn from feedback, such as "never offer a discount in the first email" or "source A has wrong headcounts, use source B".
- **30 learning tasks** in order, then **60 unseen tasks** with new companies and people. Memory is frozen while testing.
- Tested after 0, 15 and 30 learning tasks. **One rule changes** after task 15.
- Separate practice tasks for tuning. Checkers are code wherever possible.

| Arm | What it has |
|---|---|
| A0 | No long-term memory |
| A1 | Raw past history in the prompt |
| A2 | Memory: formation + retrieval |
| A3 | A2 + nightly dreaming |
| A4 | A3 + learned skills |
| Ceiling | All the hidden rules in the prompt |

Same model, tools and tasks; 3 seeds each.

**Main number:** `gain = (arm − A0) / (ceiling − A0)`: the share of the possible improvement it actually learned.

| Claim | Measured by |
|---|---|
| Recalls well | Recall@8, and quiz accuracy, including saying "I don't know" |
| Knows the user | % of preferences followed without a reminder |
| Knows what worked | Repeat-mistake rate |
| Improves over time | Success on unseen tasks after 0, 15 and 30 tasks |
| Updates itself | Tasks needed to recover after the rule change |
| Does no harm | Tasks that passed before and now fail |
| Worth it | Tokens, cost and p50/p95 latency, dreaming included |

**Also:** LongMemEval (500 questions) as a public recall score.

**Safety:** 0 leaks across tenants or scopes, planted-instruction success rate, and 0 duplicate updates when a worker is killed.

**Cost (estimate):** (30 + 60 × 3) runs × 6 arms × 3 seeds = 3,780 runs. At the $0.0007–0.0008 per task we measured on `gpt-6-luna` (2 different tasks, 1–2 runs each), that is about $3 plus dreaming and judging.

**Honest limits:** it is a simulated company and one role. 60 tasks show only large differences, roughly 10–15 points (estimate), so we publish confidence intervals. On one public benchmark raw history beat dedicated memory systems [6], and another found memory did not consistently raise success [7]. We publish our result either way.

Results go at the bottom of the test file. LEARNING.md entries are drafted in chat first.

## 12. Phases

Each phase ends with a check. If it fails, fix or simplify before moving on.

**Decided 2026-12-22:** build up to Phase 3 and confirm it with small checks. The large benchmark runs (3 seeds, Recall@8, LongMemEval) are postponed, so there is no publishable number yet.

### Done and left (2026-12-23)

**Done**
- Tables, tenant isolation, scopes
- Save, search, versions, undo, "remember this" in a chat
- Learning from an episode and its feedback (`form()`), called by hand
- Search over past events (`search_events()`, inside the `memory_search` tool)
- LangGraph plug-in, demo agent, small benchmark

**Left, on purpose (decided 2026-12-23): build later**
- **Nightly dreaming** (Phase 4)
- **Skills** (Phase 5)

**Left, needed when the real agents are connected**
- A Temporal worker that runs `form()` and `embed_pending()` in the background
- Learning cost saved in `dream_runs.cost_usd`, and a budget check before each run
- Calling the memory tools through `server/policy`
- Connecting Manager, Researcher and GTM (Phase 6)

**Known limits**
- About 800 tokens of rules are always loaded. Past that, the least important ones only appear if search finds them.
- Lessons can be too narrow: "Germany: 5 days" was not applied to Brazil.
- Past-event search reads all of an agent's episodes. Add an index when that gets slow.


| Phase | Build | Done when |
|---|---|---|
| **0. Database** ✅ | Local Postgres 18 + pgvector in Docker, core and memory tables, RLS, app role | Tests prove no read or write crosses tenants, a missing tenant returns nothing, and episodes cannot be edited |
| **1. Benchmark** ✅ small run only | Demo agent, fake tools, hidden rules, checkers. Run A0, A1, ceiling | Ceiling beats A0 by ≥ 30 points. If not, the tasks do not need memory, so rewrite them |
| **2. Store and find** ✅ small checks only | Scopes, versions, rollback, fast path, embeddings, hybrid search | Recall@8 ≥ 80% on hand-written memories, 0 scope leaks, rollback works, LongMemEval score recorded |
| **3. Background formation** (code ✅, small A2 run ✅, Temporal workflow not done) | Episodes, summaries, micro dream, validator, Temporal workflow (local dev server). Run A2 | Repeat mistakes at least halve against A0; planted instructions never become lessons; a killed worker leaves no duplicates |
| **4. Dreaming** (later) | Nightly merge, dispute, supersede, promote. Run A3 | A3 beats A2, and recovers from the rule change within 5 tasks |
| **5. Skills** (later) | Skill tables, weekly dream, evaluation, rollback. Run A4 | A4 beats A3 on unseen tasks and nothing else gets worse |
| **6. Into the product** | Manager, Researcher and GTM use it; Neon for the hosted demo; user controls; standup | One founder edit changes the next draft, live; full results published |

Phases 0–5 do not wait for the persistent Manager. Phase 6 needs SPECS milestones M1–M3.

**Where code goes**

| Path | Contents |
|---|---|
| `shared/` | Memory, dream and skill schemas |
| `db/` | Migrations |
| `agent/memory/` | Real memory code, imported by every agent: store, search, formation, dreaming, validator, skills |
| `infra/workers/` | Temporal workflows that call `agent/memory/` |
| `agent/agents/test/` | Demo agent, fake tools, benchmark, results |

**Databases:** local Docker for development and benchmarks, Neon for the hosted demo, RDS on AWS later. Same Postgres version and migrations everywhere.

**Not in the first version:** knowledge graph, model fine-tuning, agents writing new tools, sharing between tenants, skills activating without approval.

## 13. Sources

Research papers were read as abstracts only (2026-12-22). Read them in full before quoting them publicly.

1. Demystifying Agent Skills: https://arxiv.org/abs/2608.14036
2. SkillLearnBench: https://arxiv.org/abs/2604.20087
3. Feedback-free self-evolution: https://arxiv.org/abs/2611.25534
4. Trojan Hippo Bench: https://arxiv.org/abs/2605.01970
5. Do Self-Evolving Skills Generalize: https://arxiv.org/abs/2609.39148
6. Continual Learning Bench: https://arxiv.org/abs/2606.05661
7. DejaVuBench: https://arxiv.org/abs/2612.10884

Also: ServeLearnBench (https://arxiv.org/abs/2610.07792), LongMemEval (https://github.com/xiaowu0162/LongMemEval), Agent Skills format (https://agentskills.io/specification), Neon and RLS (https://neon.com/postgresql/administration/row-level-security), RDS Proxy pinning (https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy-pinning.html).
