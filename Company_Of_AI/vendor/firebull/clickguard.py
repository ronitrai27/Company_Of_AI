"""Guard in front of browser clicks that change things: post, delete, pay.

Reading a page never asks. Clicking a button that posts, deletes, pays, buys,
sends or places an order does: the owner is asked first (same gate as
agent/policy), so the agent never posts, deletes or pays merely on the model's
word. The words come from the button's own label, its id/name/aria-label, or
the form action. A click that does not match any of them stays free.
"""
import re
from urllib.parse import urlparse

ASK_MESSAGE = (
    "This click looks like it will post, delete or pay on the page. "
    "The owner must say yes first."
)

# Words that mean a click changes money or is hard to undo. Kept narrow on
# purpose: "search", "show", "open", "view", "filter" and "sort" stay free.
_ACTIONS = {
    "payment": ("pay", "payment", "checkout", "check out", "place order", "place your order", "order now",
                "buy now", "buy", "purchase", "subscribe", "donate", "transfer", "send money",
                "confirm payment", "complete purchase", "proceed to pay", "checkout now",
                "book now", "place bid"),
    "delete": ("delete", "remove", "trash", "erase", "purge", "destroy", "clear all",
               "delete account", "deactivate", "unsubscribe", "cancel account", "drop table",
               "permanently", "uninstall", "revoke"),
    "post": ("post", "publish", "share", "send", "submit", "tweet", "comment", "reply",
             "upload", "apply", "save changes", "create account", "sign up", "register",
             "confirm", "commit", "push", "message"),
}

# IDs / names / aria-labels of the button element, checked inside the page
# before the pointer moves.
_JS_BTN_INFO = """(el) => {
  if (!el) return null;
  let node = el;
  if (node.createElement) { return null; }
  if (node.closest) { node = node.closest('button, a, input[type=submit], input[type=button], [role=button]') || node; }
  const text = (node.innerText || node.textContent || node.value || '').trim().slice(0, 200);
  const id = node.id || '';
  const name = node.getAttribute ? (node.getAttribute('name') || '') : '';
  const aria = node.getAttribute ? (node.getAttribute('aria-label') || node.getAttribute('title') || '') : '';
  let action = '';
  if (node.form && node.form.getAttribute) { action = node.form.getAttribute('action') || ''; }
  if (node.tagName === 'A' && node.href) { action = node.href; }
  return { text, id, name, aria, action, tag: node.tagName || '' };
}"""


def _words(value):
    return str(value or "").lower()


# Keys that send a form or confirm an action on a page.
_SUBMIT_KEYS = ("enter", "return", "numpadenter")


def is_submit_key(key):
    """True for a key that submits: Enter / Return / NumpadEnter."""
    return str(key or "").strip().lower() in _SUBMIT_KEYS


def classify(label):
    """Return ('delete'|'payment'|'post', word) for a button label, else None."""
    text = " ".join(_words(label).split())
    if not text:
        return None
    for kind in ("payment", "delete", "post"):
        for word in _ACTIONS[kind]:
            if re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text):
                return kind, word
    return None


def _json_safe(value):
    try:
        import json

        json.loads(value)
        return value if isinstance(value, str) else json.dumps(value)
    except Exception:
        return ""


def button_info(page, args):
    """What the page says about the thing about to be clicked (text, id, name, action).

    Returns None on a coordinate-only click (x/y), where the page cannot be
    asked first. The caller then decides.
    """
    try:
        if args.get("selector"):
            handle = page.locator(args["selector"]).first
        elif args.get("text"):
            handle = page.get_by_text(args["text"]).first
        else:
            return None
        element = handle.element_handle(timeout=2000)
        if element is None:
            return None
        info = element.evaluate(_JS_BTN_INFO)
        return info if isinstance(info, dict) else None
    except Exception:
        return None


def _point_info(page, x, y):
    """Ask the page what sits at a coordinate without clicking it."""
    try:
        info = page.evaluate(
            """([x, y]) => {
              const el = document.elementFromPoint(x, y);
              if (!el) return null;
              const node = el.closest('button, a, input[type=submit], input[type=button], [role=button]') || el;
              return { text: (node.innerText || node.value || '').trim().slice(0, 200),
                       id: node.id || '', name: node.getAttribute('name') || '',
                       aria: node.getAttribute('aria-label') || '',
                       action: (node.form && node.form.getAttribute('action')) || (node.href || ''),
                       tag: node.tagName || '' };
            }""",
            [x, y],
        )
        return info if isinstance(info, dict) else None
    except Exception:
        return None


def risky(page, args):
    """Return a short reason when this click may post, delete, pay or is unknown, else ''.

    The page's own words decide first. A click with no readable label (an icon
    button, a picture, an unlabelled div) is unknown, and unknown asks the
    owner: only a click whose label is plain text (search, open, view) stays free.
    """
    info = button_info(page, args)
    if info is None and args.get("x") is not None and args.get("y") is not None:
        info = _point_info(page, float(args["x"]), float(args["y"]))
    if info is None:
        # A click with no readable target is unknown — the owner is asked.
        if args.get("selector") or args.get("text") or args.get("x") is not None:
            return "click target has no readable label"
        return ""
    parts = [info.get("text"), info.get("id"), info.get("name"), info.get("aria"), info.get("action")]
    label = " ".join(str(part) for part in parts if part).strip()
    if not label:
        return "click target has no readable label (unlabelled button or icon)"
    found = classify(label)
    if found:
        kind, word = found
        return f"click looks like it will {kind} (page says '{word}')"
    return ""


def key_risky(page, key):
    """Return a reason when this key press may submit a form or confirm, else ''.

    Enter submits the form the field sits in (a login, a payment, a post), so
    it asks the owner first. Plain navigation keys (Page Down, Escape, Tab)
    stay free.
    """
    if not is_submit_key(key):
        return ""
    where = ""
    try:
        where = str(page.url)[:120]
    except Exception:
        pass
    try:
        form = page.evaluate("""() => {
            const el = document.activeElement;
            if (!el) return '';
            const f = el.form || el.closest('form');
            if (f) return (f.getAttribute('action') || f.getAttribute('id') || 'form') + ' :: ' + (f.innerText || '').slice(0, 120);
            return '';
        }""")
    except Exception:
        form = ""
    text = f"press {key} — this submits a form" + (f" ({form})" if form else "") + (f" on {where}" if where else "")
    return text


def ask_owner_key(page, key):
    """Ask the owner before an Enter press. True only on a clear yes."""
    why = key_risky(page, key)
    if not why:
        return True, ""
    try:
        from firebull import policy

        allowed = policy.ask(why, tool="browser key")
    except Exception as error:  # a broken gate must never open
        allowed = False
        why = f"approval gate error: {error}"
    if not allowed:
        return False, why
    return True, ""


def ask_owner(page, args, click=None):
    """Ask the owner before a risky click. True only on a clear yes.

    Call this right before the mouse moves. When the owner says no the click is
    skipped and the page says why.
    """
    why = risky(page, args)
    if not why:
        return True, ""
    try:
        from firebull import policy

        target = ""
        try:
            target = str(page.url)[:120]
        except Exception:
            pass
        allowed = policy.ask(f"{why} on {target}", tool="browser click")
    except Exception as error:  # a broken gate must never open
        allowed = False
        why = f"approval gate error: {error}"
    if not allowed:
        return False, why
    return True, ""


def describe(args):
    """A short label of the click target for the ask message."""
    return str(args.get("text") or args.get("selector") or "").strip()[:80]


def _host_of(url):
    try:
        return urlparse(url or "").netloc.lower()
    except Exception:
        return ""