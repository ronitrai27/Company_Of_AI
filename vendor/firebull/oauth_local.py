"""Firebull Connect: our own OAuth 2.0 flow (no third-party broker needed).

Real authorization-code flow with PKCE:
  1. start(slug)  -> builds the provider's consent URL and listens on
                     127.0.0.1 for the redirect. The owner opens the link.
  2. finish(slug) -> receives the code, exchanges it for tokens, stores them
                     encrypted through agent.integrations and verifies them.
  3. refresh(slug, account) -> uses the refresh token to get a fresh access
                     token (called automatically when a call returns 401).

Each provider needs its own OAuth app (client id + secret). Put them in .env:
    OAUTH_GMAIL_CLIENT_ID / OAUTH_GMAIL_CLIENT_SECRET  (and so on)
Nothing about Composio or any broker is name-dropped here: this is Firebull's
own OAuth, and the UI labels it "Firebull Connect".
"""
import base64
import hashlib
import html
import json
import os
import secrets as _secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Provider OAuth endpoints. Only providers we can really drive are listed.
PROVIDERS = {
    "gmail": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
              "token": "https://oauth2.googleapis.com/token",
              "scope": "https://www.googleapis.com/auth/gmail.modify"},
    "google_calendar": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
                        "token": "https://oauth2.googleapis.com/token",
                        "scope": "https://www.googleapis.com/auth/calendar.events"},
    "google_drive": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
                     "token": "https://oauth2.googleapis.com/token",
                     "scope": "https://www.googleapis.com/auth/drive.file"},
    "google_docs": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token": "https://oauth2.googleapis.com/token",
                    "scope": "https://www.googleapis.com/auth/documents"},
    "google_sheets": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
                      "token": "https://oauth2.googleapis.com/token",
                      "scope": "https://www.googleapis.com/auth/spreadsheets"},
    "github": {"auth": "https://github.com/login/oauth/authorize",
               "token": "https://github.com/login/oauth/access_token",
               "scope": "repo workflow read:org"},
    "notion": {"auth": "https://api.notion.com/v1/oauth/authorize",
               "token": "https://api.notion.com/v1/oauth/token",
               "scope": ""},
    "slack": {"auth": "https://slack.com/oauth/v2/authorize",
              "token": "https://slack.com/api/oauth.v2.access",
              "scope": "channels:read chat:write"},
    "youtube": {"auth": "https://accounts.google.com/o/oauth2/v2/auth",
                "token": "https://oauth2.googleapis.com/token",
                "scope": "https://www.googleapis.com/auth/youtube"},
    "gitlab": {"auth": "https://gitlab.com/oauth/authorize",
               "token": "https://gitlab.com/oauth/token",
               "scope": "api"},
}

STATE_TTL = 600

_PENDING = {}
_LOCK = threading.Lock()
PORT = int(os.environ.get("FIREBULL_OAUTH_PORT", "8770"))
_BASE = f"http://127.0.0.1:{PORT}"


def _env_key(slug, kind):
    return f"OAUTH_{slug.upper()}_{kind}"


def client_for(slug):
    cid = os.environ.get(_env_key(slug, "CLIENT_ID"), "").strip()
    sec = os.environ.get(_env_key(slug, "CLIENT_SECRET"), "").strip()
    return cid, sec


def configured(slug):
    cid, _ = client_for(slug)
    return bool(cid) and slug in PROVIDERS


def _pkce():
    verifier = _secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


class _Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(url.query)
        state = (qs.get("state") or [""])[0]
        code = (qs.get("code") or [""])[0]
        error = (qs.get("error") or [""])[0]
        expired = False
        with _LOCK:
            pending = _PENDING.get(state)
            if pending is not None:
                if time.time() - float(pending.get("created") or 0) > STATE_TTL:
                    _PENDING.pop(state, None)
                    pending = None
                    expired = True
                else:
                    pending["code"] = code
                    pending["error"] = error
        note = "the sign-in link expired. Start it again." if expired else html.escape(error or "no code")
        body = ("<h2>Firebull Connect</h2><p>Done. You can close this tab.</p>" if code and not error and not expired
                else f"<h2>Firebull Connect</h2><p>Sign-in failed: {note}</p>").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


_SERVER = {"srv": None}


def _ensure_server():
    if _SERVER["srv"] is not None:
        return
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), _Callback)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _SERVER["srv"] = srv


