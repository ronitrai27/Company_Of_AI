"""Build the office in Blender, bake realistic lighting into textures, export one .glb for the web.

Same layout as the code blockout (client/src/modules/office/Room.tsx): all positions below are written in
three.js coordinates (Y up, metres) and a root rotation turns them into Blender's Z-up world.
The browser then shows the baked textures with no lighting maths at all (MeshBasicMaterial).

Run (from the repo root):
    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \
        --python infra/blender/build_office.py -- --res 2048 --samples 160
    --res / --samples: lower them (1024 / 16) for a fast test bake (~35 s); 2048 / 160 takes ~20 min.
    Bake margin (32 px) fills the empty gutters between UV islands with nearby colour: otherwise
    texture mipmaps blend in black and edges look dark from a distance.
    --blend: also save infra/blender/office.blend for hand editing (gitignored, never in public/).
Output: client/public/models/office.glb
Textures come from infra/blender/fetch_textures.py (Poly Haven, CC0).
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

REPO = Path(__file__).resolve().parents[2]
TEX = REPO / "infra" / "blender" / "textures"
OUT = REPO / "client" / "public" / "models" / "office.glb"

argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--res", type=int, default=2048)
ap.add_argument("--samples", type=int, default=128)
ap.add_argument("--exposure", type=float, default=1.5)
ap.add_argument("--blend", action="store_true")
ARGS = ap.parse_args(argv)

T0 = time.time()


def log(msg: str) -> None:
    print(f"[office {time.time() - T0:6.1f}s] {msg}", flush=True)


# ---------------------------------------------------------------- layout constants (match Room.tsx)
FLOOR = 10.4
WALL_H = 3.2
WALL_T = 0.3
H = FLOOR / 2
T = WALL_T / 2
MGR = {"x0": H, "x1": H + 4.2, "z0": -H, "z1": -H + 4.3}
WALL_Z = -FLOOR / 2 + WALL_T + 0.02 - 0.15

# three.js (Y up) -> Blender (Z up)
ROOT = Matrix.Rotation(math.pi / 2, 4, "X")


def hexc(h: str) -> tuple[float, float, float, float]:
    h = h.lstrip("#")
    srgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]
    return (*lin, 1.0)


# ---------------------------------------------------------------- scene reset
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
COLL = bpy.data.collections.new("office")
scene.collection.children.link(COLL)

# ---------------------------------------------------------------- materials
MATS: dict[str, bpy.types.Material] = {}


def _tree(mat: bpy.types.Material):
    if hasattr(mat, "use_nodes"):
        try:
            mat.use_nodes = True
        except Exception:
            pass
    return mat.node_tree


def _bsdf(nt):
    for n in nt.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None) or nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return b


def flat(name: str, color: str, rough: float = 0.6) -> bpy.types.Material:
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    b = _bsdf(_tree(m))
    b.inputs["Base Color"].default_value = hexc(color)
    b.inputs["Roughness"].default_value = rough
    MATS[name] = m
    return m


def textured(name: str, asset: str, size_m: float, tint: str, tint_mix: float, value: float = 1.0, sat: float = 1.0, normal: float = 0.6):
    """Box-projected tiling texture in world space, softened toward a tint colour."""
    m = bpy.data.materials.new(name)
    nt = _tree(m)
    b = _bsdf(nt)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / size_m, 1 / size_m, 1 / size_m)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def img_node(suffix: str, noncolor: bool):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = bpy.data.images.load(str(TEX / asset / f"{asset}_{suffix}_1k.jpg"), check_existing=True)
        if noncolor:
            n.image.colorspace_settings.name = "Non-Color"
        n.projection = "BOX"
        n.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    diff = img_node("diff", False)
    hsv = nt.nodes.new("ShaderNodeHueSaturation")
    hsv.inputs["Saturation"].default_value = sat
    hsv.inputs["Value"].default_value = value
    nt.links.new(diff.outputs["Color"], hsv.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    sock = {s.identifier: s for s in mix.inputs}
    sock["Factor_Float"].default_value = tint_mix
    nt.links.new(hsv.outputs["Color"], sock["A_Color"])
    sock["B_Color"].default_value = hexc(tint)
    res = next(s for s in mix.outputs if s.identifier == "Result_Color")
    nt.links.new(res, b.inputs["Base Color"])
    if normal > 0:
        nor = img_node("nor_gl", True)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal
        nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.7
    MATS[name] = m
    return m


log("materials")


def tile_floor(name: str, tile_m: float, c1: str, c2: str, grout: str) -> bpy.types.Material:
    """Clean square grey tiles with darker grout lines (procedural, so the lines stay crisp),
    plus a soft marble-like variation inside each tile so it does not look flat."""
    m = bpy.data.materials.new(name)
    nt = _tree(m)
    b = _bsdf(nt)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0  # tiles in a grid, not staggered like bricks
    brick.squash = 1.0
    nt.links.new(tc.outputs["Object"], brick.inputs["Vector"])
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = tile_m
    brick.inputs["Row Height"].default_value = tile_m
    brick.inputs["Mortar Size"].default_value = 0.006
    brick.inputs["Mortar Smooth"].default_value = 0.2
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Color1"].default_value = hexc(c1)
    brick.inputs["Color2"].default_value = hexc(c2)
    brick.inputs["Mortar"].default_value = hexc(grout)
    # marble-ish soft variation
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.8
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "OVERLAY"
    sock = {s.identifier: s for s in mix.inputs}
    sock["Factor_Float"].default_value = 0.22
    nt.links.new(brick.outputs["Color"], sock["A_Color"])
    nt.links.new(noise.outputs["Fac"], sock["B_Color"])  # grey only (Color output is RGB = tinted tiles)
    res = next(s for s in mix.outputs if s.identifier == "Result_Color")
    # tiles only on the top face; the slab's edges are plain grey (otherwise tile stripes run down the sides)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    side = nt.nodes.new("ShaderNodeMix")
    side.data_type = "RGBA"
    ss = {x.identifier: x for x in side.inputs}
    nt.links.new(sep.outputs["Z"], ss["Factor_Float"])
    ss["A_Color"].default_value = hexc("#9c9a96")
    nt.links.new(res, ss["B_Color"])
    nt.links.new(next(x for x in side.outputs if x.identifier == "Result_Color"), b.inputs["Base Color"])
    # grout slightly recessed
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Roughness"].default_value = 0.35
    MATS[name] = m
    return m


# 60 cm grey tiles, two close shades for natural variation, darker grout (as in the approved reference)
tile_floor("floor", 0.6, "#b4b2ae", "#a9a7a3", "#6e6c69")
tile_floor("floor_mgr", 0.6, "#b4b2ae", "#a9a7a3", "#6e6c69")
textured("wall", "painted_plaster_wall", 2.5, "#f5f2ed", 0.75, value=1.25, sat=0.5, normal=0.6)
textured("wood", "oak_veneer_01", 1.6, "#d4a878", 0.15, value=1.05, normal=0.4)
textured("wood_dark", "oak_veneer_01", 1.6, "#8f6440", 0.35, value=0.75, normal=0.4)
textured("rug", "poly_wool_herringbone", 0.6, "#b9b5ae", 0.45, value=1.6, normal=1.0)
for n, c, r in [
    ("white", "#f3f2ef", 0.45), ("offwhite", "#ebe8e3", 0.5), ("black", "#2a2c31", 0.6), ("frame", "#25282e", 0.4),
    ("metal", "#c3c8ce", 0.4), ("metal_dark", "#8e959e", 0.35), ("board", "#dde1e6", 0.4), ("ink", "#2f3a4a", 0.5),
    ("leaf", "#4f8a45", 0.7), ("leaf_dark", "#3d6e37", 0.7), ("pot", "#e6e0d7", 0.6), ("cushion", "#e3ddd4", 0.9),
    ("sage", "#c9d7c4", 0.6), ("brass", "#c99a3a", 0.35), ("bottle", "#6f8fe0", 0.2), ("paper", "#fbf7ee", 0.8),
    ("screen_off", "#1d2433", 0.3), ("keyboard", "#3a3f47", 0.5), ("vase", "#d9c7b0", 0.6), ("print", "#9aa6b2", 0.8),
    ("print_bg", "#e9eef2", 0.8), ("orange", "#e07a4f", 0.6), ("blue", "#3d5bd9", 0.6), ("yellow", "#f2c14e", 0.6),
    ("green", "#6fae6a", 0.6), ("lilac", "#a99be6", 0.6), ("cream", "#efe6d8", 0.6), ("navy", "#2f3a4a", 0.6),
    ("red", "#e0523f", 0.6),
]:
    flat(n, c, r)

# ---------------------------------------------------------------- tiny scene graph in three.js coordinates
STACK: list[Matrix] = [Matrix.Identity(4)]
GROUP: list[str] = ["furniture"]  # name of the final object each primitive is joined into
PARTS: dict[str, list[bpy.types.Object]] = {}


def mat4(pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0) -> Matrix:
    # three.js Euler order 'XYZ' == Blender order 'ZYX'
    s = scale if isinstance(scale, (tuple, list)) else (scale, scale, scale)
    return Matrix.Translation(Vector(pos)) @ Euler(rot, "ZYX").to_matrix().to_4x4() @ Matrix.Diagonal((*s, 1.0))


@contextmanager
def group(pos=(0, 0, 0), rot=(0, 0, 0), scale=1.0, name: str | None = None):
    STACK.append(STACK[-1] @ mat4(pos, rot, scale))
    if name:
        GROUP.append(name)
    try:
        yield
    finally:
        STACK.pop()
        if name:
            GROUP.pop()


def _obj(bm: bmesh.types.BMesh, mat: str, pos, rot, scale, bevel: float = 0.0, segs: int = 2) -> bpy.types.Object:
    me = bpy.data.meshes.new("p")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("p", me)
    COLL.objects.link(ob)
    ob.data.materials.append(MATS[mat])
    ob.matrix_world = ROOT @ STACK[-1] @ mat4(pos, rot, scale)
    if bevel > 0:
        md = ob.modifiers.new("bevel", "BEVEL")
        md.width = bevel
        md.segments = segs
        md.limit_method = "NONE"
        md.harden_normals = False
    PARTS.setdefault(GROUP[-1], []).append(ob)
    return ob


def box(size, pos=(0, 0, 0), rot=(0, 0, 0), mat="white", r: float = 0.0, segs: int = 2, scale=1.0):
    """three.js box (RoundedBox when r > 0): size = (x, y, z) in three.js axes."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    r = min(r, min(size) / 2 - 1e-4) if r > 0 else 0
    return _obj(bm, mat, pos, rot, scale, r, segs)


