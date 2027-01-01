"""Source tool: package the agent's own code without .env and send it to the owner."""
import time
import zipfile

from firebull import notify
from firebull.paths import ROOT, WS, is_secret_name
from firebull.registry import register

SKIP_DIRS = {".venv", "workspace", ".agentgit", ".sandbox", ".browser-libs", "__pycache__", ".git", "node_modules"}
SKIP_FILES = {".env", "vault.key", "vault.json", "browser_state.json", "logins.local.json"}


def make_zip():
    """Write a zip of the project code to workspace/source/ and return its path and file count."""
    out_dir = WS / "source"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"firebull-agent-{time.strftime('%Y%m%d_%H%M%S')}.zip"
    count = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(ROOT.rglob("*")):
            if path.is_symlink() or not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if any(part in SKIP_DIRS for part in rel.parts):
                continue
            if path.name in SKIP_FILES or path.suffix in (".zip", ".pyc"):
                continue
            if is_secret_name(path.name):
                continue
            try:
                path.resolve().relative_to(ROOT.resolve())
            except ValueError:
                continue
            archive.write(path, str(rel))
            count += 1
    return target, count


@register(
    "send_source",
    "Package your own source code (agent/, scripts/, tests/, docs) as a zip without the .env file and send it "
    "to the owner chat as a document. Use it when the owner asks for your code. The .env file with keys is never included.",
    {
        "type": "object",
        "properties": {
            "send": {"type": "boolean", "description": "Send the zip to the owner chat. Default true."},
            "caption": {"type": "string", "description": "Optional caption for the document."},
        },
    },
)
def send_source(args):
    target, count = make_zip()
    sent = False
    if args.get("send", True) is not False:
        sent = notify.document(
            str(target),
            args.get("caption") or "Firebull agent ka pura code, bina .env file ke.",
        )
    return {
        "ok": True,
        "zip": str(target),
        "files": count,
        "bytes": target.stat().st_size,
        "sent": sent,
        "env_included": False,
        "note": "The .env file is not inside the zip.",
    }
