"""Model tool: the agent sees and picks its own models on any OpenAI-compatible API."""
from firebull import models
from firebull.llm import LLM, LLMError
from firebull.registry import register


def _providers():
    try:
        return LLM().providers
    except LLMError:
        return []


@register(
    "models",
    "Your own model choice. Actions: active (current picks), list (models the API offers), pick (probe the best models of each API and remember one), use (remember a given model), test (one small call).",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["active", "list", "pick", "use", "test"]},
            "model": {"type": "string", "description": "Model name for action 'use'."},
            "base_url": {"type": "string", "description": "API for action 'use'. Optional."},
            "limit": {"type": "integer", "description": "How many names to list. Default 15."},
        },
        "required": ["action"],
    },
)
def models_tool(args):
    action = args.get("action")
    providers = _providers()
    if not providers:
        return {"ok": False, "error": "No API key set. Add LLM_API_KEY or LLM_PROVIDERS to .env."}

    if action == "active":
        try:
            current = LLM().model
        except LLMError:
            current = ""
        return {
            "ok": True,
            "current": current,
            "providers": [
                {
                    "name": provider["name"],
                    "base_url": provider["base_url"],
                    "model": provider["model"] or models.picked(provider["base_url"]) or "auto",
                }
                for provider in providers
            ],
        }

    if action == "list":
        limit = int(args.get("limit") or 15)
        rows = []
        for provider in providers:
            names = models.list_models(provider["base_url"], provider["api_key"])
            rows.append(
                {
                    "base_url": provider["base_url"],
                    "count": len(names),
                    "best_first": models.rank(names)[:limit],
                }
            )
        return {"ok": True, "providers": rows}

    if action == "pick":
        results = []
        for provider in providers:
            chosen = models.pick(provider["base_url"], provider["api_key"])
            results.append({"base_url": provider["base_url"], "picked": chosen or "none answered"})
        return {"ok": any(row["picked"] != "none answered" for row in results), "results": results}

    if action == "use":
        name = (args.get("model") or "").strip()
        if not name:
            return {"ok": False, "error": "Give a model name."}
        base_url = (args.get("base_url") or providers[0]["base_url"]).rstrip("/")
        models.remember(base_url, name)
        return {"ok": True, "base_url": base_url, "model": name, "note": "Used from now on, if this API answers."}

    if action == "test":
        try:
            answer = LLM().chat([{"role": "user", "content": "Say ok in one word."}])
        except LLMError as error:
            return {"ok": False, "error": str(error)}
        return {"ok": True, "model": LLM().model, "answer": (answer.get("content") or "")[:200]}

    return {"ok": False, "error": f"Unknown action: {action}"}
