"""Absorb tool: take useful code from other repos or zips into a separate branch."""
from firebull import absorb
from firebull.registry import register


@register(
    "absorb",
    "Take features from another project without touching your live code. action 'git' clones a repo into your workspace on a new branch absorb/<name>; "
    "'zip' unpacks a zip the same way; 'list' shows absorbed repos; 'files' lists files in one; 'read' reads a file; 'search' finds a word inside one; "
    "'history' shows what you absorbed; 'copy' copies one file from an absorbed repo into your code (you then test and commit it yourself).",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["git", "zip", "list", "files", "read", "search", "history", "copy", "diff", "survey", "suggest"]},
            "url": {"type": "string", "description": "For git: repository URL."},
            "name": {"type": "string", "description": "Short name for the repo (or the absorbed repo to inspect)."},
            "branch": {"type": "string", "description": "For git: branch to check out. Default the default branch."},
            "path": {"type": "string", "description": "For zip: path to the zip. For read: file path."},
            "query": {"type": "string", "description": "For search: the word to look for."},
            "sub": {"type": "string", "description": "For files: sub-folder."},
            "target": {"type": "string", "description": "For copy: destination path inside the agent, e.g. firebull/tools/newtool.py."},
        },
        "required": ["action"],
    },
)
def absorb_tool(args):
    action = args.get("action")
    if action == "git":
        if not args.get("url"):
            return {"ok": False, "error": "Give a url."}
        return absorb.from_git(args["url"], name=args.get("name"), branch=args.get("branch"))
    if action == "zip":
        return absorb.from_zip(args.get("path") or "", name=args.get("name"))
    if action == "list":
        return {"ok": True, "absorbed": absorb.history()}
    if action == "files":
        return absorb.list_files(args.get("name") or "", args.get("sub") or "")
    if action == "read":
        return absorb.read(args.get("name") or "", args.get("path") or "")
    if action == "search":
        return absorb.search(args.get("name") or "", args.get("query") or "")
    if action == "history":
        return {"ok": True, "history": absorb.history()}
    if action == "diff":
        return absorb.diff(args.get("name") or "")
    if action == "survey":
        return absorb.survey(args.get("name") or "")
    if action == "suggest":
        return absorb.suggest(args.get("name") or "")
    if action == "copy":
        return absorb.apply_to_agent(args.get("name") or "", args.get("path") or "", args.get("target") or "")
    return {"ok": False, "error": f"Unknown action {action}."}
