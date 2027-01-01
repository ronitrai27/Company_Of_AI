"""Build the agent computer template on E2B: desktop + Playwright + Chromium + our browser scripts.

    uv run --no-project --with e2b --with python-dotenv infra/e2b/template.py        # needs E2B_API_KEY in .env

Why: E2B's default desktop template is 8 vCPU / 8 GiB (~$0.53/h) and every run spent ~10 s
installing Chromium. This one is 2 vCPU / 2 GiB with everything preinstalled.
Starts from E2B's public `desktop` template so the e2b-desktop SDK (screenshots, mouse,
keyboard, noVNC stream) keeps working unchanged.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from e2b import Template, default_build_logger

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parents[1] / ".env")

NAME = os.getenv("E2B_TEMPLATE", "ai-company-agent-desktop")
CPU, MEM_MB = 2, 2048

template = (
    Template(file_context_path=str(HERE))
    .from_template("desktop")
    .set_user("root")
    .run_cmd("python3 -m pip install -q playwright==1.66.1 || "
             "python3 -m pip install -q --break-system-packages playwright==1.66.1")
    .run_cmd("python3 -m playwright install-deps chromium")
    .set_user("user")
    .run_cmd("python3 -m playwright install chromium")
    .copy("browser_server.py", "/home/user/browser_server.py")
    .copy("pw_action.py", "/home/user/pw_action.py")
    .set_workdir("/home/user")
)

if __name__ == "__main__":
    info = Template.build(template, NAME, cpu_count=CPU, memory_mb=MEM_MB,
                          on_build_logs=default_build_logger())
    print(f"built template {NAME}: {info}")
