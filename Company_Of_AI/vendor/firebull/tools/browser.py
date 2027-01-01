"""Live browser control with Playwright, a visible cursor overlay, and screenshots.

Every thread gets its own browser. A job runs in one worker thread, so parallel
jobs each drive their own browser with their own page and cookies. Nothing is
shared, so one job never clicks in another job's window.
"""
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from firebull.paths import SHOTS
from firebull.registry import register
from firebull.system import apply_libs

# sandbox chromium needs bundled system libs (this machine)
_libs = Path("/workspace/.cache/chrome-libs/usr/lib/x86_64-linux-gnu")
if _libs.exists():
    _cur = os.environ.get("LD_LIBRARY_PATH", "")
    if str(_libs) not in _cur:
        os.environ["LD_LIBRARY_PATH"] = f"{_libs}:{_cur}" if _cur else str(_libs)

import urllib.parse

_local = threading.local()
_all = []
_all_lock = threading.Lock()

# Draws a real-looking cursor on the page, so screenshots show where the agent acts.
CURSOR_JS = r"""
(() => {
  window.__cursor = function(x, y) {
    let st = document.getElementById('__cursor_style');
    if (!st) {
      st = document.createElement('style');
      st.id = '__cursor_style';
      st.textContent = '#__cursor{position:fixed;width:22px;height:22px;margin:-2px 0 0 -2px;z-index:2147483647;pointer-events:none;transition:left .18s ease,top .18s ease;filter:drop-shadow(0 1px 2px rgba(0,0,0,.6));}#__cursor svg{width:22px;height:22px;display:block}';
      document.documentElement.appendChild(st);
    }
    let c = document.getElementById('__cursor');
    if (!c) {
      c = document.createElement('div');
      c.id = '__cursor';
      c.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 2 L4 20 L9.5 15.5 L13 22 L16 20.5 L12.5 14 L20 14 Z" fill="#111" stroke="#fff" stroke-width="1.5"/></svg>';
      document.documentElement.appendChild(c);
    }
    c.style.left = x + 'px';
    c.style.top = y + 'px';
    return true;
  };
})();
"""


# Hides the common headless/automation signs, so sites do not block the browser at once.
STEALTH_JS = r"""
(() => {
  Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
  Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
  Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
  window.chrome = window.chrome || {runtime: {}};
  const original = window.navigator.permissions && window.navigator.permissions.query;
  if (original) {
    window.navigator.permissions.query = (params) => (
      params && params.name === 'notifications'
        ? Promise.resolve({state: Notification.permission})
        : original(params)
    );
  }
})();
"""


