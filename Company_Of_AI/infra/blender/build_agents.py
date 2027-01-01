"""Builds the agents as clay characters and renders them for review.

Run: blender -b -P infra/blender/build_agents.py -- <folder for the pictures> [glb|faces|portraits|lineup|soon|iso|<agent> ...]
`faces` writes the small pictures for the toolbar: client/public/agents/<name>.webp, see-through background.
With names behind it (`faces maya dev`) it only writes those.
`portraits` writes big plush pictures to <folder> (agent_portraits.py). Names work here too.
`glb` writes client/public/models/agents.glb, and agents_soon.glb for the ones who do not work in the office yet
(the app does not load that file). They have no arms: the browser draws those, so that a hand can go anywhere
(client/src/modules/office/arm.ts).
`lineup` shows the agents in the office, `soon` the ones who are coming.

Each body is made of simple balls and tubes that are melted together (remesh + smooth), so it looks like clay.
Z is up and the characters look towards -Y. Sizes are in metres, the same as the office.
Arms are lists of points: a new pose only needs new points.
"""
import math
import sys
from itertools import pairwise
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agent_portraits import portraits

REPO = Path(__file__).resolve().parents[2]
BODY_TRIS = 3000  # a whole character must stay under 8k (docs/SPECS.md §7)

COLORS = {
    "rox": "#3F58DB", "riya": "#C3ABF0", "sara": "#F5866D", "karan": "#A9C584",
    "tie": "#F3B844", "blush": "#EE9CC4", "eye": "#141217",
    "maya": "#E8929C", "dev": "#F6CF68", "simran": "#7FB9AC", "headset": "#3A3A40",
}
# Signs with more than one colour are painted per face, so each sign stays one mesh with one material.
PAINT = {
    "blue": "#4C82E8", "red": "#E5604F", "yellow": "#F7C544", "green": "#4FAE6C",
    "cream": "#F6EEDC", "sand": "#CDBB9C", "grey": "#55555E", "ink": "#2A2A30",
}


# ---------- materials ----------
def linear(h):
    c = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c], 1)


