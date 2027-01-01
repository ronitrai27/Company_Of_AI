"""Login tool: saved logins (encrypted) and filling a site's sign-in form."""
from firebull import vault
from firebull.paths import WS
from firebull.registry import register

STATE = WS / "browser_state.json"


def _host(url):
    try:
        from urllib.parse import urlparse

        return (urlparse(url).hostname or "").lower().replace("www.", "")
    except Exception:
        return ""


def _host_ok(site, page_host):
    """True only when the page's host belongs to the saved site.

    A password is never filled on a look-alike domain: github.com.evil.com or the
    unrelated evil.com are refused; subdomains of the site (accounts.google.com)
    are fine.
    """
    site = (site or "").lower().replace("www.", "")
    page_host = (page_host or "").lower().replace("www.", "")
    if not site or not page_host:
        return False
    return page_host == site or page_host.endswith("." + site) or site.endswith("." + page_host)


@register(
    "login",
    "Log in to a site with a saved account. Actions: save (site, username, password -> encrypted vault; never ask "
    "the owner to type a password in chat), list (sites and usernames only), fill (open the site's login page — or use "
    "the page already open — fill username and password and submit), forget (remove one), state (save the browser "
    "cookies so the login stays for next time). The saved browser cookies are reused automatically on every job.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["save", "list", "fill", "forget", "state"]},
            "site": {"type": "string", "description": "Site key, e.g. instagram.com or github.com."},
            "username": {"type": "string"},
            "password": {"type": "string"},
            "url": {"type": "string", "description": "For fill: the login page url. Optional if a page is open."},
        },
        "required": ["action"],
    },
)
def login_tool(args):
    action = args.get("action")
    if action == "list":
        vault.import_local()
        return {"ok": True, "logins": vault.names()}
    if action == "save":
        return vault.save(args.get("site", ""), args.get("username", ""), args.get("password", ""))
    if action == "forget":
        return vault.forget(args.get("site", ""))
    if action == "state":
        from firebull.tools import browser

        path = browser.save_state()
        return {"ok": bool(path), "state_file": str(path)}
    if action == "fill":
        return _fill(args)
    return {"ok": False, "error": f"Unknown action {action}."}


FILL_JS = r"""
(args) => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2 && el.type !== 'hidden'; };
  const pick = (selectors) => {
    for (const sel of selectors) {
      const el = Array.from(document.querySelectorAll(sel)).find(vis);
      if (el) return el;
    }
    return null;
  };
  const user = pick(['input[autocomplete="username"]', 'input[name="username"]', 'input[name="email"]',
    'input[name="login"]', 'input[type="email"]', 'input[type="text"]']);
  const pass = pick(['input[type="password"]', 'input[name="password"]', 'input[name="pass"]']);
  if (pass) {
    const set = (el, val) => {
      el.focus();
      const proto = Object.getPrototypeOf(el);
      const desc = Object.getOwnPropertyDescriptor(proto, 'value');
      if (desc && desc.set) desc.set.call(el, val); else el.value = val;
      el.dispatchEvent(new Event('input', {bubbles: true}));
      el.dispatchEvent(new Event('change', {bubbles: true}));
    };
    if (user && args.username) set(user, args.username);
    if (args.password) set(pass, args.password);
    const button = pick(['button[type="submit"]', 'input[type="submit"]', 'button[name="login"]']);
    const form = pass.form;
    return {filled: true, has_user: !!user, has_pass: true, button: !!button, form: !!form};
  }
  return {filled: false, url: location.href, title: document.title};
}
"""


def _fill(args):
    from firebull.tools import browser

    site = (args.get("site") or "").strip()
    url = (args.get("url") or "").strip()
    key = (site or _host(url)).lower().replace("www.", "")
    row = vault.get(key)
    if not row:
        return {"ok": False, "error": f"No saved login for {site or url}. Use action save first (or ask the owner through the secrets card)."}
    page = browser.current_page()
    if url:
        if url.startswith("file://"):
            return {"ok": False, "error": "file:// pages are not a site login. Give an https:// address."}
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if not _host_ok(site or key, _host(url)):
            return {"ok": False, "error": f"That address ({_host(url)}) is not the saved site ({site or key}). Refusing to fill a password there."}
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(1200)
    here = _host(page.url)
    if not _host_ok(site or key, here):
        return {"ok": False, "error": f"The open page ({here or 'unknown'}) is not the saved site ({site or key}). Refusing to fill a password there."}
    # Only fill when the page really shows a sign-in form for this site.
    filled = page.evaluate(FILL_JS, {"username": row.get("username", ""), "password": row.get("password", "")})
    if not filled.get("filled"):
        return {"ok": False, "error": "No password field found on this page. Open the login page first.", **filled}
    page.wait_for_timeout(500)
    try:
        page.keyboard.press("Enter")
    except Exception:
        pass
    page.wait_for_timeout(3000)
    browser.save_state()
    after = _host(page.url)
    # Signing in usually leaves the login page. Still on it with a password box = not confirmed.
    still_login = page.evaluate("() => !!document.querySelector('input[type=password]')")
    ok = not still_login or after != here
    return {
        "ok": True,
        "url": page.url,
        "title": page.title(),
        "signed_in": bool(ok),
        "note": "" if ok else "The login form is still showing; the sign-in did not go through.",
    }
