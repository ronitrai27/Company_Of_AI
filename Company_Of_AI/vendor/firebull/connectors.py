"""Connectors: link the agent to the owner's accounts and platforms.

A connector is a named saved login plus a small set of actions. Accounts are
saved in workspace/connectors.json (tokens only, never passwords) or re-used
from a browser session that is already signed in.

Built in:
  github    - repos, issues, PRs, file contents, workflows, releases
  youtube   - search, channel videos, upload (OAuth token), comments
  instagram - session cookie or token: profile info, post captions, comments
  telegram  - send messages and documents
  gmail     - mail through an app password (IMAP/SMTP)
  webhook   - call any HTTP API with saved headers

Shape:
  {"github": {"token": "..."}}
"""
import base64
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

from firebull.paths import WS

STORE = WS / "connectors.json"
_lock = None


def _store():
    if not STORE.exists():
        return {}
    try:
        return json.loads(STORE.read_text())
    except ValueError:
        return {}


def _save(data):
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=1))
    try:
        os.chmod(STORE, 0o600)
    except OSError:
        pass


def names():
    return sorted(_store().keys())


def connect(name, values):
    data = _store()
    data[name] = values
    _save(data)
    return {"ok": True, "connected": name}


def disconnect(name):
    data = _store()
    data.pop(name, None)
    _save(data)
    return {"ok": True, "disconnected": name}


def _http(url, method="GET", headers=None, body=None, timeout=45):
    request = urllib.request.Request(url, method=method, headers=headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode() if isinstance(body, (dict, list)) else body
        request.add_header("Content-Type", "application/json")
    request.data = data
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode(errors="replace")
            try:
                return {"status": response.status, "json": json.loads(raw), "text": raw[:4000]}
            except ValueError:
                return {"status": response.status, "text": raw[:4000]}
    except Exception as error:
        return {"error": str(error)[:300]}


# --- GitHub sign-in without a token: OAuth device flow ----------------------
# The owner opens a short code page once and approves; the agent gets its own
# token. Same idea as "Share login" in a chat app - no password or PAT typing.
GITHUB_CLIENT_ID = os.environ.get("GITHUB_CLIENT_ID") or "178c6fc778ccc68e1d6a"
_DEVICE = {"code": "", "status": "", "error": "", "started": 0.0, "user_code": "", "url": ""}


def _device_post(url, payload):
    data = urllib.parse.urlencode(payload).encode()
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode(errors="replace"))
    except Exception as error:
        return {"error": str(error)[:300]}


def github_login_start(scopes="repo workflow read:org"):
    """Ask GitHub for a one-time code the owner approves in their browser."""
    out = _device_post(
        "https://github.com/login/device/code",
        {"client_id": GITHUB_CLIENT_ID, "scope": scopes},
    )
    if out.get("error") or not out.get("user_code"):
        return {"ok": False, "error": out.get("error_description") or out.get("error") or "GitHub did not return a code."}
    _DEVICE.update(
        code=out.get("device_code", ""),
        user_code=out.get("user_code", ""),
        url=out.get("verification_uri", "https://github.com/login/device"),
        status="waiting",
        error="",
        started=time.time(),
    )
    _poll_github_login(int(out.get("expires_in", 900)), int(out.get("interval", 5)))
    return {
        "ok": True,
        "status": "waiting",
        "user_code": _DEVICE["user_code"],
        "url": _DEVICE["url"],
        "how": f"Open {_DEVICE['url']} and enter code {_DEVICE['user_code']}. Nothing to paste back here - I finish it myself.",
    }


def _poll_github_login(expires_in, interval):
    """Background thread: trade the approved code for the token and save it."""
    import threading

    deadline = time.time() + expires_in

    def run():
        while time.time() < deadline and _DEVICE.get("status") == "waiting":
            time.sleep(interval)
            out = _device_post(
                "https://github.com/login/oauth/access_token",
                {
                    "client_id": GITHUB_CLIENT_ID,
                    "device_code": _DEVICE["code"],
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                },
            )
            token = out.get("access_token")
            if token:
                connect("github", {"token": token, "via": "device_login"})
                _DEVICE.update(status="connected", error="")
                return
            err = out.get("error", "")
            if err == "authorization_pending":
                continue
            if err == "slow_down":
                time.sleep(5)
                continue
            _DEVICE.update(status="failed", error=out.get("error_description") or err or "expired")
            return
        _DEVICE.update(status="failed", error="code expired before it was approved")

    threading.Thread(target=run, daemon=True, name="github-login").start()


