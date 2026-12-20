"""Download the source textures for the office from Poly Haven (CC0, no attribution required).

These are inputs for Blender only: the browser never loads them. Blender bakes them, together with the
lighting, into a few compressed texture sheets inside the final office .glb.

Run from the repo root (standard library only, no installs):
    python infra/blender/fetch_textures.py            # 1k maps (default)
    python infra/blender/fetch_textures.py --res 2k   # sharper, ~4x larger
Files land in infra/blender/textures/<asset>/ (gitignored); re-running skips files that already exist.
"""

from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

API = "https://api.polyhaven.com"
UA = {"User-Agent": "office-texture-fetch/1.0"}
OUT = Path(__file__).parent / "textures"

# asset id -> what it is used for in the office
ASSETS = {
    "floor_tiles_02": "floor: large light stone tiles",
    "painted_plaster_wall": "walls: clean painted plaster",
    "oak_veneer_01": "wood: Meeting room door, round table, wood trims",
    "poly_wool_herringbone": "fabric: rug under the round table",
}
# Poly Haven map name -> our file suffix (glTF uses OpenGL-style normals, so nor_gl)
MAPS = {"Diffuse": "diff", "Rough": "rough", "nor_gl": "nor_gl"}


def get_json(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--res", default="1k", choices=["1k", "2k"])
    res = p.parse_args().res
    total = 0
    lines = ["# Office source textures", "", "All from Poly Haven, licence CC0 (public domain). Fetched by fetch_textures.py.", ""]
    for asset, use in ASSETS.items():
        files = get_json(f"{API}/files/{asset}")
        info = get_json(f"{API}/info/{asset}")
        authors = ", ".join(info.get("authors", {}))
        lines.append(f"- `{asset}` ({use}) by {authors}: https://polyhaven.com/a/{asset}")
        for ph_name, suffix in MAPS.items():
            entry = files[ph_name][res]["jpg"]
            dest = OUT / asset / f"{asset}_{suffix}_{res}.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists() or dest.stat().st_size != entry["size"]:
                req = urllib.request.Request(entry["url"], headers=UA)
                with urllib.request.urlopen(req, timeout=60) as r:
                    dest.write_bytes(r.read())
            total += dest.stat().st_size
            print(f"{dest.relative_to(OUT.parent)}  {dest.stat().st_size / 1024:.0f} KB")
    (OUT / "SOURCES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"total {total / 1024 / 1024:.1f} MB in {OUT}")


if __name__ == "__main__":
    main()
