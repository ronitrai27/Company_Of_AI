# Contributing

Thanks for helping. The [README](README.md) says what we are building and how it fits together. For anything bigger than a small fix, open an issue first so we can agree on the approach.

First time here? Pick one of the [good first issues](README.md#good-first-issues) and comment on it, or open an issue saying which one you took, so two people do not do the same work. Be kind: we follow a [code of conduct](CODE_OF_CONDUCT.md).

## Run it for development

[SETUP.md](SETUP.md) shows every service that Docker starts and what it does.

You need Docker, and Node 24 with pnpm 10 (`corepack enable`). Python and Rust run inside Docker. Run these from the repo root.

1. Copy `.env.example` to `.env` and set `BETTER_AUTH_SECRET` (`openssl rand -base64 32`).
2. Start everything but the web app: `docker compose watch policy worker voice`. This is five services: the worker, the policy server, the voice server, Temporal and Postgres. It also applies the migrations, and restarts a service when you save its code. Leave it open.
3. In a second terminal, start the web app: `cd client`, then `pnpm install` and `pnpm dev`

Only working on the web app? The database is enough: in step 2, run `docker compose up migrate` instead.

`docker compose up` (the whole app) and `pnpm dev` both use port 3000, so run one at a time.

The Rust gateway and sandbox controller are covered in [server/README.md](server/README.md). Rust runs in Docker, so you do not need it installed.

## Check your change

CI runs these on every pull request.

| Part | Command |
|---|---|
| Web app | in `client/`: `pnpm lint`, `pnpm build`, `pnpm exec tsc --noEmit` |
| Database, agents, worker | in the repo root: `docker compose up -d --build --wait` starts everything from zero |
| Rust | in `server/`: `cargo test` (or the Docker command in [server/README.md](server/README.md)) |
| Docs links | CI checks internal links in Markdown files (link check workflow) |

## Rules that are not negotiable

- Every table has `tenant_id` and row-level security. A new table calls `app.protect()`.
- Never edit a migration that has been applied. Add a new one.
- No secrets in code, docs, issues or prompts. `.env` is gitignored.
- Contracts first: change the schema in `shared/`, then the code.
- Numbers about performance or scale are measured, or labelled as estimates.

The full list is in [CLAUDE.md](CLAUDE.md).

## Pull requests

- One change per pull request.
- Commit messages are imperative and scoped, for example `gateway: add ws replay`.
- Say what you tested. For a visual change, add a screenshot.

By contributing you agree that your work is licensed under [Apache 2.0](LICENSE).
