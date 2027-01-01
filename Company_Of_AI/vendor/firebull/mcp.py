"""MCP support: connect the agent to Model Context Protocol servers (stdio and http).

Servers live in workspace/mcp.json:

    [
      {"name": "filesystem", "command": "npx", "args": ["-y", "@modelcontextprotocol/server-filesystem", "/work"]},
      {"name": "remote", "url": "https://example.com/mcp", "headers": {"Authorization": "Bearer {{env:MY_TOKEN}}"}}
    ]

`{{env:NAME}}` is filled from the environment (so keys stay out of mcp.json).

Every tool a server offers is registered as `mcp__<server>__<tool>` in the
tool registry, so the agent can call it like any other tool. No extra library
is needed: this is a small JSON-RPC client over stdio or HTTP.
"""
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

from firebull.paths import WS

CONFIG = WS / "mcp.json"
_lock = threading.Lock()
_servers = {}     # name -> state
_tool_names = {}  # server -> [tool names]


def config_path():
    return CONFIG


def _load_config():
    if not CONFIG.exists():
        return []
    try:
        data = json.loads(CONFIG.read_text())
    except ValueError:
        return []
    if isinstance(data, dict):
        data = data.get("servers") or data.get("mcpServers") or []
    if isinstance(data, dict):
        # shape {name: {command: ...}}
        data = [{"name": name, **spec} for name, spec in data.items()]
    return [row for row in data if isinstance(row, dict) and row.get("name")]


def _expand(value):
    """Fill {{env:NAME}} placeholders from the environment when present."""
    text = str(value)
    marker = "{{env:"
    while marker in text:
        start = text.index(marker)
        end = text.index("}}", start)
        name = text[start + len(marker):end].strip()
        text = text[:start] + os.environ.get(name, "") + text[end + 2:]
    return text


_SAFE_ENV_NAMES = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "TEMP", "TMP", "USER", "SHELL",
                   "PYTHONPATH", "NODE_PATH", "VIRTUAL_ENV", "SSL_CERT_FILE", "TERM")


def _safe_env():
    """Only the plain system variables go to a server, never API keys or tokens."""
    out = {k: v for k, v in os.environ.items() if k in _SAFE_ENV_NAMES}
    out.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    out.setdefault("HOME", str(Path.home()))
    return out


