---
name: browser-first-steps
description: Open a site in the live browser, read it, screenshot it, and check it really loaded before believing a result.
tags: browser, screenshot, web, verification
source: firebull
---

# Browser: first steps

1. `browser` action `open` with the URL. The reply carries `url`, `title` and any `captcha` it spotted.
2. Check `title` and `url` are the page you asked for. An error page, a search wall or "about:blank" means it did not open.
3. `browser` action `text` gives the page's readable text (no length limit on the page side; the tool clips for the prompt).
4. `browser` action `screenshot` saves a PNG and returns `image_path`. Only call it a screenshot proof when `ok` is true and the URL in the reply is the page you wanted.
5. If `ok` is false, read the `error`: missing browser binary, proxy refused, DNS, timeout. Fix the cause rather than repeating the same call.
6. `browser` action `click`, `fill`, `eval`, `back`, `reload` need a page that is already open; each returns what the new page looks like.
7. Close it with `browser` action `close` when the job is done so the next job gets a clean browser.

Never say the page opened when the tool answered `ok: false`.