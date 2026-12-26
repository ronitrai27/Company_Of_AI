# Good first issues

Five small tasks for a first contribution. None needs a paid API key. Setup is in [CONTRIBUTING.md](../CONTRIBUTING.md).

Maintainer: once these are posted on GitHub with the `good first issue` label, point the README table at the real issues and delete this file.

## 1. Add a new office background

The office has seven backgrounds. Add an eighth.

- Where: a picture in `client/public/backgrounds/`, an entry in `client/src/modules/office/backgrounds.ts`, and the same id in `shared/office-settings.schema.json`. No database change is needed.
- Tip: `client/scripts/build-backgrounds.py` paints four of the current ones with plain math. You can add yours there, or use a picture you made or that is public domain (say where it is from).
- Keep it light and low in contrast, 1920 x 1080 WebP. The current ones are all under 25 KB.

Done when: it shows in the background menu, is still selected after a reload, and the pull request has a screenshot.

## 2. Make the infra README match reality

`infra/README.md` describes Valkey, Terraform and k6 load tests. None of them is in the folder yet. It also leaves out what is there: the gateway service, `blender/`, `e2b/` and `workers/`.

Done when: every item in the README exists, or is clearly marked as planned, and each subfolder has one line saying what it is for.

## 3. Move through the office toolbar with arrow keys

The bar under the office has `role="toolbar"`, so screen reader users expect the left and right arrow keys to move between its buttons. Today only Tab does.

- Where: `client/src/modules/office/ViewControls.tsx`.
- Follow the [toolbar pattern](https://www.w3.org/WAI/ARIA/apg/patterns/toolbar/): one Tab stop for the whole bar, arrows to move, Home and End for the ends.
- Skip the buttons that are hidden while the bar is closed. Escape must still close an open popup.

Done when: every visible button can be reached with the arrow keys, Tab leaves the bar, and the pull request says how you tested it.

## 4. Add the first web tests

The office settings API rejects unknown places, items and backgrounds, but nothing tests that, and the web app has no test runner.

- Add [Vitest](https://vitest.dev/) to `client/` with a `pnpm test` script. The `@/` import alias has to work.
- Move `isPlaced` out of `client/src/app/api/office/route.ts` into `client/src/modules/office/decor.ts`, so a test can import it.
- Test it: valid settings, an unknown place, an unknown item, an emptied place that may be empty and one that may not, and values that are not an object.

Done when: `pnpm test` passes and the `web` job in `.github/workflows/ci.yml` runs it.

## 5. Check Python code with Ruff in CI

The project uses [Ruff](https://docs.astral.sh/ruff/), but CI does not run it. `agent/memory` already passes; `agent/agents` and `agent/voice` do not.

- Add a job to `.github/workflows/ci.yml` that runs `uvx ruff check` with a pinned Ruff version on `agent/`, `db/`, `infra/` and `client/scripts/`.
- Fix what it reports, or turn a rule off in the config with a short reason. Most findings have an automatic fix; read each change before you commit it.
- Do not reformat files in the same pull request.

Done when: the new job is green and the database and memory tests still pass.
