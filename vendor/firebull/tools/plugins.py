"""Load the owner's plugins: every plugins/*.py file may call register() like a tool module."""
import importlib.util

from firebull.paths import ROOT
from firebull.registry import register

ERRORS = {}
for _path in sorted((ROOT / "plugins").glob("*.py")):
    try:
        _spec = importlib.util.spec_from_file_location("firebull_plugin_" + _path.stem, _path)
        _spec.loader.exec_module(importlib.util.module_from_spec(_spec))
    except Exception as error:
        ERRORS[_path.name] = str(error)[:200]


@register("plugin_status", "Show plugins that failed to load.", {"type": "object", "properties": {}})
def plugin_status(args):
    return {"ok": not ERRORS, "errors": ERRORS}