def _new_context(browser, **extra):
    """A normal-looking browser context: real UA, locale, timezone and hidden automation flags."""
    version = ""
    try:
        version = browser.version or ""
    except Exception:
        version = ""
    user_agent = (
        f"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{version} Safari/537.36"
        if version
        else "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    )
    viewport = extra.pop("viewport", {"width": 1280, "height": 800})
    context = browser.new_context(
        viewport=viewport,
        user_agent=user_agent,
        locale="en-US",
        timezone_id="Asia/Kolkata",
        extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
        **extra,
    )
    try:
        context.add_init_script(STEALTH_JS)
    except Exception:
        pass
    return context


def _goto(page, url):
    """Open a URL; if the page is slow, accept a partial load instead of failing."""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
    except Exception:
        page.goto(url, wait_until="commit", timeout=45000)


def _state_file():
    """Where browser cookies and local storage are kept between jobs (encrypted)."""
    from firebull.paths import WS

    return WS / "browser_state.enc"


def _save_state_dict(storage):
    """Encrypt the cookies/local storage blob before it touches disk."""
    from firebull import vault
    path = _state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(vault.encrypt_text(json.dumps(storage)))


def _load_state_dict():
    """Decrypted cookies/local storage from disk, or None."""
    from firebull import vault
    path = _state_file()
    legacy = path.with_name("browser_state.json")
    if path.exists():
        try:
            text = vault.decrypt_text(path.read_text().strip())
            return json.loads(text) if text else None
        except Exception:
            return None
    if legacy.exists():
        # One-time move: encrypt the old plaintext file and remove it.
        try:
            storage = json.loads(legacy.read_text())
            _save_state_dict(storage)
            legacy.unlink()
            return storage
        except Exception:
            return None
    return None


def save_state():
    """Write this browser's cookies and local storage (logins included) to disk."""
    state = _state()
    if "context" not in state:
        return ""
    try:
        _save_state_dict(state["context"].storage_state())
        return str(_state_file())
    except Exception:
        return ""


def _state():
    """This thread's browser state."""
    state = getattr(_local, "state", None)
    if state is None:
        state = {}
        _local.state = state
        with _all_lock:
            _all.append(state)
    return state


def has_page():
    return "page" in _state()


def current_page():
    """The open page of this thread (opens one when needed)."""
    return _page()


def export_cookies():
    """Save this browser's cookies (with its logins) for yt-dlp and media readers."""
    state = _state()
    if "context" not in state:
        return ""
    try:
        from firebull import media

        return media.save_cookies(state["context"].cookies())
    except Exception:
        return ""

def _proxy():
    """The proxy this machine needs for internet access, from the env (HTTP(S)_PROXY / ALL_PROXY).

    The URL may be percent-encoded (a password with @, :, / or % arrives as %40, %2F...),
    so username and password are decoded before Chromium sees them. NO_PROXY hosts are
    passed as a bypass list, so local apps (the marketplace, localhost pages) stay direct.
    """
    for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        raw = (os.environ.get(name) or "").strip()
        if raw:
            break
    else:
        return None
    raw = raw.split("://", 1)[-1]
    credentials, _, host = raw.rpartition("@")
    if not host:
        host, credentials = credentials, ""
    host = host.split("/", 1)[0].strip()
    if not host:
        return None
    proxy = {"server": "http://" + host}
    if credentials:
        user, _, password = credentials.partition(":")
        proxy["username"] = urllib.parse.unquote(user)
        proxy["password"] = urllib.parse.unquote(password)
    bypass = (os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or "").strip()
    if bypass:
        proxy["bypass"] = ",".join(part.strip() for part in bypass.split(",") if part.strip())
    return proxy


ENGINES = ("chromium", "firefox", "webkit")


def engine_name():
    """BROWSER_ENGINE picks the browser: chromium (default), firefox, webkit, or camoufox."""
    return (os.environ.get("BROWSER_ENGINE") or "chromium").strip().lower()


def _launch_engine(pw, headless, engine):
    remote_url = os.environ.get("BROWSER_CDP_URL", "").strip()
    if remote_url:  # a browser hosted elsewhere (any CDP provider)
        return pw.chromium.connect_over_cdp(remote_url), "chromium"
    """Start one browser of the chosen engine. Returns (browser, engine)."""
    # BROWSER_PROXY=direct ignores a system proxy that refuses the browser's tunnel.
    override = os.environ.get("BROWSER_PROXY", "").strip()
    proxy = None if override == "direct" else ({"server": override} if override else _proxy())
    args = ["--no-sandbox", "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled", "--lang=en-US"]
    if engine == "camoufox":
        try:
            from camoufox.sync_api import Camoufox

            return Camoufox(headless=headless, proxy=proxy).start(), "camoufox"
        except Exception:
            engine = "chromium"
    if engine == "firefox":
        options = {"headless": headless}
        if proxy:
            options["proxy"] = proxy
        return pw.firefox.launch(**options), "firefox"
    if engine == "webkit":
        options = {"headless": headless}
        if proxy:
            options["proxy"] = proxy
        return pw.webkit.launch(**options), "webkit"
    options = {"headless": headless, "args": args, "ignore_default_args": ["--enable-automation"]}
    if proxy:
        options["proxy"] = proxy
    custom = (os.environ.get("BROWSER_EXECUTABLE") or "").strip()
    if not custom or not os.path.exists(custom):
        # Fresh checkout with no .env: find an installed Chromium-family browser
        # instead of crashing because Playwright's own download is missing.
        custom = _find_system_browser()
    if custom and os.path.exists(custom):
        # Any Chromium-family browser the owner has installed (Chrome, Brave, Edge, Vivaldi...).
        options["executable_path"] = custom
    try:
        return pw.chromium.launch(**options), "chromium"
    except Exception as error:
        if options.get("executable_path"):
            # The browser we guessed may not match; try Playwright's own.
            options.pop("executable_path", None)
            try:
                return pw.chromium.launch(**options), "chromium"
            except Exception:
                pass
        raise error


_BROWSER_CANDIDATES = (
    "/usr/local/bin/chrome", "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium",
    "/usr/bin/brave-browser", "/usr/bin/microsoft-edge", "/usr/bin/vivaldi",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
)


def _find_system_browser():
    """First Chromium-family browser installed on this machine, or ''."""
    for path in _BROWSER_CANDIDATES:
        if os.path.exists(path):
            return path
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "brave-browser", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def _page():
    state = _state()
    if "page" in state:
        return state["page"]
    apply_libs()
    from playwright.sync_api import sync_playwright

    if state.get("display"):
        os.environ["DISPLAY"] = state["display"]
    headless = state.get("headless")
    if headless is None:
        headless = os.environ.get("BROWSER_HEADLESS", "1") != "0"
    pw = sync_playwright().start()
    wanted = state.get("engine") or engine_name()
    note = ""
    try:
        browser, engine = _launch_engine(pw, headless, wanted)
    except Exception as error:
        if wanted == "chromium":
            raise
        try:
            browser, engine = _launch_engine(pw, headless, "chromium")
            note = f"{wanted} is not installed on this machine ({str(error)[:120]}). Using chromium instead."
        except Exception:
            raise error
    extra = {}
    saved = _load_state_dict()
    if saved:
        # A previous job saved its cookies and local storage, so the owner's logins stay.
        extra["storage_state"] = saved
    context = _new_context(browser, **extra)
    page = context.new_page()
    page.set_default_timeout(15000)
    state.update(pw=pw, browser=browser, context=context, page=page, engine=engine)
    if note:
        state["engine_note"] = note
    return page


def launch(headless=True, display=None, engine=None):
    """Set up a new browser for this thread: headed on `display`, or headless."""
    reset()
    state = _state()
    state["headless"] = bool(headless)
    state["display"] = display
    if engine:
        state["engine"] = engine


def _close(state):
    try:
        if "context" in state and state.get("context") is not None:
            _save_state_dict(state["context"].storage_state())
    except Exception:
        pass
    try:
        if "browser" in state:
            state["browser"].close()
    except Exception:
        pass
    try:
        if "pw" in state:
            state["pw"].stop()
    except Exception:
        pass
    state.clear()


def reset():
    """Close this thread's browser."""
    _close(_state())


def close_all():
    """Close every browser of every thread."""
    with _all_lock:
        states = list(_all)
        _all.clear()
    for state in states:
        _close(state)


def _cursor(page, x=None, y=None):
    try:
        viewport = page.viewport_size or {"width": 1280, "height": 800}
        x = viewport["width"] / 2 if x is None else x
        y = viewport["height"] / 2 if y is None else y
        page.evaluate(CURSOR_JS)
        page.evaluate("([x, y]) => window.__cursor(x, y)", [x, y])
    except Exception:
        pass


def _info(page):
    try:
        info = {"url": page.url, "title": page.title()}
    except Exception:
        info = {"url": page.url, "title": ""}
    note = _state().get("engine_note")
    if note:
        info["engine_note"] = note
    return info


# Finds captcha, robot checks and security walls in the page DOM.
CAPTCHA_JS = r"""
() => {
  const kinds = [];
  const why = [];
  const add = (kind, note) => {
    if (!kinds.includes(kind)) kinds.push(kind);
    if (why.length < 10) why.push(kind + ': ' + note);
  };
  const attr = (el, name) => el.getAttribute(name) || '';
  const ident = (el) => [
    el.id || '',
    typeof el.className === 'string' ? el.className : '',
    attr(el, 'name'), attr(el, 'alt'), attr(el, 'src'), attr(el, 'placeholder'), attr(el, 'title'), attr(el, 'aria-label')
  ].join(' ').toLowerCase();
  for (const f of document.querySelectorAll('iframe')) {
    const tag = ident(f);
    if (tag.includes('recaptcha')) add('recaptcha', 'iframe');
    else if (tag.includes('hcaptcha')) add('hcaptcha', 'iframe');
    else if (tag.includes('challenges.cloudflare.com') || tag.includes('turnstile')) add('turnstile', 'iframe');
    else if (tag.includes('arkoselabs') || tag.includes('funcaptcha')) add('funcaptcha', 'iframe');
  }
  for (const el of document.querySelectorAll('div, span, form, input, img, button, section, script')) {
    const tag = ident(el);
    if (!tag) continue;
    if (tag.includes('g-recaptcha') || tag.includes('recaptcha')) add('recaptcha', el.tagName.toLowerCase());
    if (tag.includes('h-captcha') || tag.includes('hcaptcha')) add('hcaptcha', el.tagName.toLowerCase());
    if (tag.includes('cf-turnstile') || tag.includes('turnstile')) add('turnstile', el.tagName.toLowerCase());
    if (tag.includes('funcaptcha') || tag.includes('arkose')) add('funcaptcha', el.tagName.toLowerCase());
    if (el.tagName === 'IMG' && tag.includes('captcha')) add('image_captcha', 'img');
    if (el.tagName === 'INPUT' && tag.includes('captcha')) add('text_captcha', 'input');
  }
  const text = (document.body ? document.body.innerText : '').toLowerCase();
  const title = (document.title || '').toLowerCase();
  const has = (s) => text.includes(s) || title.includes(s);
  const captchaEls = document.querySelectorAll(
    'iframe[src*="recaptcha" i], iframe[src*="hcaptcha" i], iframe[src*="turnstile" i], ' +
    'img[src*="captcha" i], img[id*="captcha" i], img[alt*="captcha" i], ' +
    'input[name*="captcha" i], input[id*="captcha" i], input[placeholder*="captcha" i], input[aria-label*="captcha" i], ' +
    '.g-recaptcha, .h-captcha, .cf-turnstile, [id*="captcha" i], [class*="captcha" i]'
  );
  const passed = /captcha (passed|solved|verified|complete)|verification (passed|complete|successful)|you are (now )?verified|thanks for verifying/.test(text);
  if (has('captcha') && captchaEls.length && !passed && !(kinds.length)) add('text_captcha', 'page says captcha');
  if (has("i'm not a robot") || has('not a robot') || has('verify you are human') || has('prove you are human') || has('human verification') || has('are you a robot')) add('human_check', 'page text');
  if (has('checking your browser') || has('just a moment') || title.includes('attention required') || has('ray id') || has('enable javascript and cookies')) add('cloudflare_challenge', 'page text');
  if (has('access denied') || has('unusual traffic')) add('blocked', 'page text');
  return {found: kinds.length > 0, kinds: kinds, why: why};
}
"""


def _captcha(page):
    """Scan the current page for captcha or security challenge signals."""
    try:
        return page.evaluate(CAPTCHA_JS)
    except Exception as error:
        return {"found": False, "kinds": [], "why": [], "error": str(error)[:160]}


def _checked(page, out):
    """Add captcha details to a browser result when a challenge is on the page."""
    found = _captcha(page)
    if found.get("found"):
        out["captcha"] = found
        out["captcha_note"] = (
            "This page shows a captcha or security check. Use browser action 'solve_captcha' first: it tries OCR "
            "or a checkbox click itself, and when that fails it sends a screenshot to the owner and waits for the answer."
        )
    return out


# Finds the captcha input, picture and checkbox on the page and marks them for clicking.
CAPTCHA_PICK_JS = r"""
() => {
  const texts = (el) => [
    el.id || '', el.className || '', el.getAttribute('name') || '', el.getAttribute('src') || '',
    el.getAttribute('alt') || '', el.getAttribute('placeholder') || '', el.getAttribute('title') || '',
    el.getAttribute('aria-label') || ''
  ].join(' ').toLowerCase();
  const vis = (el) => { const r = el.getBoundingClientRect(); return r.width > 10 && r.height > 10; };
  const drop = (attr) => document.querySelectorAll('[' + attr + ']').forEach((el) => el.removeAttribute(attr));
  drop('data-agent-cap-img'); drop('data-agent-cap-in'); drop('data-agent-cap-check');
  const mark = (el, attr) => { if (el) el.setAttribute(attr, '1'); return !!el; };
  const inputs = Array.from(document.querySelectorAll('input')).filter((el) => {
    const type = (el.type || 'text').toLowerCase();
    return vis(el) && !['hidden', 'checkbox', 'radio', 'submit', 'button', 'image', 'file', 'password'].includes(type);
  });
  let input = inputs.find((el) => /captcha|verify|code|security|answer/.test(texts(el)));
  if (!input) input = inputs.find((el) => el.form && /captcha|verify|security/.test(texts(el.form)));
  const pic = (el) => /captcha|verify|code|security/.test(texts(el));
  let img = Array.from(document.querySelectorAll('img, canvas')).find((el) => vis(el) && pic(el));
  if (!input && img) {
    input = inputs.find((el) => el.form && el.form.contains(img)) || inputs.find((el) => {
      const r = el.getBoundingClientRect(), ir = img.getBoundingClientRect();
      return Math.abs(r.top - ir.top) < 140;
    });
  }
  if (!img && input) {
    const scope = input.form || document;
    img = Array.from(scope.querySelectorAll('img, canvas')).find((el) => vis(el) && pic(el));
    if (!img) {
      const ir = input.getBoundingClientRect();
      let best = null, dist = 1e9;
      for (const el of scope.querySelectorAll('img, canvas')) {
        if (!vis(el)) continue;
        const r = el.getBoundingClientRect();
        const d = Math.abs(r.top - ir.top) + Math.abs(r.left - ir.left) / 3;
        if (d < 280 && d < dist) { best = el; dist = d; }
      }
      img = best;
    }
  }
  const check = Array.from(document.querySelectorAll('input[type=checkbox], [role=checkbox]')).find((el) => {
    if (!vis(el)) return false;
    const around = (el.parentElement ? el.parentElement.innerText : '') + ' ' + texts(el);
    return /robot|captcha|human|verify/.test(around.toLowerCase());
  });
  return {input: mark(input, 'data-agent-cap-in'), img: mark(img, 'data-agent-cap-img'), check: mark(check, 'data-agent-cap-check')};
}
"""

CAPTCHA_SUBMIT_JS = r"""
() => {
  document.querySelectorAll('[data-agent-cap-sub]').forEach((el) => el.removeAttribute('data-agent-cap-sub'));
  const input = document.querySelector('[data-agent-cap-in]');
  const scope = (input && input.form) || document;
  const words = /submit|verify|continue|check|confirm|login|sign in|send|solve|enter|ok/i;
  let btn = Array.from(scope.querySelectorAll('button, input[type=submit], input[type=button], [role=button]')).find((el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 5 || r.height < 5) return false;
    return words.test((el.innerText || el.value || '').trim());
  });
  if (!btn && input && input.form) btn = scope.querySelector('button[type=submit], input[type=submit]');
  if (btn) { btn.setAttribute('data-agent-cap-sub', '1'); return true; }
  return false;
}
"""


def _pick_captcha(page):
    try:
        picked = page.evaluate(CAPTCHA_PICK_JS) or {}
    except Exception:
        picked = {}
    return {"input": bool(picked.get("input")), "img": bool(picked.get("img")), "check": bool(picked.get("check"))}


def _read_captcha_image(path):
    """Read the code in a captcha picture: local OCR first, then a vision model."""
    from firebull import vision

    seen = vision.ocr(str(path))
    text = (seen.get("text") or "").strip() if seen.get("ok") else ""
    lines = [re.sub(r"[^A-Za-z0-9]", "", row) for row in text.splitlines()]
    lines = [row for row in lines if len(row) >= 2]
    if lines:
        return lines[0]
    if vision.enabled():
        asked = vision.describe(str(path), "Solve this captcha picture. Answer with only the code shown, no other words.")
        if asked.get("ok"):
            first = ((asked.get("description") or "").strip().splitlines() or [""])[0]
            code = re.sub(r"[^A-Za-z0-9]", "", first)
            if 2 <= len(code) <= 16:
                return code
    return ""


def _fill_captcha(page, code):
    locator = page.locator("[data-agent-cap-in]").first
    try:
        if locator.count() == 0:
            return False
        locator.scroll_into_view_if_needed(timeout=3000)
        locator.click(timeout=4000)
        locator.fill("")
        page.keyboard.type(code, delay=25)
        return True
    except Exception:
        try:
            locator.fill(code)
            return True
        except Exception:
            return False


def _submit_captcha(page):
    try:
        if page.evaluate(CAPTCHA_SUBMIT_JS):
            page.locator("[data-agent-cap-sub]").first.click(timeout=4000)
            return "button"
    except Exception:
        pass
    try:
        page.keyboard.press("Enter")
        return "enter"
    except Exception:
        return ""


def _click_checkbox(page):
    """Tick a robot-check box: inside its iframe when found, else marked on the page."""
    for frame in page.frames:
        try:
            for selector in (".recaptcha-checkbox", "#checkbox", "input[type=checkbox]", "[role=checkbox]"):
                locator = frame.locator(selector).first
                if locator.count() > 0:
                    locator.click(timeout=3000)
                    return True
        except Exception:
            continue
    try:
        locator = page.locator("[data-agent-cap-check]").first
        if locator.count() > 0:
            locator.click(timeout=3000)
            return True
    except Exception:
        pass
    try:
        frame = page.locator(
            "iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='turnstile'], iframe[title*='captcha' i]"
        ).first
        if frame.count() > 0:
            box = frame.bounding_box()
            if box:
                _click(page, box["x"] + 28, box["y"] + 28)
                return True
    except Exception:
        pass
    return False


def _solve(page, args):
    """Try to solve the captcha on the page. When it fails, send a screenshot to the owner and wait."""
    from firebull import jobs, notify

    found = _captcha(page)
    base = {"ok": True, **_info(page)}
    if not found.get("found"):
        return {**base, "found": False, "solved": False, "note": "No captcha on this page right now."}
    kinds = found.get("kinds") or []
    stamp = time.strftime("%Y%m%d_%H%M%S")
    SHOTS.mkdir(parents=True, exist_ok=True)
    tried = []
    answer = ""
    solved = False
    pick = _pick_captcha(page)

    if any(kind in kinds for kind in ("text_captcha", "image_captcha")) or (pick["img"] and pick["input"]):
        for attempt in range(2):
            if not pick["img"]:
                break
            shot = SHOTS / f"captcha_{stamp}_{attempt}.png"
            try:
                page.locator("[data-agent-cap-img]").first.scroll_into_view_if_needed(timeout=3000)
                page.locator("[data-agent-cap-img]").first.screenshot(path=str(shot))
            except Exception:
                shot = None
            if shot is None or not Path(shot).is_file():
                break
            code = _read_captcha_image(shot)
            pick = _pick_captcha(page)
            tried.append({"image": str(shot), "answer": code})
            if not code or not pick["input"]:
                break
            if not _fill_captcha(page, code):
                break
            _submit_captcha(page)
            page.wait_for_timeout(2500)
            if not _captcha(page).get("found"):
                solved = True
                answer = code
                break
            pick = _pick_captcha(page)

    if not solved and any(kind in kinds for kind in ("recaptcha", "hcaptcha", "turnstile", "human_check")):
        if _click_checkbox(page):
            page.wait_for_timeout(3500)
            if not _captcha(page).get("found"):
                solved = True
                answer = "robot check box ticked"

    if solved:
        return {
            **base, "found": True, "solved": True, "kinds": kinds, "answer": answer, "tried": tried,
            "note": "Captcha solved. Continue the work on this page.",
        }

    # Still blocked: send the owner the full page (nothing cut off), then wait for the answer.
    shot = SHOTS / f"captcha_ask_{stamp}.png"
    try:
        page.screenshot(path=str(shot), full_page=True)
    except Exception:
        try:
            page.screenshot(path=str(shot))
        except Exception:
            shot = None
    image = str(shot) if shot is not None and Path(shot).is_file() else ""
    question = (
        "Captcha or security check is blocking this page (" + ", ".join(kinds) + "). "
        "Maine auto solve try kiya par abhi bhi aa raha hai. Screenshot dekh ke batao: captcha ka answer kya hai ya kya karna hai?"
    )
    result = {
        **base, "found": True, "solved": False, "kinds": kinds, "why": found.get("why"), "answer": answer,
        "tried": tried, "image_path": image,
    }
    job_id = jobs.current()
    seconds = max(30, int(args.get("seconds") or 300))
    if args.get("ask_owner", True) is not False and job_id is not None and notify.live():
        sent = notify.photo(image, question) if image else notify.send(question)
        if not sent:
            return {**result, "need_owner": True, "note": "Could not send the captcha screenshot to the owner. Send it with ask_owner(image=...)."}
        jobs.take_notes(job_id)
        notes = jobs.wait_note(job_id, timeout=seconds)
        if not notes:
            return {
                **result, "asked": True, "error": "The owner did not answer in time.",
                "note": "Captcha is still unsolved. Tell the owner and continue what you can.",
            }
        reply = " ".join(notes).strip()
        result["owner_answer"] = reply
        pick = _pick_captcha(page)
        code = re.sub(r"[^A-Za-z0-9]", "", reply)
        if pick["input"] and 2 <= len(code) <= 16 and len(reply.split()) <= 3:
            if _fill_captcha(page, code):
                _submit_captcha(page)
                page.wait_for_timeout(2500)
                if not _captcha(page).get("found"):
                    return {
                        **result, "solved": True, "answer": code, "owner_answer": reply,
                        "note": "Owner gave the captcha answer. Filled and submitted it; the captcha is gone.",
                    }
        return {**result, "asked": True, "note": "Owner replied. Follow the owner's instruction on the page."}
    return {
        **result, "need_owner": True,
        "note": "Automatic solve failed. Send this screenshot to the owner with ask_owner(image=...) and wait for the answer.",
    }



OTP_JS = r"""
() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2 && el.type !== 'hidden'; };
  const score = (el) => {
    const tag = [el.id || '', el.name || '', el.placeholder || '', el.autocomplete || '',
      el.getAttribute('aria-label') || '', el.inputMode || '', el.type || ''].join(' ').toLowerCase();
    let s = 0;
    if (tag.includes('otp') || tag.includes('one-time') || tag.includes('one time') || tag.includes('onetime')) s += 5;
    if (tag.includes('verification') || tag.includes('verify') || tag.includes('code') || tag.includes('pin') || tag.includes('token') || tag.includes('security')) s += 3;
    if (tag.includes('sms') || tag.includes('totp') || tag.includes('2fa') || tag.includes('mfa')) s += 3;
    if (el.autocomplete === 'one-time-code') s += 6;
    if (el.inputMode === 'numeric' || el.type === 'number' || el.type === 'tel') s += 2;
    if ((el.maxLength || 0) >= 4 && (el.maxLength || 0) <= 8) s += 2;
    if (tag.includes('email') || tag.includes('password') || tag.includes('search')) s -= 5;
    return s;
  };
  const boxes = Array.from(document.querySelectorAll('input')).filter(el =>
    vis(el) && !el.disabled && !el.readOnly &&
    ['text', 'tel', 'number', 'email', ''].includes(el.type || '') &&
    el.getAttribute('autocomplete') !== 'username' && el.getAttribute('autocomplete') !== 'password' &&
    el.type !== 'password');
  const scored = boxes.map(el => ({el, s: score(el)})).filter(x => x.s >= 3).sort((a, b) => b.s - a.s);
  // A split code box: several small one-digit inputs side by side.
  const singles = boxes.filter(el => (el.maxLength === 1) && (el.inputMode === 'numeric' || el.type === 'tel' || el.type === 'number' || el.type === 'text'));
  if (singles.length >= 4) {
    const first = singles[0];
    const r = first.getBoundingClientRect();
    return {found: true, split: true, count: singles.length, x: r.x + r.width / 2, y: r.y + r.height / 2};
  }
  if (scored.length) {
    const el = scored[0].el;
    const r = el.getBoundingClientRect();
    return {found: true, split: false, count: 1, x: r.x + r.width / 2, y: r.y + r.height / 2,
      placeholder: el.placeholder || '', name: el.name || el.id || '', maxlength: el.maxLength || 0};
  }
  const text = (document.body ? document.body.innerText : '').toLowerCase();
  const asks = /(enter|type|paste)[^.]{0,40}(code|otp|pin)|verification code|one[- ]time (code|password)|we sent (a|an) (code|otp)|code (bhej|sent)/.test(text);
  return {found: false, split: false, count: 0, page_asks: asks};
}
"""


def _otp_page(page):
    """Look for a one-time-code field on the page."""
    try:
        return page.evaluate(OTP_JS)
    except Exception as error:
        return {"found": False, "error": str(error)[:160]}


def _otp_type(page, code):
    """Type a code into a single box or into a split one-digit box group."""
    info = _otp_page(page)
    code = re.sub(r"[^0-9A-Za-z]", "", code or "")
    if not code or not info.get("found"):
        return False
    page.mouse.click(float(info["x"]), float(info["y"]))
    page.wait_for_timeout(200)
    if info.get("split"):
        for ch in code:
            page.keyboard.type(ch, delay=40)
            page.wait_for_timeout(60)
    else:
        page.keyboard.type(code, delay=30)
    page.wait_for_timeout(200)
    return True


def _otp(page, args):
    """Ask the owner for the one-time code a site sent, then fill it in."""
    from firebull import jobs, notify

    info = _otp_page(page)
    base = {"ok": True, **_info(page)}
    if not info.get("found"):
        return {**base, "found": False, "note": "No one-time code field on this page right now.", "page_asks": info.get("page_asks", False)}
    code = re.sub(r"[^0-9A-Za-z]", "", str(args.get("code") or ""))
    asked = False
    owner_answer = ""
    if not code:
        job_id = jobs.current()
        seconds = max(30, int(args.get("seconds") or 300))
        what = args.get("what") or "OTP / verification code"
        question = (
            "Is page pe " + what + " maang raha hai (" + (info.get("placeholder") or info.get("name") or "code field") +
            "). Jo code aaya hai wo chat me bhej de — main page pe daal dunga."
        )
        if job_id is None or not notify.live():
            return {**base, "found": True, "need_owner": True, "question": question,
                    "note": "No chat connected to ask the owner. Use ask_owner(question) and then pass the code here."}
        sent = notify.send(question)
        if not sent:
            return {**base, "found": True, "need_owner": True, "question": question}
        asked = True
        jobs.take_notes(job_id)
        notes = jobs.wait_note(job_id, timeout=seconds)
        if not notes:
            return {**base, "found": True, "asked": True, "error": "The owner did not answer in time.",
                    "note": "Still waiting for the code. Ask the owner again with ask_owner if needed."}
        owner_answer = " ".join(notes).strip()
        code = re.sub(r"[^0-9A-Za-z]", "", owner_answer)
        if not code:
            return {**base, "found": True, "asked": True, "owner_answer": owner_answer,
                    "error": "The owner's message had no code in it.", "note": "Read the owner's reply and act on it."}

    typed = _otp_type(page, code)
    if not typed:
        return {**base, "found": True, "typed": False, "error": "Could not type into the code field."}
    if args.get("submit", True) is not False:
        try:
            page.keyboard.press("Enter")
        except Exception:
            pass
        page.wait_for_timeout(2500)
        if not _otp_page(page).get("found"):
            try:
                button = page.locator("button[type=submit], input[type=submit]").first
                if button.is_visible(timeout=500):
                    button.click()
                    page.wait_for_timeout(2500)
            except Exception:
                pass
    after = _otp_page(page)
    browser_state = "gone" if not after.get("found") else "still_there"
    return {
        **base, "found": True, "typed": True, "asked": asked, "owner_answer": owner_answer or None,
        "code_entered": bool(code), "field_after": browser_state,
        "note": "Code filled in and submitted." if browser_state == "gone" else "Code filled in; the code field is still on the page — check for an error or a next step.",
    }


def take_screenshot(full_page=False, name=None):
    page = _page()
    SHOTS.mkdir(parents=True, exist_ok=True)
    filename = name or time.strftime("shot_%Y%m%d_%H%M%S")
    if not filename.endswith(".png"):
        filename += ".png"
    path = SHOTS / filename
    page.screenshot(path=str(path), full_page=bool(full_page))
    return path


def _locator(page, args, keys):
    for key in keys:
        if args.get(key):
            if key == "selector":
                return page.locator(args[key]).first
            if key == "text":
                return page.get_by_text(args[key]).first
    raise ValueError(f"Need one of: {', '.join(keys)}")


def _click(page, x, y):
    _cursor(page, x, y)
    page.wait_for_timeout(180)
    page.mouse.move(x, y, steps=6)
    page.mouse.click(x, y)


def _target_point(page, args, keys):
    """Scroll the target into view and return its centre, or click it directly."""
    locator = _locator(page, args, keys)
    locator.scroll_into_view_if_needed(timeout=5000)
    box = locator.bounding_box()
    if not box:
        locator.click()
        return None
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def _start_error(error):
    """A clear message when Playwright or its Chromium is not installed."""
    text = str(error)
    low = text.lower()
    missing = (
        isinstance(error, (ImportError, ModuleNotFoundError))
        or "no module named 'playwright'" in low
        or "no module named \"playwright\"" in low
        or "executable doesn't exist" in low
        or "playwright install" in low
        or ("playwright" in low and ("not found" in low or "cannot find" in low or "no such" in low))
        or ("chromium" in low and "executable" in low)
    )
    if missing:
        return {
            "ok": False,
            "env_error": True,
            "error": (
                "Browser dependency missing: Playwright or its Chromium browser is not installed on this machine. "
                "Tell the owner to run: pip install -r requirements.txt && python -m playwright install --with-deps chromium. "
                "Do not run that command yourself; it needs the owner's machine setup. "
                "This is an environment setup problem, not a task failure. Do not write that the task is incomplete."
            ),
            "detail": text[:300],
        }
    return {"ok": False, "error": "Browser could not start: " + text[:300]}


@register(
    "browser",
    "Control your own live Chromium browser with a real mouse. Every job has its own browser, so several jobs can browse in parallel. Action 'text' returns the full page text at once, with no limit. Action 'captcha' checks the page for captcha, robot check or a Cloudflare challenge; open, click, reload and back also report captcha when found. Action 'solve_captcha' tries to solve a captcha: reads a text or image captcha with OCR and submits it, or ticks a robot-check box; when it still fails, it sends a screenshot to the owner in chat and waits for the answer, then fills it. Action 'otp' finds the one-time-code field on the page, asks the owner for the code in chat, types it in and submits it. Actions: open, click, type, key, scroll, back, forward, reload, wait, text, eval, info, screenshot, captcha, solve_captcha, otp, close.",
    {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "open", "click", "type", "key", "scroll", "back", "forward",
                    "reload", "wait", "text", "eval", "info", "screenshot", "captcha", "solve_captcha", "otp", "close",
                ],
            },
            "url": {"type": "string", "description": "For open."},
            "text": {"type": "string", "description": "Text to find (click) or text to type (type)."},
            "x": {"type": "number", "description": "Click position for click."},
            "y": {"type": "number", "description": "Click position for click."},
            "key": {"type": "string", "description": "For key, e.g. Enter."},
            "dy": {"type": "integer", "description": "Scroll pixels. Positive is down."},
            "script": {"type": "string", "description": "JavaScript for eval."},
            "ms": {"type": "integer", "description": "Wait time for wait."},
            "timeout_ms": {"type": "integer", "description": "How long to allow the page to load, in ms (default 45000)."},
            "full_page": {"type": "boolean", "description": "For screenshot. Default true: the whole page."},
            "selector": {"type": "string", "description": "CSS selector for click, type or text. For text, default is the whole page body."},
            "name": {"type": "string", "description": "Screenshot file name."},
            "ask_owner": {"type": "boolean", "description": "For solve_captcha: send a screenshot to the owner and wait when auto-solve fails. Default true."},
            "seconds": {"type": "integer", "description": "For solve_captcha: how long to wait for the owner's answer. Default 300."},
            "code": {"type": "string", "description": "For otp: the one-time code, when you already have it. Leave empty and the owner is asked in chat."},
            "what": {"type": "string", "description": "For otp: what the site is asking for, e.g. 'OTP' or 'email verification code'."},
            "engine": {
                "type": "string",
                "enum": ["chromium", "firefox", "webkit", "camoufox"],
                "description": "Browser engine for 'open'. Default: BROWSER_ENGINE or chromium. Changing it restarts this job's browser.",
            },
        },
        "required": ["action"],
    },
)
def browser_tool(args):
    action = args.get("action")
    if action == "close":
        reset()
        return {"ok": True, "closed": True}

    if args.get("engine") and args["engine"].lower() in ENGINES + ("camoufox",):
        wanted = args["engine"].lower()
        state = _state()
        if state.get("engine") != wanted:
            reset()
            state = _state()
            state["engine"] = wanted

    try:
        page = _page()
    except Exception as error:
        return _start_error(error)

    if action == "open":
        url = args.get("url") or "about:blank"
        if not url.startswith(("http://", "https://", "file://", "about:")):
            url = "https://" + url
        _goto(page, url)
        _cursor(page)
        page.wait_for_timeout(300)
        return _checked(page, {"ok": True, **_info(page)})

    if action == "click":
        # Post / delete / pay clicks need the owner's yes first.
        from firebull import clickguard
        ok, why = clickguard.ask_owner(page, args)
        if not ok:
            return {"ok": False, "needs_approval": True,
                    "error": f"This click was not made: {why}. The owner did not approve it.",
                    **_info(page)}
        if args.get("x") is not None and args.get("y") is not None:
            _click(page, float(args["x"]), float(args["y"]))
        else:
            point = _target_point(page, args, ("selector", "text"))
            if point:
                _click(page, *point)
        page.wait_for_timeout(400)
        return _checked(page, {"ok": True, **_info(page)})

    if action == "type":
        if args.get("selector"):
            point = _target_point(page, args, ("selector",))
            if point:
                _click(page, *point)
        elif args.get("x") is not None and args.get("y") is not None:
            page.mouse.click(float(args["x"]), float(args["y"]))
        page.keyboard.type(args.get("text", ""), delay=10)
        if args.get("submit") is True:
            from firebull import clickguard
            ok, why = clickguard.ask_owner_key(page, "Enter")
            if not ok:
                return {"ok": False, "needs_approval": True,
                        "error": f"Not submitted: {why}. The owner did not approve it.", **_info(page)}
            page.keyboard.press("Enter")
        return {"ok": True, **_info(page)}

    if action == "key":
        key = args.get("key", "Enter")
        # Enter submits the form the field sits in (login, payment, post): ask first.
        from firebull import clickguard
        ok, why = clickguard.ask_owner_key(page, key)
        if not ok:
            return {"ok": False, "needs_approval": True,
                    "error": f"This key was not pressed: {why}. The owner did not approve it.",
                    **_info(page)}
        page.keyboard.press(key)
        page.wait_for_timeout(200)
        return {"ok": True, **_info(page)}

    if action == "scroll":
        page.mouse.wheel(0, int(args.get("dy", 600)))
        page.wait_for_timeout(300)
        return {"ok": True, **_info(page)}

    if action == "back":
        page.go_back(wait_until="domcontentloaded")
        _cursor(page)
        return _checked(page, {"ok": True, **_info(page)})

    if action == "forward":
        page.go_forward(wait_until="domcontentloaded")
        _cursor(page)
        return _checked(page, {"ok": True, **_info(page)})

    if action == "reload":
        page.reload(wait_until="domcontentloaded")
        _cursor(page)
        return _checked(page, {"ok": True, **_info(page)})

    if action == "wait":
        if args.get("selector"):
            page.wait_for_selector(args["selector"], timeout=30000)
        else:
            page.wait_for_timeout(int(args.get("ms", 1000)))
        return {"ok": True, **_info(page)}

    if action == "text":
        selector = args.get("selector") or "body"
        timeout = int(args.get("timeout_ms") or 8000)
        try:
            text = page.inner_text(selector, timeout=timeout)
        except Exception:
            if selector != "body":
                body = ""
                try:
                    body = page.inner_text("body", timeout=5000)
                except Exception:
                    pass
                return {
                    "ok": False,
                    "error": f"Selector {selector!r} not found on this page (waited {timeout} ms). "
                             f"Nothing matched it. Use action 'text' with no selector for the whole page, "
                             f"or action 'eval' with document.querySelectorAll(...).length to check first.",
                    "selector": selector,
                    **_info(page),
                    "body_preview": body[:800],
                }
            raise
        return {"ok": True, **_info(page), "length": len(text), "text": text}

    if action == "eval":
        value = page.evaluate(args.get("script", "document.title"))
        return {"ok": True, "value": value}

    if action == "info":
        return {"ok": True, **_info(page)}

    if action == "captcha":
        found = _captcha(page)
        result = {"ok": True, **_info(page), **found}
        if found.get("found"):
            result["note"] = (
                "Captcha or security check detected (" + ", ".join(found.get("kinds") or []) + "). "
                "Use browser action 'solve_captcha': it tries OCR or a box click, and sends a screenshot to the owner when it still fails."
            )
        else:
            result["note"] = "No captcha or security check found on this page right now."
        return result

    if action == "otp":
        return _otp(page, args)

    if action == "solve_captcha":
        return _solve(page, args)

    if action == "screenshot":
        path = take_screenshot(args.get("full_page", True), args.get("name"))
        return {"ok": True, "image_path": str(path), **_info(page)}

    return {"ok": False, "error": f"Unknown browser action: {action}"}