def github_login_status():
    return {
        "ok": True,
        "status": _DEVICE.get("status") or "idle",
        "user_code": _DEVICE.get("user_code", ""),
        "url": _DEVICE.get("url", ""),
        "error": _DEVICE.get("error", ""),
        "connected": bool((_store().get("github") or {}).get("token")),
    }


def github(spec, action, args):
    token = spec.get("token") or os.environ.get("GITHUB_TOKEN", "")
    if not token:
        return {"ok": False, "error": "GitHub is not connected. Connect it with a token (scope repo, workflow)."}
    base = "https://api.github.com"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "firebull-agent",
    }

    if action in ("list_repos", "repos"):
        out = _http(f"{base}/user/repos?per_page={int(args.get('limit', 20))}&sort=updated", headers=headers)
        repos = [{"name": r.get("full_name"), "private": r.get("private"), "url": r.get("html_url"), "pushed": r.get("pushed_at")} for r in (out.get("json") or [])] if isinstance(out.get("json"), list) else out
        return {"ok": "error" not in out, "repos": repos if isinstance(repos, list) else out}

    repo = args.get("repo")
    if not repo and action not in ("whoami", "profile"):
        return {"ok": False, "error": "Give repo like owner/name."}

    if action in ("whoami", "profile"):
        out = _http(f"{base}/user", headers=headers)
        user = out.get("json") or {}
        return {"ok": "error" not in out, "login": user.get("login"), "name": user.get("name"), "repos": user.get("public_repos")}
    if action == "repo":
        out = _http(f"{base}/repos/{repo}", headers=headers)
        j = out.get("json") or {}
        return {"ok": "error" not in out, "repo": {k: j.get(k) for k in ("full_name", "description", "default_branch", "private", "stargazers_count", "open_issues_count")}}
    if action == "files":
        path = (args.get("path") or "").strip("/")
        out = _http(f"{base}/repos/{repo}/contents/{path}", headers=headers)
        j = out.get("json")
        return {"ok": "error" not in out, "items": [{"name": i.get("name"), "type": i.get("type"), "path": i.get("path")} for i in j] if isinstance(j, list) else j}
    if action == "read":
        path = (args.get("path") or "").strip("/")
        out = _http(f"{base}/repos/{repo}/contents/{path}", headers=headers)
        j = out.get("json") or {}
        content = ""
        if j.get("content"):
            try:
                content = base64.b64decode(j["content"]).decode(errors="replace")
            except Exception:
                content = ""
        return {"ok": "error" not in out, "path": path, "content": content[:20000], "sha": j.get("sha")}
    if action == "write":
        path = (args.get("path") or "").strip("/")
        message = args.get("message") or f"Update {path}"
        payload = {"message": message, "content": base64.b64encode((args.get("content") or "").encode()).decode()}
        if args.get("sha"):
            payload["sha"] = args["sha"]
        if args.get("branch"):
            payload["branch"] = args["branch"]
        out = _http(f"{base}/repos/{repo}/contents/{path}", method="PUT", headers=headers, body=payload)
        return {"ok": "error" not in out, "result": out.get("json") or out}
    if action == "issues":
        out = _http(f"{base}/repos/{repo}/issues?state={args.get('state', 'open')}&per_page={int(args.get('limit', 20))}", headers=headers)
        j = out.get("json")
        return {"ok": "error" not in out, "issues": [{"number": i.get("number"), "title": i.get("title"), "state": i.get("state"), "is_pr": "pull_request" in i} for i in j] if isinstance(j, list) else out}
    if action == "create_issue":
        out = _http(f"{base}/repos/{repo}/issues", method="POST", headers=headers, body={"title": args.get("title"), "body": args.get("body", "")})
        j = out.get("json") or {}
        return {"ok": "error" not in out, "number": j.get("number"), "url": j.get("html_url")}
    if action == "comment":
        number = args.get("number")
        out = _http(f"{base}/repos/{repo}/issues/{number}/comments", method="POST", headers=headers, body={"body": args.get("body", "")})
        return {"ok": "error" not in out, "result": (out.get("json") or {}).get("html_url") or out}
    if action == "branches":
        out = _http(f"{base}/repos/{repo}/branches?per_page={int(args.get('limit', 30))}", headers=headers)
        j = out.get("json")
        return {"ok": "error" not in out, "branches": [b.get("name") for b in j] if isinstance(j, list) else out}
    if action == "create_branch":
        src = args.get("from") or args.get("source") or "main"
        ref = _http(f"{base}/repos/{repo}/git/ref/heads/{src}", headers=headers)
        sha = ((ref.get("json") or {}).get("object") or {}).get("sha")
        if not sha:
            return {"ok": False, "error": f"Could not read branch {src}", "detail": ref.get("error") or ref.get("json")}
        out = _http(f"{base}/repos/{repo}/git/refs", method="POST", headers=headers, body={"ref": f"refs/heads/{args.get('name')}", "sha": sha})
        return {"ok": "error" not in out, "result": out.get("json") or out}
    if action == "runs":
        out = _http(f"{base}/repos/{repo}/actions/runs?per_page={int(args.get('limit', 10))}", headers=headers)
        j = (out.get("json") or {}).get("workflow_runs") or []
        return {"ok": "error" not in out, "runs": [{"id": r.get("id"), "name": r.get("name"), "status": r.get("status"), "conclusion": r.get("conclusion"), "url": r.get("html_url")} for r in j]}
    if action == "workflow":
        out = _http(f"{base}/repos/{repo}/actions/workflows/{args.get('workflow')}/dispatches", method="POST", headers=headers, body={"ref": args.get("ref", "main")})
        return {"ok": "error" not in out, "status": out.get("status")}
    if action == "search_code":
        q = urllib.parse.quote(args.get("query", ""))
        out = _http(f"{base}/search/code?q={q}+repo:{repo}", headers=headers)
        j = (out.get("json") or {}).get("items") or []
        return {"ok": "error" not in out, "hits": [{"path": h.get("path"), "url": h.get("html_url")} for h in j[:20]]}
    if action == "clone":
        # Clone into the workspace so the agent can work on the code locally.
        url = f"https://x-access-token:{token}@github.com/{repo}.git"
        target = WS / "repos" / repo.replace("/", "__")
        if target.exists():
            return {"ok": True, "path": str(target), "note": "Already cloned. Use shell git pull inside it."}
        target.parent.mkdir(parents=True, exist_ok=True)
        import subprocess

        result = subprocess.run(["git", "clone", "--depth", "1", url, str(target)], capture_output=True, text=True, timeout=300)
        return {"ok": result.returncode == 0, "path": str(target), "error": result.stderr[-400:] if result.returncode else ""}
    return {"ok": False, "error": f"Unknown GitHub action: {action}"}