class StdioServer:
    """One MCP server that speaks JSON-RPC over stdin/stdout."""

    def __init__(self, spec):
        command = spec.get("command")
        if not command:
            raise ValueError("stdio server needs a command")
        argv = [command] + [str(arg) for arg in spec.get("args") or []]
        env = _safe_env()
        for key, value in (spec.get("env") or {}).items():
            env[str(key)] = _expand(value)
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env
        )
        self.counter = 0
        self.send("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "firebull-agent", "version": "1.0"},
        })
        self.notify("notifications/initialized", {})

    def send(self, method, params=None):
        self.counter += 1
        message = {"jsonrpc": "2.0", "id": self.counter, "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("MCP server closed the connection")
            try:
                reply = json.loads(line)
            except ValueError:
                continue
            if reply.get("id") == self.counter:
                if "error" in reply:
                    raise RuntimeError(str(reply["error"]))
                return reply.get("result") or {}

    def notify(self, method, params=None):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def list_tools(self):
        return (self.send("tools/list") or {}).get("tools") or []

    def call_tool(self, name, arguments):
        return self.send("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self):
        try:
            self.proc.terminate()
        except Exception:
            pass


class HttpServer:
    """One MCP server over streamable HTTP (JSON-RPC POST)."""

    def __init__(self, spec):
        self.url = spec["url"]
        self.headers = {str(k): _expand(v) for k, v in (spec.get("headers") or {}).items()}
        self.headers.setdefault("Content-Type", "application/json")
        self.headers.setdefault("Accept", "application/json, text/event-stream")
        self.session = ""
        self.counter = 0
        self.send("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "firebull-agent", "version": "1.0"},
        })
        self.notify("notifications/initialized", {})

    def _post(self, payload):
        """POST one JSON-RPC message. urllib only, so no extra dependency is needed."""
        import urllib.error
        import urllib.request

        headers = dict(self.headers)
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        request = urllib.request.Request(
            self.url, data=json.dumps(payload).encode(), headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                body = response.read().decode("utf-8", "replace")
                self.session = response.headers.get("Mcp-Session-Id") or self.session
                return body
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")[:200]
            raise RuntimeError(f"HTTP {error.code}: {detail}")

    def send(self, method, params=None):
        self.counter += 1
        payload = {"jsonrpc": "2.0", "id": self.counter, "method": method}
        if params is not None:
            payload["params"] = params
        text = self._post(payload).strip()
        if "data:" in text or text.startswith("event:") or text.startswith(":"):
            # streamable HTTP answers may arrive as SSE: skip keepalive lines
            # (": connected"), read every data: payload and keep the reply for
            # this request id. Some servers send an empty body for notifications.
            for line in text.splitlines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw:
                    continue
                try:
                    reply = json.loads(raw)
                except ValueError:
                    continue
                if reply.get("id") == self.counter:
                    if "error" in reply:
                        raise RuntimeError(str(reply["error"]))
                    return reply.get("result") or {}
            return {}
        if not text:
            return {}
        reply = json.loads(text)
        if "error" in reply:
            raise RuntimeError(str(reply["error"]))
        return reply.get("result") or {}

    def notify(self, method, params=None):
        try:
            payload = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                payload["params"] = params
            self._post(payload)
        except Exception:
            pass

    def list_tools(self):
        return (self.send("tools/list") or {}).get("tools") or []

    def call_tool(self, name, arguments):
        return self.send("tools/call", {"name": name, "arguments": arguments or {}})

    def close(self):
        pass


def _connect(spec):
    if spec.get("url"):
        return HttpServer(spec)
    return StdioServer(spec)


def status():
    rows = []
    for name, server in _servers.items():
        rows.append({"name": name, "tools": _tool_names.get(name, []), "alive": True})
    return {"connected": rows, "config": str(CONFIG)}


def connect_all(registry_mod=None):
    """Connect every server in mcp.json and register its tools in the registry."""
    from firebull import registry as default_registry

    registry_mod = registry_mod or default_registry
    results = []
    for spec in _load_config():
        name = str(spec["name"]).strip()
        if name in _servers:
            results.append({"server": name, "ok": True, "note": "already connected"})
            continue
        try:
            server = _connect(spec)
            tools = server.list_tools()
            _servers[name] = server
            names = []
            for tool in tools:
                tool_name = f"mcp__{name}__{tool.get('name')}"
                names.append(tool.get("name"))
                _register(registry_mod, tool_name, server, name, tool)
            _tool_names[name] = names
            results.append({"server": name, "ok": True, "tools": names})
        except Exception as error:
            results.append({"server": name, "ok": False, "error": str(error)[:300]})
    return results


def _register(registry_mod, tool_name, server, server_name, tool_spec):
    description = (tool_spec.get("description") or f"MCP tool {tool_spec.get('name')} on {server_name}")[:1000]
    parameters = tool_spec.get("inputSchema") or {"type": "object", "properties": {}}

    def call(args, _server=server, _name=tool_spec.get("name")):
        result = _server.call_tool(_name, args)
        content = result.get("content") or []
        parts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(item.get("text") or "")
            elif isinstance(item, dict) and item.get("type") == "image":
                parts.append("[image]")
            else:
                parts.append(json.dumps(item, ensure_ascii=False)[:2000])
        out = {"ok": not result.get("isError", False), "text": "\n".join(parts)[:20000]}
        if result.get("structuredContent"):
            out["data"] = result["structuredContent"]
        return out

    registry_mod.TOOLS[tool_name] = {
        "name": tool_name,
        "description": description + " (MCP)",
        "parameters": parameters,
        "exclusive": False,
        "func": call,
        "module": f"mcp:{server_name}",
    }


def add(spec):
    """Add one server to mcp.json and connect it now."""
    rows = _load_config()
    rows = [row for row in rows if row.get("name") != spec.get("name")]
    rows.append(spec)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(rows, indent=1))
    return connect_all()


def remove(name):
    """Forget one server and drop its tools."""
    from firebull import registry

    rows = [row for row in _load_config() if row.get("name") != name]
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(rows, indent=1))
    server = _servers.pop(name, None)
    if server:
        server.close()
    for tool in [t for t, spec in registry.TOOLS.items() if str(spec.get("module", "")) == f"mcp:{name}"]:
        registry.TOOLS.pop(tool, None)
    _tool_names.pop(name, None)
    return {"ok": True, "removed": name}


