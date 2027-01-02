"""Who serves a model. Its id says it: "claude-..." is Anthropic's, "sarvam:..." is Sarvam Token Factory's,
"custom:<name>|<url>" was added in the app (any server that speaks OpenAI's chat completions, such as OpenRouter),
everything else is OpenAI's. Keys come from .env. The voice server has its own copy (agent/voice/talker.py).
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

OPENAI_MODEL = "gpt-6-luna"  # the cheap one of each: it decides, and it is the default
CLAUDE_MODEL = "claude-haiku-5-5"
SARVAM_MODEL = "sarvam:deepseekv4.1-flash-1214"
OWN, SARVAM = "custom:", "sarvam:"
SARVAM_URL = "https://api.sarvam.ai/v2"
KEY_OF_HOST = {"openrouter.ai": "OPENROUTER_API_KEY", "api.sarvam.ai": "SARVAM_API_KEY"}


def provider(model: str) -> str:
    if model.startswith(OWN):
        return "custom"
    if model.startswith(SARVAM):
        return "sarvam"
    return "anthropic" if model.startswith("claude-") else "openai"


def short_name(model: str) -> str:
    """What its own server calls it."""
    return model.removeprefix(OWN).removeprefix(SARVAM).split("|")[0]


def server(model: str) -> tuple[str, str]:
    """For a sarvam or custom model: the address, and which key of .env it gets. A key is only ever sent to its own maker,
    and only over https. Empty: no key. The same as client/src/modules/agent/models.ts."""
    url = SARVAM_URL if model.startswith(SARVAM) else model.split("|", 1)[-1]
    at = urlsplit(url)
    return url, KEY_OF_HOST.get(at.hostname or "", "") if at.scheme == "https" else ""


def default_model() -> str:
    """What an agent uses when none was chosen. Empty: no key is set up."""
    if os.environ.get("OPENAI_API_KEY"):
        return OPENAI_MODEL
    if os.environ.get("ANTHROPIC_API_KEY"):
        return CLAUDE_MODEL
    return SARVAM_MODEL if os.environ.get("SARVAM_API_KEY") else ""
