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

# Template quickstart

> Create a custom E2B sandbox template with the CLI or the SDK: define the base image, files, and start command, then build it and start sandboxes from it.

E2B templates allow you to define custom sandboxes.
You can define the base image, environment variables, files to copy, commands to run, and
a [start command](https://docs.e2b.dev/template/start-ready-command.md#start-command) that runs during the template build and is captured in a snapshot — so the process is **already running** when you create a sandbox from that template.
This gives you fully configured sandboxes with running processes ready to use with zero wait time for your users.

There are two ways how you can start creating a new template:

* using the CLI
* manually using the SDK

## CLI

You can use the E2B CLI to create a new template.

**1. Install the E2B CLI**

Install the latest version of the [E2B CLI](https://docs.e2b.dev/cli.md)

**2. Initialize a new template**

```bash theme={"theme":"css-variables"}
e2b template init
```

**3. Follow the prompts**

Follow the prompts to create a new template.

**4. Done**

Check the generated `README.md` file to see how to build and use your new template.

## Manual

### Install the packages

> [!NOTE]
>
> Requires the E2B SDK version at least 2.3.0

```bash JavaScript & TypeScript theme={"theme":"css-variables"}
npm install e2b dotenv
```

```bash Python theme={"theme":"css-variables"}
pip install e2b dotenv
```

Create the `.env` file

```bash theme={"theme":"css-variables"}
E2B_API_KEY=e2b_***
```

### Create a new template file

Create a template file with the following name and content

```typescript JavaScript & TypeScript theme={"theme":"css-variables"}
// template.ts
import { Template, waitForTimeout } from 'e2b';

export const template = Template()
  .fromBaseImage()
  .setEnvs({
    HELLO: "Hello, World!",
  })
  .setStartCmd("echo $HELLO", waitForTimeout(5_000));
```

```python Python theme={"theme":"css-variables"}
# template.py
from e2b import Template, wait_for_timeout

template = (
    Template()
    .from_base_image()
    .set_envs(
        {
            "HELLO": "Hello, World!",
        }
    )
    .set_start_cmd("echo $HELLO", wait_for_timeout(5_000)))
```

### Create a development build script

```typescript JavaScript & TypeScript theme={"theme":"css-variables"}
// build.dev.ts
import 'dotenv/config';
import { Template, defaultBuildLogger } from 'e2b';
import { template } from './template';

async function main() {
  await Template.build(template, 'template-tag-dev', {
    cpuCount: 1,
    memoryMB: 1024,
    onBuildLogs: defaultBuildLogger(),
  });
}

main().catch(console.error);
```

```python Python theme={"theme":"css-variables"}
# build_dev.py
from dotenv import load_dotenv
from e2b import Template, default_build_logger
from template import template

load_dotenv()

if __name__ == '__main__':
    Template.build(
        template,
        'template-tag-dev',
        cpu_count=1,
        memory_mb=1024,
        on_build_logs=default_build_logger(),
    )
```

### Create a production build script

```typescript JavaScript & TypeScript theme={"theme":"css-variables"}
// build.prod.ts
import 'dotenv/config';
import { Template, defaultBuildLogger } from 'e2b';
import { template } from './template';

async function main() {
  await Template.build(template, 'template-tag', {
    cpuCount: 1,
    memoryMB: 1024,
    onBuildLogs: defaultBuildLogger(),
  });
}

main().catch(console.error);
```

```python Python theme={"theme":"css-variables"}
# build_prod.py
from dotenv import load_dotenv
from e2b import Template, default_build_logger
from template import template

load_dotenv()

if __name__ == '__main__':
    Template.build(
        template,
        'template-tag',
        cpu_count=1,
        memory_mb=1024,
        on_build_logs=default_build_logger(),
    )
```

### Build the template

Build the development template

```bash JavaScript & TypeScript theme={"theme":"css-variables"}
npx tsx build.dev.ts
```

```bash Python theme={"theme":"css-variables"}
python build_dev.py
```

Build the production template

```bash JavaScript & TypeScript theme={"theme":"css-variables"}
npx tsx build.prod.ts
```

```bash Python theme={"theme":"css-variables"}
python build_prod.py
```

## Create a new Sandbox from the Template

```typescript JavaScript & TypeScript theme={"theme":"css-variables"}
import 'dotenv/config';
import { Sandbox } from 'e2b';

// Create a Sandbox from development template
const sandbox = await Sandbox.create("template-tag-dev");

// Create a Sandbox from production template
const sandbox = await Sandbox.create("template-tag");
```

```python Python theme={"theme":"css-variables"}
from dotenv import load_dotenv
from e2b import Sandbox

load_dotenv()

# Create a new Sandbox from the development template
sbx = Sandbox.create(template="template-tag-dev")

# Create a new Sandbox from the production template
sbx = Sandbox.create(template="template-tag")
```

> [!NOTE]
>
> The template name is the identifier that can be used to create a new Sandbox.

## Scaling templates

You can create a large number of templates with low overhead, for example one template per customer, per project, or per agent run. There's currently no limit on the number of templates, though pricing for total storage used by templates may be introduced in the future.

The template build environment is a full sandbox environment, so you can do anything during the build that you can do inside a running sandbox, including running Docker containers as part of the setup.

Compared to [snapshots](https://docs.e2b.dev/sandbox/snapshots.md), templates start faster and use fewer resources because the guest OS is restarted before the long-running process is captured and prefetching is significantly more effective. If your workload involves spinning up many per-customer or per-project environments, prefer templates over snapshots.

### Layering templates with `fromTemplate`

When you build many similar templates (e.g. a customer-specific template per customer that all share the same base setup), use [`fromTemplate`](https://docs.e2b.dev/sdk-reference/js-sdk/latest/template#fromtemplate) to start from an existing template instead of rebuilding the shared layers from scratch each time. This keeps per-customer builds fast and reuses the cached base.

```typescript JavaScript & TypeScript theme={"theme":"css-variables"}
import { Template } from 'e2b'

// Per-customer template built on top of a shared base template
export const template = Template()
  .fromTemplate('my-base-template')
  .copy('./customers/acme', '/app/config')
  .setEnvs({ CUSTOMER_ID: 'acme' })
```

```python Python theme={"theme":"css-variables"}
from e2b import Template

# Per-customer template built on top of a shared base template
template = (
    Template()
    .from_template("my-base-template")
    .copy("./customers/acme", "/app/config")
    .set_envs({"CUSTOMER_ID": "acme"})
)
```

## Build limits

Template builds are subject to the following limits:

* **Max build duration**: Builds can run for **up to 1 hour**. If a build exceeds this, it will be terminated.
* **Max vCPUs per build**: 8 vCPUs on Hobby, up to 32 vCPUs on Pro (on request), up to 32 vCPUs on Enterprise.
* **Max memory per build**: 8 GiB on Hobby, up to 32 GiB on Pro (on request), up to 32 GiB on Enterprise.
* **Free disk space in the built template**: 10 GiB on Hobby and 20 GiB on Pro and Enterprise by default. Request more with [`minFreeDiskMb`/`min_free_disk_mb`](https://docs.e2b.dev/template/build#minimum-free-disk-space), up to 25 GiB on Hobby and 50 GiB on Pro, custom on Enterprise.
* **Concurrent builds**: 20 on Hobby and Pro, custom on Enterprise.

See [Billing & limits](https://docs.e2b.dev/billing.md#plans) for the full list of plan limits. Need higher limits? Contact [support@e2b.dev](mailto:support@e2b.dev).
