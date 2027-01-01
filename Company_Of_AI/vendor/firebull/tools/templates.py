"""Ready-made task templates (ready agents): pick one, fill the blank, run it as a job."""
from firebull import jobs
from firebull.registry import register

TEMPLATES = {
    "research": "Research '{input}' on at least 3 sites. Give a short summary with the links. Say what you could not verify.",
    "price": "Compare the price of '{input}' on 3 shopping sites. Make a small table. Do not buy anything.",
    "news": "Collect today's top 5 news about '{input}' with links, in Hinglish.",
    "video": "Watch this video completely and summarize it in Hinglish: {input}",
    "site_check": "Open {input}, take a screenshot and report anything that looks broken.",
    "code_review": "Clone or read {input} and list the real bugs with file and line. Change nothing.",
}


@register("template", "Ready-made agents. action 'list' shows them; 'run' starts one as a background job with 'name' and 'input'.",
          {"type": "object", "properties": {"action": {"type": "string", "enum": ["list", "run"]},
           "name": {"type": "string"}, "input": {"type": "string"}}, "required": ["action"]})
def template(args):
    if args.get("action") != "run":
        return {"ok": True, "templates": TEMPLATES}
    text, value = TEMPLATES.get(args.get("name")), str(args.get("input") or "").strip()
    if not text or not value:
        return {"ok": False, "error": "Give a known template name and an input."}
    meta = jobs.start(text.replace("{input}", value))
    return {"ok": True, "job_id": meta["id"]}
