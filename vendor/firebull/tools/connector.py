"""Connector tool: the agent uses the owner's accounts (GitHub, YouTube, Instagram, Telegram, Gmail)."""
from firebull import connectors
from firebull.registry import register


@register(
    "connector",
    "Your connected accounts. action 'list' shows what is connected (and their available actions). 'connect' saves an account: "
    "'login' signs in to GitHub the way an app does: it returns a code and a link, the owner approves once in their browser and the token saves itself (no token typing). Use 'login_status' to check. "
    "'signin' opens the site's own sign-in page in the browser (github, instagram, youtube, gmail, x, facebook, linkedin, reddit, telegram, whatsapp) so the owner signs in once - no token or client id needed; 'signin_check' confirms the session and saves the connector. "
    "Otherwise for github give token; youtube give api_key and/or token; instagram give token; telegram give bot_token and chat_id; gmail give email and app_password. "
    "'disconnect' removes one. 'call' runs an action on a connector: give connector and call_action plus its arguments. "
    "connector='github': call_action list_repos | repo | files | read | write | issues | create_issue | comment | branches | create_branch | runs | search_code | clone "
    "(give repo='owner/name' and other args in 'args'). "
    "connector='youtube': search | channel | comments | upload. connector='instagram': me | media | publish. "
    "connector='gmail': send | list. connector='telegram': send.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "connect", "disconnect", "call", "login", "login_status", "signin", "signin_check"]},
            "connector": {"type": "string", "description": "github, youtube, instagram, telegram or gmail."},
            "values": {"type": "object", "description": "For connect: fields such as token, api_key, bot_token, chat_id, email, app_password."},
            "call_action": {"type": "string", "description": "For call: the connector action, e.g. list_repos."},
            "args": {"type": "object", "description": "For call: action arguments (repo, path, content, title, body, query, text, ...)."},
        },
        "required": ["action"],
    },
)
def connector_tool(args):
    action = args.get("action")
    if action == "list":
        data = connectors._store()
        return {
            "ok": True,
            "connected": [
                {"name": name, "fields": sorted(value.keys()) if isinstance(value, dict) else []}
                for name, value in data.items()
            ],
            "available": sorted(connectors.HANDLERS),
        }
    if action == "connect":
        name = (args.get("connector") or "").strip().lower()
        if name not in connectors.HANDLERS:
            return {"ok": False, "error": f"Unknown connector {name}."}
        return connectors.connect(name, args.get("values") or {})
    if action == "login":
        name = (args.get("connector") or "github").strip().lower()
        if name == "github":
            return connectors.github_login_start(args.get("scopes") or "repo workflow read:org")
        return {"ok": False, "error": f"Sign-in login flow is only built for github right now, not {name}."}
    if action == "login_status":
        return connectors.github_login_status()
    if action == "signin":
        return connectors.signin_open(args.get("connector") or "")
    if action == "signin_check":
        return connectors.signin_check(args.get("connector") or "")
    if action == "disconnect":
        return connectors.disconnect((args.get("connector") or "").strip().lower())
    if action == "call":
        name = (args.get("connector") or "").strip().lower()
        return connectors.call(name, args.get("call_action") or "", args.get("args") or {})
    return {"ok": False, "error": f"Unknown action {action}."}
