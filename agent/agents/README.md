# agent/agents

The agents. **One folder per agent, and `shared/` for everything they have in common.**

| Folder or file | What is in it |
|---|---|
| `manager/` | The Manager |
| `researcher/` | The Researcher. It plans a research, reads the web, looks again until the questions are proven, and writes a report with its sources |
| `shared/` | Used by every agent: `brain.py` (every model call, word by word), `live.py` (how words get out), `tools/` (Gmail, Notion, Google Docs, web), `loop.py` (working with tools), `run.py` (what the worker and an agent tell each other) |
| `gtm/` | The GTM agent. It finds leads in several places at the same time, sorts them and saves the list |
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

## The Researcher

| File | What it does |
|---|---|
| `agent.py` | Talks, and starts a research with `start_research`. Start reading here |
| `graph.py` | The research: a LangGraph. Scope, Split, Recall, Next, Route, Collect, Verify, Challenge, Chart, Write, Audit |
| `patents.py` | Plain code: takes a whole patent apart. Claims, the fitting part of the description, class codes, citations |
| `chart.py` | The table of parts: an idea against the closest patents, papers and products. Code draws the conclusion |
| `web.py` | One search, and one page from opening it to its facts |
| `check.py` | Plain code: is the quote really on the page, and are the numbers in it? |
| `report.py` | The report: which fact every sentence stands on. Links, sources and what is still open come from code |
| `case.py` | The case file: goal and questions, and the code that repairs what a model gets wrong |
| `prompts.py` | Every word the model is told |

```
message -> answer, or ask back
        -> start_research(title, task) -> a run of its own in the background, and it is free to talk
card for the Researcher ----------------^ (db/0022_research.sql, started by the dispatcher)

that run:  scope -> split -> recall -> next -> route -> searches -> collect -> pages -> verify
                           (code) <------ not proven yet, or a new question ---+
                             |                            each page: open, extract, check, save
                             +-> challenge (deep only, at most twice) -> next
                             +-> chart (patents only) -> write -> audit -> the report
                                   ^-------+ statements without proof, once
```

- Every thought, every search and every page is one step of the worker. After a crash `graph.step` rebuilds the state from the saved steps and goes on after the last one. A page is saved together with its facts (`db/0023_research_pages.sql`), so it is never read or paid again.
- A fact is used only when `check.py` finds its quote on the page. The ones it threw out are kept with the reason.
- Scope asks the Decision API what kind of research it is, while the model writes the goal. In neutral mode one small question is not split.
- After every round Verify calls each question proven, weak, missing, contradicted or not public. Everything but proven and not public is looked for again with other words. The same verdict 2 times in a row (deep: 3) closes a question, and 30 rounds are a safety stop.
- A sentence of the report names its facts. Code checks the numbers, and a model that sees only the sentence and the quotes checks the meaning. What is wrong is corrected once. What is still not proven stays and is marked as unverified, and what nobody found says unknown.
- A name or a wish that is not clear is asked back first, and nothing is started (`ask` in `START_SHAPE`). A name from earlier in the chat never takes the place of a new one.
- "Save it as a PDF" (or Word, Markdown, text), in the same message or later: the Decision API says which kind, and from there it is only code. The database saves the finished report in the Vault (`db/0027_research_files.sql`), and the web app makes the file when it is downloaded (`client/src/modules/vault/make.ts`). Google Docs, Notion and email are the Manager's work.
- A quick question, such as the price of one product, gets its answer without links and sources. They stay in the trace (`quick` in `case.py`).
- Two messages for one wish, such as a sentence with a pause in it, become one research: the Decision API says if the new message belongs to a research of the last 10 minutes that still runs. That one is stopped, and the new one gets both tasks (`app.start_research` in `db/0026_research_deep.sql`).
- Recall looks in the earlier researches of the company before the first search. A page that is still fresh is used without opening it: 7 days for prices, 30 for other pages, 90 for patents and laws, always for papers (`fresh_days` in `case.py`). An older one is opened again, and the report says which numbers are gone.
- Route chooses for every question: web, news, papers, patents, law, or several. The class codes and owners of the closest patents, and the patents they cite, lead to the next ones.
- Nothing in a report says that no patent exists. It says what was searched, what was closest, and which part was not found.
- No page or no search works in two rounds? The run fails and says why. No money left? It ends with the facts until then.
- Neutral or deep is chosen on the Researcher's page. A run keeps the mode it started with.

## The GTM agent

| File | What it does |
|---|---|
| `agent.py` | One step at a time: search, save, search again. Start reading here |
| `leads.py` | Plain code: what a lead is, which two are the same, who has no contact, and the CSV file |
| `prompts.py` | Every word the model is told |

```
message -> search maps, Apollo and Hunter, web and Reddit at the same time
        -> save_leads: doubles merged, each one ready / no contact / left out, .csv in the Vault (db/0029_leads_file.sql)
        -> look for the missing contacts, search again
        -> add the ready ones to HubSpot, or else Google Sheets or Notion (no asking, `free_for` in shared/tools.json) -> answer
```

It works inside the chat. Cards for it wait on the whiteboard: nothing starts them yet (`docs/GTM_plan.md`).

## A new agent

1. A folder with its name, for example `sre/`, with a class that has `decide` and `use` (`shared/run.py`).
2. Its line in `make_team` in `infra/workers/worker.py`, and its package in `pyproject.toml`.
3. Its tools in `shared/tools.json`.
