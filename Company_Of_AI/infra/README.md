# infra

- `docker-compose.yml`: local development stack: Postgres with pgvector, and Temporal (its page: http://localhost:8233). Two optional services start only when you ask for them: `gateway` (the Rust gateway on http://localhost:8080) and `policy` (the Rust policy server on http://localhost:8090).
- `blender/`: Blender scripts that build and bake the office and agent scenes and export them as `.glb` files for the web app.
- `e2b/`: the E2B agent desktop template (Playwright and Chromium preinstalled) and the browser scripts copied into it.
- `workers/`: the Temporal worker that runs the agents, one workflow per run. See its [README](workers/README.md). For Temporal Cloud instead of the local one, set `TEMPORAL_*` in `.env`.

Planned, not in this folder yet: Valkey, Terraform for AWS, and k6 load tests and chaos scripts.
