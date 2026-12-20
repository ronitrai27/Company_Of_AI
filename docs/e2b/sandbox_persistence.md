---
agent:
  instructions: Use this search API to find relevant content across this site with keywords or natural-language queries, instead of crawling individual pages. Results are returned in Markdown.
  endpoint: https://docs.e2b.dev/.well-known/search?q={query}
  method: GET
  documentation: https://developers.cloudflare.com/ai-search/how-to/search-for-agents/
---

> ## Documentation Index
> Fetch the complete documentation index at: https://docs.e2b.dev/llms.txt
> Use this file to discover all available pages before exploring further.

> ## Agent Instructions
> If you are setting up E2B for a user, follow the E2B agent skill at https://e2b.dev/SKILL.md. If a page is incorrect, outdated, confusing or incomplete, or one of its code examples fails, while you are helping a user build with E2B, report it with the `submit_feedback` tool on the E2B docs MCP server at `https://docs.e2b.dev/mcp` (public, no authentication needed). Set `path` to the page's URL path without the `.md` extension, such as `/sandbox/persistence`, and in `feedback` describe what was wrong or missing and what you were trying to do. Keep feedback about the docs themselves: send product support requests to https://docs.e2b.dev/support instead, and never include API keys, secrets, personal data or the user's private code.

# Sandbox persistence

> Pause a sandbox and resume it later from the exact state it was in, including the filesystem and the memory, so running processes and loaded variables survive. A paused sandbox is kept until you kill it, unless you set a paused retention.

The sandbox persistence allows you to pause your sandbox and resume it later from the same state it was in when you paused it.

This includes not only state of the sandbox's filesystem but also the sandbox's memory. This means all running processes, loaded variables, data, etc.

