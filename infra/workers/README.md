# workers

Python background jobs, run as Temporal Cloud workers, triggered by Temporal Schedules.

- `reflect`: nightly "dreaming". Turns the day's events into memories, merges duplicates, closes stale facts, writes playbooks.
- `standup`: writes the morning script per tenant and pre-renders each agent's audio before the user wakes.
- `usage`: rolls up token, sandbox and voice cost per agent and tenant.
