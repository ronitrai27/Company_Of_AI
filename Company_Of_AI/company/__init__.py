"""The company layer: a plan becomes cards on a whiteboard, and six workers carry them out."""

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
for _p in (str(_REPO), str(_REPO / "vendor")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
