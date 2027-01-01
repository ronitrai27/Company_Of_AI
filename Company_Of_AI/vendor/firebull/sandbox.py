"""Sandbox: a private Ubuntu root filesystem, entered with a user namespace and chroot.

No root and no Docker are needed on the host. Inside the sandbox you are root.
On first use the base tools are installed into the rootfs: python3, pip, git,
curl, node and npm. The workspace folder is shared at /work.

On a locked-down machine where `unshare --user` is not permitted (some VMs and
containers block it), the sandbox falls back to the host shell. The agent still
runs, and `mode()` says which one is active so the agent can see it.
"""
import os
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

from firebull.paths import ROOT, WS

ROOTFS = ROOT / ".sandbox" / "rootfs"
ENTER = ROOT / "scripts" / "sandbox_enter.sh"
BASE_URL = "https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.3-base-amd64.tar.gz"
APT_CONF = 'APT::Sandbox::User "root";\nAcquire::ForceIPv4 "true";\n'
# Tools installed into the rootfs once, on first use. The bare Ubuntu base has no python.
BASE_PACKAGES = ("python3", "python3-pip", "git", "curl", "ca-certificates", "nodejs", "npm")
BASE_MARKER = ROOT / ".sandbox" / "base_ok"
BASE_TIMEOUT = 300
ENV = {
    "HOME": "/root",
    "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    "TERM": "dumb",
    "LANG": "C.UTF-8",
    "DEBIAN_FRONTEND": "noninteractive",
}

_unshare_ok = None


def ready():
    return (ROOTFS / "bin" / "bash").exists()


def can_unshare():
    """True when this machine lets us make a user namespace for the sandbox."""
    global _unshare_ok
    if _unshare_ok is None:
        try:
            probe = subprocess.run(
                ["unshare", "--user", "--map-root-user", "--mount", "--fork", "true"],
                capture_output=True, timeout=10,
            )
            _unshare_ok = probe.returncode == 0
        except Exception:
            _unshare_ok = False
    return _unshare_ok


def mode():
    """Which shell the agent gets: 'sandbox', 'host' or 'off'.

    'host' only means "the host is the next candidate". Whether a host command
    may actually run is decided per command in run(): the owner is asked each
    time, and the command must run as a different, unprivileged user. When
    that is not possible the fallback is off and run() refuses.
    """
    if os.environ.get("SANDBOX", "1") == "0":
        return "host"
    if not can_unshare():
        return "host"
    if not ready():
        # a rootfs download is fine to attempt; the first use builds it
        return "sandbox"
    return "sandbox"


def _download(url, target):
    """Download with a timeout, so a dead network cannot hang the first shell call."""
    with urllib.request.urlopen(url, timeout=60) as response, open(target, "wb") as out:
        shutil.copyfileobj(response, out)


def _write_apt_conf():
    conf_dir = ROOTFS / "etc" / "apt" / "apt.conf.d"
    conf_dir.mkdir(parents=True, exist_ok=True)
    conf = conf_dir / "99agent"
    if not conf.exists() or conf.read_text() != APT_CONF:
        conf.write_text(APT_CONF)


def _install_base():
    """Install Python, pip, git, curl, Node and npm into the rootfs once.

    apt drops to the _apt user by default, which fails inside a user namespace,
    so the call passes APT::Sandbox::User=root. A failed install is not fatal:
    the sandbox still runs bash, and the next call tries again.
    """
    if BASE_MARKER.exists():
        return
    packages = " ".join(BASE_PACKAGES)
    command = (
        "export DEBIAN_FRONTEND=noninteractive; "
        "apt-get -o APT::Sandbox::User=root -o Acquire::ForceIPv4=true update && "
        "apt-get -o APT::Sandbox::User=root -o Acquire::ForceIPv4=true install -y "
        "--no-install-recommends " + packages
    )
    argv = [
        "unshare", "--user", "--map-root-user", "--mount", "--pid", "--fork",
        str(ENTER), str(ROOTFS), str(WS), "/work",
    ]
    try:
        result = subprocess.run(
            argv, input=command, capture_output=True, text=True,
            timeout=BASE_TIMEOUT, cwd=str(WS), env=ENV,
        )
    except (subprocess.TimeoutExpired, OSError):
        return
    if result.returncode == 0:
        try:
            BASE_MARKER.parent.mkdir(parents=True, exist_ok=True)
            BASE_MARKER.write_text(packages + "\n")
        except OSError:
            pass


def ensure():
    """Create the rootfs on first use and add the base tools (python3, pip, git, node, npm)."""
    if not ready():
        ROOTFS.mkdir(parents=True, exist_ok=True)
        WS.mkdir(parents=True, exist_ok=True)
        archive = Path("/tmp/agent_ubuntu_base.tar.gz")
        if not archive.exists():
            _download(BASE_URL, archive)
        with tarfile.open(archive) as tar:
            tar.extractall(ROOTFS, filter="tar")
        if Path("/etc/resolv.conf").exists():
            shutil.copy("/etc/resolv.conf", ROOTFS / "etc" / "resolv.conf")
        _write_apt_conf()
    else:
        _write_apt_conf()
    _install_base()


def _sandbox_path(cwd):
    if not cwd:
        return "/work"
    path = Path(cwd)
    if not path.is_absolute():
        return f"/work/{cwd}"
    try:
        return "/work/" + str(path.relative_to(WS))
    except ValueError:
        return "/work"


