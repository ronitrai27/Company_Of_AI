"""Talk to the agent from Discord, Slack or WhatsApp. Only the owner's id is heard."""
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.parse
import urllib.request

from firebull import jobs, notify


def _env(name):
    return os.environ.get(name, "").strip()


def _http(url, headers, body=None):
    data = None if body is None else json.dumps(body).encode()
    headers = dict(headers, **{"Content-Type": "application/json", "User-Agent": "FireBull (local, 1.0)"})
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as response:
        return json.load(response)


class Discord:
    needs = ("DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_OWNER_ID")

    def __init__(self):
        self.base = f"https://discord.com/api/v10/channels/{_env('DISCORD_CHANNEL_ID')}/messages"
        self.auth = {"Authorization": "Bot " + _env("DISCORD_BOT_TOKEN")}
        self.last = None

    def send_text(self, chat_id, text):
        for start in range(0, len(text) or 1, 1900):
            _http(self.base, self.auth, {"content": text[start:start + 1900] or "(empty)",
                                         "allowed_mentions": {"parse": []}})

    def poll(self):
        if self.last is None:  # skip what was said before we started
            newest = _http(self.base + "?limit=1", self.auth)
            self.last = newest[0]["id"] if newest else "0"
            return []
        rows = _http(self.base + "?limit=50&after=" + self.last, self.auth)
        rows.sort(key=lambda m: int(m["id"]))
        if rows:
            self.last = rows[-1]["id"]
        return [m.get("content", "") for m in rows if m.get("author", {}).get("id") == _env("DISCORD_OWNER_ID")]


class Slack:
    needs = ("SLACK_BOT_TOKEN", "SLACK_CHANNEL_ID", "SLACK_OWNER_ID")

    def __init__(self):
        self.auth = {"Authorization": "Bearer " + _env("SLACK_BOT_TOKEN")}
        self.last = f"{time.time():.6f}"

    def _call(self, url, body=None):
        data = _http(url, self.auth, body)
        if not data.get("ok"):
            raise RuntimeError("Slack: " + str(data.get("error")))
        return data

    def send_text(self, chat_id, text):
        self._call("https://slack.com/api/chat.postMessage",
                   {"channel": _env("SLACK_CHANNEL_ID"), "text": text[:39000]})

    def poll(self):
        query = urllib.parse.urlencode({"channel": _env("SLACK_CHANNEL_ID"), "oldest": self.last, "limit": 50})
        rows = self._call("https://slack.com/api/conversations.history?" + query).get("messages", [])
        rows.sort(key=lambda m: float(m["ts"]))
        if rows:
            self.last = rows[-1]["ts"]
        return [m.get("text", "") for m in rows if m.get("user") == _env("SLACK_OWNER_ID")]


class WhatsApp:
    """Meta's official Cloud API. Messages arrive on a signed webhook."""
    needs = ("WHATSAPP_TOKEN", "WHATSAPP_PHONE_ID", "WHATSAPP_OWNER", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN")

    def send_text(self, chat_id, text):
        _http(f"https://graph.facebook.com/v21.0/{_env('WHATSAPP_PHONE_ID')}/messages",
              {"Authorization": "Bearer " + _env("WHATSAPP_TOKEN")},
              {"messaging_product": "whatsapp", "to": _env("WHATSAPP_OWNER"), "type": "text",
               "text": {"body": text[:4000]}})


def whatsapp_texts(raw, signature):
    """Owner texts from one webhook call; nothing when the signature is wrong."""
    secret = _env("WHATSAPP_APP_SECRET")
    good = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not secret or not hmac.compare_digest(good.encode(), str(signature or "").encode()):
        return []
    out = []
    for entry in json.loads(raw).get("entry", []):
        for change in entry.get("changes", []):
            for message in change.get("value", {}).get("messages", []):
                if message.get("from") == _env("WHATSAPP_OWNER") and message.get("type") == "text":
                    out.append(message["text"]["body"])
    return out


def handle(client, text, mine):
    """An owner message answers a waiting job first; otherwise it starts a new job."""
    for item in jobs.waiting():
        if item["id"] in mine and jobs.note(item["id"], text):
            return item["id"]
    meta = jobs.start(text, chat_id="channel")
    if meta:
        mine.add(meta["id"])
        client.send_text("", f"Job {meta['id']} shuru.")
        return meta["id"]


def reporter(client, event, job):
    if event in ("done", "error", "cancelled"):
        try:
            client.send_text("", f"Job {job['id']} {event}: {job.get('result') or job.get('error') or ''}")
        except Exception as error:
            print(f"[channel] {error}", flush=True)


def serve(name):
    kinds = {"discord": Discord, "slack": Slack, "whatsapp": WhatsApp}
    if name not in kinds:
        raise SystemExit("Use: discord, slack or whatsapp")
    missing = [key for key in kinds[name].needs if not _env(key)]
    if missing:
        raise SystemExit("Set in .env: " + ", ".join(missing))
    client, mine = kinds[name](), set()
    notify.configure(client, "owner")  # approvals and questions go to this channel
    jobs.set_reporter(lambda event, job, line="": reporter(client, event, job))
    if name == "whatsapp":
        return _webhook(client, mine)
    while True:
        try:
            for text in client.poll():
                if text.strip():
                    handle(client, text.strip(), mine)
        except Exception as error:
            print(f"[channel] {error}", flush=True)
            time.sleep(10)
        time.sleep(3)


def _webhook(client, mine):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    seen = set()

    class Hook(BaseHTTPRequestHandler):
        def _reply(self, code, text=""):
            self.send_response(code)
            self.end_headers()
            self.wfile.write(text.encode())

        def do_GET(self):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if query.get("hub.verify_token", [""])[0] == _env("WHATSAPP_VERIFY_TOKEN"):
                return self._reply(200, query.get("hub.challenge", [""])[0])
            self._reply(403)

        def do_POST(self):
            size = min(int(self.headers.get("Content-Length") or 0), 1_000_000)
            raw = self.rfile.read(size)
            signature = self.headers.get("X-Hub-Signature-256")
            self._reply(200)
            digest = hashlib.sha256(raw).hexdigest()
            texts = whatsapp_texts(raw, signature)
            if texts and digest not in seen:  # Meta may deliver twice
                seen.add(digest)
                for text in texts:
                    threading.Thread(target=handle, args=(client, text, mine), daemon=True).start()

    ThreadingHTTPServer(("127.0.0.1", int(_env("WHATSAPP_PORT") or 3230)), Hook).serve_forever()
