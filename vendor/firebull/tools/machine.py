"""Machine tool: see and manage the whole Linux machine the agent lives on."""
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from firebull import sandbox
from firebull.paths import ROOT, WS
from firebull.registry import register


def _run(argv, timeout=20):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


@register(
    "machine",
    "The Linux machine you live on. action 'info' shows OS, CPU, memory, disk, user, installed tools and the sandbox mode. "
    "'processes' lists running processes. 'ports' lists listening ports. 'env' shows safe environment values (keys are hidden). "
    "'disk' shows disk use per top folder. 'install' installs a package (apt_list|pip_list|npm_list passed as 'package') with the right manager. "
    "'edit_hosts' not allowed. Use 'shell' to run anything else.",
    {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["info", "processes", "ports", "env", "disk", "install", "kill"]},
            "package": {"type": "string", "description": "For install: package name."},
            "manager": {"type": "string", "enum": ["pip", "apt", "npm"], "description": "For install: which manager. Default pip."},
            "pid": {"type": "integer", "description": "For kill: the process id."},
        },
        "required": ["action"],
    },
)
def machine(args):
    action = args.get("action")
    if action == "info":
        mem = {}
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                key, _, rest = line.partition(":")
                mem[key] = rest.strip()
        except OSError:
            pass
        usage = shutil.disk_usage(os.path.expanduser("~"))
        return {
            "ok": True,
            "hostname": platform.node(),
            "os": _run(["bash", "-lc", "source /etc/os-release 2>/dev/null; echo $PRETTY_NAME"]),
            "kernel": platform.release(),
            "arch": platform.machine(),
            "cpu_count": os.cpu_count(),
            "user": os.environ.get("USER") or os.environ.get("LOGNAME"),
            "home": os.path.expanduser("~"),
            "memory": {"total": mem.get("MemTotal"), "free": mem.get("MemAvailable")},
            "disk_gb": {"free": round(usage.free / 1e9, 1), "total": round(usage.total / 1e9, 1)},
            "tools": {name: bool(shutil.which(name)) for name in ("git", "python3", "node", "npm", "ffmpeg", "curl", "docker", "Xvfb", "apt-get", "pip")},
            "sandbox": sandbox.status(),
            "agent_root": str(ROOT),
            "workspace": str(WS),
            "shared": str(ROOT.parent.parent / "shared"),
        }
    if action == "processes":
        return {"ok": True, "processes": _run(["ps", "-eo", "pid,ppid,user,pcpu,pmem,comm", "--sort=-pcpu"]).splitlines()[:40]}
    if action == "ports":
        out = _run(["bash", "-lc", "ss -ltnp 2>/dev/null || netstat -ltnp 2>/dev/null"])
        return {"ok": True, "listening": out.splitlines()[:40]}
    if action == "env":
        hidden = ("KEY", "TOKEN", "SECRET", "PASSWORD", "PASS", "PROXY")
        safe = {
            key: ("<hidden>" if any(word in key.upper() for word in hidden) else value[:200])
            for key, value in sorted(os.environ.items())
        }
        return {"ok": True, "env": safe}
    if action == "disk":
        out = _run(["bash", "-lc", f"du -sh {os.path.expanduser('~')}/* 2>/dev/null | sort -h | tail -20"])
        return {"ok": True, "folders": out.splitlines()}
    if action == "install":
        package = (args.get("package") or "").strip()
        if not package:
            return {"ok": False, "error": "Give a package name."}
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._+@/-]*$", package) or ".." in package:
            return {"ok": False, "error": "Bad package name. Use only letters, digits, . _ - + @ /."}
        manager = (args.get("manager") or "pip").lower()
        if manager not in ("pip", "apt", "npm"):
            return {"ok": False, "error": "manager must be pip, apt or npm."}
        pip_bin = str(Path(ROOT) / ".venv" / "bin" / "pip")
        if not Path(pip_bin).exists():
            pip_bin = "pip"
        commands = {
            "pip": [pip_bin, "install", "--no-user", package],
            "apt": ["apt-get", "install", "-y", package],
            "npm": ["npm", "install", "-g", package],
        }
        try:
            proc = subprocess.run(commands[manager], capture_output=True, text=True, timeout=600)
            return {"ok": proc.returncode == 0, "manager": manager,
                    "output": (proc.stdout or "")[-2000:], "error": (proc.stderr or "")[-2000:]}
        except Exception as error:
            return {"ok": False, "error": str(error)[:300]}
    if action == "kill":
        try:
            pid = int(args.get("pid") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "pid must be a number."}
        if not pid or pid <= 1:
            return {"ok": False, "error": "Give a real pid (not 1)."}
        if pid == os.getpid() or pid == os.getppid():
            return {"ok": False, "error": "That is the agent itself (or its parent). Not killing it."}
        try:
            os.kill(pid, 15)
            return {"ok": True, "killed": pid}
        except Exception as error:
            return {"ok": False, "error": str(error)[:200]}
    return {"ok": False, "error": f"Unknown action {action}."}
