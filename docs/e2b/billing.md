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

# Billing & limits

> E2B plans, limits, and usage-based pricing. Covers the Hobby, Pro, and Enterprise plan table (max continuous runtime, concurrent sandboxes, vCPU, memory, disk), API rate limits, and how per-second compute billing works.

E2B uses [usage-based pricing](#usage-based-pricing) - you pay only for what you use. New users receive \$100 in free credits to get started.

[Manage billing in console](https://console.e2b.dev/?tab=billing)

## Plans

| Feature | Hobby | Pro | Enterprise |
| :- | - | - | - |
| **Base price** | \$0/month | \$150/month | Custom |
| **Free credits** | \$100 (one-time) | No additional credits | Custom |
| **Max vCPUs** | 8 vCPUs | 8 - 32 vCPUs | Up to 32 vCPUs |
| **Max memory** | 8 GiB | 8 - 32 GiB | Up to 32 GiB |
| **Max free disk space (A template build gets 10 GiB of free disk space on Hobby and 20 GiB on Pro and Enterprise by default. Request more with minFreeDiskMb when you build a template, up to the listed limit. Contact [support@e2b.dev](mailto:support@e2b.dev) if you need more than that.)** | 25 GiB | 50 GiB | Custom |
| **Max continuous runtime (Time a sandbox can run without being paused.)** | 1 hour | 24 hours | Custom |
| **Concurrent sandboxes (Number of sandboxes running at the same time.)** | 10 | 100 - 1,100 (Includes 100 concurrent sandboxes. Each add-on adds 500 slots for \$500/month, up to 1,100 on Pro.) | 1,100+ |
| **Concurrent builds (Number of template builds running at the same time.)** | 20 | 20 | Custom |
| **Sandbox creation rate (How quickly you can create new sandboxes.)** | 1 / sec | 5 / sec | Custom |
| **Paused sandbox retention** | Unlimited | Unlimited | Unlimited |
| **[Secrets](https://docs.e2b.dev/secrets.md) per project** | 10 | 100 | 100 |

On Pro, sandboxes can use up to 32 vCPUs and 32 GiB of RAM on request (contact [support@e2b.dev](mailto:support@e2b.dev)).

Max continuous runtime is the time a sandbox can run **without being paused**, not a cap on how long a sandbox can exist. Pausing and resuming resets it, and a paused sandbox is kept indefinitely unless you set a [paused retention](https://docs.e2b.dev/sandbox/persistence.md#paused-sandbox-retention) on it. See [How long does a sandbox live?](https://docs.e2b.dev/faq/sandbox-lifetime.md).

To upgrade your plan or purchase add-ons, visit the [console billing tab](https://console.e2b.dev/?tab=billing). For Enterprise plans, [contact sales](mailto:enterprise@e2b.dev).

***

## API rate limits

E2B applies rate limits to API requests. The following default limits are in **requests per second, per project, per endpoint**:

| Endpoint | Hobby | Pro | Enterprise |
| :- | -: | -: | -: |
| [`GET /sandboxes`](https://docs.e2b.dev/api-reference/sandboxes/list-sandboxes) | 10 | 20 | Custom |
| [`GET /v2/sandboxes`](https://docs.e2b.dev/api-reference/sandboxes/list-sandboxes-v2) | 10 | 20 | Custom |
| [`GET /sandboxes/metrics`](https://docs.e2b.dev/api-reference/sandboxes/list-sandbox-metrics) | 10 | 20 | Custom |
| [`GET /snapshots`](https://docs.e2b.dev/api-reference/sandboxes/list-snapshots) | 10 | 20 | Custom |
| [`GET /templates`](https://docs.e2b.dev/api-reference/templates/list-templates) | 10 | 20 | Custom |
| [`GET /v2/templates`](https://docs.e2b.dev/api-reference/templates/list-templates-v2) | 10 | 20 | Custom |
| [`GET /templates/{templateID}`](https://docs.e2b.dev/api-reference/templates/get-template) | 10 | 20 | Custom |
| [`GET /v2/templates/{templateID}`](https://docs.e2b.dev/api-reference/templates/get-template-v2) | 10 | 20 | Custom |
| [`GET /templates/{templateID}/builds`](https://docs.e2b.dev/api-reference/templates/list-template-builds) | 10 | 20 | Custom |
| [`GET /templates/{templateID}/tags`](https://docs.e2b.dev/api-reference/tags/list-template-tags) | 10 | 20 | Custom |
| [`GET /api-keys`](https://docs.e2b.dev/api-key) | 10 | 20 | Custom |
| [`GET /volumes`](https://docs.e2b.dev/api-reference/volumes/list-team-volumes) | 10 | 20 | Custom |
| [`GET /secrets`](https://docs.e2b.dev/api-reference/secrets/list-secrets) | 10 | 20 | Custom |

> [!NOTE]
>
> Enterprise plans come with API rate limits sized to your workload. [Book a call](https://e2b.dev/contact) with our team or contact us at [enterprise@e2b.dev](mailto:enterprise@e2b.dev) to discuss your limits.

You share each endpoint's limit across all API keys and clients in your [project](https://docs.e2b.dev/projects.md). Requests to one endpoint do not consume another endpoint's allowance. For endpoints with a path parameter, such as `/templates/{templateID}`, requests for different template IDs share the same allowance.

These limits include requests made through the SDKs and CLI. Each request for a page of results counts toward the limit.

### Exceeding a limit

If you exceed a limit, you receive an HTTP `429 Too Many Requests` response with a `Retry-After` header.

Starting with version **2.49.1**, the E2B JavaScript and Python SDKs automatically retry these requests using the `Retry-After` delay.

If you handle retries yourself, wait the number of seconds in `Retry-After` before retrying the request.

### Requesting a higher limit

To request a higher API rate limit, contact [support@e2b.dev](mailto:support@e2b.dev). For custom limits on the Enterprise plan, [contact sales](mailto:enterprise@e2b.dev).

***

## Usage-based pricing

You pay per second for compute resources while your sandbox is running.

Upgrading to the Pro tier does not grant additional credits. It only increases the limits available to your project (such as concurrent sandboxes, continuous runtime, and resource ceilings).

### Compute costs

Use the [usage cost calculator](https://e2b.dev/pricing#:~:text=Usage%20Cost%20Calculator) on our pricing page to estimate costs for your specific configuration.

### Customizing compute resources

You can customize allocated CPU and RAM when building custom templates by specifying `cpuCount` and `memoryMB` in the build configuration.

```js JavaScript & TypeScript theme={"theme":"css-variables"}
import { Template, defaultBuildLogger } from 'e2b'

await Template.build(template, 'my-template', {
  cpuCount: 4,
  memoryMB: 4096,
  onBuildLogs: defaultBuildLogger(),
})
```

```python Python theme={"theme":"css-variables"}
from e2b import Template, default_build_logger

Template.build(
    template,
    'my-template',
    cpu_count=4,
    memory_mb=4096,
    on_build_logs=default_build_logger(),
)
```

See [template quickstart](https://docs.e2b.dev/template/quickstart.md) for more details on building custom templates.

> [!NOTE]
>
> Need higher CPU or RAM limits? Contact [support@e2b.dev](mailto:support@e2b.dev) for more information.

***

## Monitoring usage

Check your usage and costs on the [Usage page](https://console.e2b.dev/?tab=usage) in the E2B Console.

***

## FAQ

> [accordion] When am I charged?
>
> Automatically at the start of the month for the previous month's usage.

> [accordion] What happens when I run out of credits?
>
> If you have no payment method, your [workspace](https://docs.e2b.dev/workspaces.md#billing) is blocked once your credits run out. Add a payment method to continue using E2B.

> [accordion] How do I add a tax ID to my invoices?
>
> A workspace owner can set a tax ID, such as a VAT, EIN, or GST/HST number, in the **Tax ID** card on the workspace's [billing page](https://console.e2b.dev/workspace/_/billing) in the E2B Console. It is shown on invoices issued after you save it. Invoices that were already issued are not updated. See [Tax ID](https://docs.e2b.dev/workspaces.md#tax-id).

> [accordion] Can I set spending limits?
>
> Yes, you can set a monthly spending limit for each project on the [Limits page](https://console.e2b.dev/?tab=limits) in the E2B Console. When a project's usage for the month reaches it, the project is blocked the same way.

> [accordion] How do I optimize costs?
>
> * **Enable auto-pause** - Automatically pause sandboxes after a period of inactivity to stop compute billing while preserving state
> * **Pause sandboxes when idle** - Use `sbx.pause()` to stop compute billing while keeping state available for later
> * **Kill sandboxes you no longer need** - Use `sbx.kill()` to stop billing and release resources permanently
> * **Allocate only what you need** - Start with default resources (2 vCPU, 512 MiB RAM) and increase only if necessary
> * **Monitor actively running sandboxes** - Use the [CLI](https://docs.e2b.dev/cli/list-sandboxes.md) or [console](https://console.e2b.dev/?tab=usage) to track active sandboxes
> * **Use lifecycle events** - Set up [webhooks](https://docs.e2b.dev/sandbox/lifecycle-events-webhooks.md) to get notified when sandboxes are created

> [accordion] Do I pay for compute on stopped sandboxes?
>
> No. You only pay while a sandbox is actively running. Once a sandbox is paused, killed or times out, compute billing stops immediately.