def start(slug):
    """Build the consent URL for one provider. Returns {ok, url, state}."""
    if slug not in PROVIDERS:
        return {"ok": False, "error": f"Firebull Connect has no OAuth endpoints for {slug} yet."}
    cid, _ = client_for(slug)
    if not cid:
        return {"ok": False, "needs_setup": _env_key(slug, "CLIENT_ID"),
                "error": f"Firebull Connect needs {_env_key(slug, 'CLIENT_ID')} (the provider's OAuth app) in .env."}
    _ensure_server()
    verifier, challenge = _pkce()
    state = _secrets.token_urlsafe(24)
    prov = PROVIDERS[slug]
    params = {
        "client_id": cid,
        "response_type": "code",
        "redirect_uri": _BASE + "/callback",
        "scope": prov["scope"],
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = prov["auth"] + "?" + urllib.parse.urlencode(params)
    with _LOCK:
        _PENDING[state] = {"slug": slug, "verifier": verifier, "created": time.time(), "code": ""}
    return {"ok": True, "provider": "firebull", "slug": slug, "url": url, "state": state,
            "redirect_uri": _BASE + "/callback", "state_ttl": 600}


def _exchange(slug, code, verifier):
    cid, sec = client_for(slug)
    prov = PROVIDERS[slug]
    data = urllib.parse.urlencode({
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": _BASE + "/callback",
        "client_id": cid,
        "client_secret": sec,
        "code_verifier": verifier,
    }).encode()
    req = urllib.request.Request(prov["token"], data=data, method="POST",
                                 headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.loads(res.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as err:
        try:
            return json.loads(err.read().decode("utf-8", "replace"))
        except Exception:
            return {"error": f"HTTP {err.code}"}
    except Exception as error:
        return {"error": str(error)[:200]}


def finish(state=None, wait_s=0):
    """Pick up the callback. With wait_s, blocks until the code arrives."""
    deadline = time.time() + wait_s
    while True:
        with _LOCK:
            items = list(_PENDING.items())
            for key, pend in items:
                if state and key != state:
                    continue
                if pend.get("code") or pend.get("error"):
                    _PENDING.pop(key, None)
                    break
            else:
                pend = None
        if pend is not None:
            slug = pend["slug"]
            if pend.get("error"):
                return {"ok": False, "error": pend["error"], "slug": slug}
            tokens = _exchange(slug, pend["code"], pend["verifier"])
            if tokens.get("error"):
                return {"ok": False, "error": str(tokens.get("error"))[:200], "slug": slug,
                        "detail": tokens.get("error_description") or ""}
            creds = {"access_token": tokens.get("access_token") or tokens.get("authed_user", {}).get("access_token", ""),
                     "refresh_token": tokens.get("refresh_token", ""),
                     "expires_at": int(time.time()) + int(tokens.get("expires_in", 3600)),
                     "scope": tokens.get("scope", "")}
            from firebull import integrations as I

            saved = I.connect(slug, creds, "default", "firebull")
            return {"ok": True, "provider": "firebull", "slug": slug, "saved": saved,
                    "has_refresh": bool(creds.get("refresh_token"))}
        if time.time() > deadline:
            return {"ok": True, "waiting": True, "detail": "No callback yet — open the link and approve."}
        time.sleep(0.25)


def refresh(slug, account="default"):
    """Use the stored refresh token to get a new access token."""
    from firebull import integrations as I

    prov = PROVIDERS.get(slug)
    if not prov:
        return {"ok": False, "error": f"No OAuth endpoints for {slug}."}
    creds = I.secrets(slug, account)
    token = (creds or {}).get("refresh_token")
    if not token:
        return {"ok": False, "error": "No refresh token saved for this account."}
    cid, sec = client_for(slug)
    data = urllib.parse.urlencode({
        "grant_type": "refresh_token", "refresh_token": token,
        "client_id": cid, "client_secret": sec,
    }).encode()
    req = urllib.request.Request(prov["token"], data=data, method="POST",
                                 headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            tokens = json.loads(res.read().decode("utf-8", "replace"))
    except Exception as error:
        return {"ok": False, "error": str(error)[:200]}
    if tokens.get("error"):
        return {"ok": False, "error": str(tokens.get("error"))[:200]}
    new = dict(creds)
    new["access_token"] = tokens.get("access_token", "")
    new["expires_at"] = int(time.time()) + int(tokens.get("expires_in", 3600))
    if tokens.get("refresh_token"):
        new["refresh_token"] = tokens["refresh_token"]
    I.connect(slug, new, account, "firebull")
    return {"ok": True, "slug": slug, "account": account, "refreshed": True}
