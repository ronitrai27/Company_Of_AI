"""Build the meeting room (a separate room from the main office), bake it, export one .glb.

Layout follows the approved reference: oval wooden table for 8 with black task chairs, a projector screen
with a wall-mounted projector on the back wall, a frosted-glass agenda board on the left wall, a glass door
back to the office, plants in the corners, the same grey tile floor and plaster walls as the office.
Positions are three.js coordinates (Y up, metres); live content (slide, agenda text, glass) is drawn
on top in the browser: client/src/modules/office/MeetingModel.tsx.

Run (from the repo root):
    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \\
        --python infra/blender/build_meeting.py -- --res 2048 --samples 128
Output: client/public/models/meeting.glb
"""

import math
import sys
from pathlib import Path

import bmesh

sys.path.insert(0, str(Path(__file__).parent))
from mathutils import Vector  # noqa: E402

from office_lib import (  # noqa: E402
    REPO, WALL_H, WALL_T, _obj, box, cyl, finish, flat, group, laptop, log, office_chair, plant,
)

# room: 8 m wide (x), 6.4 m deep (z)
RW, RD = 8.0, 6.4
HX, HZ = RW / 2, RD / 2
T = WALL_T / 2
BACK_Z = -HZ + T + 0.02  # front face of the back wall
LEFT_X = -HX + T + 0.02  # room-side face of the left wall

flat("screen", "#f4f5f7", 0.5)
flat("glass_board", "#e6ebee", 0.2)
flat("projector", "#eceeef", 0.4)


def stadium(length: float, radius: float, height: float, pos, mat: str, segs: int = 24):
    """Rounded-end table top (two half circles joined by straight sides), extruded upward."""
    bm = bmesh.new()
    pts = []
    c = length / 2 - radius
    for side, cx in ((1, c), (-1, -c)):
        for i in range(segs + 1):
            a = -math.pi / 2 + i / segs * math.pi
            x = cx + side * math.cos(a) * radius
            z = side * math.sin(a) * radius
            pts.append(bm.verts.new((x, 0, z)))
    face = bm.faces.new(pts)
    if face.normal.y < 0:
        face.normal_flip()
    ext = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, vec=Vector((0, height, 0)), verts=[v for v in ext["geom"] if isinstance(v, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return _obj(bm, mat, pos, (0, 0, 0), 1.0, bevel=0.012, segs=2)


def wall(name, a, b):
    lx, lz = abs(b[0] - a[0]), abs(b[1] - a[1])
    with group(name=name):
        box((max(lx, WALL_T), WALL_H, max(lz, WALL_T)), ((a[0] + b[0]) / 2, WALL_H / 2, (a[1] + b[1]) / 2), mat="wall", r=0.06)
        if lx > lz:
            box((lx - 0.1, 0.09, 0.03), ((a[0] + b[0]) / 2, 0.045, (a[1] + b[1]) / 2 + T + 0.012), mat="offwhite")
        else:
            side = 1 if a[0] < 0 else -1
            box((0.03, 0.09, lz - 0.1), (a[0] + side * (T + 0.012), 0.045, (a[1] + b[1]) / 2), mat="offwhite")


log("geometry")
with group(name="floor"):
    box((RW, 0.4, RD), (0, -0.2, 0), mat="floor", r=0.12, segs=3)

wall("wall_back", (-HX - T, -HZ), (HX + T, -HZ))
# side walls start at the back wall's inner face (the back wall owns the corners), so the cut-away
# never exposes a face that was in shadow inside the other wall during the bake
wall("wall_left", (-HX, -HZ + T), (-HX, HZ + T))
wall("wall_right", (HX, -HZ + T), (HX, HZ + T))

# projector screen + wall-mounted projector (back wall, visible from both camera angles)
with group((-0.9, 0, BACK_Z), name="obj_screen"):
    box((3.1, 0.12, 0.14), (0, 2.75, 0.08), mat="frame", r=0.02)  # roller housing
    box((2.9, 1.65, 0.02), (0, 1.86, 0.03), mat="screen")  # screen cloth (slide drawn on top in the browser)
    box((2.9, 0.04, 0.03), (0, 1.02, 0.035), mat="frame", r=0.01)  # bottom bar
    for x in (-1.5, 1.5):
        box((0.04, 0.2, 0.04), (x, 2.75, 0.02), mat="frame")
    # projector on an arm above the screen
    box((0.08, 0.08, 0.7), (0, 2.98, 0.35), mat="frame")
    with group((0, 2.95, 0.8)):
        box((0.42, 0.13, 0.32), mat="projector", r=0.03)
        cyl(0.05, 0.05, 0.03, (0.12, 0, 0.17), (math.pi / 2, 0, 0), mat="frame", segs=16)

# frosted-glass agenda board on the left wall
with group((LEFT_X, 1.75, 0.2), (0, math.pi / 2, 0), name="obj_agenda"):
    box((2.3, 1.35, 0.025), (0, 0, 0.05), mat="glass_board", r=0.01)
    for x in (-1.05, 1.05):
        for y in (-0.58, 0.58):
            cyl(0.025, 0.025, 0.06, (x, y, 0.06), (math.pi / 2, 0, 0), mat="metal", segs=12)
    box((0.6, 0.04, 0.08), (0.6, -0.74, 0.07), mat="metal", r=0.01)  # marker ledge

# glass door back to the office (right end of the back wall)
with group((2.9, 0, BACK_Z), name="obj_door"):
    box((1.2, 2.4, 0.08), (0, 1.2, 0.04), mat="frame", r=0.01)  # dark frame behind the glass
    box((1.05, 2.28, 0.02), (0, 1.18, 0.09), mat="glass_board")
    for x in (-0.56, 0.56):
        box((0.05, 2.4, 0.09), (x, 1.2, 0.09), mat="frame")
    box((1.17, 0.05, 0.09), (0, 2.38, 0.09), mat="frame")
    box((0.04, 0.5, 0.04), (0.4, 1.1, 0.16), mat="frame", r=0.01)  # long handle
    box((0.04, 0.04, 0.06), (0.4, 1.3, 0.12), mat="frame")
    box((0.04, 0.04, 0.06), (0.4, 0.9, 0.12), mat="frame")

# oval table for 8
TABLE = (0.0, 0.0, 0.35)
with group(TABLE, name="obj_table"):
    stadium(3.8, 0.8, 0.06, (0, 0.72, 0), "wood")
    for x in (-1.1, 1.1):
        box((0.5, 0.7, 0.5), (x, 0.36, 0), mat="offwhite", r=0.03)  # pedestal legs
    box((0.9, 0.012, 0.22), (0, 0.785, 0), mat="frame", r=0.005)  # cable tray
    plant((-0.15, 0.78, 0.0), 0.28)
    plant((0.18, 0.78, 0.05), 0.2)
    laptop((0.9, 0.79, 0.35), 0.3)
    for x in (-1.15, 0.0, 1.15):
        office_chair((x, 0, -1.2), 0.0)
        office_chair((x, 0, 1.2), math.pi)
    office_chair((-2.55, 0, 0), math.pi / 2)
    office_chair((2.55, 0, 0), -math.pi / 2)

# plants in the corners
plant((-HX + 0.55, 0, -HZ + 0.55), 1.2)
plant((1.45, 0, -HZ + 0.6), 1.0)  # between screen and door, not in front of the door
plant((HX - 0.6, 0, HZ - 0.7), 1.0)

finish(
    REPO / "client" / "public" / "models" / "meeting.glb",
    {"shell": ["floor", "wall_back", "wall_left", "wall_right"], "props": ["*rest"]},
    cx=0.0,
    blend_name="meeting",
)
