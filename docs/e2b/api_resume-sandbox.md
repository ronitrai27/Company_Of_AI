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

# Resume sandbox

> Resume the sandbox. Answers 409 when the sandbox is already running, or when its snapshot was taken while the sandbox guest agent was not responding and a plain resume would restore that memory (error_code sandbox_snapshot_guest_agent_unresponsive); resume such a sandbox without memory (`memory: false`).



## OpenAPI

````yaml /openapi-public.yaml post /sandboxes/{sandboxID}/resume
openapi: 3.1.0
info:
  title: E2B API
  version: 0.1.0
  description: >-
    Complete E2B developer API. Platform endpoints are served on api.e2b.app.
    Sandbox endpoints (envd) are served on the shared sandbox host
    (sandbox.e2b.app); target a specific sandbox with the E2b-Sandbox-Id and
    E2b-Sandbox-Port headers.
servers:
  - url: https://api.e2b.app
    description: E2B Platform API
security: []
tags:
  - name: Sandboxes
  - name: Templates
  - name: Tags
  - name: Volumes
  - name: Envd
  - name: Filesystem
  - name: Process
  - name: Teams
  - name: Secrets
  - name: Events
  - name: Webhooks
paths:
  /sandboxes/{sandboxID}/resume:
    servers:
      - url: https://api.e2b.app
        description: E2B Platform API
    post:
      tags:
        - Sandboxes
      summary: Resume sandbox
      description: >-
        Resume the sandbox. Answers 409 when the sandbox is already running, or
        when its snapshot was taken while the sandbox guest agent was not
        responding and a plain resume would restore that memory (error_code
        sandbox_snapshot_guest_agent_unresponsive); resume such a sandbox
        without memory (`memory: false`).
      operationId: postSandboxResume
      parameters:
        - $ref: '#/components/parameters/sandboxID'
      requestBody:
        required: false
        content:
          application/json:
            schema:
              $ref: '#/components/schemas/ResumedSandbox'
      responses:
        '201':
          description: The sandbox was resumed successfully
          content:
            application/json:
              schema:
                $ref: '#/components/schemas/Sandbox'
        '400':
          description: Bad request
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 400
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                invalidSandboxId:
                  summary: The sandbox ID is malformed
                  value:
                    code: 400
                    message: Invalid sandbox ID
        '401':
          description: Authentication error
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 401
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                missingAuthentication:
                  summary: No supported authentication header was supplied
                  value:
                    code: 401
                    message: authorization header is missing
        '403':
          description: Forbidden
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 403
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                teamBanned:
                  summary: The team is banned at authentication
                  value:
                    code: 403
                    message: team is banned
                teamBlocked:
                  summary: >-
                    The authenticated team is blocked. The message may append a
                    reason
                  value:
                    code: 403
                    message: team is blocked
        '404':
          description: Not found
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 404
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                sandboxNotFound:
                  summary: No accessible sandbox or saved snapshot was found
                  value:
                    code: 404
                    message: >-
                      Sandbox "sandboxid" doesn't exist or you don't have access
                      to it
        '409':
          description: Conflict
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 409
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                alreadyRunning:
                  summary: The sandbox is already running
                  value:
                    code: 409
                    message: Sandbox sandboxid is already running
        '429':
          description: Too many requests
          headers:
            Retry-After:
              description: >-
                When present, the number of seconds to wait before retrying the
                request.
              required: false
              schema:
                type: integer
                minimum: 0
              example: 30
            RateLimit-Limit:
              description: Configured rate-limit burst size.
              schema:
                type: integer
            RateLimit-Remaining:
              description: Requests remaining in the rate-limit window.
              schema:
                type: integer
            RateLimit-Reset:
              description: Seconds until the rate-limit window resets.
              schema:
                type: integer
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 429
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                rateLimitExceeded:
                  summary: A configured API rate limit was exceeded
                  value:
                    code: 429
                    message: Rate limit exceeded
        '500':
          description: Server error
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 500
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                operationFailed:
                  summary: The saved snapshot lookup fails
                  value:
                    code: 500
                    message: Error when getting snapshot
        '503':
          description: Service unavailable
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 503
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                capacityUnavailable:
                  summary: No node has capacity for the requested sandbox
                  value:
                    code: 503
                    message: >-
                      Failed to place sandbox: not enough capacity for the
                      requested resources right now, please retry shortly
                    error_code: sandbox_capacity_unavailable
        '504':
          description: Backend timeout
          content:
            application/json:
              schema:
                required:
                  - code
                  - message
                properties:
                  code:
                    type: integer
                    format: int32
                    description: Error code
                    example: 504
                  error_code:
                    type: string
                    description: >-
                      Machine-readable semantic error code. Not a closed set;
                      initial values: sandbox_capacity_unavailable,
                      sandbox_placement_timeout, sandbox_no_compatible_node,
                      sandbox_create_failed (a node could not create the sandbox
                      this time; retry), sandbox_create_refused (a node refused
                      the sandbox for a reason no retry changes, such as a vcpu
                      count out of bounds in the stored build; a server error,
                      since no request field reaches that check),
                      internal_server_error, secret_limit_reached,
                      idempotency_request_mismatch, idempotency_in_progress,
                      idempotency_outcome_unknown,
                      sandbox_snapshot_guest_agent_unresponsive (a plain resume
                      of a snapshot taken while the sandbox guest agent was not
                      responding; resume it with memory: false).
                  message:
                    type: string
                    description: Error
                type: object
              examples:
                placementTimeout:
                  summary: Placement times out before its first attempt
                  value:
                    code: 504
                    message: 'Failed to place sandbox: placement timed out, please retry'
                    error_code: sandbox_placement_timeout
      deprecated: true
      security:
        - ApiKeyAuth: []