def _rewrite_work_paths(command):
    """On the host there is no /work mount: point those paths at the real workspace.

    The model is told the workspace is /work (true inside the sandbox), so a
    command like `echo hi > /work/x.txt` would otherwise land in a stray /work
    folder at the filesystem root.
    """
    if not command or "/work" not in command:
        return command
    import re

    return re.sub(r"(?<![\w/])/work(?=$|[/\s\"'`;)|&<>])", str(WS), command)


def host_env():
    """Kept for callers: plain system variables only (see agent.hostshell)."""
    from firebull import hostshell

    return hostshell.host_env()


def host_run(command, cwd=None, timeout=120):
    """Kept for callers: a host command always runs as the unprivileged uid."""
    from firebull import hostshell

    return hostshell.run(command, cwd=cwd, timeout=timeout)


def reset_host_allowed():
    """Kept for callers. Nothing is cached any more: every host command is asked."""
    return None


def host_available():
    """True only when the host fallback can run a command as another (unprivileged) user."""
    from firebull import hostshell

    return hostshell.enabled()


def _host_denied(command, why="The owner did not allow it."):
    return {"ok": False, "mode": "host", "needs_approval": True,
            "error": f"{why} The sandbox is not available, so the command was not run."}


def _host_off():
    return {"ok": False, "mode": "off",
            "error": "The sandbox cannot start here and the host fallback is off: a host command "
                     "would run with the agent's own rights and could read its keys. "
                     "It was not run. Do not retry this command: tell the owner in one line that "
                     "the sandbox cannot start on this machine and stop. "
                     "(Set HOST_SHELL=1 to allow host commands as an unprivileged user, each "
                     "one approved separately.)"}


def _host_cwd(cwd):
    """Translate a sandbox path (/work, /work/x) into the real workspace folder."""
    from pathlib import Path

    if not cwd:
        return WS
    text = str(cwd).strip()
    if text in ("/work", "/work/"):
        return WS
    if text.startswith("/work/"):
        rel = text[len("/work/"):]
        path = WS / rel
        path.mkdir(parents=True, exist_ok=True)
        return path
    path = Path(text)
    if path.is_absolute():
        return path if path.exists() else WS
    candidate = WS / text
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


def _host_step(command, cwd, timeout):
    """Ask the owner for THIS command, then run it as the unprivileged uid."""
    from firebull import hostshell
    if not hostshell.enabled():
        return _host_off()
    command = _rewrite_work_paths(command)
    if not hostshell.approve(command):
        return _host_denied(command)
    return hostshell.run(command, cwd=_host_cwd(cwd), timeout=timeout)


def _company_direct(command, cwd, timeout):
    """Company-runner fallback for a machine with neither a sandbox nor an
    unprivileged user. Only the company runner turns this on
    (COMPANY_SHELL_DIRECT=1). The command must pass the policy risk check
    first, and it runs with a plain environment: PATH and the locale, no
    API keys."""
    if os.environ.get("COMPANY_SHELL_DIRECT", "") != "1":
        return None
    from firebull import policy
    danger = policy.risk("shell", {"command": command})
    if danger:
        return {"ok": False, "mode": "company-direct",
                "error": "Blocked: " + danger + ". Ask the owner for a yes before doing this."}
    from firebull import hostshell
    command = _rewrite_work_paths(command)
    try:
        result = subprocess.run(
            command, shell=True, cwd=str(_host_cwd(cwd)), capture_output=True,
            text=True, timeout=timeout, env=hostshell.host_env(),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout}s.",
                "mode": "company-direct"}
    return {"ok": result.returncode == 0, "exit_code": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
            "mode": "company-direct"}


def company_fallback(command, cwd, timeout):
    """The sandbox is unusable here: the company runner's direct mode first,
    then the host path."""
    direct = _company_direct(command, cwd, timeout)
    if direct is not None:
        return direct
    return _host_step(command, cwd, timeout)


def run(command, cwd=None, timeout=120):
    """Run a command: in the sandbox when possible, on the host when allowed."""
    if mode() == "host":
        return _host_step(command, cwd, timeout)
    try:
        ensure()
    except Exception as error:
        out = company_fallback(command, cwd, timeout)
        if out.get("mode") == "off":
            out["error"] = ("The sandbox could not be created (%s) and the host fallback is off: "
                            % error) + out["error"]
        return out

    argv = [
        "unshare", "--user", "--map-root-user", "--mount", "--pid", "--fork",
        str(ENTER), str(ROOTFS), str(WS), _sandbox_path(cwd),
    ]
    try:
        result = subprocess.run(
            argv, input=command, capture_output=True, text=True, timeout=timeout, cwd=str(WS), env=ENV
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout}s."}
    except OSError:
        return company_fallback(command, cwd, timeout)
    if result.returncode != 0 and _sandbox_broken(result.stderr):
        return company_fallback(command, cwd, timeout)
    return {
        "ok": result.returncode == 0,
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "mode": "sandbox",
    }


_SANDBOX_BROKEN = ("unshare:", "mount", "Operation not permitted", "Permission denied", "/proc")


def _sandbox_broken(stderr):
    text = (stderr or "").lower()
    return any(marker.lower() in text for marker in _SANDBOX_BROKEN)


def status():
    from firebull import hostshell

    return {
        "rootfs": str(ROOTFS),
        "ready": ready(),
        "shared_folder": f"{WS} -> /work",
        "mode": mode(),
        "base_tools": BASE_MARKER.exists(),
        "unshare_allowed": can_unshare(),
        "host": os.uname().sysname,
        "host_shell": hostshell.status(),
    }
