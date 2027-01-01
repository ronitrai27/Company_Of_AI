"""MCP tool: the agent connects to MCP servers and calls their tools itself."""
from firebull import mcp
from firebull.registry import register


@register(
    "mcp",
    "Model Context Protocol. action 'status' shows connected servers and their tools. 'list' shows the servers in mcp.json. "
    "'search' looks for servers in the official MCP registry (give query). 'install' adds one from the registry by name and connects it now. "
    "'add' saves a server (command+args for stdio, or url for http) and connects it now. 'connect' reconnects every server. "
    "'remove' drops one. 'call' runs one MCP tool by its full name mcp__<server>__<tool>.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["status", "list", "add", "connect", "remove", "call", "search", "install"]},
            "query": {"type": "string", "description": "For search/install: what the server should do, e.g. filesystem or github."},
            "name": {"type": "string", "description": "Server name, for add or remove."},
            "command": {"type": "string", "description": "For add (stdio): executable, e.g. npx."},
            "args": {"type": "array", "items": {"type": "string"}, "description": "For add (stdio): arguments."},
            "url": {"type": "string", "description": "For add (http): the server URL."},
            "env": {"type": "object", "description": "For add: environment variables for the server."},
            "headers": {"type": "object", "description": "For add (http): headers, may use {{env:NAME}}."},
            "tool": {"type": "string", "description": "For call: full tool name mcp__server__tool."},
            "arguments": {"type": "object", "description": "For call: tool arguments."},
        },
        "required": ["action"],
    },
)
def mcp_tool(args):
    action = args.get("action")
    if action == "status":
        servers = mcp.status()
        servers["runners"] = mcp.find_installed()
        return {"ok": True, **servers}
    if action == "list":
        return {"ok": True, "servers": mcp._load_config(), "config": str(mcp.config_path())}
    if action == "search":
        return mcp.search_registry(args.get("query") or "", int(args.get("limit") or 10))
    if action == "install":
        if not args.get("query"):
            return {"ok": False, "error": "Give query: what the server should do."}
        out = mcp.install_from_registry(args["query"], args.get("name"))
        if out.get("ok"):
            from firebull import registry

            registry.load_tools()
            mcp.connect_all()
        return out
    if action == "connect":
        return {"ok": True, "results": mcp.connect_all()}
    if action == "add":
        if not args.get("name") or (not args.get("command") and not args.get("url")):
            return {"ok": False, "error": "Need a name and either a command or a url."}
        spec = {"name": args["name"]}
        for key in ("command", "args", "url", "env", "headers"):
            if args.get(key):
                spec[key] = args[key]
        return {"ok": True, "results": mcp.add(spec)}
    if action == "remove":
        if not args.get("name"):
            return {"ok": False, "error": "Need a server name."}
        return mcp.remove(args["name"])
    if action == "call":
        from firebull import registry

        if not args.get("tool"):
            return {"ok": False, "error": "Need the full tool name."}
        return {"ok": True, "result": registry.call(args["tool"], args.get("arguments") or {})}
    return {"ok": False, "error": f"Unknown action {action}."}
