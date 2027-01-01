"""Firebull agent package.

Loading the package reads the .env file once, so every tool call (whether from
main.py, a script or a test) sees the same settings: BROWSER_EXECUTABLE, API
keys, ports. Without this a tool imported on its own missed the whole .env.
"""
from firebull.env import load_env as _load_env

_load_env()
