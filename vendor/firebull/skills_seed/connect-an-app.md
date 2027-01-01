---
name: connect-an-app
description: Connect an email, drive, repo or other account to the agent and use it (Gmail, GitHub, Slack, Notion, Drive...).
tags: connectors, integrations, gmail, github, slack, notion, oauth, account
source: firebull
---

# Connect an app and use it

1. `integrations` action `list` — see which apps are connected and which actions each one has. A badge says `Connected` only after a live health check passed.
2. No account yet: `integrations` action `connect` with the app name returns a link. The owner opens it, signs in, approves. After that `integrations` action `check` (or `sync`) refreshes the status.
3. Reading data: `integrations` action `run` with an action id from step 1 (for example Gmail's unread mails). Read actions are safe; they run without a prompt.
4. Writing or sending (send mail, post a message, create an issue, upload a file): these need the `write` permission for that app and the owner's approval. Ask in chat; a "nahi karo" or "mat karo" is a no.
5. A credential missing: the health check says which env var is needed. Ask the owner for a key through the secret card, never in plain chat.
6. Composio-backed accounts work the same way: `integrations` action `run` routes to the connected Composio tool; the account id alone is not a token, so never try to call the provider API directly with it.

If a call fails, read the error: bad credentials (401), missing scope, wrong app name. Fix that and retry once.