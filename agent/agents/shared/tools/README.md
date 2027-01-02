# agent/agents/shared/tools

Every tool an agent can call. **Who has which tool: `shared/tools.json`.** That list is the only one; `server/policy`
reads it too and refuses anything else.

| File | What it does |
|---|---|
| `__init__.py` | `tools_for()`: the tools one agent gets, from its role and the app tools the founder left on |
| `policy.py` | Sends a call to `server/policy`, which holds the keys, checks the budget and writes it down |
| `search.py` | `search` (up to 5 topics at once: web, news, papers, patents, Google Maps) and `read_pages` (up to 5 at once) |
| `app.py` | What all connected apps have in common: asking policy, the warning in front of texts from outside, and what a change answers |
| `gmail.py` | 21 tools: search, read, drafts, send, reply, forward, labels, trash |
| `notion.py` | 21 tools: search, pages, blocks, comments, databases and their rows |
| `googledocs.py` | 19 tools: search, read, who has access, PDF, write, tabs, tables |
| `gtm.py` | The GTM agent's apps: Google Calendar, Calendly, HubSpot and Apollo. Each tool's arguments are in `gtm.json`, taken from Composio |
| `notion_format.py` | Turns Notion's nested JSON into short text for a model, and values back into Notion's form |

A tool here never talks to the internet itself and never sees a key.

A change on Ask me first waits for the founder (`../approval.py`): the tool does nothing for that, `App.ask` stops it.
A change answers `DONE: …` only when the app said so, and `FAILED: …` with the reason otherwise. An agent can't tell
them apart by guessing, so nothing else may start with these words. Every model call goes through `../brain.py`, which
asks policy first.


To add one: a line in `shared/tools.json`, a function here (for a GTM app an entry in `gtm.json`; `free_for` in `tools.json`: a role has it from the start and uses it without asking), and for a new kind
of web search a function in `server/policy/src/web.rs`.

Which sites did an agent look at? `SELECT created_at, tool, query, status, pages FROM web_calls ORDER BY created_at DESC;`
The row is there from the moment the search starts.
