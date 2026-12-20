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

# Sandbox metadata

Metadata is a way to attach arbitrary key-value pairs for a sandbox.

This is useful in various scenarios, for example:

* Associate a sandbox with a user session.
* Store custom user data for a sandbox like API keys.
* Associate a sandbox with a user ID and [connect to it later](https://docs.e2b.dev/sandbox/connect.md).

You specify metadata when creating a sandbox and can access it later through listing running sandboxes with `Sandbox.list()` method.

```js JavaScript & TypeScript highlight={6} theme={"theme":"css-variables"}
import { Sandbox } from 'e2b'

// Create sandbox with metadata.
const sandbox = await Sandbox.create({
  metadata: {
    userId: '123',
  },
})

// List running sandboxes and access metadata.
const paginator = await Sandbox.list()
const runningSandboxes = await paginator.nextItems()
// Will print:
// {
//   'userId': '123',
// }
console.log(runningSandboxes[0].metadata)
```

```python Python highlight={6} theme={"theme":"css-variables"}
from e2b import Sandbox

# Create sandbox with metadata.
sandbox = Sandbox.create(
  metadata={
    'userId': '123',
  },
)

# List running sandboxes and access metadata.
paginator = Sandbox.list()
running_sandboxes = paginator.next_items()
# Will print:
# {
#   'userId': '123',
# }
print(running_sandboxes[0].metadata)
```

## Filtering sandboxes by metadata

You can also filter sandboxes by metadata, you can find more about it [here](https://docs.e2b.dev/sandbox/list.md#filtering-sandboxes).