def material(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    if name == "painted":
        paint = m.node_tree.nodes.new("ShaderNodeVertexColor")
        paint.layer_name = "Color"
        m.node_tree.links.new(paint.outputs["Color"], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = linear(COLORS[name])
    b.inputs["Roughness"].default_value = 0.15 if name == "eye" else 0.75
    return m


# ---------- shapes ----------
def new_object(bm, name, mat, smooth=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(material(mat))
    for p in me.polygons:
        p.use_smooth = smooth
    return ob


def painted(bm, name, color, smooth=True):
    """Like new_object, in a PAINT colour. `color` can also be a function: middle of a face -> colour name."""
    ob = new_object(bm, name, "painted", smooth)
    layer = ob.data.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
    for p in ob.data.polygons:
        rgba = linear(PAINT[color(p.center) if callable(color) else color])
        for i in p.loop_indices:
            layer.data[i].color = rgba
    return ob


def ball(pos, r, segs=24):
    """An egg: `r` is one size or (x, y, z)."""
    r = (r, r, r) if isinstance(r, (int, float)) else r
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=segs // 2 + 2, radius=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * r[0], v.co.y * r[1], v.co.z * r[2])) + Vector(pos)
    return bm


def pillow(pos, r, square=4, segs=48):
    """A ball pushed towards a box: `square` 2 is a ball, higher has flatter sides."""
    bm = ball((0, 0, 0), 1, segs)
    for v in bm.verts:
        v.co /= sum(abs(c) ** square for c in v.co) ** (1 / square)
        v.co = Vector((v.co.x * r[0], v.co.y * r[1], v.co.z * r[2])) + Vector(pos)
    return bm


def slab(pos, size, corner):
    """A flat plate with round corners, facing +Z. size: (width, height, thickness)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    upright = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-6]
    bmesh.ops.bevel(bm, geom=upright, offset=corner, segments=4, affect="EDGES", profile=0.5)
    rim = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
    bmesh.ops.bevel(bm, geom=rim, offset=size[2] * 0.3, segments=2, affect="EDGES", profile=0.5)
    bmesh.ops.translate(bm, verts=bm.verts, vec=Vector(pos))
    return bm


def curve(points, steps=10):
    """A smooth line through (x, y, z, radius) points."""
    p = [Vector(q) for q in points]
    p = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1 : i + 3]
        for k in range(steps):
            t = k / steps
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return [*out, p[-2]]


def tube(points, segs=10, steps=8):
    """A round tube along the points, closed with round ends."""
    pts = curve(points, steps)
    bm = bmesh.new()
    rings = []
    side = None
    for i, q in enumerate(pts):
        ahead = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).to_3d().normalized()
        if side is None:
            side = ahead.orthogonal().normalized()
        side = (side - ahead * side.dot(ahead)).normalized()
        up = ahead.cross(side)
        rings.append([bm.verts.new(q.to_3d() + (side * math.cos(a) + up * math.sin(a)) * max(q.w, 0.001))
                      for a in (math.tau * k / segs for k in range(segs))])
    for a, b in pairwise(rings):
        for k in range(segs):
            bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    for q in (pts[0], pts[-1]):
        add(bm, ball(q.to_3d(), max(q.w, 0.001), segs))
    return bm


def lathe(profile, depth=1.0, segs=40):
    """A vase: spins (z, radius) points around the middle. `depth` flattens it from front to back."""
    pts = curve([(r, 0, z, 0) for z, r in profile], 8)
    bm = bmesh.new()
    rings = [[bm.verts.new((q.x * math.cos(a), q.x * math.sin(a) * depth, q.z))
              for a in (math.tau * k / segs for k in range(segs))] for q in pts]
    for a, b in pairwise(rings):
        for k in range(segs):
            bm.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    return bm


def add(bm, other):
    me = bpy.data.meshes.new("tmp")
    other.to_mesh(me)
    other.free()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    return bm


def clay(name, mat, parts, tris, voxel=0.014, soft=14):
    """Melts the parts into one soft shape with about `tris` triangles."""
    bm = bmesh.new()
    for p in parts:
        add(bm, p)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = new_object(bm, name, mat)
    for kind, values in (
        ("REMESH", {"mode": "VOXEL", "voxel_size": voxel, "use_smooth_shade": True}),
        ("SMOOTH", {"factor": 0.5, "iterations": soft}),
    ):
        m = ob.modifiers.new(kind, kind)
        for k, v in values.items():
            setattr(m, k, v)
    bake_modifiers(ob)
    count = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    m = ob.modifiers.new("DECIMATE", "DECIMATE")
    m.ratio = min(1, tris / count)
    bake_modifiers(ob)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def bake_modifiers(ob):
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    ob.modifiers.clear()
    ob.data = me


# ---------- things that lie on the surface ----------
class Skin:
    """Finds the front of a shape, so eyes, cheeks and tie sit exactly on it."""

    def __init__(self, ob):
        self.tree = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())

    def at(self, x, z, lift=0.0):
        hit, normal, *_ = self.tree.ray_cast(Vector((x, -3, z)), Vector((0, 1, 0)))
        if hit is None:
            raise ValueError(f"nothing at x={x} z={z}")
        return hit + normal * lift, normal

    def dot(self, name, mat, x, z, r, flat):
        """A button on the skin. r: (half width, half height)."""
        pos, normal = self.at(x, z)
        ob = new_object(ball((0, 0, 0), (r[0], r[1], min(r) * flat), 16), name, mat)
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = normal.to_track_quat("Z", "Y")
        ob.location = pos
        return ob

    def eyes(self, who, left, right, r=0.032):
        for n, (x, z) in (("r", left), ("l", right)):  # their right eye is on our left
            self.dot(f"{who}_eye_{n}", "eye", x, z, (r, r * 1.15), 0.6)

    def cloth(self, name, mat, rows, lift=0.008, columns=6):
        """A strip of cloth on the front. rows: (z, half width)."""
        bm = bmesh.new()
        grid = [[bm.verts.new(self.at(w * (2 * c / columns - 1), z, lift)[0]) for c in range(columns + 1)] for z, w in rows]
        for a, b in pairwise(grid):
            for c in range(columns):
                bm.faces.new((a[c], b[c], b[c + 1], a[c + 1]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        ob = new_object(bm, name, mat)
        for kind, values in (("SOLIDIFY", {"thickness": 0.026, "offset": 0}), ("BEVEL", {"width": 0.008, "segments": 2})):
            m = ob.modifiers.new(kind, kind)
            for k, v in values.items():
                setattr(m, k, v)
        bake_modifiers(ob)
        return ob


def feet(who, x, r):
    """Two short feet, each its own object so it can step. r: (half width, half depth, half height)."""
    for side, n in ((1, "l"), (-1, "r")):
        parts = [ball((side * x, -0.03, r[2]), r), ball((side * x, 0, r[2] * 1.9), (r[0] * 0.82, r[1] * 0.75, r[2]))]
        clay(f"{who}_foot_{n}", who, parts, 320, 0.012, 6)


def arm(who, side, points):
    """One soft mitten. It is its own object, so it can move without the body."""
    clay(f"{who}_arm", who, [tube([(side * x, y, z, r) for x, y, z, r in points], 16, 6)], 560, 0.01, 6)


# ---------- the agents: one soft shape, two eyes, and one sign that says who it is ----------
def rox():
    """Manager: the biggest. Sign: a tie."""
    feet("rox", 0.26, (0.155, 0.19, 0.07))
    skin = Skin(clay("rox_body", "rox", [
        lathe([(0.09, 0.22), (0.15, 0.38), (0.26, 0.5), (0.42, 0.565), (0.62, 0.555), (0.83, 0.515), (1.02, 0.45), (1.16, 0.345), (1.25, 0.2), (1.285, 0.03)], 0.8),
    ], BODY_TRIS))
    for s in (-1, 1):
        arm("rox", s, [(0.45, -0.06, 0.74, 0.075), (0.48, -0.2, 0.6, 0.1), (0.4, -0.345, 0.47, 0.115)])
    skin.eyes("rox", (-0.19, 0.93), (0.19, 0.93), 0.036)
    skin.cloth("rox_tie", "tie", [(0.74, 0.05), (0.725, 0.056), (0.68, 0.036), (0.665, 0.034), (0.65, 0.04), (0.55, 0.062), (0.44, 0.08), (0.4, 0.084), (0.375, 0.06), (0.335, 0.006)])


def riya():
    """PM: a tall drop with a curl. Sign: blush on her cheeks."""
    feet("riya", 0.15, (0.13, 0.165, 0.062))
    skin = Skin(clay("riya_body", "riya", [
        lathe([(0.09, 0.14), (0.15, 0.25), (0.28, 0.375), (0.44, 0.44), (0.62, 0.41), (0.82, 0.315), (1.01, 0.225), (1.14, 0.15), (1.2, 0.1)], 0.84),
        tube([(-0.01, 0, 1.0, 0.2), (-0.015, 0, 1.18, 0.135), (0.02, 0, 1.31, 0.1), (0.11, 0, 1.37, 0.077), (0.195, 0, 1.33, 0.064), (0.21, 0, 1.25, 0.066)], 16),
    ], BODY_TRIS + 800))
    for s in (-1, 1):
        arm("riya", s, [(0.33, -0.1, 0.63, 0.055), (0.26, -0.28, 0.51, 0.078), (0.1, -0.375, 0.435, 0.088)])
    skin.eyes("riya", (-0.125, 0.82), (0.125, 0.82))
    for s in (-1, 1):
        skin.dot("riya_blush", "blush", s * 0.2, 0.735, (0.046, 0.03), 0.16)


def sara():
    """GTM: a soft pear, waving. Sign: two leaves on top."""
    feet("sara", 0.17, (0.135, 0.17, 0.064))
    skin = Skin(clay("sara_body", "sara", [
        lathe([(0.09, 0.2), (0.13, 0.33), (0.24, 0.445), (0.38, 0.475), (0.53, 0.435), (0.68, 0.355), (0.82, 0.285), (0.94, 0.215), (1.02, 0.12), (1.045, 0.03)], 0.86),
    ], BODY_TRIS))
    arm("sara", -1, [(0.41, -0.1, 0.55, 0.06), (0.4, -0.27, 0.45, 0.085), (0.28, -0.385, 0.38, 0.095)])
    arm("sara", 1, [(0.4, -0.04, 0.5, 0.06), (0.54, -0.1, 0.59, 0.075), (0.61, -0.13, 0.76, 0.088)])
    skin.eyes("sara", (-0.125, 0.75), (0.125, 0.75), 0.034)
    clay("sara_leaves", "sara", [
        tube([(s * x, 0, z, r) for x, z, r in ((0, 1.0, 0.045), (0.03, 1.07, 0.042), (0.09, 1.15, 0.08), (0.165, 1.21, 0.098), (0.255, 1.255, 0.05))], 16)
        for s in (-1, 1)
    ], 700, 0.011, 6)


def karan():
    """Researcher: a small soft triangle in a cap. Sign: round glasses."""
    feet("karan", 0.18, (0.125, 0.15, 0.057))
    skin = Skin(clay("karan_body", "karan", [
        lathe([(0.09, 0.24), (0.12, 0.36), (0.19, 0.45), (0.28, 0.46), (0.4, 0.415), (0.54, 0.36), (0.68, 0.3), (0.8, 0.23), (0.88, 0.15), (0.92, 0.03)], 0.84),
    ], BODY_TRIS - 800, 0.011, 10))
    for s in (-1, 1):
        arm("karan", s, [(0.34, -0.08, 0.46, 0.05), (0.34, -0.23, 0.36, 0.07), (0.25, -0.34, 0.3, 0.08)])
    skin.eyes("karan", (-0.12, 0.6), (0.12, 0.6), 0.03)

    def lens(x, z):  # the glasses bend around the head and lean back with it
        return x, -0.33 + max(abs(x) - 0.02, 0) * 0.35 + (z - 0.6) * 0.4, z

    for s in (-1, 1):
        ring = [(*lens(s * 0.122 + 0.094 * math.cos(a), 0.6 + 0.094 * math.sin(a)), 0.0125) for a in (math.tau * k / 24 for k in range(25))]
        painted(tube(ring, 8, 1), "karan_glasses", "ink")
        painted(tube([(*lens(s * 0.216, 0.61), 0.01), (s * 0.31, -0.14, 0.61, 0.01), (s * 0.34, 0.0, 0.61, 0.01)], 8, 4), "karan_glasses", "ink")
    painted(tube([(*lens(x, 0.61 + 0.008 * (x == 0)), 0.0105) for x in (-0.03, 0, 0.03)], 8, 3), "karan_glasses", "ink")

    dome, peak, band = cap(0.27, 0.25, 0.23, 24)
    # worn a little crooked, with the peak towards his right
    on_head = Matrix.Translation((0, -0.01, 0.8)) @ Matrix.Rotation(math.radians(-9), 4, "Y") @ Matrix.Rotation(math.radians(7), 4, "X") @ Matrix.Rotation(math.radians(-38), 4, "Z")
    for bm in (dome, peak, band, ball((0, 0, 0.23), (0.024, 0.024, 0.014), 12)):
        painted(bm, "karan_cap", "sand").data.transform(on_head)


def maya():
    """Customer success: a soft cloud. Sign: a headset with a microphone."""
    feet("maya", 0.24, (0.15, 0.18, 0.066))
    skin = Skin(clay("maya_body", "maya", [
        ball((0, 0, 0.37), (0.5, 0.38, 0.28), 40),
        ball((0, 0, 0.74), (0.37, 0.36, 0.35), 40),
        ball((-0.36, 0, 0.46), (0.255, 0.33, 0.265), 40),
        ball((0.36, 0, 0.46), (0.255, 0.33, 0.265), 40),
    ], BODY_TRIS, 0.014, 22))
    for s in (-1, 1):
        arm("maya", s, [(0.45, -0.12, 0.5, 0.065), (0.43, -0.28, 0.43, 0.092), (0.31, -0.39, 0.37, 0.105)])
    skin.eyes("maya", (-0.135, 0.72), (0.135, 0.72), 0.034)
    ear = Vector((0.375, -0.06, 0.79))
    pad = new_object(ball((0, 0, 0), (0.05, 0.085, 0.095), 20), "maya_headset", "headset")
    pad.location, pad.rotation_euler = ear, (0, math.radians(-6), math.radians(-14))
    mic = skin.at(0.18, 0.555, 0.045)[0]
    bend = skin.at(0.3, 0.62, 0.05)[0]
    new_object(tube([(*(ear + Vector((0, -0.06, -0.05))), 0.014), (*bend, 0.013), (*mic, 0.013)], 8, 6), "maya_headset", "headset")
    new_object(ball(mic, (0.04, 0.028, 0.028), 14), "maya_headset", "headset")


def cap(wide, deep, high, segs=32):
    """The shapes of a baseball cap: dome, a short, slightly drooping peak in front, and the band around the head."""
    dome = bmesh.new()
    rings = [[dome.verts.new((wide * math.cos(t) * math.cos(a), deep * math.cos(t) * math.sin(a), high * math.sin(t)))
              for a in (math.tau * k / segs for k in range(segs))] for t in (math.radians(d) for d in (-20, 0, 20, 40, 60, 80))]
    for a, b in pairwise(rings):
        for k in range(segs):
            dome.faces.new((a[k], a[(k + 1) % segs], b[(k + 1) % segs], b[k]))
    dome.faces.new(rings[-1])
    peak = bmesh.new()
    rows = []
    for k in range(17):
        a = math.radians(200 + 140 * k / 16)
        out = 0.03 + 0.15 * math.sin(math.pi * k / 16) ** 0.7
        rows.append([peak.verts.new(((wide + out * f * 0.55) * math.cos(a), (deep + out * f) * math.sin(a), 0.012 - 0.3 * out * f * f)) for f in (0, 0.35, 0.7, 1)])
    for a, b in pairwise(rows):
        for k in range(3):
            peak.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
    bmesh.ops.recalc_face_normals(peak, faces=peak.faces)
    bmesh.ops.solidify(peak, geom=peak.faces[:], thickness=0.022)
    bmesh.ops.recalc_face_normals(peak, faces=peak.faces)
    band = tube([(wide * 1.005 * math.cos(a), deep * 1.005 * math.sin(a), 0, 0.017) for a in (math.tau * k / 36 for k in range(37))], 8, 1)
    return dome, peak, band


def dev():
    """Engineer (SRE): a soft cube. Sign: a cap in four colours with a propeller."""
    feet("dev", 0.27, (0.155, 0.18, 0.066))
    skin = Skin(clay("dev_body", "dev", [pillow((0, 0, 0.585), (0.54, 0.4, 0.5), 3.6)], BODY_TRIS))
    for s in (-1, 1):
        arm("dev", s, [(0.46, -0.1, 0.53, 0.065), (0.45, -0.28, 0.45, 0.092), (0.33, -0.4, 0.385, 0.105)])
    skin.eyes("dev", (-0.18, 0.8), (0.18, 0.8), 0.036)

    def panel(p):  # eight panels, four colours
        return ("blue", "red", "yellow", "green")[int((math.atan2(p.y, p.x) % math.tau) / (math.tau / 8)) % 4]

    high = 0.26
    dome, peak, band = cap(0.36, 0.32, high)
    blades = []
    for side, color in ((1, "red"), (-1, "yellow")):
        blade = ball((0, 0, 0), (0.105, 0.042, 0.012), 16)
        bmesh.ops.rotate(blade, verts=blade.verts, matrix=Matrix.Rotation(side * math.radians(24), 3, "X"))
        bmesh.ops.translate(blade, verts=blade.verts, vec=(side * 0.105, 0, high + 0.085))
        blades.append((blade, color))
    parts = [(dome, panel), (peak, "blue"), (band, "blue"),
             (tube([(0, 0, high - 0.02, 0.014), (0, 0, high + 0.085, 0.012)], 8, 2), "blue"),
             (ball((0, 0, high + 0.09), 0.027, 12), "green"), *blades]
    on_head = Matrix.Translation((0, -0.04, 1.075)) @ Matrix.Rotation(math.radians(2), 4, "Y") @ Matrix.Rotation(math.radians(4), 4, "X")
    for bm, color in parts:
        painted(bm, "dev_cap", color).data.transform(on_head)


def simran():
    """RevOps and finance: a tall egg. Sign: a calculator in her left hand."""
    feet("simran", 0.23, (0.145, 0.175, 0.066))
    skin = Skin(clay("simran_body", "simran", [
        lathe([(0.08, 0.2), (0.13, 0.33), (0.25, 0.46), (0.42, 0.52), (0.6, 0.515), (0.78, 0.468), (0.94, 0.38), (1.06, 0.265), (1.13, 0.15), (1.16, 0.03)], 0.8),
    ], BODY_TRIS))
    arm("simran", -1, [(0.44, -0.1, 0.55, 0.062), (0.43, -0.28, 0.46, 0.09), (0.31, -0.4, 0.39, 0.102)])
    arm("simran", 1, [(0.45, -0.1, 0.55, 0.062), (0.49, -0.29, 0.45, 0.09), (0.4, -0.46, 0.42, 0.1)])
    skin.eyes("simran", (-0.155, 0.87), (0.155, 0.87), 0.034)

    pos, normal = skin.at(0.255, 0.545, 0.06)
    held = Matrix.Translation(pos) @ normal.to_track_quat("Z", "Y").to_matrix().to_4x4() @ Matrix.Rotation(math.radians(-12), 4, "Z")
    parts = [(slab((0, 0, 0), (0.22, 0.29, 0.05), 0.035), "cream"), (slab((0, 0.08, 0.024), (0.155, 0.07, 0.014), 0.012), "grey")]
    parts += [(ball((x, y, 0.024), (0.028, 0.028, 0.014), 12), "grey") for x in (-0.045, 0.045) for y in (-0.015, -0.09)]
    for bm, color in parts:
        painted(bm, "simran_calculator", color).data.transform(held)


# name: (build it, x in the line-up picture, height)
AGENTS = {"rox": (rox, -1.62, 1.28), "riya": (riya, -0.45, 1.44), "sara": (sara, 0.62, 1.32), "karan": (karan, 1.72, 1.05)}
SOON = {"maya": (maya, -1.4, 1.09), "dev": (dev, 0, 1.38), "simran": (simran, 1.35, 1.16)}  # not in the office yet
EVERYONE = AGENTS | SOON


def show_only(names):
    for who in EVERYONE:
        for ob in bpy.data.objects[who].children:
            ob.hide_render = who not in names


# ---------- pictures ----------
def light_and_floor():
    s = bpy.context.scene
    world = bpy.data.worlds.new("w")
    s.world = world
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value, bg.inputs[1].default_value = (1, 0.95, 0.9, 1), 0.72
    bm = bmesh.new()  # floor that curves up into a wall
    line = [(-30, 0), (3, 0), (4, 0.15), (4.8, 0.8), (5.2, 2), (5.2, 9)]
    rows = [[bm.verts.new((x, y, z)) for x in (-14, 14)] for y, z in line]
    for a, b in pairwise(rows):
        bm.faces.new((a[0], a[1], b[1], b[0]))
    COLORS["floor"] = "#F6E6D6"
    new_object(bm, "floor", "floor")
    for pos, size, power in (((-3.5, -4, 5), 3.5, 170), ((4.5, -3, 3), 4, 45), ((0, 3.5, 5), 3, 110)):
        lamp = bpy.data.lights.new("lamp", "AREA")
        lamp.size, lamp.energy = size, power
        ob = bpy.data.objects.new("lamp", lamp)
        bpy.context.collection.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (Vector((0, 0, 0.8)) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def render(path, eye, look, width, size, samples=20):
    s = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    bpy.context.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale = "ORTHO", width
    cam.location = eye
    cam.rotation_euler = (Vector(look) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    s.camera = cam
    s.render.engine = "CYCLES"
    s.cycles.samples, s.cycles.use_denoising = samples, True
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d.type == kind
            s.cycles.device = "GPU"
            break
    s.view_settings.view_transform = "Standard"
    s.render.resolution_x, s.render.resolution_y = size
    s.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


# what the toolbar pictures show: (height of the middle, width of the picture)
FACES = {"rox": (0.85, 1.02), "riya": (0.98, 0.95), "sara": (0.86, 1.08), "karan": (0.66, 0.96),
         "maya": (0.63, 1.3), "dev": (0.89, 1.26), "simran": (0.72, 1.12)}


def faces(names):
    folder = REPO / "client/public/agents"
    folder.mkdir(exist_ok=True)
    s = bpy.context.scene
    s.render.film_transparent = True
    s.render.image_settings.file_format, s.render.image_settings.quality = "WEBP", 90
    s.render.image_settings.color_mode = "RGBA"
    bpy.data.objects["floor"].hide_render = True
    for who in names:
        z, width = FACES[who]
        bpy.data.objects[who].location.x = 0
        show_only([who])
        for ob in bpy.data.objects[who].children:
            ob.hide_render = "_arm" in ob.name  # only the face
        render(folder / f"{who}.webp", (0, -8, z + 0.5), (0, 0, z), width, (160, 160))


def export(names, file):
    """One .glb: agent > body, eyes, feet and sign. Turning is baked in, so "up" is up for every part."""
    bpy.ops.object.select_all(action="DESELECT")
    for who in names:
        root = bpy.data.objects[who]
        root.location.x = 0
        signs = []
        for ob in list(root.children):
            if ob.name.startswith(f"{who}_arm"):
                bpy.data.objects.remove(ob)
                continue
            turn = ob.matrix_basis.to_3x3().to_4x4()
            ob.data.transform(turn)
            ob.matrix_basis = Matrix.Translation(ob.location)
            if not ob.name.startswith((f"{who}_body", f"{who}_eye", f"{who}_foot")):
                signs.append(ob)
        if len(signs) > 1:
            with bpy.context.temp_override(active_object=signs[0], selected_editable_objects=signs):
                bpy.ops.object.join()
        signs[0].name = f"{who}_sign"
        for ob in (root, *root.children):
            ob.select_set(True)
    out = REPO / "client/public/models" / file
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", use_selection=True, export_apply=True, export_yup=True, export_texcoords=False)
    print(f"AGENT {file}: {out.stat().st_size // 1024} KB", flush=True)


def main():
    out, *want = sys.argv[sys.argv.index("--") + 1 :]
    out = Path(out)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name, (build, x, _) in EVERYONE.items():
        before = set(bpy.data.objects)
        build()
        root = bpy.data.objects.new(name, None)
        bpy.context.collection.objects.link(root)
        tris = 0
        for ob in set(bpy.data.objects) - before - {root}:
            if ob.name.startswith("probe"):
                bpy.data.objects.remove(ob)
                continue
            ob.parent = root
            tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
        root.location.x = x
        print(f"AGENT {name}: {tris} triangles", flush=True)
    if "portraits" not in want:
        bpy.ops.wm.save_as_mainfile(filepath=str(REPO / "infra/blender/agents.blend"), compress=True)
    if "glb" in want:
        export(AGENTS, "agents.glb")
        export(SOON, "agents_soon.glb")
        return
    light_and_floor()
    named = [who for who in EVERYONE if who in want]
    if "faces" in want:
        faces(named or list(EVERYONE))
        return
    if "portraits" in want:
        portraits(named or list(EVERYONE), out, show_only, render, "draft" in want)
        return
    for picture, names in (("lineup", AGENTS), ("soon", SOON)):
        if picture in want:
            show_only(names)
            render(out / f"agents_{picture}.png", (0, -10, 1.3), (0.05, 0, 0.7), 4.7, (1200, 600))
    if "iso" in want:
        show_only(AGENTS)
        render(out / "agents_iso.png", (7, -7, 6.5), (0.1, 0, 0.65), 4.8, (900, 540))
    for who in named:
        _, x, h = EVERYONE[who]
        show_only([who])
        render(out / f"agents_{who}.png", (x + 3.5, -9, 2.4), (x, 0, h * 0.5), h * 1.25, (800, 800))


main()
