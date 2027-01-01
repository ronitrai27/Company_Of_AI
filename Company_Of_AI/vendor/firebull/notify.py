"""Chat sink. Background work talks to the owner chat through this module.

The bot calls `configure()` once. Jobs and tools then send progress, pictures
and files without knowing about Telegram.
"""
_client = None
_chat_id = ""
_lock_off = False


def configure(client, chat_id):
    global _client, _chat_id
    _client = client
    _chat_id = str(chat_id or "")


def chat_id():
    return _chat_id


def live():
    return _client is not None and bool(_chat_id)


def send(text):
    """Send a short text to the owner. Returns True when it went out."""
    if not live():
        return False
    try:
        _client.send_text(_chat_id, text)
        return True
    except Exception as error:
        print(f"[notify] {error}", flush=True)
        return False


def photo(path, caption=""):
    return _file(path, caption, as_document=False)


def video(path, caption=""):
    return _file(path, caption, as_document=False)


def document(path, caption=""):
    return _file(path, caption, as_document=True)


def _file(path, caption, as_document):
    if not live():
        return False
    try:
        _client.send_file(_chat_id, path, caption, as_document=as_document)
        return True
    except Exception as error:
        print(f"[notify file] {error}", flush=True)
        return False
