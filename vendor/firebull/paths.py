"""Project paths, used by every module."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the Aikya repo root
WS = ROOT / "workspace"
SHOTS = WS / "shots"

SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")
SECRET_NAMES = ("secret", "secrets", "credentials", "credential", "vault.key", "vault.json",
                "browser_state.json", "logins.local.json", "token", "tokens", "auth.json",
                "accounts.json", "cookie", "cookies", "id_rsa", "id_ed25519")


def is_secret_name(name):
    """True for files that hold keys, tokens or cookies and must never be shipped."""
    low = str(name or "").lower()
    if low in (".env",) or low.startswith(".env."):
        return True
    if low.endswith(SECRET_SUFFIXES):
        return True
    stem = low.split(".")[0]
    return any(word == stem or word in low for word in SECRET_NAMES)
