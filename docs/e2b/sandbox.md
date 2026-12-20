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

# Sandbox lifecycle

> The sandbox lifecycle: create, connect to, pause, resume, and kill an isolated Linux VM for your agent, and control what happens when its timeout expires.

Sandboxes stay running as long as you need them. When their timeout expires, they can automatically pause to save resources — preserving their full state so you can resume at any time. You can also configure an explicit timeout or shut down a sandbox manually.

> [!NOTE]
>
> Sandboxes can run continuously for up to 24 hours (Pro) or 1 hour (Hobby). For longer workloads, use [pause and resume](https://docs.e2b.dev/sandbox/persistence.md) - pausing resets the runtime window, and your sandbox's full state is preserved until you kill it, or until a [paused retention](https://docs.e2b.dev/sandbox/persistence.md#paused-sandbox-retention) you set runs out.
>
> This limit is about the sandbox, not about a single stream to it. See [Stream connections](https://docs.e2b.dev/faq/sandbox-lifetime.md#stream-connections).

```js JavaScript & TypeScript highlight={6} theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

// Create sandbox with and keep it running for 60 seconds.
// 🚨 Note: The units are milliseconds.
const sandbox = await Sandbox.create({
  timeoutMs: 60_000,
})
```

```python Python highlight={6} theme={"theme":"css-variables"}
from e2b import Sandbox

# Create sandbox with and keep it running for 60 seconds.
# 🚨 Note: The units are seconds.
sandbox = Sandbox.create(
  timeout=60,
)
```

## Change sandbox timeout during runtime

You can change the sandbox timeout when it's running by calling the `setTimeout` method in JavaScript or `set_timeout` method in Python.

When you call the set timeout method, the sandbox timeout will be reset to the new value that you specified.

This can be useful if you want to extend the sandbox lifetime when it's already running.
You can for example start with a sandbox with 1 minute timeout and then periodically call set timeout every time a user interacts with it in your app.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

// Create sandbox with and keep it running for 60 seconds.
const sandbox = await Sandbox.create({ timeoutMs: 60_000 })

// Change the sandbox timeout to 30 seconds.
// 🚨 The new timeout will be 30 seconds from now.
await sandbox.setTimeout(30_000)
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

# Create sandbox with and keep it running for 60 seconds.
sandbox = Sandbox.create(timeout=60)

# Change the sandbox timeout to 30 seconds.
# 🚨 The new timeout will be 30 seconds from now.
sandbox.set_timeout(30)
```

## Retrieve sandbox information

You can retrieve sandbox information like sandbox ID, template, metadata, started at/end at date by calling the `getInfo` method in JavaScript or `get_info` method in Python.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

// Create sandbox with and keep it running for 60 seconds.
const sandbox = await Sandbox.create({ timeoutMs: 60_000 })

// Retrieve sandbox information.
const info = await sandbox.getInfo()

console.log(info)

// {
//   sandboxId: 'iiny0783cype8gmoawzmx',
//   templateId: 'rki5dems9wqfm4r03t7g',
//   name: 'base',
//   metadata: {},
//   allowInternetAccess: undefined,
//   envdVersion: '0.6.10',
//   startedAt: 2026-10-04T11:21:01.301Z,
//   endAt: 2026-10-04T11:22:01.301Z,
//   state: 'running',
//   cpuCount: 2,
//   memoryMB: 512,
//   network: undefined,
//   lifecycle: { onTimeout: 'kill', autoResume: false },
//   sandboxDomain: undefined,
//   volumeMounts: []
// }
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

# Create sandbox with and keep it running for 60 seconds.
sandbox = Sandbox.create(timeout=60)

# Retrieve sandbox information.
info = sandbox.get_info()

print(info)

# SandboxInfo(sandbox_id='ig6f1yt6idvxkxl562scj',
#   sandbox_domain=None,
#   template_id='rki5dems9wqfm4r03t7g',
#   name='base',
#   metadata={},
#   started_at=datetime.datetime(2026, 10, 4, 11, 21, 3, 40545, tzinfo=tzutc()),
#   end_at=datetime.datetime(2026, 10, 4, 11, 22, 3, 40545, tzinfo=tzutc()),
#   state=<SandboxState.RUNNING: 'running'>,
#   cpu_count=2,
#   memory_mb=512,
#   envd_version='0.6.10',
#   allow_internet_access=None,
#   network=None,
#   lifecycle={'on_timeout': <SandboxOnTimeout.KILL: 'kill'>, 'auto_resume': False},
#   volume_mounts=[]
# )
```

## Shutdown sandbox

You can shut down the sandbox any time even before the timeout is up by calling the `kill` method.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

// Create sandbox with and keep it running for 60 seconds.
const sandbox = await Sandbox.create({ timeoutMs: 60_000 })

// Shutdown the sandbox immediately.
await sandbox.kill()
```

```python Python theme={"theme":"css-variables"}
from e2b import Sandbox

# Create sandbox with and keep it running for 60 seconds.
sandbox = Sandbox.create(timeout=60)

# Shutdown the sandbox immediately.
sandbox.kill()
```