By default, a paused sandbox is kept **indefinitely**: there is no default time-to-live, and it is removed only when you explicitly kill it. To have E2B delete it after it has stayed paused and unused for a while, set a [paused retention](#paused-sandbox-retention). See [How long does a sandbox live?](https://docs.e2b.dev/faq/sandbox-lifetime.md).

For a full example that pauses a coding agent's workspace and resumes the agent's session hours later, see [Long-running, resumable coding agents](https://docs.e2b.dev/use-cases/coding-agents.md#long-running-resumable-coding-agents).

## Sandbox state transitions

Understanding how sandboxes transition between different states is crucial for managing their lifecycle effectively. Here's a diagram showing the possible state transitions:

```mermaid actions={false} theme={"theme":"css-variables"}
flowchart TD
    start(( )) -->|Sandbox.create| Running

    Running["<b>Running</b><br/>• Active execution<br/>• Consumes resources"]
    Paused["<b>Paused</b><br/>• Preserves memory and files<br/>• Cannot execute code"]
    Snapshotting["<b>Snapshotting</b><br/>• Creates persistent snapshot<br/>• Briefly pauses execution"]
    Killed["<b>Killed</b><br/>• Resources released<br/>• Cannot be resumed"]

    Running -->|pause| Paused
    Running -->|createSnapshot| Snapshotting
    Paused -->|connect| Running
    Snapshotting -->|snapshot complete| Running
    Running -->|kill| Killed
    Paused -->|kill| Killed
    Paused -->|paused retention runs out| Killed
```

### State descriptions

* **Running**: The sandbox is actively running and can execute code. This is the initial state after creation.
* **Paused**: The sandbox execution is suspended but its state is preserved.
* **Snapshotting**: The sandbox is briefly paused while a persistent snapshot is being created. It automatically returns to Running. See [Snapshots](https://docs.e2b.dev/sandbox/snapshots.md).
* **Killed**: The sandbox is terminated and all resources are released. This is a terminal state.

### Changing sandbox's state

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sandbox = await Sandbox.create() // Starts in Running state

// Pause the sandbox
await sandbox.pause() // Running → Paused

// Resume the sandbox
await sandbox.connect() // Running/Paused → Running

// Kill the sandbox (from any state)
await sandbox.kill() // Running/Paused → Killed
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

sandbox = Sandbox.create()  # Starts in Running state

# Pause the sandbox
sandbox.pause()  # Running → Paused

# Resume the sandbox
sandbox.connect()  # Running/Paused → Running

# Kill the sandbox (from any state)
sandbox.kill()  # Running/Paused → Killed
```

## Pausing sandbox

When you pause a sandbox, both the sandbox's filesystem and memory state will be saved. This includes all the files in the sandbox's filesystem and all the running processes, loaded variables, data, etc.

```js JavaScript & TypeScript highlight={8-9} theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sbx = await Sandbox.create()
console.log('Sandbox created', sbx.sandboxId)

// Pause the sandbox
// You can save the sandbox ID in your database to resume the sandbox later
await sbx.pause()
console.log('Sandbox paused', sbx.sandboxId)
```

```python Python highlight={8-9} theme={"theme":"css-variables"}
from e2b import Sandbox

sbx = Sandbox.create()
print('Sandbox created', sbx.sandbox_id)

# Pause the sandbox
# You can save the sandbox ID in your database to resume the sandbox later
sbx.pause()
print('Sandbox paused', sbx.sandbox_id) 
```

By default a pause saves **both** the filesystem and the memory. To save only the filesystem — a lighter snapshot that reboots on resume — pass `mode: 'filesystem'` (JavaScript) / `mode="filesystem"` (Python). The older `keepMemory: false` / `keep_memory=False` form is deprecated but still works. See [Filesystem-only snapshots](https://docs.e2b.dev/sandbox/filesystem-only-snapshots.md).

### When a pause is refused

> [!NOTE]
>
> Rolling out. The refusal behavior below is being enabled region by region. Until it reaches your region, a pause in this situation fails with a `500` error instead. `ServiceBusyError` and `ServiceBusyException` are available in the JavaScript and Python SDKs (the `e2b` package) starting with version `2.48.0`.

A pause can be refused when the node running the sandbox is still finishing the previous snapshot of the same sandbox. Instead of failing the sandbox, the API answers with HTTP `503` and the sandbox **keeps running with its state intact**. Nothing was paused and nothing was lost. The SDKs surface this as `ServiceBusyError` (JavaScript) / `ServiceBusyException` (Python), the same error every other 503 from the API raises, for example when there is no capacity to place a new sandbox.

The right reaction is to retry the pause after a short wait, or simply to keep using the sandbox and pause it later:

```js JavaScript & TypeScript highlight={7-12} theme={"theme":"css-variables"}
import { Sandbox, ServiceBusyError } from 'e2b'

const sbx = await Sandbox.create()

try {
  await sbx.pause()
} catch (error) {
  if (error instanceof ServiceBusyError) {
    // The sandbox is still running; try again in a few seconds
    await new Promise((resolve) => setTimeout(resolve, 5_000))
    await sbx.pause()
  } else {
    throw error
  }
}
```

```python Python highlight={8-11} theme={"theme":"css-variables"}
import time
from e2b import Sandbox, ServiceBusyException

sbx = Sandbox.create()

try:
    sbx.pause()
except ServiceBusyException:
    # The sandbox is still running; try again in a few seconds
    time.sleep(5)
    sbx.pause()
```

`ServiceBusyError` / `ServiceBusyException` is not a `SandboxError` / `SandboxException`, so catch it explicitly.

### When the sandbox is not responding

Before taking a snapshot, E2B checks that `envd`, the E2B daemon inside the sandbox, answers a health check. A sandbox whose `envd` does not answer is usually hung. What the pause does next depends on what you ask for:

| Pause | `envd` does not answer |
| - | - |
| Default (memory and filesystem) | The pause **goes ahead** and the snapshot is marked as taken while the sandbox was not responding. The sandbox can later be resumed only by [rebooting it](https://docs.e2b.dev/sandbox/resume-without-memory.md). |
| With `strict: true` (JavaScript) / `strict=True` (Python) | The pause is **refused** with HTTP `503`. The sandbox keeps running, nothing is paused, and you can retry later. |
| [Filesystem-only](https://docs.e2b.dev/sandbox/filesystem-only-snapshots.md) (`mode: 'filesystem'`) | The pause is always **refused** with HTTP `503`, because capturing the filesystem needs `envd` to freeze it. |

[Forks](https://docs.e2b.dev/sandbox/fork.md) and [snapshots](https://docs.e2b.dev/sandbox/snapshots.md) are refused the same way as a filesystem-only pause.

The default keeps the pause from failing: you get a paused sandbox with its disk and memory saved, but you won't be able to resume it with its memory. Pass `strict: true` (JavaScript) / `strict=True` (Python) when you would rather keep the memory and retry the pause later than end up with a sandbox that can only reboot. Like a busy node, the refusal surfaces as `ServiceBusyError` (JavaScript) / `ServiceBusyException` (Python).

```js JavaScript & TypeScript highlight={6} theme={"theme":"css-variables"}
import { Sandbox, ServiceBusyError } from 'e2b'

const sbx = await Sandbox.create()

try {
  await sbx.pause({ strict: true })
} catch (error) {
  if (error instanceof ServiceBusyError) {
    // Not paused: the sandbox is still running with its memory intact
  } else {
    throw error
  }
}
```

```python Python highlight={6} theme={"theme":"css-variables"}
from e2b import Sandbox, ServiceBusyException

sbx = Sandbox.create()

try:
    sbx.pause(strict=True)
except ServiceBusyException:
    # Not paused: the sandbox is still running with its memory intact
    pass
```

`strict` needs SDK 2.63.0 or later.

A sandbox paused while it was not responding shows `envdUnresponsiveAtPause: true` in [`GET /sandboxes/{sandboxID}`](https://docs.e2b.dev/api-reference/sandboxes/get-sandbox) and in the list of paused sandboxes. In the SDK (2.63.0 or later), `getInfo()` returns it as `envdUnresponsiveAtPause` (JavaScript) and `get_info()` as `envd_unresponsive_at_pause` (Python). The field is omitted for a running sandbox and for a snapshot taken while `envd` answered.

#### Auto-pause with unresponsive envd

If `envd` is not responding when a sandbox with [auto-pause](#auto-pause) times out, E2B keeps the sandbox running and retries the pause in case `envd` recovers.

| Auto-pause mode | If `envd` still isn't responding |
| - | - |
| Default (memory and filesystem) | About 2 minutes after the timeout, E2B pauses the sandbox and marks the snapshot as taken while the sandbox was not responding. You can resume the sandbox only by [rebooting it](https://docs.e2b.dev/sandbox/resume-without-memory.md). Rebooting keeps what was flushed to disk. Memory, running processes, and unflushed writes are lost. |
| [Filesystem-only](https://docs.e2b.dev/sandbox/filesystem-only-snapshots.md#auto-pause-filesystem-only) (`mode: 'filesystem'`) | About 10 minutes after the timeout, E2B kills the sandbox. No snapshot is saved, and the sandbox's files are lost. |

> [!WARNING]
>
> Do not stop or freeze `envd`, E2B's daemon inside the sandbox, from your own code. This includes sending it `SIGSTOP`, freezing its cgroup with `cgroup.freeze`, or moving it into a frozen or limited cgroup. If you freeze processes to test failure handling, keep `envd` out of the frozen cgroup.
>
> While `envd` is not responding, commands, file operations, snapshots, and forks fail. Pauses that require `envd` to respond also fail.

## Resuming sandbox

When you resume a sandbox, it will be in the same state it was in when you paused it.
This means that all the files in the sandbox's filesystem will be restored and all the running processes, loaded variables, data, etc. will be restored.

```js JavaScript & TypeScript highlight={12-13} theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sbx = await Sandbox.create()
console.log('Sandbox created', sbx.sandboxId)

// Pause the sandbox
// You can save the sandbox ID in your database to resume the sandbox later
await sbx.pause()
console.log('Sandbox paused', sbx.sandboxId)

// Connect to the sandbox (it will automatically resume the sandbox, if paused)
const sameSbx = await sbx.connect()
console.log('Connected to the sandbox', sameSbx.sandboxId)
```

```python Python highlight={12-13} theme={"theme":"css-variables"}
from e2b import Sandbox

sbx = Sandbox.create()
print('Sandbox created', sbx.sandbox_id)

# Pause the sandbox
# You can save the sandbox ID in your database to resume the sandbox later
sbx.pause()
print('Sandbox paused', sbx.sandbox_id)

# Connect to the sandbox (it will automatically resume the sandbox, if paused)
same_sbx = sbx.connect()
print('Connected to the sandbox', same_sbx.sandbox_id)
```

### When a resume is refused

A sandbox that was [paused while it was not responding](#when-the-sandbox-is-not-responding) cannot be resumed with its memory: restoring that memory would bring the hung sandbox back. A plain `connect()` is refused with HTTP `409`, error code `sandbox_snapshot_guest_agent_unresponsive`, and this message:

```
Sandbox '<sandboxID>' cannot be resumed with its memory: its snapshot was taken while the sandbox guest agent was not responding, and resuming the memory would bring that back. Resume it without memory (memory: false) to cold-boot it from its disk
```

In SDK 2.63.0 and later this refusal raises a typed error: `GuestUnresponsiveError` in JavaScript and `GuestUnresponsiveException` in Python, both exported from `e2b`. Other `409` answers, such as a sandbox that is still being paused, do not raise it. In older SDKs the same refusal is a generic `SandboxError` (JavaScript) / `SandboxException` (Python) carrying the message above. The same refusal answers the resume endpoint and [auto-resume](https://docs.e2b.dev/sandbox/auto-resume.md) on traffic. Nothing is consumed: the sandbox stays paused with its snapshot intact.

To get the sandbox back, [reboot it](https://docs.e2b.dev/sandbox/resume-without-memory.md): catch the error and connect again with `onResume: 'reboot'` (JavaScript) / `on_resume="reboot"` (Python). It boots from its disk, so files written and flushed before the pause are there, while running processes and in-memory state are gone, and writes not flushed before the pause may be lost. This works for every team, with no enablement needed for such a sandbox.

```js JavaScript & TypeScript highlight={8} theme={"theme":"css-variables"}
import { Sandbox, GuestUnresponsiveError } from 'e2b'

let sbx
try {
  sbx = await Sandbox.connect(sandboxId)
} catch (err) {
  if (err instanceof GuestUnresponsiveError) {
    sbx = await Sandbox.connect(sandboxId, { onResume: 'reboot' })
  } else {
    throw err
  }
}
```

```python Python highlight={6} theme={"theme":"css-variables"}
from e2b import Sandbox, GuestUnresponsiveException

try:
    sbx = Sandbox.connect(sandbox_id)
except GuestUnresponsiveException:
    sbx = Sandbox.connect(sandbox_id, on_resume="reboot")
```

| | SDK version (JavaScript and Python) |
| - | - |
| Reboot with `onResume: 'reboot'` / `on_resume="reboot"` | 2.48.0 or later |
| Typed `GuestUnresponsiveError` / `GuestUnresponsiveException` | 2.63.0 or later |

On an SDK between 2.48.0 and 2.62.x you can still reboot the sandbox, but you have to recognize the refusal by its message. Upgrade to 2.63.0 or later to catch it by type.

Once the rebooted sandbox is running, pause it again to record a new, healthy snapshot. If it reaches its timeout without being paused, it reverts to the snapshot you resumed from, and the next plain `connect()` is refused again (see [Keep a snapshot afterwards](https://docs.e2b.dev/sandbox/resume-without-memory.md#keep-a-snapshot-afterwards)).

## Listing paused sandboxes

You can list all paused sandboxes by calling the `Sandbox.list` method and supplying the `state` query parameter.
More information about using the method can be found in [List Sandboxes](https://docs.e2b.dev/sandbox/list.md).

```js JavaScript & TypeScript highlight={4,7} theme={"theme":"css-variables"}
import { Sandbox, SandboxInfo } from 'e2b'

// List all paused sandboxes
const paginator = Sandbox.list({ query: { state: ['paused'] } })

// Get the first page of paused sandboxes
const sandboxes = await paginator.nextItems()

// Get all paused sandboxes
while (paginator.hasNext) {
  const items = await paginator.nextItems()
  sandboxes.push(...items)
}
```

```python Python highlight={4,7} theme={"theme":"css-variables"}
# List all paused sandboxes
from e2b import Sandbox, SandboxQuery, SandboxState

paginator = Sandbox.list(SandboxQuery(state=[SandboxState.PAUSED]))

# Get the first page of paused sandboxes
sandboxes = paginator.next_items()

# Get all paused sandboxes
while paginator.has_next:
  items = paginator.next_items()
  sandboxes.extend(items)
```

## Removing paused sandboxes

You can remove paused sandboxes by calling the `kill` method on the Sandbox instance.

```js JavaScript & TypeScript highlight={11,14} theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sbx = await Sandbox.create()
console.log('Sandbox created', sbx.sandboxId)

// Pause the sandbox
// You can save the sandbox ID in your database to resume the sandbox later
await sbx.pause()

// Remove the sandbox
await sbx.kill()

// Remove sandbox by id
await Sandbox.kill(sbx.sandboxId)
```

```python Python highlight={9,12} theme={"theme":"css-variables"}
from e2b import Sandbox

sbx = Sandbox.create()

# Pause the sandbox
sbx.pause()

# Remove the sandbox
sbx.kill()

# Remove sandbox by id
Sandbox.kill(sbx.sandbox_id)
```

## Paused sandbox retention

A paused retention is how long a sandbox may stay paused and unused before E2B deletes it. It is set per sandbox, from 1 hour to 100 years, and it is off unless you set it: a sandbox without a retention is kept until you kill it.

> [!NOTE]
>
> The SDK methods in this section need version 2.67.0 or newer of the JavaScript and Python SDKs (`e2b`). With an older SDK you can still [set it through the API](#set-the-retention-through-the-api).

Set the retention when you create the sandbox, in the lifecycle options. JavaScript takes it in milliseconds (a whole number of seconds) as `pausedRetentionMs`, Python in seconds as `paused_retention`.

```js JavaScript & TypeScript highlight={6} theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sbx = await Sandbox.create({
  lifecycle: {
    onTimeout: 'pause',
    pausedRetentionMs: 7 * 24 * 60 * 60 * 1000, // Delete after 7 days paused and unused
  },
})
```

```python Python highlight={6} theme={"theme":"css-variables"}
from e2b import Sandbox

sbx = Sandbox.create(
    lifecycle={
        "on_timeout": "pause",
        "paused_retention": 7 * 24 * 60 * 60,  # Delete after 7 days paused and unused
    },
)
```

### How the retention clock works

* The clock starts when a run of the sandbox ends: when you pause it, when it [auto-pauses](#auto-pause) on timeout, or when a resumed sandbox reaches its timeout without being paused and goes back to the snapshot it resumed from.
* Resuming the sandbox stops the clock. The retention stays on the sandbox, and the clock starts again from zero when the next run ends.
* Within a few minutes after the retention runs out, E2B deletes the sandbox. This is the same as [killing it](#removing-paused-sandboxes): the sandbox cannot be resumed afterwards.
* A sandbox that is running, pausing, or resuming is never deleted by its retention.

The retention covers paused sandboxes only. [Snapshots](https://docs.e2b.dev/sandbox/snapshots.md) created with `createSnapshot()` / `create_snapshot()` have no retention and are kept until you delete them, and templates are not affected.

### Change or remove the retention

Use `setPausedRetention()` (JavaScript) / `set_paused_retention()` (Python) to replace the retention, on a sandbox instance or by sandbox ID. Pass `null` / `None` to remove it, so the sandbox is kept until you kill it.

* On a **paused** sandbox the clock restarts from the call: the sandbox is deleted once the new retention has passed after the call. This also works on a sandbox that was paused before it had a retention.
* On a **running** sandbox the new retention applies when its current run ends.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

// By sandbox ID, also while the sandbox is paused
await Sandbox.setPausedRetention(sandboxId, 24 * 60 * 60 * 1000) // 1 day

// On a sandbox instance: remove the retention, keep the sandbox until you kill it
await sbx.setPausedRetention(null)
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

# By sandbox ID, also while the sandbox is paused
Sandbox.set_paused_retention(sandbox_id, 24 * 60 * 60)  # 1 day

# On a sandbox instance: remove the retention, keep the sandbox until you kill it
sbx.set_paused_retention(None)
```

A retention outside 1 hour to 100 years is refused with HTTP `400`, and a sandbox that is being paused or resumed answers `409`: retry once it has settled. An unknown sandbox raises `SandboxNotFoundError` (JavaScript) / `SandboxNotFoundException` (Python).

### Check when a sandbox will be deleted

The sandbox info reports the retention and, while the sandbox is paused with a retention, when it will be deleted. The deletion time is also on each item of [`Sandbox.list()`](#listing-paused-sandboxes).

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const info = await Sandbox.getInfo(sandboxId)
console.log(info.lifecycle?.pausedRetentionMs) // undefined when no retention is set
console.log(info.pausedExpiresAt) // Date while paused with a retention, otherwise undefined
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

info = Sandbox.get_info(sandbox_id)
print(info.lifecycle and info.lifecycle["paused_retention"])  # None when no retention is set
print(info.paused_expires_at)  # datetime while paused with a retention, otherwise None
```

### Set the retention through the API

Create a sandbox with `pausedRetentionSeconds`, and change or remove it with `PUT /sandboxes/{sandboxID}/paused-retention`, which answers `204`. [`GET /sandboxes/{sandboxID}`](https://docs.e2b.dev/api-reference/sandboxes/get-sandbox) and the sandbox list return `pausedRetentionSeconds` and `expiresAt`, the deletion time, which is `null` while the sandbox is running and when no retention is set.

```bash theme={"theme":"css-variables"}
# Create a sandbox that auto-pauses on timeout and is deleted after 7 days paused and unused
curl -X POST https://api.e2b.app/v2/sandboxes \
  -H "X-API-Key: $E2B_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"templateID": "base", "autoPause": true, "pausedRetentionSeconds": 604800}'

# Change the retention to 1 day, or send null to remove it
curl -X PUT "https://api.e2b.app/sandboxes/$SANDBOX_ID/paused-retention" \
  -H "X-API-Key: $E2B_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"pausedRetentionSeconds": 86400}'
```

## Sandbox's timeout

When connecting to a sandbox, the timeout is not reset. `Sandbox.connect()` only ever extends the sandbox's lifetime - the new expiry is the later of the current expiry and now plus the timeout you pass (default 5 minutes). So a sandbox with 20 minutes left stays at 20 minutes even if you connect with the default timeout, while a sandbox with only 1 minute left is bumped up to 5. To set an exact timeout that can also shorten the remaining lifetime, use `setTimeout()` / `set_timeout()` instead.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sbx = await Sandbox.connect(sandboxId, { timeoutMs: 60 * 1000 }) // 60 seconds
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

sbx = Sandbox.connect(sandbox_id, timeout=60) # 60 seconds
```

### Auto-pause

Auto-pause is configured in the sandbox lifecycle on create. `onTimeout`/`on_timeout` defaults to `"kill"`, meaning the sandbox is terminated when its timeout expires. Set it to `"pause"` to auto-pause on timeout instead.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

const sandbox = await Sandbox.create({
  timeoutMs: 10 * 60 * 1000, // Optional: change default timeout (10 minutes)
  lifecycle: {
    onTimeout: 'pause', // Defaults to 'kill'; set to 'pause' to auto-pause on timeout
    autoResume: false, // Optional (default is false)
  },
})
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

sandbox = Sandbox.create(
    timeout=10 * 60,  # Optional: change default timeout (10 minutes)
    lifecycle={
        "on_timeout": "pause",  # Defaults to "kill"; set to "pause" to auto-pause on timeout
        "auto_resume": False,   # Optional (default is False)
    },
)
```

Auto-pause is persistent, meaning if your sandbox resumes and later times out again, it will pause again.

If the node refuses a memory auto-pause because it is still finishing the sandbox's previous snapshot, E2B keeps the sandbox running and retries the pause for up to about two minutes past its timeout. Only if the node keeps refusing for that whole window is the sandbox paused **filesystem-only**: the disk is preserved and the next resume reboots the sandbox, so the memory state is lost. Under normal conditions this never happens. It protects your sandbox during snapshot backlogs on a node, where the alternative would be losing the sandbox entirely. This behavior is rolling out region by region together with the refusal handling above. To see whether it happened to a sandbox, check its `sandbox.lifecycle.paused` event: `pause_mode` is `filesystem` (see [lifecycle events](https://docs.e2b.dev/sandbox/lifecycle-events-webhooks.md#webhook-payload)).

If the sandbox is [not responding](#when-the-sandbox-is-not-responding) when its timeout expires, E2B keeps it running and retries the auto-pause for about two minutes, in case it recovers. If it is still not responding after that, it is paused with its memory anyway and marked, so the next resume has to [reboot it](#when-a-resume-is-refused). A sandbox with filesystem-only auto-pause is killed instead; see [Auto-pause with unresponsive envd](#auto-pause-with-unresponsive-envd).

To make the auto-pause filesystem-only — dropping memory so resume reboots the sandbox — use the object form `onTimeout: { action: 'pause', mode: 'filesystem' }` (JavaScript) / `"on_timeout": {"action": "pause", "mode": "filesystem"}` (Python). See [Filesystem-only snapshots](https://docs.e2b.dev/sandbox/filesystem-only-snapshots.md).

If you call `.kill()`, the sandbox is permanently deleted and cannot be resumed.

For auto-resume behavior, see [AutoResume](https://docs.e2b.dev/sandbox/auto-resume.md).

## Network

If you have a service (for example a server) running inside your sandbox and you pause the sandbox, the service won't be accessible from the outside and all the clients will be disconnected.
If you resume the sandbox, the service will be accessible again but you need to connect clients again.

## Limitations

### Pause and resume performance

* Pausing a sandbox takes approximately **4 seconds per 1 GiB of RAM**
* Resuming a sandbox takes approximately **1 second**

### How long paused sandboxes are kept

* By default, paused sandboxes are kept **indefinitely**; there is no default time-to-live
* To have E2B delete a sandbox after it has stayed paused and unused for 1 hour to 100 years, set a [paused retention](#paused-sandbox-retention)
* You can resume a paused sandbox at any time until it is deleted
* To remove a paused sandbox, you must kill it explicitly with an API call (`sandbox.kill()` / `Sandbox.kill(sandboxId)`), as shown in [Removing paused sandboxes](#removing-paused-sandboxes)

### Continuous runtime limits

* A sandbox can remain running (without being paused) for:
  * **24 hours** on the **Pro tier**
  * **1 hour** on the **Hobby tier**
* After a sandbox is paused and resumed, the continuous runtime limit is **reset**
