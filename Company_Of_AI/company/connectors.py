"""Connectors: our own first, Composio additional.

Own connectors keep tokens on our server (encrypted there). An app we
have not built yet falls back to Composio, clearly labelled secondary,
so the founder always knows where a token lives. Send/delete/payment
actions need owner approval whichever route they take.
"""
from __future__ import annotations

import os

OWN = ("gmail", "calendar", "drive", "docs", "sheets", "github",
       "telegram", "notion", "slack", "discord")
APPROVAL_ACTIONS = ("send", "delete", "post", "pay", "payment", "invite")


def route(app: str, action: str = "read") -> dict:
    name = (app or "").strip().lower()
    needs_approval = any(word in (action or "").lower() for word in APPROVAL_ACTIONS)
    if name in OWN:
        return {"app": name, "via": "own", "primary": True,
                "token_location": "our server (encrypted)",
                "approval_required": needs_approval,
                "configured": bool(os.environ.get(f"{name.upper()}_TOKEN") or os.environ.get("ACTIPY_KEY"))}
    return {"app": name, "via": "composio", "primary": False,
            "token_location": "Composio (additional/secondary)",
            "approval_required": needs_approval,
            "configured": bool(os.environ.get("COMPOSIO_API_KEY"))}


def listing() -> str:
    lines = ["Connectors — own primary, Composio additional:"]
    for app in OWN:
        r = route(app)
        lines.append(f"- {app}: own (primary), token {r['token_location']}, "
                     f"{'configured' if r['configured'] else 'token needed'}")
    lines.append("- any other app: Composio (additional/secondary), "
                 f"{'configured' if os.environ.get('COMPOSIO_API_KEY') else 'COMPOSIO_API_KEY needed'}")
    lines.append("Send/delete/post/payment always needs owner approval, either route.")
    return "\n".join(lines)
