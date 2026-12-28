import base64
import json
import sys

from playwright.sync_api import sync_playwright

MARK_JS = """() => {
  const sel = 'a[href],button,input,select,textarea,[role=button],[role=link],[role=tab],[role=option],[role=combobox],[role=checkbox],[onclick],summary';
  document.querySelectorAll('[data-aid]').forEach(e => e.removeAttribute('data-aid'));
  const out = []; let i = 0;
  for (const el of document.querySelectorAll(sel)) {
    const r = el.getBoundingClientRect(), st = getComputedStyle(el);
    if (r.width < 2 || r.height < 2 || st.visibility === 'hidden' || st.display === 'none') continue;
    if (r.bottom < 0 || r.top > window.innerHeight * 3) continue;
    el.setAttribute('data-aid', String(i));
    const lab = (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('placeholder')
                 || el.getAttribute('title') || el.name || el.id || '').trim().replace(/\\s+/g, ' ').slice(0, 70);
    const o = {id: i, tag: el.tagName.toLowerCase(), label: lab};
    if (el.type && el.tagName !== 'BUTTON') o.type = el.type;
    if (el.tagName === 'A') o.href = (el.getAttribute('href') || '').slice(0, 90);
    out.push(o); i++; if (i >= 80) break;
  }
  return out;
}"""

FORM_JS = """() => Array.from(document.querySelectorAll('input,select,textarea'))
  .filter(e => e.type !== 'hidden' && e.offsetParent !== null)
  .map(e => ({field: (e.labels && e.labels[0] ? e.labels[0].innerText : '') || e.name || e.id || e.getAttribute('aria-label') || e.placeholder || '',
              type: e.type,
              value: e.type === 'password' ? '***' : (e.type === 'checkbox' || e.type === 'radio') ? (e.checked ? 'checked' : '') : (e.value || '')}))
  .filter(x => x.value).map(x => ({...x, field: x.field.trim().slice(0, 60), value: String(x.value).slice(0, 200)}))"""

INFO_JS = """(el) => ({tag: el.tagName.toLowerCase(), type: el.type || '',
  label: (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('title') || '').trim().slice(0, 80),
  form_fields: el.form ? el.form.querySelectorAll('input:not([type=hidden]),select,textarea').length : 0})"""

cmd = json.loads(base64.b64decode(sys.argv[1]))
act = cmd["action"]
out = {}
with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    ctx = browser.contexts[0]
    page = ctx.pages[-1] if ctx.pages else ctx.new_page()
    page.bring_to_front()
    loc = lambda: page.locator(f'[data-aid="{cmd["id"]!s}"]').first
    if act == "goto":
        page.goto(cmd["url"], wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(1500)
    elif act == "read":
        out["elements"] = page.evaluate(MARK_JS)
        out["text"] = page.evaluate("() => document.body ? document.body.innerText : ''")[: cmd.get("max_chars", 3500)]
        out["has_password"] = page.locator("input[type=password]:visible").count() > 0
        out["has_captcha"] = page.locator("iframe[src*='captcha'], iframe[src*='challenges.cloudflare']").count() > 0
    elif act == "info":
        out["el"] = loc().evaluate(INFO_JS)
        out["form"] = page.evaluate(FORM_JS)
    elif act == "click":
        loc().click(timeout=10000)
        page.wait_for_timeout(1500)
    elif act == "type":
        l = loc(); l.fill(cmd["text"], timeout=10000)
        if cmd.get("enter"):
            l.press("Enter"); page.wait_for_timeout(2000)
    elif act == "select":
        loc().select_option(label=cmd["value"], timeout=10000)
    elif act == "scroll":
        page.mouse.wheel(0, 700 if cmd.get("down", True) else -700); page.wait_for_timeout(500)
    elif act == "screenshot":
        page.screenshot(path="/tmp/shot.jpg", type="jpeg", quality=55)
    elif act == "form":
        out["form"] = page.evaluate(FORM_JS)
    page = ctx.pages[-1]  # a click may open a new tab
    out["url"], out["title"] = page.url, page.title()
print("@@JSON@@" + json.dumps(out))
