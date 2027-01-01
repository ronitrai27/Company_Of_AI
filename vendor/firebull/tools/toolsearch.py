"""Tool search: find the right tool when the registry grows big, and load it for the model."""
import re

from firebull import registry
from firebull.registry import register

# Plain words the owner/model uses map to words a tool's text may use instead.
SYNONYMS = {
    "email": ["mail", "gmail", "smtp", "imap", "inbox", "send"],
    "mail": ["email", "gmail", "inbox"],
    "photo": ["image", "picture", "screenshot"],
    "picture": ["image", "photo", "screenshot"],
    "image": ["picture", "photo", "screenshot"],
    "video": ["watch", "record", "transcribe", "mp4"],
    "browse": ["browser", "open", "url", "page"],
    "web": ["browser", "url", "page", "search"],
    "download": ["fetch", "file", "save"],
    "remember": ["memory", "note", "recall"],
    "schedule": ["automate", "cron", "jobs"],
    "calendar": ["event", "integrations", "google"],
    "github": ["repo", "connector", "git"],
    "code": ["self_edit", "shell", "python", "script"],
    "login": ["password", "vault", "sign in"],
}


def _words(query):
    base = [w for w in re.findall(r"[a-z0-9_]+", (query or "").lower()) if len(w) > 1]
    extra = []
    for word in base:
        for syn in SYNONYMS.get(word, []):
            extra.extend(re.findall(r"[a-z0-9_]+", syn))
        extra.extend(w for w in SYNONYMS if word in SYNONYMS[w] and score_word(word, w))
    seen = []
    for word in base + extra:
        if word not in seen:
            seen.append(word)
    return seen


def score_word(word, text):
    return word in text


def _score(name, description, words):
    """A tool that matches more of the query words ranks above one that matches just one."""
    low_name = name.lower()
    low_desc = (name + " " + (description or "")).lower()
    score = 0
    matched = 0
    for word in words:
        if word == low_name:
            score += 10
            matched += 1
        elif word in low_name:
            score += 5
            matched += 1
        elif word in low_desc:
            score += 3
            matched += 1
    return score + matched * 3


def search(query, limit=10):
    """Rank loaded tools by name and description words."""
    words = _words(query)
    rows = registry.TOOLS
    if not words:
        return [{"name": name, "description": tool["description"]} for name, tool in list(rows.items())[:limit]]
    scored = []
    for name, tool in rows.items():
        if name == "tool_search":
            continue
        score = _score(name, tool.get("description", ""), words)
        if score:
            scored.append((score, name, tool))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [
        {"name": name, "description": tool["description"], "score": score}
        for score, name, tool in scored[:limit]
    ]


@register(
    "tool_search",
    "Find and load the right tool: give a few words (e.g. 'send email', 'screenshot', 'pdf') and it lists matching tools and loads the best ones into your tool list. Use it when you do not see a tool you need, or when the tool list looks short.",
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What you want to do, in plain words."},
            "limit": {"type": "integer", "description": "How many matches. Default 8."},
        },
        "required": ["query"],
    },
)
def tool_search(args):
    limit = max(1, min(int(args.get("limit", 8)), 30))
    query = args.get("query", "")
    found = search(query, limit)
    if not found:
        return {"ok": True, "query": query, "matches": [], "note": "No tool matched. Try one word, e.g. 'mail' or 'file'."}
    # Load the best matches for the model from the next step (when the registry is big).
    loaded = registry.activate([row["name"] for row in found[:5]])
    answer = {"ok": True, "query": query, "matches": found[:limit], "count": len(found)}
    if loaded:
        answer["loaded"] = loaded
        answer["note"] = "These tools are now in your tool list; call them directly."
    return answer