def find_installed():
    """Find the runners an MCP server can use on this machine."""
    found = []
    for binary in ("npx", "uvx", "docker"):
        path = shutil.which(binary)
        if path:
            found.append({"runner": binary, "path": path})
    return found


REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"


def search_registry(query, limit=10):
    """Find MCP servers in the official registry. Returns ready-to-add specs."""
    import urllib.parse
    import urllib.request

    url = f"{REGISTRY}?search={urllib.parse.quote(str(query))}&limit={max(1, min(int(limit or 10), 25))}"
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8", "replace"))
    except Exception as error:
        return {"ok": False, "error": str(error)[:200]}
    rows = []
    seen = set()
    for entry in data.get("servers") or []:
        server = entry.get("server") or entry
        key = server.get("name") or ""
        if key in seen:
            continue
        seen.add(key)
        row = {
            "name": server.get("name") or "",
            "description": (server.get("description") or "")[:300],
            "version": server.get("version") or "",
            "repository": (server.get("repository") or {}).get("url") or "",
            "spec": _spec_from_registry(server),
        }
        if row["spec"]:
            rows.append(row)
    return {"ok": True, "found": len(rows), "servers": rows}


def _spec_from_registry(server):
    """Turn a registry entry into an mcp.json spec we can run, or None."""
    for package in server.get("packages") or []:
        kind = (package.get("registryType") or package.get("registry_type") or "").lower()
        ident = package.get("identifier") or ""
        if not ident:
            continue
        transport = package.get("transport") or {}
        if (transport.get("type") or "stdio") != "stdio":
            continue
        args = [arg.get("value") for arg in (package.get("runtimeArguments") or []) if isinstance(arg, dict) and arg.get("value")]
        env = {}
        for item in package.get("environmentVariables") or []:
            if isinstance(item, dict) and item.get("name") and not item.get("isRequired"):
                env[item["name"]] = "{{env:" + item["name"] + "}}"
        spec = {}
        if kind == "npm":
            spec = {"command": "npx", "args": (args if "-y" in args else args + ["-y"]) + [ident]}
        elif kind == "pypi":
            spec = {"command": "uvx", "args": args + [ident]}
        elif kind == "oci":
            continue
        else:
            continue
        if env:
            spec["env"] = env
        spec["source"] = server.get("name") or ""
        return spec
    # Nothing to run locally: a hosted (streamable HTTP) server works just as well.
    for remote in server.get("remotes") or []:
        url = remote.get("url")
        kind = (remote.get("type") or "").lower()
        if url and ("http" in kind or kind in ("sse", "streamable-http", "streamable_http")):
            spec = {"url": url, "source": server.get("name") or ""}
            headers = remote.get("headers") or {}
            if headers:
                spec["headers"] = headers
            return spec
    return None


def install_from_registry(query, name=None):
    """Find a server in the official registry by name and connect it."""
    found = search_registry(query, limit=25)
    if not found.get("ok"):
        return found
    wanted = (name or query).strip().lower()
    for row in found.get("servers") or []:
        if row["name"].lower().endswith(wanted) or wanted in row["name"].lower():
            spec = dict(row["spec"])
            spec["name"] = wanted.replace("/", "-").replace(" ", "-")
            result = add(spec)
            return {"ok": True, "added": spec, "results": result}
    return {
        "ok": False,
        "error": f"No runnable server matched '{query}'.",
        "options": [row["name"] for row in (found.get("servers") or [])[:8]],
    }