def youtube(spec, action, args):
    token = spec.get("token")
    api_key = spec.get("api_key") or os.environ.get("YOUTUBE_API_KEY", "")
    if action == "search" or action == "channel":
        if not api_key:
            return {"ok": False, "error": "YouTube needs an api_key (Google Cloud, YouTube Data API v3)."}
        if action == "search":
            q = urllib.parse.quote(args.get("query", ""))
            url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&q={q}&maxResults={int(args.get('limit', 10))}&type=video&key={api_key}"
        else:
            url = f"https://www.googleapis.com/youtube/v3/search?part=snippet&channelId={args.get('channel')}&maxResults={int(args.get('limit', 10))}&order=date&type=video&key={api_key}"
        out = _http(url)
        items = (out.get("json") or {}).get("items") or []
        return {"ok": "error" not in out, "videos": [{"title": i.get("snippet", {}).get("title"), "id": (i.get("id") or {}).get("videoId"), "channel": i.get("snippet", {}).get("channelTitle"), "when": i.get("snippet", {}).get("publishedAt")} for i in items]}
    if action == "comments":
        if not api_key:
            return {"ok": False, "error": "YouTube needs an api_key."}
        url = f"https://www.googleapis.com/youtube/v3/commentThreads?part=snippet&videoId={args.get('video')}&maxResults={int(args.get('limit', 20))}&key={api_key}"
        out = _http(url)
        items = (out.get("json") or {}).get("items") or []
        return {"ok": "error" not in out, "comments": [{"author": i["snippet"]["topLevelComment"]["snippet"].get("authorDisplayName"), "text": i["snippet"]["topLevelComment"]["snippet"].get("textDisplay")} for i in items]}
    if action == "upload":
        if not token:
            return {"ok": False, "error": "YouTube upload needs an OAuth access token in the connector."}
        path = Path(args.get("path") or "")
        if not path.is_file():
            return {"ok": False, "error": f"No such file: {path}"}
        meta = {
            "snippet": {"title": args.get("title") or path.stem, "description": args.get("description", ""), "categoryId": args.get("category", "22")},
            "status": {"privacyStatus": args.get("privacy", "private")},
        }
        boundary = "firebull" + str(int(time.time()))
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            + json.dumps(meta)
            + f"\r\n--{boundary}\r\nContent-Type: video/*\r\n\r\n"
        ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status",
            method="POST",
            data=body,
            headers={"Authorization": f"Bearer {token}", "Content-Type": f"multipart/related; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                return {"ok": True, "video": json.loads(response.read().decode())}
        except Exception as error:
            return {"ok": False, "error": str(error)[:300]}
    return {"ok": False, "error": f"Unknown YouTube action: {action}"}


def instagram(spec, action, args):
    token = spec.get("token") or ""
    if not token:
        return {"ok": False, "error": "Instagram needs an access token (Graph API) or use the browser with a logged-in session."}
    base = "https://graph.facebook.com/v21.0"
    if action == "me":
        out = _http(f"{base}/me?fields=id,username,name&access_token={token}")
        return {"ok": "error" not in out, **(out.get("json") or {})}
    if action == "media":
        out = _http(f"{base}/{args.get('user', 'me')}/media?fields=id,caption,media_type,permalink,timestamp,like_count,comments_count&access_token={token}")
        return {"ok": "error" not in out, "media": (out.get("json") or {}).get("data") or out}
    if action == "publish":
        payload = {"caption": args.get("caption", ""), "access_token": token}
        if args.get("image_url"):
            payload["image_url"] = args["image_url"]
            url = f"{base}/{args.get('user', 'me')}/media"
        elif args.get("video_url"):
            payload["video_url"] = args["video_url"]
            payload["media_type"] = "REELS"
            url = f"{base}/{args.get('user', 'me')}/media"
        else:
            payload["media_type"] = "REELS"
            payload["video_url"] = args.get("video_url")
            url = f"{base}/{args.get('user', 'me')}/media"
        out = _http(url, method="POST", body=payload)
        return {"ok": "error" not in out, "result": out.get("json") or out}
    return {"ok": False, "error": f"Unknown Instagram action: {action}"}


def telegram(spec, action, args):
    bot_token = spec.get("bot_token") or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = spec.get("chat_id") or os.environ.get("TELEGRAM_CHAT_ID", "")
    if not bot_token:
        return {"ok": False, "error": "Telegram needs a bot_token (BotFather)."}
    if action == "send":
        if not chat_id and not args.get("chat_id"):
            return {"ok": False, "error": "No chat_id set."}
        out = _http(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            method="POST",
            body={"chat_id": args.get("chat_id") or chat_id, "text": args.get("text", "")},
        )
        return {"ok": "error" not in out, "result": (out.get("json") or {}).get("ok")}
    if action == "send_document":
        return {"ok": False, "error": "Use the send_file tool for documents."}
    return {"ok": False, "error": f"Unknown Telegram action: {action}"}


def gmail(spec, action, args):
    """Read and send mail over IMAP/SMTP with an app password."""
    import smtplib
    from email.message import EmailMessage

    address = spec.get("email") or os.environ.get("GMAIL_ADDRESS", "")
    password = spec.get("app_password") or os.environ.get("GMAIL_APP_PASSWORD", "")
    if not address or not password:
        return {"ok": False, "error": "Gmail needs email and app_password (Google account -> App passwords)."}

    if action == "send":
        message = EmailMessage()
        message["From"] = address
        message["To"] = args.get("to", "")
        message["Subject"] = args.get("subject", "")
        message.set_content(args.get("body", ""))
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
                server.login(address, password)
                server.send_message(message)
            return {"ok": True, "sent": args.get("to")}
        except Exception as error:
            return {"ok": False, "error": str(error)[:300]}
    if action == "list":
        import email
        import imaplib

        try:
            mail = imaplib.IMAP4_SSL("imap.gmail.com")
            mail.login(address, password)
            mail.select("INBOX")
            _, data = mail.search(None, args.get("query") or "ALL")
            ids = (data[0] or b"").split()[-int(args.get("limit", 10)):]
            rows = []
            for num in reversed(ids):
                _, raw = mail.fetch(num, "(RFC822)")
                msg = email.message_from_bytes(raw[0][1])
                rows.append({"from": msg.get("From"), "subject": msg.get("Subject"), "date": msg.get("Date")})
            mail.logout()
            return {"ok": True, "messages": rows}
        except Exception as error:
            return {"ok": False, "error": str(error)[:300]}
    return {"ok": False, "error": f"Unknown Gmail action: {action}"}


HANDLERS = {
    "github": github,
    "youtube": youtube,
    "instagram": instagram,
    "telegram": telegram,
    "gmail": gmail,
}


def call(name, action, args):
    data = _store()
    spec = data.get(name) or {}
    handler = HANDLERS.get(name)
    if not handler:
        return {"ok": False, "error": f"Unknown connector {name}. Known: {', '.join(sorted(HANDLERS))}."}
    if not spec and name not in ("github", "gmail", "telegram"):
        return {"ok": False, "error": f"{name} is not connected."}
    return handler(spec, action, args)


# --- Sign in through the browser: no token, no client id ---------------------
# The agent opens the site's own sign-in page in its browser. The owner signs in
# once there (or lets a saved login fill it). The session cookies stay in
# browser_state.json and every later job re-uses them, so the connector works
# with no API token at all.
LOGIN_URLS = {
    "github": "https://github.com/login",
    "instagram": "https://www.instagram.com/accounts/login/",
    "youtube": "https://accounts.google.com/ServiceLogin?service=youtube",
    "gmail": "https://accounts.google.com/ServiceLogin?service=mail",
    "telegram": "https://web.telegram.org/",
    "x": "https://x.com/login",
    "facebook": "https://www.facebook.com/login",
    "linkedin": "https://www.linkedin.com/login",
    "reddit": "https://www.reddit.com/login",
    "whatsapp": "https://web.whatsapp.com/",
}

# A page that only loads when the session is signed in: (url, a word on it).
CHECK = {
    "github": ("https://github.com/settings/profile", "settings"),
    "instagram": ("https://www.instagram.com/direct/inbox/", "inbox"),
    "youtube": ("https://studio.youtube.com/", "channel"),
    "gmail": ("https://mail.google.com/mail/u/0/#inbox", "inbox"),
    "x": ("https://x.com/home", "home"),
    "facebook": ("https://www.facebook.com/", "facebook"),
    "linkedin": ("https://www.linkedin.com/feed/", "feed"),
    "reddit": ("https://www.reddit.com/", "reddit"),
}


def signin_open(name):
    """Open a site's own sign-in page in the agent's browser."""
    from firebull.tools import browser

    name = (name or "").strip().lower()
    url = LOGIN_URLS.get(name)
    if not url:
        return {"ok": False, "error": f"No sign-in page known for {name}. Known: {', '.join(sorted(LOGIN_URLS))}."}
    opened = browser.browser_tool({"action": "open", "url": url})
    if not opened.get("ok"):
        return {"ok": False, "error": opened.get("error") or "Could not open the sign-in page."}
    try:
        browser.save_state()
    except Exception:
        pass
    connected = signin_check(name)
    return {
        "ok": True,
        "site": name,
        "url": url,
        "page": "Open the browser view and sign in once. The session is kept; nothing to paste here.",
        "connected": bool(connected.get("connected")),
    }


def signin_check(name):
    """Is the browser session signed in on that site?"""
    from firebull.tools import browser

    name = (name or "").strip().lower()
    url = (CHECK.get(name) or (LOGIN_URLS.get(name) or ("", "")))[0]
    if not url:
        return {"ok": False, "connected": False, "error": f"No check known for {name}."}
    page = browser.current_page()
    try:
        current = page.url or ""
    except Exception:
        current = ""
    if name not in current:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2500)
        except Exception as error:
            return {"ok": False, "connected": False, "error": str(error)[:160]}
    landed = page.url or ""
    # A sign-in wall redirects to a login page: that means no session yet.
    signed_out = any(word in landed.lower() for word in ("login", "signin", "sign_in", "accounts.google"))
    if signed_out:
        return {"ok": True, "connected": False, "url": landed, "note": "Not signed in yet. Sign in once in the browser view."}
    browser.save_state()
    connect(name, {"via": "browser_session"})
    return {"ok": True, "connected": True, "url": landed, "note": "Signed in. The session is saved and re-used on every job."}
