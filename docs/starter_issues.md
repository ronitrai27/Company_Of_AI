# Starter issues (drafts, not posted yet)

Label each one `good first issue` on GitHub. Delete this file after posting them.

## 1. Add a new office background
The office has seven backgrounds. Add one: a light picture in `client/public/backgrounds/`, an entry in `client/src/modules/office/backgrounds.ts` and its id in `shared/office-settings.schema.json`.
Done when: it shows in the background menu, and is still selected after a reload.

## 2. Remove the leftover Daytona setup
E2B is the only sandbox provider, but `.env.example` still lists `DAYTONA_API_KEY` and `agent/agents/test/pyproject.toml` still depends on `daytona`.
Done when: both are gone, along with any experiment code that only used Daytona, `uv.lock` is updated and the tests pass.

## 3. Fix the outdated infra README
`infra/README.md` says the local stack has Valkey. `infra/docker-compose.yml` has no Valkey service.
Done when: the README lists what the compose files really start.

## 4. Test the office settings API
`client/src/app/api/office/route.ts` rejects unknown places, items and backgrounds, and nothing tests that. The web app has no test runner yet, so propose one in the issue first.
Done when: valid settings and each kind of invalid one are covered, and CI runs the tests.

## 5. Check the office with a keyboard and screen reader
Try to change the background, change furniture and open an agent without a mouse. Fix what you cannot reach or what is read out badly.
Done when: the pull request lists what was tried and what was fixed.
