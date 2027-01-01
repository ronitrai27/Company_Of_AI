"""Telegram HTTP client. urllib only, no dependency.

The bot and the agent tools use this class. It never prints the token. Every
text goes out as plain text: markdown marks are removed, so the chat reads clean.
"""
import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request

from firebull.text import plain


class TelegramError(Exception):
    pass


def _multipart(fields, files):
    """Build a multipart/form-data body for sendPhoto and sendDocument."""
    boundary = "----agent" + str(abs(hash(tuple(fields.values()))) % 10**12)
    body = bytearray()
    for key, value in fields.items():
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode()
        body += f"{value}\r\n".encode()
    for key, (filename, data) in files.items():
        kind = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        body += f"--{boundary}\r\n".encode()
        body += f'Content-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'.encode()
        body += f"Content-Type: {kind}\r\n\r\n".encode()
        body += data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    return bytes(body), f"multipart/form-data; boundary={boundary}"


class Telegram:
    def __init__(self, token, timeout=30):
        self.token = (token or "").strip()
        self.timeout = timeout

    def call(self, method, params=None, files=None, timeout=None):
        """One API call. Waits on a rate limit, retries a dropped line or a 5xx.

        Many messages at once must not lose an answer to a Telegram 429, so the
        call sleeps for `retry_after` seconds and tries again, up to a minute.
        """
        url = f"https://api.telegram.org/bot{self.token}/{method}"
        if files:
            data, kind = _multipart(params or {}, files)
        else:
            data = urllib.parse.urlencode(params or {}).encode()
            kind = "application/x-www-form-urlencoded"
        deadline = time.time() + 60
        drops = 0
        while True:
            request = urllib.request.Request(url, data=data, headers={"Content-Type": kind})
            try:
                with urllib.request.urlopen(request, timeout=timeout or self.timeout) as response:
                    payload = json.load(response)
            except urllib.error.HTTPError as error:
                detail = {}
                try:
                    detail = json.loads(error.read().decode("utf-8", "replace"))
                except Exception:
                    detail = {}
                described = detail.get("description") or f"Telegram {method} HTTP {error.code}"
                if error.code == 429 and time.time() < deadline:
                    wait = float((detail.get("parameters") or {}).get("retry_after") or 1)
                    time.sleep(min(max(wait, 1.0), 20.0))
                    continue
                if error.code >= 500 and drops < 2 and time.time() < deadline:
                    drops += 1
                    time.sleep(1.5)
                    continue
                raise TelegramError(described)
            except TelegramError:
                raise
            except Exception as error:
                drops += 1
                if drops <= 2:
                    time.sleep(1)
                    continue
                raise TelegramError(f"Telegram {method} failed: {error}")
            if not payload.get("ok"):
                raise TelegramError(payload.get("description", "Telegram said no"))
            return payload.get("result")

    def send_text(self, chat_id, text, limit=4000):
        """Send plain text in chunks. Returns the message ids."""
        text = plain(text) or "(empty)"
        ids = []
        for start in range(0, len(text), limit):
            result = self.call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": text[start : start + limit],
                    "disable_web_page_preview": "true",
                },
            )
            ids.append(result["message_id"])
        return ids

    def edit_text(self, chat_id, message_id, text):
        """Replace a sent message with a better plain answer."""
        text = (plain(text) or "(empty)")[:4000]
        try:
            self.call(
                "editMessageText",
                {
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "text": text,
                    "disable_web_page_preview": "true",
                },
            )
        except TelegramError as error:
            # The same text again is not an error for the owner.
            if "not modified" not in str(error).lower():
                raise

    def send_file(self, chat_id, path, caption="", as_document=False):
        """Send a picture, a video or a file from disk."""
        with open(path, "rb") as handle:
            data = handle.read()
        name = str(path).rsplit("/", 1)[-1]
        video = name.lower().endswith((".mp4", ".mov", ".webm", ".mkv"))
        if as_document:
            method, field = "sendDocument", "document"
        elif video:
            method, field = "sendVideo", "video"
        else:
            method, field = "sendPhoto", "photo"
        return self.call(
            method,
            {"chat_id": chat_id, "caption": plain(caption)[:1000]},
            files={field: (name, data)},
            timeout=120,
        )

    def download_file(self, file_id, dest):
        """Download one Telegram file (voice note, audio, picture) to disk."""
        info = self.call("getFile", {"file_id": file_id}, timeout=30) or {}
        remote = info.get("file_path") or ""
        if not remote:
            raise TelegramError("Telegram gave no file path for this file.")
        url = f"https://api.telegram.org/file/bot{self.token}/{remote}"
        with urllib.request.urlopen(url, timeout=90) as response, open(dest, "wb") as target:
            target.write(response.read())
        return dest

    def typing(self, chat_id):
        self.call("sendChatAction", {"chat_id": chat_id, "action": "typing"}, timeout=15)
