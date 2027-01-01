"""Memory and skill tools: the agent keeps what it learns."""
from firebull import memory, skilllib, skills
from firebull.registry import register


@register(
    "remember",
    "Save one short fact for later: an owner preference, a password-free detail, a URL, or what worked. It comes back in every future run.",
    {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "One clear sentence."},
            "tag": {"type": "string", "description": "Optional label, e.g. owner, site, trick."},
            "importance": {"type": "integer", "description": "1 (small) to 5 (critical). Default 3."},
        },
        "required": ["text"],
    },
)
def remember(args):
    importance = max(1, min(int(args.get("importance", 3)), 5))
    row = memory.remember(args.get("text", ""), args.get("tag", "note"), importance)
    if row is None:
        return {"ok": False, "error": "Nothing to save."}
    return {"ok": True, "saved": row["text"], "total": len(memory.facts(1000))}


@register(
    "forget",
    "Remove a fact from long-term memory when it is wrong or outdated.",
    {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "Exact fact text, or a piece of it."}},
        "required": ["text"],
    },
)
def forget(args):
    return memory.forget(args.get("text", ""))


@register(
    "recall",
    "Search your long-term memory and past task cards for a word or a phrase.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Word or phrase. Empty gives the newest facts."},
            "limit": {"type": "integer", "description": "Default 10."},
        },
    },
)
def recall(args):
    limit = max(1, min(int(args.get("limit", 10)), 40))
    found = memory.search(args.get("query", ""), limit)
    cards = [card for card in memory.cards(30) if not args.get("query") or args["query"].lower() in card.get("task", "").lower()]
    return {"ok": True, "facts": found, "past_jobs": cards[-limit:]}


@register(
    "skills",
    "Your searchable skill library: short how-to guides. Use action 'search' with words to find a skill, 'load' (or 'read') to get its full steps, 'list' to browse, 'install' to add skills from a public GitHub repo, 'save' to write one yourself.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["search", "load", "read", "list", "save", "install", "count"]},
            "query": {"type": "string", "description": "For search: what you want to do, e.g. 'pdf form fill', 'excel chart'."},
            "name": {"type": "string", "description": "Skill name for load/read."},
            "body": {"type": "string", "description": "For save: markdown steps. First line a one-line description."},
            "repo": {"type": "string", "description": "For install: a public GitHub repo as owner/name."},
            "limit": {"type": "integer", "description": "How many results. Default 8."},
        },
        "required": ["action"],
    },
)
def skills_tool(args):
    action = (args.get("action") or "list").lower()
    limit = max(1, min(int(args.get("limit", 8)), 40))
    if action in ("list", "count"):
        rows = skilllib._rows()
        return {"ok": True, "count": len(rows), "skills": [r["slug"] for r in rows][:60], "index": skilllib.index(30)}
    if action == "search":
        found = skilllib.search(args.get("query", ""), limit)
        return {"ok": True, "query": args.get("query", ""), "results": found, "count": len(found)}
    if action in ("load", "read"):
        got = skilllib.load(args.get("name", ""))
        if got:
            return {"ok": True, "name": got["name"], "description": got["description"], "body": got["body"][:8000]}
        old = skills.read(args.get("name", ""))
        if old:
            return {"ok": True, "name": args.get("name", ""), "body": old[:8000]}
        return {"ok": False, "error": "Skill not found. Search first with action 'search'."}
    if action == "save":
        if not args.get("name") or not args.get("body"):
            return {"ok": False, "error": "Need a name and a body."}
        path = skilllib.save(args["name"], args["body"])
        skills.save(args["name"], args["body"])
        return {"ok": True, "path": str(path), "count": skilllib.count()}
    if action == "install":
        out = skilllib.install_github(args.get("repo", ""), limit=limit if limit > 8 else 200)
        return out
    return {"ok": False, "error": "Unknown action " + action}
