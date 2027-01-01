"""Third-party connector-platform adapter: plug in YOUR OWN platform.

Composio is one connector platform; the marketplace must not be locked to it.
Any platform that speaks this small contract can be added and becomes the
first auth option for the apps it supports — with its own name in the UI.

Contract (all JSON over HTTPS):
    GET  {base}/toolkits                      -> {"toolkits":[{"slug","name","auth"}]}
    POST {base}/connect   {"slug","account"}  -> {"redirect_url": "..."} (or {"status":"active"})
    GET  {base}/accounts?slug=                -> {"accounts":[{"id","status","email"}]}
    POST {base}/execute   {"slug","tool","arguments","account"} -> {"ok":bool,"data":...}

Configure in .env:
    CONNECTOR_PLATFORM_NAME=YourPlatform
    CONNECTOR_PLATFORM_URL=https://api.yourplatform.dev/v1
    CONNECTOR_PLATFORM_KEY=...

Or point at an MCP server (streamable HTTP) instead:
    CONNECTOR_PLATFORM_MCP_URL=https://yourplatform/mcp
    CONNECTOR_PLATFORM_MCP_KEY=...
"""
import json
import os
import urllib.error
import urllib.request

from firebull.paths import WS

CONFIG = WS / "platforms.json"


def _env(name, default=""):
    return os.environ.get(name, "").strip() or default


def name():
    return _env("CONNECTOR_PLATFORM_NAME", "Custom Connector Platform")


