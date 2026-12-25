"""Build the main office in Blender, bake realistic lighting into textures, export one .glb for the web.

Same layout as the code blockout (client/src/modules/office/Room.tsx); shared tools in office_lib.py.
The browser shows the baked textures with no lighting maths at all (MeshBasicMaterial).

Run (from the repo root):
    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \
        --python infra/blender/build_office.py -- --res 2048 --samples 128
    --res / --samples: 1024 / 32 for a fast test bake (~1 min); 2048 / 128 takes ~10 min.
    --blend: also save infra/blender/office.blend for hand editing (gitignored, never in public/).
Output: client/public/models/office.glb
Textures come from infra/blender/fetch_textures.py (Poly Haven, CC0).
The app shows this room in parts, so plants, paintings, vault and lounge can be changed: build_decor.py bakes those
parts from the code below.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from office_lib import (  # noqa: E402
    REPO, WALL_H, WALL_T, box, cyl, disc, finish, group, laptop, log, office_chair, plane, plant, sphere, _obj,
)
import bmesh  # noqa: E402

FLOOR = 10.4
H = FLOOR / 2
T = WALL_T / 2
MGR = {"x0": H, "x1": H + 4.2, "z0": -H, "z1": -H + 4.3}
WALL_Z = -FLOOR / 2 + WALL_T + 0.02 - 0.15

# ---------------------------------------------------------------- build
log("geometry")
# shell: floor
with group(name="floor"):
    box((FLOOR, 0.4, FLOOR), (0, -0.2, 0), mat="floor", r=0.12, segs=3)
    box((MGR["x1"] - MGR["x0"] + 0.4, 0.4, MGR["z1"] - MGR["z0"]),
        ((MGR["x0"] + MGR["x1"]) / 2 - 0.2, -0.2, (MGR["z0"] + MGR["z1"]) / 2), mat="floor_mgr", r=0.12, segs=3)


def wall(name, a, b):
    lx, lz = abs(b[0] - a[0]), abs(b[1] - a[1])
    with group(name=name):
        box((max(lx, WALL_T), WALL_H, max(lz, WALL_T)), ((a[0] + b[0]) / 2, WALL_H / 2, (a[1] + b[1]) / 2), mat="wall", r=0.06, segs=2)
        # skirting board on the room side
        if lx > lz:
            box((lx - 0.1, 0.09, 0.03), ((a[0] + b[0]) / 2, 0.045, (a[1] + b[1]) / 2 + T + 0.012), mat="offwhite")
        else:
            side = 1 if a[0] < 0 else -1
            box((0.03, 0.09, lz - 0.1), (a[0] + side * (T + 0.012), 0.045, (a[1] + b[1]) / 2), mat="offwhite")


def side_window(name, x, z, facing):
    with group(name=name), group((x, 1.85, z), (0, facing * math.pi / 2, 0)):
        box((2.3, 1.45, 0.08), mat="white", r=0.03)
        box((0.05, 1.25, 0.05), (0, 0, 0.04), mat="white")
        box((2.2, 0.06, 0.12), (0, -0.74, 0.06), mat="white", r=0.02)  # sill


wall("wall_back", (-H - T, -H), (MGR["x1"] + T, -H))
# side walls start at the back wall's inner face: the back wall owns the corners, so hiding a
# side wall (cut-away) never exposes a face that was in shadow inside the other wall during the bake
wall("wall_left", (-H, -H + T), (-H, H + T))
side_window("wall_left", -H + T + 0.02, 1.2, 1)
wall("wall_right", (H, MGR["z1"]), (H, H + T))
side_window("wall_right", H - T - 0.02, 2.2, -1)
wall("wall_mgr", (MGR["x1"], -H + T), (MGR["x1"], MGR["z1"] + T))


def glass_frames(a, b, door_at=None):
    dx, dz = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dz)
    rot = -math.atan2(dz, dx)
    posts = max(2, round(ln / 1.4) + 1)
    with group(((a[0] + b[0]) / 2, 0, (a[1] + b[1]) / 2), (0, rot, 0)):
        for y in (0.03, WALL_H - 0.03):
            box((ln, 0.06, 0.07), (0, y, 0), mat="frame")
        for i in range(posts):
            box((0.06, WALL_H, 0.07), (-ln / 2 + i * ln / (posts - 1), WALL_H / 2, 0), mat="frame")
        if door_at is not None:
            with group((-ln / 2 + door_at * ln, 0, 0)):
                for x in (-0.5, 0.5):
                    box((0.05, 2.2, 0.08), (x, 1.1, 0), mat="frame")
                box((1.05, 0.05, 0.08), (0, 2.2, 0), mat="frame")
                box((0.03, 0.6, 0.03), (0.35, 1.05, 0.06), mat="metal")
                box((0.03, 0.6, 0.03), (0.35, 1.05, -0.06), mat="metal")


with group(name="glass_frames"):
    glass_frames((H, MGR["z1"]), (H, MGR["z0"] + T), 0.25)
    glass_frames((MGR["x0"], MGR["z1"]), (MGR["x1"], MGR["z1"]))

# back wall items
with group((-0.55, 1.8, WALL_Z), name="obj_plan"):
    box((3.4, 1.95, 0.08), (0, 0, 0.04), mat="board", r=0.03)
    box((1.3, 0.05, 0.14), (0.6, -1.02, 0.1), mat="board", r=0.015)
    for i, c in enumerate(("red", "blue", "navy")):
        cyl(0.025, 0.025, 0.2, (0.25 + i * 0.25, -0.98, 0.12), (0, 0, math.pi / 2), mat=c, segs=10)

with group((-3.75, 1.85, WALL_Z), name="obj_notice"):
    box((1.75, 1.6, 0.08), (0, 0, 0.04), mat="wood_dark", r=0.03)

with group((3.3, 0, WALL_Z), name="obj_meeting"):
    box((1.5, 2.5, 0.1), (0, 1.25, 0.05), mat="wood_dark", r=0.03)
    box((1.28, 2.34, 0.08), (0, 1.17, 0.11), mat="wood", r=0.02)
    for y in (1.7, 0.65):
        box((0.95, 0.75, 0.02), (0, y, 0.16), mat="wood", r=0.015)
    sphere(0.05, (0.46, 1.15, 0.2), mat="brass", segs=12, rings=8)
    box((0.12, 0.03, 0.03), (0.42, 1.15, 0.2), mat="brass")
    box((1.42, 0.32, 0.04), (0, 2.78, 0.04), mat="ink", r=0.02)

# big shared desk
SEATS = [(-0.95, 1), (0.95, 1), (-0.95, -1), (0.95, -1)]
with group((0.9, 0, 0.9), name="obj_desk"):
    W, D = 3.8, 1.7
    box((W, 0.06, D), (0, 0.78, 0), mat="white", r=0.025)
    for x in (-W / 2 + 0.06, W / 2 - 0.06):
        box((0.08, 0.75, D - 0.1), (x, 0.375, 0), mat="white", r=0.02)
    for d in (-1, 1):
        with group((0, 0, d * 0.42)):
            box((0.45, 0.66, 0.7), (0, 0.35, 0), mat="offwhite", r=0.02)
            for k, y in enumerate((0.55, 0.33, 0.12)):
                box((0.2, 0.02, 0.02), (0, y, d * 0.36), mat="metal_dark")
    box((W - 0.3, 0.36, 0.03), (0, 0.99, 0), mat="sage", r=0.012)
    for x, side in SEATS:
        with group((x, 0.81, side * 0.38), (0, 0 if side == 1 else math.pi, 0)):
            with group((0, 0, -0.12)):
                cyl(0.03, 0.04, 0.24, (0, 0.12, 0), mat="metal_dark", segs=10)
                box((0.28, 0.015, 0.18), (0, 0.008, 0), mat="metal_dark", r=0.006)
                box((0.8, 0.48, 0.035), (0, 0.46, 0), mat="frame", r=0.012)
            box((0.48, 0.018, 0.15), (0, 0.01, 0.2), mat="keyboard", r=0.006)
            box((0.07, 0.02, 0.11), (0.36, 0.01, 0.2), mat="keyboard", r=0.008)
    plant((-W / 2 + 0.25, 0.81, 0.45), 0.3)
    plant((W / 2 - 0.25, 0.81, -0.45), 0.3)
    cyl(0.05, 0.045, 0.11, (-0.3, 0.865, 0.55), mat="orange", segs=14)
    for x, side in SEATS:
        office_chair((x, 0, side * 1.25), math.pi if side == 1 else 0)

# manager room
CX = (MGR["x0"] + MGR["x1"]) / 2
CZ = (MGR["z0"] + MGR["z1"]) / 2
with group((CX, 0, CZ), name="obj_manager"):
    with group((0.1, 0, 0.1)):
        box((1.9, 0.06, 0.9), (0, 0.76, 0), mat="white", r=0.02)
        for x in (-0.88, 0.88):
            box((0.06, 0.74, 0.8), (x, 0.37, 0), mat="white", r=0.015)
        box((0.6, 0.55, 0.6), (-0.5, 0.29, 0), mat="offwhite", r=0.02)
        laptop((0, 0.8, 0.05), math.pi)
        plant((0.75, 0.79, -0.2), 0.28)
        office_chair((0, 0, -0.85), 0, tall=True)
    box((0.9, 0.75, 0.45), (1.45, 0.375, -1.7), mat="offwhite", r=0.02)
    plant((1.45, 0.75, -1.7), 0.35)
    with group((-0.6, 1.9, -FLOOR / 2 + WALL_T / 2 + 0.03 - CZ)):
        box((1.0, 0.75, 0.04), mat="frame", r=0.01)
        plane(0.88, 0.63, (0, 0, 0.022), mat="print_bg")
        with group((0, -0.08, 0.027)):
            bm = bmesh.new()
            bmesh.ops.create_circle(bm, cap_ends=True, segments=3, radius=0.26)
            _obj(bm, "print", (0, 0, 0), (0, 0, math.pi / 2), 1.0)
    plant((-1.6, 0, -1.65), 0.95)

# round table corner (static furniture)
with group((-2.55, 0, 1.9)):
    disc(1.75, (0, 0.006, 0))
    cyl(0.85, 0.85, 0.06, (0, 0.74, 0), mat="wood", segs=48, bevel=0.015)
    cyl(0.07, 0.09, 0.7, (0, 0.37, 0), mat="white", segs=16)
    cyl(0.42, 0.45, 0.05, (0, 0.03, 0), mat="white", segs=32, bevel=0.01)
    laptop((0.15, 0.78, 0.1), -0.6)
    plane(0.3, 0.38, (-0.35, 0.775, -0.2), (-math.pi / 2, 0, 0.4), mat="paper")
    cyl(0.045, 0.04, 0.1, (0.45, 0.82, -0.35), mat="cream", segs=14)
    for a in (0.6, 2.6, 4.4):
        with group((math.sin(a) * 1.2, 0, math.cos(a) * 1.2)):
            cyl(0.26, 0.24, 0.1, (0, 0.46, 0), mat="cushion", segs=24, bevel=0.03)
            cyl(0.035, 0.035, 0.42, (0, 0.22, 0), mat="wood_dark", segs=10)
            cyl(0.2, 0.22, 0.02, (0, 0.01, 0), mat="wood_dark", segs=20)

# bookshelf
BOOKS = ("orange", "blue", "yellow", "green", "lilac", "cream", "navy")
with group((-4.55, 0, -1.6)):
    for y in (0.06, 0.56, 1.06, 1.56):
        box((0.55, 0.05, 2.2), (0, y, 0), mat="white", r=0.012)
    for z in (-1.07, 1.07):
        box((0.55, 1.6, 0.05), (0, 0.8, z), mat="white", r=0.012)
    box((0.03, 1.6, 2.2), (-0.26, 0.8, 0), mat="offwhite")
    for i in range(24):
        shelf, k = divmod(i, 8)
        h = 0.26 + ((i * 7) % 5) * 0.03
        box((0.3, h, 0.06 + (i % 3) * 0.015), (0.02, 0.09 + shelf * 0.5 + h / 2, -0.85 + k * 0.16 + (shelf % 2) * 0.1),
            (0.18 if k == 7 else 0, 0, 0), mat=BOOKS[(i * 3) % len(BOOKS)], r=0.006)
    sphere(0.12, (0, 1.72, 0.6), mat="vase", segs=16, rings=10)
    plant((0, 1.58, -0.6), 0.4)

# vault (file cabinet)
with group((4.6, 0, -4.62), name="obj_vault"):
    box((0.9, 1.35, 0.75), (0, 0.675, 0), mat="metal", r=0.03)
    for y in (0.32, 0.72, 1.12):
        with group((0, y, 0.38)):
            box((0.8, 0.36, 0.03), mat="metal", r=0.012)
            box((0.3, 0.04, 0.04), (0, 0.06, 0.03), mat="metal_dark", r=0.01)
            plane(0.2, 0.07, (0, -0.06, 0.017), mat="paper")
    for i, c in enumerate(("blue", "yellow", "orange")):
        box((0.06, 0.3, 0.42), (-0.25 + i * 0.09, 1.5, 0), (0, 0, -0.3 if i == 2 else 0), mat=c, r=0.008)

# water cooler
with group((4.5, 0, 0.6)):
    box((0.5, 1.0, 0.5), (0, 0.5, 0), mat="white", r=0.03)
    cyl(0.18, 0.2, 0.5, (0, 1.25, 0), mat="bottle", segs=20, bevel=0.03)
    box((0.06, 0.06, 0.04), (0.1, 0.7, 0.26), mat="blue")
    box((0.06, 0.06, 0.04), (-0.1, 0.7, 0.26), mat="red")

plant((-4.25, 0, -4.25), 1.25)
plant((2.05, 0, -4.3), 0.9)
plant((4.4, 0, 4.4), 1.0)


finish(
    REPO / "client" / "public" / "models" / "office.glb",
    {"shell": ["floor", "wall_back", "wall_left", "wall_right", "wall_mgr", "glass_frames"], "props": ["*rest"]},
    cx=1.8,
    blend_name="office",
)
