"""Integrations tool: the agent uses the marketplace's connected apps.

Connections live in workspace/integrations.json (encrypted). The agent can list
what is connected, ask a provider for data, and only does a write or execute
action after the owner approves it in chat.
"""
from firebull import consent, integrations as I
from firebull import jobs, notify
from firebull.registry import register

RISKY = ("write", "execute", "send", "post", "delete", "upload", "pay", "create", "update")


def _approve(what):
    """Human approval before anything that sends, spends or deletes."""
    job_id = jobs.current()
    if job_id is None or not notify.live():
        return {"ok": False, "error": "No chat connected to ask the owner for approval. Do not do this action."}
    jobs.take_notes(job_id)
    if not notify.send("Approval chahiye: " + what + "\nHaan ya na, bolo."):
        return {"ok": False, "error": "Could not reach the owner."}
    notes = jobs.wait_note(job_id, timeout=300)
    if not notes:
        return {"ok": False, "error": "No answer from the owner in time. Do not do it."}
    answer = " ".join(notes).strip().lower()
    verdict = consent.parse(answer)
    if verdict is True:
        return {"ok": True, "approved": True}
    if verdict is False:
        return {"ok": False, "error": "The owner said no."}
    return {"ok": False, "error": "Not a clear yes."}


@register(
    "integrations",
    "Your app connections from the Integration Marketplace (75 apps: Gmail, Outlook, Slack, GitHub, Notion, Drive, Stripe, AWS…). Read email, send mail, post a message, create an issue, list files and more through them. "
    "Actions: list (what is connected + permissions), search (find an app), connect (save an API key/token), "
    "disconnect, health (live check), permissions (set read/write/execute). "
    "Write or execute actions on a connected app must first pass `approve`.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "search", "connect", "disconnect", "health", "permissions", "detail", "assign", "run", "actions", "composio_connect", "composio_check", "composio_run", "composio_search",
                       "firebull_connect", "firebull_finish", "platform_connect", "platform_check", "platform_state"]},
            "tool_slug": {"type": "string", "description": "For composio_run: the Composio tool slug, e.g. GMAIL_FETCH_EMAILS."},
            "slug": {"type": "string", "description": "App slug, e.g. github, slack, notion."},
            "account": {"type": "string", "description": "Account label when several are connected. Default 'default'."},
            "credential": {"type": "string", "description": "API key or token for connect."},
            "method": {"type": "string", "enum": ["api_key", "oauth", "browser", "composio"]},
            "read": {"type": "boolean"}, "write": {"type": "boolean"}, "execute": {"type": "boolean"},
            "query": {"type": "string"},
            "agents": {"type": "array", "items": {"type": "string"}, "description": "For assign: agent names allowed to use this connection. Empty = all."},
            "run": {"type": "string", "description": "For run: the action name, e.g. 'list repos'."},
            "args": {"type": "object", "description": "For run: action arguments such as repo."},
        },
        "required": ["action"],
    },
)
def integrations_tool(args):
    action = (args.get("action") or "list").strip()
    slug = (args.get("slug") or "").strip().lower()
    account = (args.get("account") or "default").strip()

    if action == "list":
        rows = I.connections()
        return {"ok": True, "count": len(rows), "connected": rows}
    if action == "search":
        state = I.marketplace_state((args.get("query") or "").strip())
        return {"ok": True, "total": state["total"], "items": [
            {"slug": r["slug"], "name": r["name"], "category": r["category"], "auth": r["auth"], "connected": r["connected"]}
            for r in state["items"][:25]
        ]}
    if action == "detail":
        row = I.BY_SLUG.get(slug)
        if not row:
            return {"ok": False, "error": f"Unknown app {slug}."}
        return {"ok": True, **{k: row[k] for k in ("slug", "name", "category", "description", "auth", "scopes", "actions", "docs", "note")},
                "connections": I.connections(slug)}
    if action == "connect":
        method = args.get("method") or ("api_key" if args.get("credential") else "browser")
        creds = {}
        if args.get("credential"):
            creds["api_key" if method == "api_key" else "access_token"] = args["credential"]
        return I.connect(slug, creds, account, method, {"read": True, "write": False, "execute": False})
    if action == "disconnect":
        if not _approve(f"{slug} ({account}) ka connection hatana").get("ok"):
            return {"ok": False, "error": "Owner approval needed before disconnecting an app."}
        return I.disconnect(slug, account)
    if action == "health":
        return I.health(slug, account)
    if action == "actions":
        return {"ok": True, "slug": slug, "implemented": sorted((I.ACTIONS.get(slug) or {}).keys()),
                "listed": I.BY_SLUG.get(slug, {}).get("actions", {})}
    if action == "run":
        name = (args.get("run") or "").strip()
        need = "write" if name.split(" ")[0] in ("send", "post", "create", "upload", "delete", "update", "move", "label", "draft", "share") else "read"
        if need == "write":
            got = _approve(f"{slug} pe '{name}' chalana")
            if not got.get("ok"):
                return {"ok": False, "error": got.get("error", "Owner approval needed.")}
        return I.run_action(slug, name, account, dict(args.get("args") or {}, agent=args.get("agent", "")))
    if action == "firebull_connect":
        got = I.firebull_start(slug)
        if not got.get("ok"):
            return got
        return {"ok": True, "slug": slug, "provider": "firebull", "link": got.get("url"),
                "state": got.get("state"),
                "tell_owner": "Open the link, approve for this provider, then call firebull_finish with this state."}
    if action == "firebull_finish":
        return I.firebull_finish(args.get("state") or None, int(args.get("wait_s") or 0))
    if action == "platform_state":
        return I.platform_status()
    if action == "platform_connect":
        got = I.platform_start(slug, account if account != "default" else "")
        if not got.get("ok"):
            return got
        return {"ok": True, "slug": slug, "provider": "platform", "link": got.get("redirect_url"),
                "tell_owner": "Open the link, approve, then call platform_check."}
    if action == "platform_check":
        return I.platform_sync(slug)
    if action == "composio_connect":
        got = I.composio_initiate(slug, account=account if account != "default" else "")
        if not got.get("ok"):
            return got
        return {"ok": True, "slug": slug, "toolkit": got.get("toolkit"), "link": got.get("redirect_url"),
                "tell_owner": "Open the link, sign in to the provider and approve. Then call composio_check."}
    if action == "composio_check":
        return I.composio_sync(slug)
    if action == "composio_search":
        return I.composio_search(args.get("query") or "", limit=5)
    if action == "composio_run":
        tool_slug = (args.get("tool_slug") or "").strip()
        if not tool_slug:
            return {"ok": False, "error": "tool_slug is required (use composio_search first)."}
        risky = any(w in tool_slug.upper() for w in ("SEND", "CREATE", "DELETE", "UPDATE", "POST", "UPLOAD", "PAY", "REMOVE", "ARCHIVE", "MOVE", "ADD_"))
        if risky:
            got = _approve(f"{slug or 'app'} pe Composio tool {tool_slug} chalana")
            if not got.get("ok"):
                return {"ok": False, "error": got.get("error", "Owner approval needed.")}
        return I.composio_execute(slug, tool_slug, args.get("args") or {}, account if account != "default" else "")
    if action == "assign":
        return I.assign(slug, account, args.get("agents") or [])
    if action == "permissions":
        return I.set_permissions(slug, account, args.get("read", True), args.get("write", False), args.get("execute", False))
    return {"ok": False, "error": f"Unknown action {action}."}
