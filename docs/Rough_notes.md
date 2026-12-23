## This is for me to write thoughts just , not for claude code or other agents.


To run the gateway (keep pnpm dev running in client/):
docker compose -f infra/docker-compose.yml up gateway

1. Temporal has no stable official Rust client. For now the Rust gateway will reach Temporal through a small Python API in agent/
2. It only redraws when something changes (frameloop="demand"). A still office uses close to zero GPU, so the laptop stays cool.
The lighting is baked in. No real-time shadows, just one ambient and one directional light.
Few draw calls and triangles: the target is under 100 draw calls and under 150k triangles for the room plus 5 agents.
Labels are plain HTML, not 3D text: "Plan", "Build", "Vault", and status chips.
Pixel ratio capped at 1.5, and rendering pauses when the tab is hidden.
If the frame rate drops below 30, quality drops; if it's still slow, the app switches to a 2D team view.
Only the current room is 3D. Locked rooms are just doors with a lock.

3. Agents sit at their spots, and the board shows the real plan.
Hovering an object lights it up.
Clicking the whiteboard opens the plan; clicking the Vault opens files.

4. The sandbox controller. CLAUDE.md lists a server/sandbox Rust controller for later. It becomes a small wrapper around E2B: create, pause, resume and kill sandboxes, tag each one with its tenant, enforce budgets and time limits, and clean up. It doesn't run any VMs itself.
A custom E2B template: 2 vCPU, 2 GiB, with Chromium and our browser scripts already installed. That cuts the cost of the 8 vCPU default and removes the install step from every run.
One small sandbox interface, like the Box / E2BBox pair in the test. Then switching to Daytona (once your account reaches Tier 3) or another provider later is one new class, not a rewrite.

5. What "persistent" requires, and how we'd build each part
Requirement from the doc	What it means for the Manager	How we build it
Goal-oriented	Works on goals with a target ("20 demos by Jan 31"), not single tasks	Goals on the whiteboard, each with a number to hit; the Manager measures progress and changes course
Event-driven	Wakes when something happens, not only when you message it	Composio triggers (new email, new CRM lead) plus fixed schedules
Highly available	Answers you even while work runs in the background	The Manager only coordinates; Researcher and GTM do the long work in the background, so the Manager never waits on them. The doc says DeepSeek's agents use the same split
Proactive	Keeps making progress when nothing new happens	A heartbeat every 30 min: read the board, decide what's next, stay quiet if nothing's needed. Plus a tool that lets it schedule its own next check-in, run as a durable timer
Improves over time	Gets better the longer it runs	Memory learned from four signals: starting knowledge, your edits, outcomes (replies, results), and discoveries. Kept at three levels: per user, per agent, per company. A nightly "dreaming" job reviews the day and updates memory (SPECS already plans a nightly reflect job)
Harness (how the model gets the right context)	Can run for days without its context overflowing	Summarise old conversation; store big tool outputs as files it reads back when needed; load skills and tools only when a task needs them
Queues and steering	Your message beats background work; you can redirect a task mid-run	Priority queue (chat first, scheduled work after), plus a rule for what happens when you message mid-task
Durable execution	Survives crashes and redeploys without starting over	One long-lived Temporal workflow per agent (already in SPECS), with retries capped
Streaming decoupled from the run	Close the tab, reopen on your phone, catch up	Events go to a stream; the UI replays what it missed
Sandbox, "brain vs hands"	The agent's thinking runs outside the computer it uses	Done: E2B plus our Rust controller
Governed	Rules enforced by code, not by asking the model nicely	server/policy plus approvals before anything is sent (CLAUDE.md rules 3 and 4)
Observed	You can see whether it's getting better	Langfuse traces (already in SPECS) plus a fixed set of test tasks we score

6. Build one Persistent Manager in four milestones. Each milestone ends with something you can show live and a number you measured:

Milestone	What you build	What you show
1. Durable	Manager as a Temporal workflow, whiteboard in Postgres, chat with it	Kill the worker mid-task; it resumes with no duplicate emails or cards
2. Always-on	Heartbeat, self-scheduling, one real trigger (new lead in the CRM)	A new lead arrives at 3 AM; the Manager wakes, adds a card and hands it to GTM
3. A team	Researcher and GTM pick up cards from the board in the background	Redirect the Manager while GTM is mid-task; it answers right away
4. Learns	Your edits become memory; nightly review; scored test tasks	Edit one draft; the next draft follows your style. Show the score before and after