def _http(url, method="GET", body=None, key="", timeout=30):
    headers = {"Accept": "application/json"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(url, method=method, headers=headers,
                                 data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read().decode("utf-8", "replace")
            try:
                return {"ok": True, "status": res.status, "data": json.loads(raw)}
            except ValueError:
                return {"ok": True, "status": res.status, "data": {"raw": raw[:2000]}}
    except urllib.error.HTTPError as err:
        raw = err.read(600).decode("utf-8", "replace")
        return {"ok": False, "status": err.code, "error": raw[:400]}
    except Exception as error:
        return {"ok": False, "status": 0, "error": str(error)[:300]}


def configured():
    """Is a connector platform set up (HTTP base or MCP url)?"""
    return bool(_env("CONNECTOR_PLATFORM_URL") or _env("CONNECTOR_PLATFORM_MCP_URL"))


def status():
    out = {"name": name(), "configured": configured(),
           "url": _env("CONNECTOR_PLATFORM_URL"), "mcp_url": _env("CONNECTOR_PLATFORM_MCP_URL"),
           "has_key": bool(_env("CONNECTOR_PLATFORM_KEY") or _env("CONNECTOR_PLATFORM_MCP_KEY"))}
    if out["configured"]:
        r = toolkits()
        out["reachable"] = r.get("ok", False)
        out["toolkits"] = len(r.get("toolkits") or [])
        if not r.get("ok"):
            out["error"] = r.get("error")
    return out


def _mcp_server():
    from firebull import mcp

    return mcp.HttpServer({"url": _env("CONNECTOR_PLATFORM_MCP_URL"),
                           "headers": {"Authorization": f"Bearer {_env('CONNECTOR_PLATFORM_MCP_KEY')}"}})


def _call(tool, args=None):
    """One MCP call when the platform is exposed as MCP."""
    try:
        res = _mcp_server().call_tool(tool, args or {})
    except Exception as error:
        return {"ok": False, "error": str(error)[:300]}
    text = "\n".join(i.get("text", "") for i in (res.get("content") or []) if i.get("type") == "text")
    try:
        return {"ok": not res.get("isError"), "data": json.loads(text)}
    except ValueError:
        return {"ok": not res.get("isError"), "data": {"raw": text[:2000]}}


def toolkits():
    """Apps this platform can connect. Both HTTP and MCP shapes are accepted."""
    if _env("CONNECTOR_PLATFORM_MCP_URL"):
        out = _call("list_toolkits")
        rows = (out.get("data") or {}).get("toolkits") if isinstance(out.get("data"), dict) else out.get("data")
        return {"ok": out.get("ok", False), "toolkits": _normalise(rows), "error": out.get("error")}
    if not _env("CONNECTOR_PLATFORM_URL"):
        return {"ok": False, "toolkits": [], "error": "No connector platform configured."}
    r = _http(_env("CONNECTOR_PLATFORM_URL").rstrip("/") + "/toolkits", key=_env("CONNECTOR_PLATFORM_KEY"))
    rows = (r.get("data") or {}).get("toolkits") if isinstance(r.get("data"), dict) else None
    return {"ok": r.get("ok", False), "toolkits": _normalise(rows), "error": r.get("error")}


def _normalise(rows):
    out = []
    for row in rows or []:
        if isinstance(row, str):
            out.append({"slug": row, "name": row, "auth": ["platform"]})
        elif isinstance(row, dict):
            out.append({"slug": row.get("slug") or row.get("name", ""),
                        "name": row.get("name") or row.get("slug", ""),
                        "auth": row.get("auth") or ["platform"],
                        "raw": row})
    return [r for r in out if r["slug"]]


def slug_map():
    """Our marketplace slug -> this platform's toolkit slug (by name match)."""
    rows = toolkits().get("toolkits") or []
    by_name = {}
    for row in rows:
        by_name[(row.get("name") or row["slug"]).lower().replace(" ", "").replace("_", "")] = row["slug"]
        by_name[row["slug"].lower()] = row["slug"]
    from firebull import integrations as I

    out = {}
    for row in I.CATALOG:
        key = row["name"].lower().replace(" ", "").replace("_", "")
        if key in by_name:
            out[row["slug"]] = by_name[key]
    return out


def start(slug, account=""):
    """Start the platform's connect flow and return its link."""
    toolkit = slug_map().get(slug)
    if not toolkit:
        return {"ok": False, "error": f"{name()} has no toolkit for {slug}."}
    if _env("CONNECTOR_PLATFORM_MCP_URL"):
        out = _call("start_connection", {"slug": toolkit, "account": account})
        data = out.get("data") or {}
        return {"ok": out.get("ok", False), "provider": "platform", "toolkit": toolkit,
                "redirect_url": data.get("redirect_url"), "status": data.get("status"),
                "error": out.get("error")}
    r = _http(_env("CONNECTOR_PLATFORM_URL").rstrip("/") + "/connect", "POST",
              {"slug": toolkit, "account": account}, _env("CONNECTOR_PLATFORM_KEY"))
    data = r.get("data") or {}
    return {"ok": r.get("ok", False), "provider": "platform", "toolkit": toolkit,
            "redirect_url": data.get("redirect_url"), "status": data.get("status"),
            "error": r.get("error")}


def accounts(slug=None):
    toolkit = slug_map().get(slug) if slug else None
    if slug and not toolkit:
        return {"ok": True, "accounts": []}
    if _env("CONNECTOR_PLATFORM_MCP_URL"):
        out = _call("list_accounts", {"slug": toolkit or ""})
        rows = (out.get("data") or {}).get("accounts") or []
        return {"ok": out.get("ok", False), "accounts": rows, "error": out.get("error")}
    url = _env("CONNECTOR_PLATFORM_URL").rstrip("/") + "/accounts" + (f"?slug={toolkit}" if toolkit else "")
    r = _http(url, key=_env("CONNECTOR_PLATFORM_KEY"))
    rows = (r.get("data") or {}).get("accounts") if isinstance(r.get("data"), dict) else []
    return {"ok": r.get("ok", False), "accounts": rows or [], "error": r.get("error")}


def execute(slug, tool, arguments=None, account=""):
    toolkit = slug_map().get(slug)
    if not toolkit:
        return {"ok": False, "error": f"{name()} has no toolkit for {slug}."}
    if _env("CONNECTOR_PLATFORM_MCP_URL"):
        out = _call("execute_tool", {"slug": toolkit, "tool": tool, "arguments": arguments or {},
                                     "account": account})
        return {"ok": out.get("ok", False), "data": out.get("data"), "error": out.get("error")}
    r = _http(_env("CONNECTOR_PLATFORM_URL").rstrip("/") + "/execute", "POST",
              {"slug": toolkit, "tool": tool, "arguments": arguments or {}, "account": account},
              _env("CONNECTOR_PLATFORM_KEY"))
    return {"ok": r.get("ok", False), "data": r.get("data"), "error": r.get("error")}
