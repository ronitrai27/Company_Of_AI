## https://www.langchain.com/blog/building-persistent-agents#the-runtime -  by S. Runkle, V. Moreira, H. Chase, N. Drezner

# new category of agents persistent agents, which:

1. Work toward a goal that outlasts any single run
2. Are always-on, waking up when something happens and picking up where they left off
3. Get better over time by learning from past runs
4. Are multiplayer and multi-surface, working directly inside the systems we already use across people and teams

-> persistent agents are more autonomous

it helps to look at their behavior through three lenses:

1. Designed behavior: How do you shape an agent to make progress without spelling out every step? This happens through a context-managing harness and reliable runtime infrastructure.
2. Observed behavior: How do you know it's getting better when most of the work happens out of sight? This is tracked via traces, evals, and agent-assisted analysis.
3. Governed behavior: How do you enforce what it can do on behalf of different people? These boundaries and permissions must be deterministically enforced.

## 1 Examples of persistent agents
# 1.1 General-purpose personal & workplace agents
->OpenClaw was the first well-known agent in this category. The open-source project popularized the idea of an always-on, proactive personal agent. It ran locally on a laptop and was popular with developers, as it was a bit more technical to set up.
# 1.2 Consumer personal agents:
 More recent personal agents like Meta's Muse and Instinct gained popularity because of their ability to take actions on behalf of their users in the real world, like purchasing items and booking appointments. They also rely on persistent memory systems that quickly learn a user's tastes and preferences over time.
# 1.3 Workplace teammates:
 Major AI labs also launched cloud-hosted, always-on agents built primarily for knowledge work, including Claude Duet, OpenAI Dots, and xAI's Grok Bot. These are similar to the consumer personal agents, just business-goal-oriented.

 ## 2 What makes an agent persistent
 # 2.1 Goal-oriented
 Most agents work on one-off tasks and stop when the task is done. Persistent agents work toward loftier goals instead. The move from tasks to goals comes down to two shifts:

A goal specifies an outcome instead of an action.
A goal is an ongoing responsibility instead of a bounded task.
For example, "Write this article" is a one-off task. "Grow the blog's readership" is a goal: the agent decides what tasks it needs, like picking a topic, writing individual articles, and replying to comments.

To achieve an outcome, an agent needs to measure its progress and self-correct when it isn't making any. It's best practice to give the goal a measurable target and metrics the agent can track against it

# 2.2 Designing goals
As agents work toward goals, they need the right context in order to design and execute the tasks those goals require. An agent working on generating more pipeline, for example, needs to know how to do outbound and draft effective emails.Your agent writes an email, you correct it, and it should remember your preferences the next time.


## ----> 📖 Actively, which builds GTM agents, reworked how its agents are scoped to make feedback easier. At first, each account had its own agent, with the goal of moving that account toward a deal. But the hardest lessons, like how to write a good outbound email, came down to taste and business strategy and applied to every account. That meant reps had to make the same corrections in agent after agent. Actively recently rebuilt its agents around motions. A motion is one job, like outbound, done across many accounts. Reps now review similar work together, and one correction carries over to every account.
![alt text](image-7.png)

 Goal engineering is an emerging discipline with high leverage for agent engineers. As we discussed in a recent article, "if the scope of your agent makes it really easy to give lots of high quality feedback on the agent's work, that will help you immensely in building an agent that can reliably pursue a long-horizon goal."

 # 2.3 Alignment
 One challenge with setting agents loose to work on goals is that models, especially those at the frontier, are prone to reward hacking. This means that the agent might cheat in unpredictable ways to achieve the outcome. The classic example here is an agent told to "rid the codebase of all bugs" that deletes the codebase (because, "no code = no bugs").

Alignment is by no means a solved problem, but it can be tackled from a few angles:

1. Models becoming more intrinsically aligned, which happens at the model labs during training
2. Observability, which lets you monitor agent behavior and catch cheating/loopholes in early stages
3. Governance, which restricts the actions an agent can take (so that destructive actions like deleting a codebase aren't possible)

# 2.4 Always-on
The first agents were chatbots, which ran only when a user sent a message. In early 2025 we wrote about ambient agents, which respond to events or run on a schedule instead of waiting for a prompt. What sets a persistent agent apart from an ambient agent is that it can orchestrate itself, deciding which events to respond to and what to work on next in service of its goal.

Three characteristics make an agent always-on:

1. Event-driven: it starts work when something in the real world happens or a schedule fires, without waiting for a prompt.
2. Highly available: a user can still reach it and steer it while it's busy with other work in the background.
3. Proactive: it schedules its own check-ins, so it keeps making progress on its goal even when nothing outside it has happened.(LIKE CLAUDE CODE)

# 2.5 Event-driven
The first criterion for an always-on agent is that it is event-driven, meaning that it can be triggered by real-world events and scheduled jobs as well as by a human prompt. Anthropic calls these always-on agents, because they respond in real time to external events. The diagram below shows the three types of event sources.

![alt text](image-8.png)

📖 Our GTM Agent responds to Salesforce events. When a new lead comes in, it first checks for reasons not to reach out, like a recent support ticket or a teammate's email earlier that week. Then it researches the lead and sends the rep a draft in Slack to approve.
Developer schedules: These triggers are preset by the developer and run on a fixed cadence.
📖 GTM Agent runs a weekly job, set by its developers, that compacts each rep

Agent schedules: These triggers are configured by the agent: it uses a tool to schedule its own runs to keep making progress toward its goal, and adjusts them in response to feedback, like changing the frequency of a report. When the agent sets these on its own initiative, it's being proactive, which we cover below.

# 2.6 Highly available
eing highly available means the agent responds promptly whenever a user prompts it, even while it's working in the background.

DeepSeek calls this trait being productive and applies it to its persistent agents, which it calls Super-agents. It built this capability by splitting the agent in two: an orchestrator that talks to users, and workers that carry out tasks in the background. Since the orchestrator never waits on that work, it's always available to users, who can ask for something new or steer a task in real time while it runs. Availability also depends on where you can reach an agent, which we cover in the multi-surface section below.

# 2.7 Proactive
A proactive agent schedules its own runs to keep making progress toward its goal. This builds on the agent schedules covered under the event-driven section above. Persistent agents generally do this through two mechanisms:

A heartbeat, a special case of a schedule that runs on a fixed interval, with general instructions to keep making progress toward the agent's goal.
📖 OpenClaw wakes on a heartbeat every 30 minutes by default. On each heartbeat it reads a short checklist and decides whether anything needs your attention. If nothing does, it stays quiet. During a heartbeat it can also rewrite that checklist, which changes what it checks on the next one.

# 2.8 Improves over time
Persistent agents learn and improve over time through a primitive called memory. Memory for agents actually works a lot like memory for humans: it's just information learned over time.Memory matters a lot for persistent agents because memory holds some of the most important context for how to make progress on a goal. The better the memory, the faster an agent can achieve a goal.

Think about a new teammate: you'd expect them to get better at the job over time. They learn from a few kinds of signals, and an agent can learn from the same ones:

1. A seed of existing knowledge that gives them a starting point, like the onboarding docs they read in their first week
2. Feedback on their work, like a manager's notes on a first draft or pull request
3. Outcomes of what they do, which often come back later, like whether a launch they worked on hit its targets
4. Discovery of information along the way, like learning which teammate owns which accounts
![alt text](image-9.png)

📖 Our GTM Agent researches new leads and drafts outbound emails for LangChain's sales reps. It learns from each signal:
• Seed: org knowledge that subject matter experts helped write down
• Feedback: when a rep edits a draft, GTM Agent compares the two versions, records what the edit says about that rep's style, and reads those notes before drafting their next email
• Outcomes: replies (or lack thereof) to emails can be tied back to drafts so the agent can learn over time what writing strategies are more effective
• Discovery: an account status change it finds while researching shapes what the next draft says
Everything it learns shapes how it handles the next lead, so each run starts better prepared to convert more inbound leads.

# 2.9 Memory infrastructure
------> One way to manage this is dreaming, a scheduled background run that reads the agent's recent traces and updates its memory before the next run. GTM Agent's version of this is a weekly job that compacts each rep's style notes. Dreaming also fits into the persistent agent primitives. It's an event-driven job on a schedule the developer sets, so the agent can manage it as one more task in service of its goal and improve itself along the way.

# 2.9.1 Multiplayer and multi-surface
Persistent agents have the capacity to work like teammates. To do this, they need to be able to work in team-based settings (multiplayer) and work where teams work (across platforms, or multi-surface).

A multiplayer agent is one that can be invoked by many different users in a single session. All of our agents at LangChain are multiplayer: they're accessible in Slack DMs, and in channels that enable multiplayer experiences. It's very useful to have agents accessible where you work, and for a lot of people, lots of work is in these team settings.

A multi-surface agent can be reached from and respond in more than one place because different work suits different platforms.

📖 Our GTM Agent works in both Slack and a web app. In Slack, reps can approve one-off Gmail drafts as they come in. We found that this UX wasn't sustainable for bulk review though, so we built a custom review UI for bulk work.

Being multi-surface helps an agent feel always-on, as long as the experience is consistent across every surface people reach it from.

# 2.9.2 The harness
An agent can be defined as a model plus its harness. The job of a harness is to get a model the right context at the right time so that it can reliably complete a given task.

For a long time, "context engineering" was hard because models had a relatively small context window. Even if agents were focused on a narrow set of tasks, it was still hard to fit the right context into this window.
![alt text](image-10.png)


# 2.9.3 Goal-oriented
Persistent agents work toward a goal over hours or days, so their context grows far past what fits in a single window. Deep Agents manages this with two strategies:

Summarization when a thread approaches the context limit
Context offloading of large tool inputs/outputs to the filesystem, which the agent can read back on demand

## -----> 2.9.4 Progressive disclosure
 means giving the agent a short summary of a resource and loading the full thing only when it's needed. Skills work this way by default. The agent reads each skill's name and description at startup, then reads the full workflow only when a task matches it. Tool search does the same for tools, holding back tool schemas until the model searches for the one it needs. The filesystem scales this approach, since skills and offloaded tool results live as files the agent can list, search, and read on demand.

 # 2.9.5 Always-on
 One core feature that makes persistent agents "proactive" is their ability to organize work (and self-schedule runs). A Deep Agent comes with the option to attach a tool that allows it to schedule its own runs.

Being always-on also means staying available while work is in flight. Deep Agents is designed with support for async subagents, which allow an orchestrator to hand off tasks to background workers so it remains available to the end user.

![alt text](image-11.png)

# 2.9.6 Improves over time
A persistent agent should get better the longer it runs. In Deep Agents, memory is stored as files in a virtual filesystem that the agent reads and edits as it works.

Memory can be scoped at the following levels:

1. User-scoped memory holds an individual's preferences, like how they want a report formatted, and stays isolated to them.
2. Agent-scoped memory is shared across every user, so the agent builds up knowledge about its own work with each conversation.
3. Organization-scoped memory, such as company policies, is typically read-only and can be shared across agents.

# 2.9.7 Schedules
Persistent agents also need to wake up on their own, without anyone calling in. Agent Server includes a built-in scheduling (cron) API that fires runs automatically on a recurring schedule, or lets an agent schedule its own follow-ups. A scheduled run can start a fresh thread or pick up an existing one, so a daily check remembers what it found the day before.


# 2.9.8 Queues and steering
When a persistent agent serves many people across multiple surfaces while background jobs fire on schedules, there is a lot of work coming from different surfaces. You need a queue in order to organize that work and decide which gets done first. Agent Server lets you prioritize runs so urgent work, like interactive chat, starts ahead of background work, like scheduled jobs, even during a spike in traffic.

Users also send messages while an agent is already mid-run. Double texting on Agent Server decides what happens next.

![alt text](image-12.png)

# 2.9.9 Durable execution and state
An agent working toward a goal over days will live through crashes and redeploys along the way. Agent Server provides durable execution (the same pattern workflow engines like Temporal brought to long-running backend jobs), built directly into the agent runtime. It saves the agent's progress and any pending approvals outside the running process, so work survives crashes and redeploys. If the machine running the agent goes down, another one picks up the work from the last saved step instead of starting over, and retries are capped so a run that keeps failing does not loop forever.

# 2.9.9.1 Streaming
For a persistent agent, streaming has to be decoupled from execution. Someone might kick off a task on their laptop, close the tab the agent was running in, and check back on their phone ten minutes later while a teammate watches the same thread. Agent Server separates the running agent from any single client connection: a client can disconnect without stopping the run and rejoin later from any surface, catching up on persisted thread state and recent stream events before resuming live updates.


# 2.9.9.2 Sandboxes
A harness running on your laptop already has a computer to write code, install packages, and run scripts. An always-on agent cannot rely on anyone's local machine. It wakes up at 3 a.m. on a schedule, serves teammates across Slack, and keeps working long after laptops are closed.

Since persistent agents run in the cloud, they need a sandbox: a remote, isolated computer in the cloud where the agent can safely run code or drive a browser without putting your production systems at risk.

Modern agent platforms keep the agent loop separate from the sandbox where agent-written code runs, a pattern Anthropic calls splitting the "brain" from the "hands". Ramp's Laminar, OpenAI's persistent agents, and Deep Agents all follow this boundary.

![alt text](image-13.png)