7. Memory kinds
Working: the Temporal workflow state plus the LangGraph thread. It isn't stored as memory rows.
Episodic: saved automatically when a card ends: goal, what was done, outcome, cost, links to traces. The model doesn't decide this.
Semantic: facts, each with a source, valid_from and valid_to, and a confidence score. Facts are closed, never deleted.
Procedural: learned "lessons" kept on top of the seed playbook. The seed playbook itself is never rewritten. A lesson starts as a hypothesis and becomes active once 3 or more episodes support it.
Preference: style notes taken from the founder's edits to drafts (we compare the draft with the edited version).

8. Giving each agent limited tools

Composio supports this directly. The setup that fits our rules:

One Composio user_id per founder, not per agent. The founder connects Gmail, Apollo and the rest once. If each agent had its own user_id, the founder would have to connect Gmail once per agent.
One Composio session per agent. Each session has its own allowlist. The Researcher's session has no Gmail toolkit, so it can't call Gmail even though the founder's Gmail is connected.
The allowlist lives in the role config, so adding a role is still writing a config, not code.

Draft per-role setup (Manager and Researcher follow the same pattern):

# GTM
composio:
  toolkits: [gmail, apollo, clay]
  tools:
    gmail: [GMAIL_FETCH_EMAILS, GMAIL_CREATE_EMAIL_DRAFT, GMAIL_SEND_EMAIL]
  approval_required: [GMAIL_SEND_EMAIL, APOLLO_*_DELETE*]   # enforced by server/policy

# Researcher
composio:
  toolkits: [firecrawl, tavily, gmail]
  tools:
    gmail: [GMAIL_FETCH_EMAILS, GMAIL_CREATE_EMAIL_DRAFT]   # read + draft, no send

# Manager
composio:
  toolkits: [gmail]
  tools:
    gmail: [GMAIL_FETCH_EMAILS, GMAIL_CREATE_EMAIL_DRAFT]

At runtime, composio.create(user_id=founder, toolkits={"enable": [...]}, tools={"gmail": {"enable": [...]}}) builds each agent's session from its config.

9. Instead of giving your LangGraph agent just a vector database for memory, build a continuous learning engine that allows it to remember experiences, reflect on previous executions, learn from mistakes and develop reusable skills.

The agent should have three independent systems:
- Memory Engine: Remembers what it knows and what it has experienced.
- Dreaming Engine: Reflects, reorganizes memories and identifies lessons during idle time.
- Skill Engine: Learns how to perform tasks and creates reusable procedures.

Memory type	Purpose	Example
Working	Current task context	Current plan and tool results
Episodic	Previous experiences	A workflow failed because of an API timeout
Semantic	Established knowledge	Workspace uses GitHub and Supabase
Procedural	How to perform tasks	Steps to investigate a failed deployment
Prospective	Future commitments	Recheck an unresolved task

use PostgreSQL with pgvector so structured metadata and semantic search can coexist.

Every long-term memory should follow a structure similar to this:
{
  "id": "mem_001",
  "agent_id": "kaya",
  "workspace_id": "workspace_01",
  "type": "episodic",
  "content": "Deployment failed due to missing environment variables.",
  "importance": 0.85,
  "confidence": 0.95,
  "source_run_ids": ["run_102"],
  "status": "active",
  "access_count": 3,
  "version": 1,
  "created_at": "...",
  "last_accessed_at": "..."
}
Additionally, store an embedding, timestamps, provenance and an optional reference to any memory this record supersedes.

Intelligent memory retrieval
Don't inject all memories into the system prompt. Retrieve relevant memories before each task.

Use a hybrid retrieval algorithm that considers:
Proposed memory ranking formula
Semantic similarity 45% 

Task and entity relevance 25% 

Importance 20% 

Recency 10%
Illustrative starting weights. Tune them against actual retrieval quality.
Filter by workspace, user permissions, agent and memory validity before ranking. Retrieve approximately 5–10 useful memories initially, within a fixed token budget.
Three levels of dreaming
Level 1 — Micro Dream

Extract important observations from a single execution. Save lessons, corrections and successful approaches.


Level 2 — Consolidation Dream

Analyze multiple sessions, merge duplicate memories, identify contradictions and discover patterns across tasks.


Level 3 — Deep Dream

Generate hypotheses, discover new strategies, propose skills and evaluate existing skills against historical executions.



Use a cheaper LLM for micro dreaming and a more capable reasoning model for deep dreaming.
Dreaming agent system prompt
You are the learning and memory consolidation
engine of an autonomous AI agent.

Analyze past executions, tool results, user
feedback and existing memories.

Your objectives:

1. Discover useful and reusable knowledge.
2. Identify successful execution patterns.
3. Understand causes of previous failures.
4. Merge redundant memories.
5. Identify outdated or contradictory facts.
6. Discover opportunities to create skills.
7. Improve existing skills using evidence.
8. Identify knowledge gaps.

Separate verified facts from hypotheses.

Every proposed memory must reference evidence.
Never invent experiences or outcomes.

Return structured memory operations and skill
proposals for independent validation.

Do not modify permissions, system policies,
credentials or approval requirements.


The dreaming agent should return structured output rather than directly modifying your database.
{
  "memory_operations": [
    {
      "action": "create",
      "type": "procedural",
      "content": "Check environment configuration when a deployment fails.",
      "evidence": ["run_102", "run_106"]
    }
  ],
  "skill_proposals": [
    {
      "name": "deployment-diagnostics",
      "reason": "A repeatable workflow was discovered.",
      "source_runs": ["run_102", "run_106"]
    }
  ],
  "hypotheses": [],
  "unresolved_questions": []
}


A separate validator decides which updates can be committed.

Self-creating Agent Skills
This is where your agent becomes particularly interesting.

A tool is an individual capability. A skill is knowledge about how to combine capabilities to achieve a goal.
Tool	Skill
Read GitHub issues	Analyze project backlog
Fetch deployment logs	Diagnose deployment failure
Search database	Generate business insights
Read documents	Produce a research report
Update task	Manage a project sprint
The agent doesn't necessarily need to create new tools. It can learn to combine existing tools more effectively.
Skill file structure
Follow the open Agent Skills specification, so your skills remain portable across compatible agent frameworks. 
Agent Skills+1

skills/
├── deployment-diagnostics/
│   ├── SKILL.md
│   ├── references/
│   └── examples/
│
├── sprint-planning/
│   ├── SKILL.md
│   └── examples/
│
└── backlog-analysis/
    ├── SKILL.md
    └── references/


Example of a skill the agent could generate by itself:

skills/deployment-diagnostics/SKILL.md
---
name: deployment-diagnostics
description: Diagnose failed application deployments
  using logs, configuration and build information.
---

# Objective

Identify the root cause of a failed deployment.

## Workflow

1. Retrieve deployment logs.
2. Identify the first meaningful error.
3. Check recent code changes.
4. Check environment configuration.
5. Compare with previous successful deployments.
6. Generate a diagnosis.
7. Recommend a fix.
8. Request approval before modifying anything.

## Success criteria

- Root cause supported by evidence.
- Clear remediation recommendation.
- No unnecessary external modifications.


Keep additional metadata such as version, allowed tools, evaluation scores and source executions in your skill registry.

Every dreaming job should have an idempotency key, a processing lease and retry limits. This prevents duplicated learning updates when a worker crashes and restarts.
How to measure whether your agent is actually learning
Don't assume that generating more memories or skills means the agent is improving.

Compare four versions of the same agent on unseen tasks:
- Baseline agent without long-term memory.
- Agent with memory retrieval.
- Agent with memory, dreaming and learned skills.

Experience → Reflection → Knowledge → Skill → Evaluation → Better execution.


10. Folders: memory code stays outside the tests, so our real agents can import it later.

Folder	What's in it
agent/memory/	The real memory code: store, search, dreaming, skills
agent/agents/test/	Only the demo agent, fake tools, persona, benchmark and results

The test agent will import agent/memory/ exactly as the Manager, Researcher and GTM will. That way, we benchmark the same code we ship.


11. Established memory benchmarks
Benchmark	What it evaluates	Priority
LongMemEval	Long-term recall, memory updates, temporal and cross-session reasoning	Start here
LoCoMo	Memory across lengthy, multi-session conversations	High
MemoryAgentBench	Continual learning, accurate retrieval and selective forgetting	High
LongMemEval-V2	Learning from past agent executions, workflows and environmental failures	Advanced
LongMemEval contains 500 questions covering five core memory capabilities. LongMemEval-V2 is particularly relevant to your company of AI agents because it tests whether agents can learn from operational experience. 
proceedings.iclr.cc+1

2. Custom benchmarks you can perform today
Test 1 — Cross-session recall
- Session 1: Tell your agent 20 unique facts about a fictional company.
- Run the Temporal memory workflow.
- Start a completely new conversation.
- Ask 20 questions about those facts.
Metric: Recall accuracy.
Test 2 — Needle in a haystack
- Feed your agent 50 conversations containing unrelated information.
- Hide one important fact inside conversation 12.
- Ask about that fact using different wording.
Metric: Retrieval accuracy, Recall@5.