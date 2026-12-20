import { TabItem, Tabs } from '@astrojs/starlight/components'
import ConceptVisual from '@components/ConceptVisual.astro'

Daytona sandboxes are isolated by default. Code running in a sandbox cannot read another sandbox's filesystem or memory, is not on a shared network with other sandboxes, and its credentials and API access are scoped to its own organization.

Isolation operates at three boundaries:

| **Boundary** | **What is separated**                                        | **Mechanisms**                                                                                                                                                                                 |
| ------------ | ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Runtime      | Processes, filesystem, memory, and devices of each sandbox   | • <u>[**Sandbox classes**](/docs/en/sandboxes)</u> <br /> • <u>[**Reserved resources**](/docs/en/sandboxes#resources)</u>                                                                      |
| Network      | Traffic entering (ingress) and leaving (egress) each sandbox | • <u>[**Network limits**](/docs/en/network-limits)</u> <br /> • <u>[**Preview authentication**](/docs/en/preview)</u> <br /> • <u>[**Link networks**](/docs/en/sandboxes#linked-sandboxes)</u> |
| Organization | Access to sandboxes, data, and credentials                   | • <u>[**Organizations**](/docs/en/organizations)</u> <br /> • <u>[**API key permissions**](/docs/en/api-keys#permissions--scopes)</u> <br /> • <u>[**Secrets**](/docs/en/secrets)</u>          |

<ConceptVisual name="isolation" />

## Runtime isolation

Runtime isolation separates what runs inside one sandbox from the runner it executes on and from every other sandbox. Each sandbox runs as an isolated instance with its own processes, network, filesystem mounts, and inter-process communication: see [architecture](/docs/en/architecture#sandbox-runners) for details.

Resources are part of the runtime boundary. Each sandbox reserves its own **vCPU**, **memory**, and **disk**, enforced as hard limits, so one sandbox cannot consume the resources of another regardless of what its code does. Sandbox classes differ in the kind of boundary they provide:

| **Sandbox class**                          | **Runtime boundary**                                                                                                                                        |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Container                                  | Isolated container with dedicated namespaces and enforced resource limits. Code runs as root inside the sandbox without affecting the runner.               |
| VM sandboxes <br /> (Linux VM and Windows) | Full virtual machine with its own kernel. The hardware virtualization boundary enables VM-only capabilities: <u>[**pause / resume**](/docs/en/sandboxes#pause--resume-sandboxes)</u>, <u>[**fork**](/docs/en/sandboxes#fork-sandboxes)</u>, and <u>[**hot snapshots**](/docs/en/snapshots#create-snapshot-from-sandbox)</u>. |
| GPU                                        | Isolated container with exclusive GPU allocation: assigned GPU devices belong to one sandbox at a time and are never shared.                                 |

Resource limits are visible inside the sandbox through `cgroup` values. Tools such as `nproc` and `free` read host-level values and do not reflect the sandbox's own limits:

```bash
cat /sys/fs/cgroup/cpu.max      # "<quota> <period>" (cores = quota / period)
cat /sys/fs/cgroup/memory.max   # bytes
df -h /                         # disk
```

## Network isolation

Network isolation controls traffic in each direction separately. Outbound and inbound access are configured per sandbox; sandbox-to-sandbox networking is off unless sandboxes are explicitly linked.

| **Direction**       | **Default**                                          | **Controls**                                                                                                              |
| ------------------- | ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Sandbox to internet | Open on Tier 3 and above; restricted on Tier 1 and 2 | <u>[**Network limits**](/docs/en/network-limits)</u>: block all, CIDR allow list, domain allow list, or <u>[**outbound proxy**](/docs/en/network-limits#outbound-proxy)</u> |
| Internet to sandbox | Authenticated preview URLs and SSH access            | <u>[**Preview tokens and signed URLs**](/docs/en/preview)</u> and <u>[**SSH tokens**](/docs/en/ssh-access)</u>; the **`public`** flag opts previews out of authentication |
| Sandbox to sandbox  | No shared network                                    | <u>[**Linked sandboxes**](/docs/en/sandboxes#linked-sandboxes)</u> join a parent and its children into a link network     |

<Tabs syncKey="network-direction">
<TabItem label="Outbound">

**Outbound** traffic passes a per-sandbox firewall. [Tier-based restrictions](/docs/en/network-limits#tier-based-network-restrictions) apply automatically, and each sandbox can be locked down further with one of three mutually exclusive settings: block all traffic, allow specific CIDR ranges, or allow specific domains. Under the default tier policy, [essential services](/docs/en/network-limits#essential-services) such as package registries stay reachable on all tiers. A sandbox-level allow list or block-all setting on Tier 3 or Tier 4 is strict: essential services do not bypass it.

<Tabs syncKey="language">
<TabItem label="Python" icon="seti:python">

```python
from daytona import Daytona
from daytona.v0 import CreateSandboxFromSnapshotParams

daytona = Daytona()

# Block all outbound traffic
sandbox = daytona.v0.create(CreateSandboxFromSnapshotParams(
    network_block_all=True,
))

# Or allow specific domains only
sandbox = daytona.v0.create(CreateSandboxFromSnapshotParams(
    domain_allow_list="example.com,*.daytona.io",
))

# Or allow specific CIDR ranges only
sandbox = daytona.v0.create(CreateSandboxFromSnapshotParams(
    network_allow_list="208.80.154.232/32,192.168.1.0/24",
))
```

</TabItem>
<TabItem label="TypeScript" icon="seti:typescript">

```typescript
import { Daytona } from '@daytona/sdk'

const daytona = new Daytona()

// Block all outbound traffic
const blocked = await daytona.v0.create({
  networkBlockAll: true,
})

// Or allow specific domains only
const domainRestricted = await daytona.v0.create({
  domainAllowList: 'example.com,*.daytona.io',
})

// Or allow specific CIDR ranges only
const cidrRestricted = await daytona.v0.create({
  networkAllowList: '208.80.154.232/32,192.168.1.0/24',
})
```

</TabItem>
<TabItem label="Ruby" icon="seti:ruby">

```ruby
require 'daytona'

daytona = Daytona::Daytona.new

# Block all outbound traffic
sandbox = daytona.create(
  Daytona::CreateSandboxFromSnapshotParams.new(
    network_block_all: true
  )
)

# Or allow specific domains only
sandbox = daytona.create(
  Daytona::CreateSandboxFromSnapshotParams.new(
    domain_allow_list: 'example.com,*.daytona.io'
  )
)

# Or allow specific CIDR ranges only
sandbox = daytona.create(
  Daytona::CreateSandboxFromSnapshotParams.new(
    network_allow_list: '208.80.154.232/32,192.168.1.0/24'
  )
)
```

</TabItem>
<TabItem label="Go" icon="seti:go">

```go
package main

import (
	"context"

	"github.com/daytona/clients/sdk-go/pkg/daytona"
	"github.com/daytona/clients/sdk-go/pkg/types"
)

func main() {
	client, _ := daytona.NewClient()
	ctx := context.Background()

	// Block all outbound traffic
	_, err := client.Create(ctx, types.SnapshotParams{
		SandboxBaseParams: types.SandboxBaseParams{
			NetworkBlockAll: true,
		},
	})
	if err != nil {
		// handle error
	}

	// Or allow specific domains only
	domainAllowList := "example.com,*.daytona.io"
	_, err = client.Create(ctx, types.SnapshotParams{
		SandboxBaseParams: types.SandboxBaseParams{
			DomainAllowList: &domainAllowList,
		},
	})
	if err != nil {
		// handle error
	}

	// Or allow specific CIDR ranges only
	networkAllowList := "208.80.154.232/32,192.168.1.0/24"
	_, err = client.Create(ctx, types.SnapshotParams{
		SandboxBaseParams: types.SandboxBaseParams{
			NetworkAllowList: &networkAllowList,
		},
	})
	if err != nil {
		// handle error
	}
}
```

</TabItem>
<TabItem label="Java" icon="seti:java">

```java
import io.daytona.sdk.Daytona;
import io.daytona.sdk.Sandbox;
import io.daytona.sdk.model.CreateSandboxFromSnapshotParams;

public class App {
    public static void main(String[] args) {
        try (Daytona daytona = new Daytona()) {
            // Block all outbound traffic
            CreateSandboxFromSnapshotParams blockedParams = new CreateSandboxFromSnapshotParams();
            blockedParams.setNetworkBlockAll(true);
            Sandbox blocked = daytona.create(blockedParams);

            // Or allow specific domains only
            CreateSandboxFromSnapshotParams domainParams = new CreateSandboxFromSnapshotParams();
            domainParams.setDomainAllowList("example.com,*.daytona.io");
            Sandbox domainRestricted = daytona.create(domainParams);
        }
    }
}
```

</TabItem>
<TabItem label="CLI" icon="seti:shell">

```bash
# Block all outbound traffic
daytona-v0 create --network-block-all

# Or allow specific CIDR ranges only
daytona-v0 create --network-allow-list '208.80.154.232/32,192.168.1.0/24'
```

</TabItem>
<TabItem label="API" icon="seti:json">

```bash
# Block all outbound traffic
curl 'https://app.daytona.io/api/sandbox' \
  --request POST \
  --header 'Content-Type: application/json' \
  --header 'Authorization: Bearer YOUR_API_KEY' \
  --data '{
  "networkBlockAll": true
}'

# Or allow specific domains only
curl 'https://app.daytona.io/api/sandbox' \
  --request POST \
  --header 'Content-Type: application/json' \
  --header 'Authorization: Bearer YOUR_API_KEY' \
  --data '{
  "domainAllowList": "example.com,*.daytona.io"
}'

# Or allow specific CIDR ranges only
curl 'https://app.daytona.io/api/sandbox' \
  --request POST \
  --header 'Content-Type: application/json' \
  --header 'Authorization: Bearer YOUR_API_KEY' \
  --data '{
  "networkAllowList": "208.80.154.232/32,192.168.1.0/24"
}'
```

</TabItem>
</Tabs>

</TabItem>
<TabItem label="Inbound">

**Inbound** traffic reaches a sandbox through [preview URLs](/docs/en/preview) or [SSH access](/docs/en/ssh-access), and both paths are authenticated: preview URLs require a preview token or a signed URL unless the sandbox is explicitly made public, and SSH connections require an SSH access token.

<Tabs syncKey="language">
<TabItem label="Python" icon="seti:python">

```python
from daytona import Daytona

daytona = Daytona()
sandbox = daytona.v0.create()

# Preview URLs require a token unless the sandbox is public
preview = sandbox.get_preview_link(3000)
print(preview.url)    # https://3000-{sandboxId}.{proxy-domain}
print(preview.token)  # sent via the x-daytona-preview-token header
```

</TabItem>
<TabItem label="TypeScript" icon="seti:typescript">

```typescript
import { Daytona } from '@daytona/sdk'

const daytona = new Daytona()
const sandbox = await daytona.v0.create()

// Preview URLs require a token unless the sandbox is public
const preview = await sandbox.getPreviewLink(3000)
console.log(preview.url)    // https://3000-{sandboxId}.{proxy-domain}
console.log(preview.token)  // sent via the x-daytona-preview-token header
```

</TabItem>
<TabItem label="Ruby" icon="seti:ruby">

```ruby
require 'daytona'

daytona = Daytona::Daytona.new
sandbox = daytona.create

# Preview URLs require a token unless the sandbox is public
preview = sandbox.preview_url(3000)
puts preview.url    # https://3000-{sandboxId}.{proxy-domain}
puts preview.token  # sent via the x-daytona-preview-token header
```

</TabItem>
<TabItem label="Go" icon="seti:go">

```go
package main

import (
	"context"
	"fmt"

	"github.com/daytona/clients/sdk-go/pkg/daytona"
	"github.com/daytona/clients/sdk-go/pkg/types"
)

func main() {
	client, _ := daytona.NewClient()
	ctx := context.Background()

	sandbox, err := client.Create(ctx, types.SnapshotParams{})
	if err != nil {
		// handle error
	}

	// Preview URLs require a token unless the sandbox is public
	preview, err := sandbox.GetPreviewLink(ctx, 3000)
	if err != nil {
		// handle error
	}
	fmt.Println(preview.URL)   // https://3000-{sandboxId}.{proxy-domain}
	fmt.Println(preview.Token) // sent via the x-daytona-preview-token header
}
```

</TabItem>
<TabItem label="CLI" icon="seti:shell">

```bash
# Create a public sandbox (preview URLs skip authentication)
daytona-v0 create --public

# Or get a signed preview URL for an existing sandbox
daytona-v0 preview-url <sandbox-name> --port 3000 --expires 3600
```

</TabItem>
<TabItem label="API" icon="seti:json">

```bash
# Get a standard preview URL and token
curl 'https://app.daytona.io/api/sandbox/{sandboxId}/ports/3000/preview-url' \
  --header 'Authorization: Bearer YOUR_API_KEY'

# Authenticate to the preview with the returned token
curl -H "x-daytona-preview-token: PREVIEW_TOKEN" \
  "https://3000-{sandboxId}.{proxy-domain}"
```

</TabItem>
</Tabs>

</TabItem>
<TabItem label="Between sandboxes">

**Between sandboxes**, there is no shared network. [Linked sandboxes](/docs/en/sandboxes#linked-sandboxes) are the deliberate exception: children are scheduled onto the same runner as their parent and joined into a link network where each sandbox is reachable by name, while remaining isolated from every sandbox outside the group.

<Tabs syncKey="language">
<TabItem label="Python" icon="seti:python">

```python
from daytona import Daytona
from daytona.v0 import CreateSandboxFromSnapshotParams

daytona = Daytona()

parent = daytona.v0.create()

# Only linked sandboxes share a network; everything else is isolated
child = daytona.v0.create(CreateSandboxFromSnapshotParams(
    linked_sandbox=parent.id,
    ephemeral=True,
))

# Sandboxes on the link network are reachable by name
response = child.process.exec(f"curl http://{parent.name}:3000/")
```

</TabItem>
<TabItem label="TypeScript" icon="seti:typescript">

```typescript
import { Daytona } from '@daytona/sdk'

const daytona = new Daytona()

const parent = await daytona.v0.create()

// Only linked sandboxes share a network; everything else is isolated
const child = await daytona.v0.create({
  linkedSandbox: parent.id,
  ephemeral: true,
})

// Sandboxes on the link network are reachable by name
const response = await child.process.executeCommand(
  `curl http://${parent.name}:3000/`
)
```

</TabItem>
<TabItem label="Ruby" icon="seti:ruby">

```ruby
require 'daytona'

daytona = Daytona::Daytona.new

parent = daytona.create

# Only linked sandboxes share a network; everything else is isolated
child = daytona.create(
  Daytona::CreateSandboxFromSnapshotParams.new(
    linked_sandbox: parent.id,
    ephemeral: true
  )
)

# The link network registers each sandbox under its name and ID as DNS aliases.
# The Ruby SDK does not expose the sandbox name, so address the parent by ID.
response = child.process.exec(command: "curl http://#{parent.id}:3000/")
```

</TabItem>
<TabItem label="Go" icon="seti:go">

```go
package main

import (
	"context"
	"fmt"

	"github.com/daytona/clients/sdk-go/pkg/daytona"
	"github.com/daytona/clients/sdk-go/pkg/types"
)

func main() {
	client, _ := daytona.NewClient()
	ctx := context.Background()

	parent, err := client.Create(ctx, types.SnapshotParams{})
	if err != nil {
		// handle error
	}

	// Only linked sandboxes share a network; everything else is isolated
	child, err := client.Create(ctx, types.SnapshotParams{
		SandboxBaseParams: types.SandboxBaseParams{
			LinkedSandbox: parent.ID,
			Ephemeral:     true,
		},
	})
	if err != nil {
		// handle error
	}

	// Sandboxes on the link network are reachable by name
	response, err := child.Process.ExecuteCommand(
		ctx, fmt.Sprintf("curl http://%s:3000/", parent.Name),
	)
	if err != nil {
		// handle error
	}
	fmt.Println(response.Result)
}
```

</TabItem>
<TabItem label="Java" icon="seti:java">

```java
import io.daytona.sdk.Daytona;
import io.daytona.sdk.Sandbox;
import io.daytona.sdk.model.CreateSandboxFromSnapshotParams;
import io.daytona.sdk.model.ExecuteResponse;

public class App {
    public static void main(String[] args) {
        try (Daytona daytona = new Daytona()) {
            Sandbox parent = daytona.create();

            // Only linked sandboxes share a network; everything else is isolated
            CreateSandboxFromSnapshotParams childParams = new CreateSandboxFromSnapshotParams();
            childParams.setLinkedSandbox(parent.getId());
            childParams.setAutoDeleteInterval(0); // linked sandboxes must be ephemeral
            Sandbox child = daytona.create(childParams);

            // Sandboxes on the link network are reachable by name
            ExecuteResponse response = child.getProcess()
                .executeCommand("curl http://" + parent.getName() + ":3000/");
        }
    }
}
```

</TabItem>
<TabItem label="API" icon="seti:json">

```bash
# Create parent sandbox
curl 'https://app.daytona.io/api/sandbox' \
  --request POST \
  --header 'Content-Type: application/json' \
  --header 'Authorization: Bearer YOUR_API_KEY' \
  --data '{}'

# Create linked child sandbox (replace PARENT_SANDBOX_ID)
curl 'https://app.daytona.io/api/sandbox' \
  --request POST \
  --header 'Content-Type: application/json' \
  --header 'Authorization: Bearer YOUR_API_KEY' \
  --data '{
  "linkedSandbox": "PARENT_SANDBOX_ID",
  "autoDeleteInterval": 0
}'
```

</TabItem>
</Tabs>

</TabItem>
</Tabs>

## Organization isolation

Organization isolation separates tenants. Every sandbox, snapshot, and volume belongs to exactly one [organization](/docs/en/organizations), and access control is enforced at that boundary: an API key from one organization cannot see or operate on another organization's resources.

Within an organization, access narrows further to the following mechanisms:

<Tabs syncKey="organization-mechanism">
<TabItem label="Scoped API keys">

**[API key permissions](/docs/en/api-keys#permissions--scopes)** scope what a key can do. A key issued with only `write:sandboxes` cannot delete snapshots or read volumes.

**[Managed API keys](/docs/en/api-keys#managed-api-keys)** issue scoped child keys at runtime, so a multi-tenant application can hand each tenant a key limited to its own operations.

```bash
# A manager key issues a child key scoped to one tenant's operations;
# child key permissions must be a subset of the manager key's permissions
curl 'https://app.daytona.io/api/api-keys' \
  --request POST \
  --header 'X-Daytona-Organization-ID: YOUR_ORGANIZATION_ID' \
  --header 'Content-Type: application/json' \
  --header 'Authorization: Bearer YOUR_MANAGER_API_KEY' \
  --data '{
  "name": "tenant-a-key",
  "permissions": ["write:sandboxes", "delete:sandboxes"]
}'
```

</TabItem>
<TabItem label="Secrets">

**[Secrets](/docs/en/secrets)** keep plaintext credentials out of sandbox environment variables. The sandbox holds a placeholder; the outbound proxy substitutes it in HTTPS request headers sent to the secret's allowed hosts.

Before running this example:

1. Open [Daytona Secrets ↗](https://app.daytona.io/dashboard/secrets) in the organization that will own the sandbox.
2. Create `github-api-token` with a GitHub token that has only the permissions your workflow requires.
3. Set **Allowed Hosts** to `api.github.com` before saving the secret.

Provisioning requires `manage:secrets`; mounting the existing name requires `write:sandboxes`, not `manage:secrets`. Run the SDK code on your trusted host, keeping its Daytona API key there.

```python
from daytona import Daytona
from daytona.v0 import CreateSandboxFromSnapshotParams

daytona = Daytona()

# The sandbox receives a placeholder instead of the token
sandbox = daytona.v0.create(CreateSandboxFromSnapshotParams(
    secrets={
        "GITHUB_TOKEN": "github-api-token",
    },
))

# Use the placeholder in an HTTPS request header
response = sandbox.process.exec(
    'curl -s -o /dev/null -w "%{http_code}" '
    '-H "Authorization: Bearer $GITHUB_TOKEN" https://api.github.com/user'
)
print(response.result)
```

The allowlist controls substitution destinations, not the API actions the credential authorizes. Use provider-side permissions to restrict those actions. Placeholders do not resolve in bodies, query strings, SSH, native database protocols, or local signing; see [substitution scope](/docs/en/secrets#substitution-scope).

</TabItem>
<TabItem label="Volume subpath">

**[Volumes](/docs/en/volumes)** scope shared data with a `subpath`, so each sandbox mounts only its tenant's slice of a shared volume.

```python
from daytona import Daytona
from daytona.v0 import CreateSandboxFromSnapshotParams, VolumeMount

daytona = Daytona()
volume = daytona.v0.volume.get("tenant-data", create=True)

# Each sandbox mounts only its tenant's slice of the shared volume
sandbox = daytona.v0.create(CreateSandboxFromSnapshotParams(
    volumes=[VolumeMount(
        volume_id=volume.id,
        mount_path="/home/daytona/data",
        subpath="tenants/tenant-a",
    )],
))
```

</TabItem>
</Tabs>