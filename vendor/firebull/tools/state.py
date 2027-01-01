"""State tool: the agent looks at itself and its sandbox."""
import os
import shutil
import subprocess

from firebull import registry, sandbox, snapshots
from firebull.paths import WS
from firebull.registry import register


@register(
    "state",
    "Inspect yourself: your loaded tools, load errors, files, processes, disk space, code snapshots and model config.",
    {"type": "object", "properties": {}},
)
def state(args):
    WS.mkdir(parents=True, exist_ok=True)
    files = []
    for item in sorted(WS.rglob("*")):
        rel = item.relative_to(WS)
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        if len(rel.parts) > 3:
            continue
        files.append(("d " if item.is_dir() else "f ") + str(rel))
        if len(files) >= 60:
            files.append("... [truncated]")
            break

    try:
        processes = subprocess.run(
            ["ps", "-eo", "pid,comm", "--sort=-pid"], capture_output=True, text=True, timeout=5
        ).stdout.splitlines()[:14]
    except Exception:
        processes = []

    disk = shutil.disk_usage("/")
    return {
        "ok": True,
        "model": {
            "base_url": os.environ.get("LLM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
            "model": os.environ.get("LLM_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
            "vision": os.environ.get("LLM_VISION", "1") != "0",
        },
        "tools": [{"name": t["name"], "description": t["description"]} for t in registry.TOOLS.values()],
        "tool_load_errors": dict(registry.LOAD_ERRORS),
        "workspace": str(WS),
        "workspace_files": files,
        "processes": processes,
        "disk_gb": {
            "free": round(disk.free / 1e9, 1),
            "total": round(disk.total / 1e9, 1),
        },
        "sandbox": sandbox.status(),
        "snapshots": snapshots.log(8),
    }
