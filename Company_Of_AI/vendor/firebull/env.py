"""Tiny .env loader. No extra dependency."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(path=None):
    """Key/value pairs from the .env file, in order."""
    p = Path(path) if path else ROOT / ".env"
    values = {}
    if not p.exists():
        return values
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in values:
            values[key] = value
    return values


def load_env(path=None):
    """First load: fill only keys that are not in the environment yet."""
    for key, value in _read(path).items():
        os.environ.setdefault(key, value)


def reload_env(path=None):
    """Read .env again and update changed values.

    The bot calls this while it runs, so a key added to .env later (like a new
    DeepSeek key) works without a restart. Returns the names that changed.
    """
    changed = []
    for key, value in _read(path).items():
        if os.environ.get(key) != value:
            os.environ[key] = value
            changed.append(key)
    return changed