def cyl(r_top, r_bot, h, pos=(0, 0, 0), rot=(0, 0, 0), mat="white", segs=24, scale=1.0, bevel=0.0):
    """three.js cylinder (axis = Y)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r_bot, radius2=r_top, depth=h)
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-math.pi / 2, 3, "X"))
    return _obj(bm, mat, pos, rot, scale, bevel)


def sphere(r, pos=(0, 0, 0), rot=(0, 0, 0), mat="white", segs=16, rings=10, scale=1.0):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    ob = _obj(bm, mat, pos, rot, scale)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def disc(r, pos=(0, 0, 0), rot=(0, 0, 0), mat="rug", segs=48, thick=0.012):
    """Flat round rug: a very thin cylinder."""
    return cyl(r, r, thick, pos, rot, mat, segs, bevel=0.005)


def plane(w, h, pos=(0, 0, 0), rot=(0, 0, 0), mat="paper"):
    """three.js plane: XY, facing +Z."""
    return box((w, h, 0.004), pos, rot, mat)


# ---------------------------------------------------------------- props
def plant(pos, scale=1.0):
    with group(pos, scale=scale):
        cyl(0.28, 0.22, 0.5, (0, 0.25, 0), mat="pot", segs=24, bevel=0.02)
        cyl(0.25, 0.25, 0.02, (0, 0.49, 0), mat="wood_dark", segs=24)  # soil
        cyl(0.025, 0.03, 0.45, (0, 0.65, 0), mat="leaf_dark", segs=6)
        n = 11
        for i in range(n):
            a = i / n * math.tau + (0.3 if i % 2 else 0)
            tall = i == 0
            k = 0.18 + (i % 3) * 0.05
            sphere(
                1,
                (0 if tall else math.sin(a) * k, 1.2 if tall else 0.78 + (i % 4) * 0.1, 0 if tall else math.cos(a) * k),
                (0 if tall else math.cos(a) * 0.75, 0, 0 if tall else -math.sin(a) * 0.75),
                mat="leaf" if i % 3 else "leaf_dark",
                segs=12,
                rings=8,
                scale=(0.13, 0.42 if tall else 0.34, 0.05),
            )


def office_chair(pos, rot_y=0.0, tall=False):
    with group(pos, (0, rot_y, 0)):
        box((0.55, 0.1, 0.52), (0, 0.48, 0), mat="black", r=0.04)
        box((0.52, 0.85 if tall else 0.6, 0.08), (0, 0.98 if tall else 0.86, -0.25), (-0.1, 0, 0), mat="black", r=0.04)
        for x in (-0.3, 0.3):  # armrests
            box((0.05, 0.04, 0.3), (x, 0.68, -0.02), mat="black", r=0.015)
            box((0.04, 0.18, 0.04), (x, 0.59, -0.1), mat="black")
        cyl(0.03, 0.03, 0.42, (0, 0.26, 0), mat="metal_dark", segs=10)
        for i in range(5):
            box((0.05, 0.04, 0.32), (0, 0.06, 0), (0, i * math.tau / 5, 0), mat="black", r=0.01)
            a = i * math.tau / 5
            sphere(0.035, (math.sin(a) * 0.3, 0.035, math.cos(a) * 0.3), mat="black", segs=8, rings=6)


def laptop(pos, rot_y):
    with group(pos, (0, rot_y, 0)):
        box((0.5, 0.02, 0.34), mat="metal", r=0.008)
        box((0.5, 0.32, 0.02), (0, 0.16, -0.17), (-0.25, 0, 0), mat="metal", r=0.008)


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
wall("wall_left", (-H, -H - T), (-H, H + T))
side_window("wall_left", -H + T + 0.02, 1.2, 1)
wall("wall_right", (H, MGR["z1"]), (H, H + T))
side_window("wall_right", H - T - 0.02, 2.2, -1)
wall("wall_mgr", (MGR["x1"], -H - T), (MGR["x1"], MGR["z1"] + T))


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

# ---------------------------------------------------------------- join parts into named objects
log(f"joining {sum(len(v) for v in PARTS.values())} parts into {len(PARTS)} objects")
FINAL: dict[str, bpy.types.Object] = {}
for name, parts in PARTS.items():
    for ob in parts:
        for md in list(ob.modifiers):
            with bpy.context.temp_override(object=ob, active_object=ob):
                bpy.ops.object.modifier_apply(modifier=md.name)
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in parts:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if len(parts) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name
    FINAL[name] = ob

# drop faces nobody ever sees (floor slab bottoms) to save texture space
bm = bmesh.new()
bm.from_mesh(FINAL["floor"].data)
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -0.9], context="FACES")
bm.to_mesh(FINAL["floor"].data)
bm.free()

tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in FINAL.values())
log(f"{len(FINAL)} objects, {tris:,} triangles")

# ---------------------------------------------------------------- lighting
log("lighting")
world = bpy.data.worlds.new("sky")
scene.world = world
wnt = _tree(world)
bg = next((n for n in wnt.nodes if n.type == "BACKGROUND"), None)
if bg is None:
    bg = wnt.nodes.new("ShaderNodeBackground")
    wout = next((n for n in wnt.nodes if n.type == "OUTPUT_WORLD"), None) or wnt.nodes.new("ShaderNodeOutputWorld")
    wnt.links.new(bg.outputs["Background"], wout.inputs["Surface"])
bg.inputs["Color"].default_value = hexc("#e9eef6")
bg.inputs["Strength"].default_value = 0.9 * ARGS.exposure

sun_d = bpy.data.lights.new("sun", "SUN")
sun_d.energy = 2.2 * ARGS.exposure
sun_d.angle = math.radians(12)
sun_d.color = (1.0, 0.96, 0.9)
sun = bpy.data.objects.new("sun", sun_d)
COLL.objects.link(sun)
# from front-right-top (three.js (6, 12, 8)) -> Blender (6, -8, 12)
d = Vector((6, -8, 12)).normalized()
sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()

# soft fill from the open front (where the camera is), so cut-away rooms are not dark
fill_d = bpy.data.lights.new("fill", "AREA")
fill_d.energy = 900 * ARGS.exposure
fill_d.size = 14
fill_d.color = (0.97, 0.98, 1.0)
fill = bpy.data.objects.new("fill", fill_d)
COLL.objects.link(fill)
fill.location = (1.8, -9, 7)
fill.rotation_euler = (Vector((1.8, 0, 0.5)) - fill.location).to_track_quat("-Z", "Y").to_euler()

# ---------------------------------------------------------------- render device
scene.render.engine = "CYCLES"
try:
    import addon_utils

    addon_utils.enable("cycles", default_set=True)
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for t in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = t
            prefs.get_devices()
            gpus = [dv for dv in prefs.devices if dv.type == t]
            if gpus:
                for dv in prefs.devices:
                    dv.use = dv.type == t
                scene.cycles.device = "GPU"
                log(f"bake device: GPU {t} {[g.name for g in gpus]}")
                break
        except Exception:
            continue
except Exception as e:
    log(f"GPU setup failed, using CPU: {e}")
scene.cycles.samples = ARGS.samples
scene.cycles.use_denoising = False

# ---------------------------------------------------------------- UV + bake, per texture sheet
SHEETS = {
    "shell": ["floor", "wall_back", "wall_left", "wall_right", "wall_mgr", "glass_frames"],
    "props": [n for n in FINAL if n not in ("floor", "wall_back", "wall_left", "wall_right", "wall_mgr", "glass_frames")],
}


def bake_sheet(sheet: str, names: list[str]) -> bpy.types.Image:
    obs = [FINAL[n] for n in names]
    log(f"[{sheet}] UV unwrap {len(obs)} objects")
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in obs:
        ob.data.uv_layers.new(name="bake")
        ob.data.uv_layers.active = ob.data.uv_layers["bake"]
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004)
    bpy.ops.uv.pack_islands(margin=0.006, rotate=True)
    bpy.ops.object.mode_set(mode="OBJECT")

    def set_target(img: bpy.types.Image) -> None:
        for m in {s.material for ob in obs for s in ob.material_slots if s.material}:
            nt = m.node_tree
            for n in [n for n in nt.nodes if n.name == "BAKE_TARGET"]:
                nt.nodes.remove(n)
            n = nt.nodes.new("ShaderNodeTexImage")
            n.name = "BAKE_TARGET"
            n.image = img
            nt.nodes.active = n

    # Bake ONE joined copy of the sheet's objects. Baking several objects into one image one after the
    # other lets each object's margin fill paint over the islands of the others (first try: green leaf
    # colour on desks). One object = one margin pass, done after all islands exist.
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in obs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.duplicate()
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    for ob in obs:
        ob.hide_render = True  # the copy stands in for them; no coincident surfaces in the ray tracer

    # Two bakes instead of one: lighting alone (noisy, but smooth by nature, so it can be denoised
    # without losing anything) and surface colour alone (sharp, nearly noise-free).
    # final = colour x denoised lighting -> grout lines, wood grain and text stay crisp, noise is gone.
    def bake(passes: set[str], samples: int, label: str) -> np.ndarray:
        img = bpy.data.images.new(f"{sheet}_{label}", ARGS.res, ARGS.res, alpha=False, float_buffer=True)
        set_target(img)
        scene.cycles.samples = samples
        t = time.time()
        bpy.ops.object.bake(type="DIFFUSE", pass_filter=passes, margin=32, use_clear=True, target="IMAGE_TEXTURES")
        log(f"[{sheet}] {label} bake {ARGS.res}px @ {samples} samples: {time.time() - t:.0f}s")
        px = np.empty(ARGS.res * ARGS.res * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        return px.reshape(-1, 4), img

    light, light_img = bake({"DIRECT", "INDIRECT"}, ARGS.samples, "light")
    albedo, _ = bake({"COLOR"}, 16, "albedo")
    for ob in obs:
        ob.hide_render = False
    bpy.data.objects.remove(proxy, do_unlink=True)

    t = time.time()
    light = denoise(light_img)
    log(f"[{sheet}] denoised lighting in {time.time() - t:.0f}s")
    rgb = albedo[:, :3] * light[:, :3]
    w = 1.6  # soft roll-off of highlights (extended Reinhard) so white desks do not clip
    rgb = rgb * (1 + rgb / (w * w)) / (1 + rgb)
    final = np.concatenate([rgb, np.ones((rgb.shape[0], 1), np.float32)], axis=1)
    out = bpy.data.images.new(f"office_{sheet}", ARGS.res, ARGS.res, alpha=False, float_buffer=False)
    out.pixels.foreach_set(final.ravel())
    return out


def denoise(img: bpy.types.Image) -> np.ndarray:
    """Intel Open Image Denoise through Blender's compositor, on the CPU (the GPU compositor crashed
    in the Intel driver on this laptop). Runs in a throwaway scene so nothing else is rendered."""
    ds = bpy.data.scenes.get("denoise") or bpy.data.scenes.new("denoise")
    ds.render.compositor_device = "CPU"
    ds.render.resolution_x = img.size[0]
    ds.render.resolution_y = img.size[1]
    ds.render.resolution_percentage = 100
    ds.render.image_settings.file_format = "OPEN_EXR"
    ds.render.image_settings.color_depth = "32"
    tree = bpy.data.node_groups.new("denoise", "CompositorNodeTree")
    ds.compositing_node_group = tree
    src = tree.nodes.new("CompositorNodeImage")
    src.image = img
    dn = tree.nodes.new("CompositorNodeDenoise")
    tree.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    out = tree.nodes.new("NodeGroupOutput")
    tree.links.new(src.outputs["Image"], dn.inputs["Image"])
    tree.links.new(dn.outputs["Image"], out.inputs[0])
    path = Path(bpy.app.tempdir) / f"denoise_{img.name}.exr"
    ds.render.filepath = str(path)
    bpy.ops.render.render(write_still=True, scene=ds.name)
    res = bpy.data.images.load(str(path))
    px = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
    res.pixels.foreach_get(px)
    bpy.data.images.remove(res)
    return px.reshape(-1, 4)


baked = {s: bake_sheet(s, n) for s, n in SHEETS.items()}

# ---------------------------------------------------------------- swap to baked materials, export
log("export")
for sheet, names in SHEETS.items():
    m = bpy.data.materials.new(f"baked_{sheet}")
    nt = _tree(m)
    b = _bsdf(nt)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = baked[sheet]
    uvn = nt.nodes.new("ShaderNodeUVMap")
    uvn.uv_map = "bake"
    nt.links.new(uvn.outputs["UV"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 1.0
    for n in names:
        ob = FINAL[n]
        ob.data.materials.clear()
        ob.data.materials.append(m)
        for uv in [u for u in ob.data.uv_layers if u.name != "bake"]:
            ob.data.uv_layers.remove(uv)

for ob in bpy.context.selected_objects:
    ob.select_set(False)
for ob in FINAL.values():
    ob.select_set(True)

OUT.parent.mkdir(parents=True, exist_ok=True)
kw = dict(filepath=str(OUT), export_format="GLB", use_selection=True, export_apply=True, export_yup=True,
          export_normals=False, export_texcoords=True, export_materials="EXPORT", export_image_format="WEBP")
try:
    bpy.ops.export_scene.gltf(**kw, export_image_quality=82)
except TypeError:
    bpy.ops.export_scene.gltf(**kw)
if ARGS.blend:
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(__file__).parent / "office.blend"))  # not in public/
log(f"wrote {OUT} ({OUT.stat().st_size / 1024 / 1024:.2f} MB), {tris:,} triangles, objects: {', '.join(FINAL)}")