components:
  parameters:
    sandboxID:
      name: sandboxID
      in: path
      required: true
      schema:
        type: string
  schemas:
    ResumedSandbox:
      properties:
        timeout:
          type: integer
          format: int32
          minimum: 0
          default: 15
          description: Time to live for the sandbox in seconds.
        cpuCount:
          allOf:
            - $ref: '#/components/schemas/CPUCount'
          description: >-
            Online vCPU target for the resumed sandbox. Defaults to the
            snapshot's cpuCount; at most the template's maxCpuCount (fixed-size
            templates accept only their cpuCount).
        memoryMB:
          allOf:
            - $ref: '#/components/schemas/MemoryMB'
          description: >-
            Memory for the resumed sandbox in MiB. Defaults to the memory the
            sandbox had when it was paused; at most the template's maxMemoryMB,
            in steps of 128 MiB above its memoryMB. A size below the one the
            sandbox paused with, down to the template's memoryMB, is accepted
            only where resuming with less memory is enabled, and is refused with
            400 elsewhere. It is best effort: the sandbox may keep more memory
            than asked for, never less, and the response's memoryMB reports the
            size it kept.
        autoPause:
          type: boolean
          deprecated: true
          description: Automatically pauses the sandbox after the timeout
        memory:
          type: boolean
          description: >-
            Defaults to true. When false, resume from disk state only: the
            sandbox cold-boots fresh and any memory in the snapshot is ignored,
            never modified or deleted. Disk state has crash-recovery semantics —
            writes not flushed before the pause may be lost. A no-op for
            snapshots that contain no memory. Rejected with an error in
            environments where this capability is not enabled, never silently
            downgraded to a memory restore. A snapshot taken while the sandbox
            guest agent was not responding (envdUnresponsiveAtPause) can only be
            resumed this way, and needs no enablement.
      type: object
    Sandbox:
      required:
        - templateID
        - sandboxID
        - clientID
        - envdVersion
      properties:
        templateID:
          type: string
          description: Identifier of the template from which is the sandbox created
        sandboxID:
          type: string
          description: Identifier of the sandbox
        alias:
          type: string
          description: Alias of the template
        clientID:
          type: string
          deprecated: true
          description: Identifier of the client
        envdVersion:
          $ref: '#/components/schemas/EnvdVersion'
        envdAccessToken:
          type: string
          description: Access token used for envd communication
        trafficAccessToken:
          type:
            - string
            - 'null'
          x-omitempty: true
          description: Token required for accessing sandbox via proxy.
        domain:
          type:
            - string
            - 'null'
          x-omitempty: true
          description: Base domain where the sandbox traffic is accessible
        cpuCount:
          allOf:
            - $ref: '#/components/schemas/CPUCount'
          description: >-
            Online vCPUs the sandbox runs with. A connect reports the count of
            the sandbox it returns, which differs from a requested cpuCount when
            the request was ignored. Absent from older API versions.
        memoryMB:
          allOf:
            - $ref: '#/components/schemas/MemoryMB'
          description: >-
            Memory the sandbox runs with in MiB. A connect reports the size of
            the sandbox it returns, which differs from a requested memoryMB when
            the request was ignored. A resume or connect that asked for less
            memory than the sandbox paused with reports the size the sandbox
            kept, which can be more than asked. While the API does not know a
            sandbox's size (it was started by an older API version, for
            example), this reports its boot RAM. Absent from older API versions.
      type: object
    CPUCount:
      type: integer
      format: int32
      minimum: 1
      description: CPU cores for the sandbox
    MemoryMB:
      type: integer
      format: int32
      minimum: 128
      description: Memory for the sandbox in MiB
    EnvdVersion:
      type: string
      description: Version of the envd running in the sandbox
  securitySchemes:
    ApiKeyAuth:
      type: apiKey
      in: header
      name: X-API-Key

````