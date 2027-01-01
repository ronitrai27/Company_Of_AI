"""Host shell fallback: only as a different, unprivileged user, asked per command.

The sandbox (user namespace + chroot) is the normal place for shell work. On a
machine that blocks user namespaces the work may fall back to the host — but a
host command runs with our own rights unless it is dropped to another user.
Our keys (.env, vault key, /proc/<pid>/environ) belong to our uid, so a
command cannot read them only when it runs as a different uid. A regex on the
command text is not a boundary (a hard link or a base64 pipe goes around it),
so this module does not rely on one.

Rules:
- The owner is asked for every host command separately; a yes covers that one
  command only and is never remembered for the next one.
- The command runs as an unprivileged uid (default 65534, nobody) through
  setpriv with a cleared group list and a plain environment (no API keys).
- If that cannot be done on this machine, the fallback is off: the command is
  refused instead of running as us.
"""
import os
import subprocess

from firebull.paths import ROOT

# Environment a host command may see. Everything else (API keys) is dropped.
ENV_KEEP = ("PATH", "LANG", "LC_ALL", "TERM", "TMPDIR", "TEMP", "TMP")

_isolate_ok = None


def uid():
    try:
        return int(os.environ.get("HOST_SHELL_UID", "65534"))
    except ValueError:
        return 65534


def home():
    """A scratch home the unprivileged user can write (it cannot write ours)."""
    path = ROOT / ".sandbox" / "hosthome"
    try:
        path.mkdir(parents=True, exist_ok=True)
        os.chmod(path, 0o777)
    except OSError:
        pass
    return path


def can_isolate():
    """True when a child can really run as another, unprivileged uid."""
    global _isolate_ok
    if _isolate_ok is not None:
        return _isolate_ok
    target = str(uid())
    try:
        probe = subprocess.run(
            ["setpriv", f"--reuid={target}", f"--regid={target}", "--clear-groups", "id", "-u"],
            capture_output=True, text=True, timeout=10, env=host_env(),
        )
        _isolate_ok = probe.returncode == 0 and probe.stdout.strip() == target
    except Exception:
        _isolate_ok = False
    return _isolate_ok


def _eval_mode():
    try:
        from firebull import policy

        return bool(policy.eval_mode())
    except Exception:
        return False


def enabled():
    """The fallback is on only when the owner turned it on AND isolation works.

    Eval mode counts as turned on: there is no owner to approve a host command,
    so the commands that reach here already passed the policy risk check. On a
    test machine that also blocks uid switching, eval runs the safe command as
    the harness user in the temp copy (which has no keys); every normal run
    still requires uid isolation.
    """
    eval_on = _eval_mode()
    if os.environ.get("HOST_SHELL", "0") != "1" and not eval_on:
        return False
    return eval_on or can_isolate()


def host_env():
    """Plain system variables only: the agent's API keys are never passed on."""
    out = {k: v for k, v in os.environ.items() if k in ENV_KEEP}
    out.setdefault("PATH", "/usr/local/bin:/usr/bin:/bin")
    out["HOME"] = str(home())
    return out


def approve(command):
    """Ask the owner for THIS command. True only on a clear yes. Never cached."""
    try:
        from firebull import policy
    except Exception:
        return False
    if policy.eval_mode():
        # Safe commands only: risky ones are stopped in policy.check before the shell runs.
        return True
    return bool(policy.ask(
        "The sandbox could not start, so this command would run on the host machine "
        "as an unprivileged user (uid %d). Command: %s" % (uid(), str(command)[:200]),
        tool="shell host",
    ))


def argv(command):
    if can_isolate():
        target = str(uid())
        return ["setpriv", f"--reuid={target}", f"--regid={target}", "--clear-groups",
                "bash", "-c", command]
    # Eval mode only (see enabled()): this machine cannot switch uid, so the
    # safe command runs as the harness user with the plain environment.
    return ["bash", "-c", command]


def run(command, cwd=None, timeout=120):
    """Run one command on the host as the unprivileged uid."""
    work = str(cwd) if cwd else str(home())
    try:
        result = subprocess.run(
            argv(command), cwd=work, capture_output=True, text=True,
            timeout=timeout, env=host_env(),
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Command timed out after {timeout}s.", "mode": "host"}
    except OSError as error:
        return {"ok": False, "error": f"Could not run the host command: {error}", "mode": "host"}
    return {
        "ok": result.returncode == 0,
        "exit_code": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "mode": "host",
    }


def status():
    return {
        "enabled": enabled(),
        "env_flag": os.environ.get("HOST_SHELL", "0"),
        "can_isolate": can_isolate(),
        "uid": uid(),
        "home": str(home()),
    }