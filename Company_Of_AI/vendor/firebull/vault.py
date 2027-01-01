"""Encrypted vault for site logins the owner gave the agent.

Passwords are saved encrypted (Fernet, key in workspace/vault.key, 0600) and
never printed back or logged. The agent can read them only to fill a login
form in its own browser. `list` shows site and username only.
"""
import json
import os
import time
from pathlib import Path

from firebull.paths import WS

VAULT = WS / "vault.json"

# The key lives outside the workspace (in the user's home config dir, 0600), so a
# copied or zipped workspace holds only ciphertext. VAULT_KEY_PATH overrides it.
def _keypath():
    override = os.environ.get("VAULT_KEY_PATH")
    if override:
        return Path(override)
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "firebull" / "vault.key"


KEY = _keypath()
LEGACY_KEY = WS / "vault.key"

_lock = None


def _fernet():
    global _lock
    import threading

    if _lock is None:
        _lock = threading.Lock()
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    import base64

    with _lock:
        key = _keypath()
        key.parent.mkdir(parents=True, exist_ok=True)
        if not key.exists() and LEGACY_KEY.exists():
            # One-time move out of the workspace so a copy cannot decrypt the vault.
            try:
                key.write_text(LEGACY_KEY.read_text().strip())
                os.chmod(key, 0o600)
                LEGACY_KEY.unlink()
            except OSError:
                pass
        if not key.exists():
            secret = os.environ.get("VAULT_PASSPHRASE") or os.urandom(32).hex()
            kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=b"firebull-vault", iterations=200_000)
            raw = base64.urlsafe_b64encode(kdf.derive(secret.encode())).decode()
            key.write_text(raw)
            try:
                os.chmod(key, 0o600)
            except OSError:
                pass
        raw = key.read_text().strip()
    return Fernet(raw.encode())


def _load():
    if not VAULT.exists():
        return {}
    try:
        return json.loads(VAULT.read_text())
    except ValueError:
        return {}


def import_local():
    """Import logins the owner wrote by hand in workspace/logins.local.json.

    The owner can put {"instagram.com": {"username": "me", "password": "..."}}
    in that file (it is git-ignored) instead of typing passwords in chat. Each
    row is moved into the encrypted vault and removed from the file.
    """
    plain = WS / "logins.local.json"
    if not plain.exists():
        return {"ok": True, "imported": []}
    try:
        data = json.loads(plain.read_text())
    except ValueError:
        return {"ok": False, "error": "logins.local.json is not valid JSON."}
    imported = []
    for site, row in (data or {}).items():
        if not isinstance(row, dict):
            continue
        user = row.get("username") or row.get("email") or ""
        if site and user:
            save(site, user, row.get("password") or "")
            imported.append(site)
    if imported:
        plain.write_text("{}")
    return {"ok": True, "imported": imported}


def _save(data):
    VAULT.parent.mkdir(parents=True, exist_ok=True)
    tmp = VAULT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1))
    os.replace(tmp, VAULT)
    try:
        os.chmod(VAULT, 0o600)
    except OSError:
        pass


def save(site, username, password, extra=None):
    """Save or update one login. Values are encrypted before they touch disk."""
    site = (site or "").strip().lower().replace("www.", "")
    if not site or not username:
        return {"ok": False, "error": "site and username are required."}
    fernet = _fernet()
    data = _load()
    row = data.get(site) or {}
    row["username"] = username
    if password:
        row["password"] = fernet.encrypt(str(password).encode()).decode()
    if extra:
        row["extra"] = extra
    row["at"] = time.time()
    data[site] = row
    _save(data)
    return {"ok": True, "site": site, "username": username}


def get(site):
    """Decrypted login for one site, or None."""
    site = (site or "").strip().lower().replace("www.", "")
    data = _load()
    row = data.get(site)
    if not row:
        # try a suffix match (accounts.google.com -> google.com)
        for key, value in data.items():
            if site.endswith(key) or key.endswith(site):
                row = value
                break
    if not row:
        return None
    out = {"username": row.get("username", "")}
    if row.get("password"):
        try:
            out["password"] = _fernet().decrypt(row["password"].encode()).decode()
        except Exception:
            out["password"] = ""
    if row.get("extra"):
        out["extra"] = row["extra"]
    return out


def names():
    """Sites with a saved login (no secrets)."""
    return [
        {"site": site, "username": row.get("username", ""), "saved": bool(row.get("password"))}
        for site, row in sorted(_load().items())
    ]


def forget(site):
    site = (site or "").strip().lower().replace("www.", "")
    data = _load()
    if site in data:
        del data[site]
        _save(data)
        return {"ok": True, "removed": site}
    return {"ok": False, "error": f"No saved login for {site}."}


def encrypt_text(text):
    """Encrypt any text with the vault key (used for browser cookies/state)."""
    return _fernet().encrypt(str(text).encode()).decode()


def decrypt_text(token):
    """Decrypt text written by encrypt_text. Returns None when it does not fit."""
    try:
        return _fernet().decrypt(str(token).encode()).decode()
    except Exception:
        return None
