"""Host machine setup: the ffmpeg binary and the local copy of browser libraries."""
import os
import shutil
from pathlib import Path

from firebull.paths import ROOT

BROWSER_LIBS = ROOT / ".browser-libs"


def ffmpeg():
    """Path of ffmpeg: the FFMPEG env var, then PATH, then a bundled copy."""
    chosen = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if chosen:
        return chosen
    for candidate in sorted(Path("/opt/freebuff/ffmpeg").glob("*/ffmpeg"), reverse=True):
        if candidate.is_file():
            return str(candidate)
    return ""


def apply_libs():
    """Point the process at local browser libraries and fonts, when they exist."""
    libs = BROWSER_LIBS / "usr" / "lib" / "x86_64-linux-gnu"
    current = os.environ.get("LD_LIBRARY_PATH", "")
    if libs.is_dir() and str(libs) not in current:
        os.environ["LD_LIBRARY_PATH"] = f"{libs}:{current}" if current else str(libs)
    fonts = BROWSER_LIBS / "etc" / "fonts" / "fonts.conf"
    if fonts.is_file():
        os.environ.setdefault("FONTCONFIG_FILE", str(fonts))
