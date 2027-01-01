"""The alternatives a user can pick: how each one is modelled.

Same rules as infra/blender/office_lib.py: metres, y is up, +z is the front. Every item stands on (0, 0, 0)
of its slot; paintings hang with their middle on it. ITEMS at the bottom says which item fits which slot.
"""
import math
import random

import bmesh
import office_lib as lib
from mathutils import Vector
from office_lib import _obj, box, cyl, group, laptop, plane, sphere

# The bakes are shown without the usual screen curve, which makes colours darker and stronger than their code.
# So here a colour is written the way it should LOOK, and `screen` finds the material colour for it.
def screen(color):
    out = "#"
    for i in (1, 3, 5):
        v = int(color[i : i + 2], 16) / 255 * 0.8
        out += f"{round(255 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)):02x}"
    return out


for name, color, rough in [
    ("terracotta", "#c9775a", 0.7), ("terracotta_soft", "#dc9c84", 0.9), ("boucle", "#efe8dc", 1.0), ("boucle_shade", "#dccfbd", 1.0),
    ("sage_fabric", "#94a78c", 1.0), ("sage_deep", "#7a8f74", 1.0), ("mustard", "#ddaa52", 0.9), ("rose", "#e3aaa8", 0.9),
    ("lilac_soft", "#b3a4dc", 0.8), ("sky", "#a9c4e2", 0.8), ("sky_deep", "#6484b8", 0.8), ("sand", "#e6d8c4", 0.9), ("peach", "#f2c9a8", 0.9),
    ("plum", "#7d628f", 0.9), ("olive", "#7f9268", 0.7), ("olive_light", "#a2b187", 0.7), ("olive_dark", "#5d7050", 0.7),
    ("monstera", "#3f7d47", 0.6), ("monstera_light", "#5f9a58", 0.6), ("snake", "#3f6e4c", 0.6), ("snake_edge", "#c3c274", 0.6),
    ("bark", "#7d6350", 0.9), ("safe", "#43587f", 0.4), ("safe_door", "#50689a", 0.4), ("charcoal", "#42454d", 0.6), ("gold", "#dcae55", 0.35),
    ("rug_cream", "#cdbfab", 1.0), ("rug_line", "#c08d72", 1.0), ("rug_blue", "#8c9fbe", 1.0),
    ("water", "#a8dcea", 0.5), ("water_deep", "#74b9d4", 0.5), ("fish", "#f28a3c", 0.5), ("coffee", "#5a3a28", 0.4),
]:
    lib.flat(name, screen(color), rough)

TAU = math.tau


# ---------- shapes ----------
def smooth(ob):
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def soft(size, pos=(0, 0, 0), rot=(0, 0, 0), mat="boucle", r=0.08):
    """A cushion: a box with big round edges."""
    return smooth(box(size, pos, rot, mat, r=r, segs=4))


def loft(rings, mat, pos=(0, 0, 0), rot=(0, 0, 0), closed=False, caps=True):
    """Skin over rings of points."""
    bm = bmesh.new()
    rows = [[bm.verts.new(p) for p in ring] for ring in rings]
    pairs = list(zip(rows, rows[1:], strict=False)) + ([(rows[-1], rows[0])] if closed else [])
    for a, b in pairs:
        for k in range(len(a)):
            bm.faces.new((a[k], a[(k + 1) % len(a)], b[(k + 1) % len(a)], b[k]))
    if caps and not closed:
        bm.faces.new(rows[0][::-1])
        bm.faces.new(rows[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return smooth(_obj(bm, mat, pos, rot, 1.0))


def tube(points, radius, mat, closed=False, segs=8, pos=(0, 0, 0), rot=(0, 0, 0)):
    """A round tube along points. `radius` is a number, or a function of 0..1 along the tube."""
    pts = [Vector(p) for p in points]
    n = len(pts)
    side = None
    rings = []
    for i, p in enumerate(pts):
        ahead = (pts[(i + 1) % n] - pts[i - 1]) if closed else (pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)])
        ahead.normalize()
        side = ahead.orthogonal() if side is None else side - ahead * side.dot(ahead)
        side.normalize()
        up = ahead.cross(side)
        r = radius(i / max(n - 1, 1)) if callable(radius) else radius
        rings.append([p + (side * math.cos(a) + up * math.sin(a)) * r for a in (TAU * k / segs for k in range(segs))])
    return loft(rings, mat, pos, rot, closed)


def bend(a, b, c, steps=8):
    """Points on a soft curve from a to c, pulled towards b."""
    a, b, c = Vector(a), Vector(b), Vector(c)
    return [a * (1 - t) ** 2 + b * 2 * t * (1 - t) + c * t * t for t in (i / steps for i in range(steps + 1))]


def arc_block(r_in, r_out, y0, y1, start, end, mat, edge=0.09, steps=28):
    """A curved sofa part: a round-edged block that follows a circle. Angles in degrees, 0 is +z, 90 is +x."""
    mid_r, mid_y, half_r, half_y = (r_in + r_out) / 2, (y0 + y1) / 2, (r_out - r_in) / 2, (y1 - y0) / 2
    edge = min(edge, half_r - 0.005, half_y - 0.005)

    def section(inset):
        out = []
        e = max(edge - inset, 0.004)
        for cx, cy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
            for k in range(5):
                a = math.radians(a0 + k * 22.5)
                out.append((cx * (half_r - inset - e) + e * math.cos(a), cy * (half_y - inset - e) + e * math.sin(a)))
        return out

    turn = math.degrees(edge / mid_r)
    # round ends: the section gets smaller towards both ends
    head = [(start + turn * (1 - math.cos(t)), edge * (1 - math.sin(t))) for t in (0, 0.4, 0.8, 1.2, math.pi / 2)]
    tail = [(end - (a - start), inset) for a, inset in reversed(head)]
    body = [(start + turn + (end - start - 2 * turn) * i / steps, 0) for i in range(1, steps)]
    rings = []
    for a, inset in [*head, *body, *tail]:
        s, c = math.sin(math.radians(a)), math.cos(math.radians(a))
        rings.append([((mid_r + x) * s, mid_y + y, (mid_r + x) * c) for x, y in section(inset)])
    return loft(rings, mat)


def shape(points, mat, z=0.0, thick=0.0):
    """A flat shape facing +z, from its outline."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((x, y, z)) for x, y in points])
    face.normal_update()
    if face.normal.z < 0:
        face.normal_flip()
    if thick:
        up = bmesh.ops.extrude_face_region(bm, geom=[face])
        bmesh.ops.translate(bm, verts=[v for v in up["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, 0, thick))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    return _obj(bm, mat, (0, 0, 0), (0, 0, 0), 1.0)


def slab(outline, y, thick, mat, r=0.015):
    """A table top from an outline seen from above: list of (x, z)."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((x, y, z)) for x, z in outline])
    up = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, verts=[v for v in up["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0, thick, 0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    rim = [e for e in bm.edges if abs(e.verts[0].co.y - e.verts[1].co.y) < 1e-6]
    bmesh.ops.bevel(bm, geom=rim, offset=r, segments=3, affect="EDGES", profile=0.5)
    return _obj(bm, mat, (0, 0, 0), (0, 0, 0), 1.0)


def pebble(a, b, power=2.6, wobble=0.0, n=48):
    """An outline between an oval and a rectangle."""
    out = []
    for k in range(n):
        t = TAU * k / n
        c, s = math.cos(t), math.sin(t)
        grow = 1 + wobble * math.sin(2 * t + 0.6) + wobble * 0.6 * math.cos(3 * t)
        out.append((a * grow * math.copysign(abs(c) ** (2 / power), c), b * grow * math.copysign(abs(s) ** (2 / power), s)))
    return out


def leaf(length, width, mat, pos, tilt, droop=0.3, split=False, fold=0.12, rows=10):
    """One leaf that grows outward (+z). tilt 0 points up, 90 lies flat. `split` cuts it like a monstera."""
    bm = bmesh.new()
    if split:
        rows = 26
    grid = []
    for i in range(rows + 1):
        t = i / rows
        w = width / 2 * math.sin(math.pi * min(1, t**0.62 * 0.97 + 0.03)) ** 0.75
        if split and i in (8, 13, 18, 22):  # the cuts between the fingers
            w *= 0.42
        y, z = length * t, droop * length * t * t
        # a heart shape: the outer edge starts a little behind the stem
        back = 0.16 * length * (1 - t) ** 3 if split else 0
        grid.append([bm.verts.new((w * f, y - back * abs(f), z + fold * w * (1 - abs(f)) * -1)) for f in (-1, -0.5, 0, 0.5, 1)])
    for a, b in zip(grid, grid[1:], strict=False):
        for k in range(4):
            bm.faces.new((a[k], a[k + 1], b[k + 1], b[k]))
    bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.008)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return smooth(_obj(bm, mat, pos, (math.radians(tilt), 0, 0), 1.0))


def ribs(r, y, h, count, mat, thick=0.02):
    for k in range(count):
        a = TAU * k / count
        cyl(thick, thick, h, (math.sin(a) * r, y, math.cos(a) * r), mat=mat, segs=8)


def small_book_stack(pos, mats=("navy", "terracotta", "cream"), turn=0.3):
    with group(pos, (0, turn, 0)):
        for i, m in enumerate(mats):
            box((0.3 - i * 0.03, 0.035, 0.21 - i * 0.015), (0, 0.018 + i * 0.036, 0), (0, i * 0.18, 0), mat=m, r=0.006)


def vase(pos, mat="terracotta", scale=1.0):
    with group(pos, scale=scale):
        profile = [(0.05, 0), (0.085, 0.05), (0.095, 0.11), (0.07, 0.18), (0.035, 0.23), (0.04, 0.26)]
        loft([[(r * math.sin(TAU * k / 20), y, r * math.cos(TAU * k / 20)) for k in range(20)] for r, y in profile], mat)
        for a, h in ((0.3, 0.3), (2.4, 0.36), (4.3, 0.27)):
            tip = (math.sin(a) * 0.12, 0.26 + h, math.cos(a) * 0.12)
            tube(bend((0, 0.2, 0), (0, 0.26 + h * 0.6, 0), tip, 5), 0.005, "bark", segs=5)
            sphere(0.032, tip, mat="sand", segs=8, rings=6, scale=(1, 1.7, 1))


# ---------- plants (and one sculpture) ----------
def monstera():
    """Big split leaves in a ribbed white pot on oak legs."""
    cyl(0.235, 0.235, 0.4, (0, 0.32, 0), mat="pot", segs=32, bevel=0.015)
    ribs(0.235, 0.32, 0.38, 30, "pot", 0.02)
    cyl(0.215, 0.215, 0.02, (0, 0.515, 0), mat="bark", segs=24)
    for k in range(4):
        a = TAU * (k + 0.5) / 4
        cyl(0.022, 0.016, 0.24, (math.sin(a) * 0.19, 0.11, math.cos(a) * 0.19), mat="wood", segs=10)
    leaves = [(0.2, 0.30, 0.98, 74), (1.5, 0.33, 0.86, 84), (2.7, 0.27, 1.05, 70), (3.9, 0.33, 0.9, 82), (5.2, 0.3, 1.0, 76),
              (0.9, 0.14, 1.27, 52), (3.2, 0.13, 1.33, 46), (5.0, 0.15, 1.2, 56), (2.1, 0.36, 0.7, 98), (4.6, 0.36, 0.68, 100), (6.0, 0.36, 0.7, 98)]
    for i, (a, out, y, tilt) in enumerate(leaves):
        with group((0, 0, 0), (0, a, 0)):
            tube(bend((0, 0.5, 0.02), (0, y, out * 0.25), (0, y, out), 6), 0.011, "monstera_light", segs=6)
            leaf(0.44 if i < 8 else 0.36, 0.44 if i < 8 else 0.36, "monstera" if i % 3 else "monstera_light", (0, y, out - 0.03), tilt, 0.35, split=True)


def olive_tree():
    """A small olive tree: thin trunk, airy round crown, terracotta pot."""
    profile = [(0.19, 0), (0.25, 0.04), (0.27, 0.2), (0.255, 0.38), (0.24, 0.42), (0.21, 0.42), (0.2, 0.37)]
    loft([[(r * math.sin(TAU * k / 32), y, r * math.cos(TAU * k / 32)) for k in range(32)] for r, y in profile], "terracotta")
    cyl(0.2, 0.2, 0.02, (0, 0.38, 0), mat="bark", segs=24)
    top = Vector((0.03, 0.98, 0))
    tube(bend((-0.02, 0.36, 0), (-0.09, 0.7, 0.02), top, 8), lambda t: 0.034 - 0.012 * t, "bark")
    rng = random.Random(4)
    middle, size = Vector((0.02, 1.27, 0)), Vector((0.37, 0.34, 0.37))
    for k in range(7):
        a = TAU * k / 7
        end = middle + Vector((math.sin(a) * size.x * 0.75, (k % 3 - 1) * 0.14 + 0.05, math.cos(a) * size.z * 0.75))
        tube(bend(top, (top + end) / 2 + Vector((0, 0.08, 0)), end, 4), 0.011, "bark", segs=5)
    # leaves sit near the outside of the crown, each pointing outward and up
    bms = {m: bmesh.new() for m in ("olive", "olive_light", "olive_dark")}
    for _ in range(330):
        d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
        depth = rng.uniform(0.5, 1.0)
        p = middle + Vector((d.x * size.x, d.y * size.y, d.z * size.z)) * depth
        ahead = (d + Vector((0, 0.5, 0)) + Vector([rng.uniform(-0.6, 0.6) for _ in range(3)])).normalized()
        side = ahead.cross(Vector((rng.random(), rng.random(), rng.random()))).normalized()
        up = side.cross(ahead)
        ln, w = rng.uniform(0.13, 0.17), 0.026
        bm = bms["olive_dark" if depth < 0.62 else rng.choice(("olive", "olive", "olive_light"))]
        v = [bm.verts.new(p + q) for q in (Vector((0, 0, 0)), ahead * ln * 0.5 + side * w, ahead * ln, ahead * ln * 0.5 - side * w, ahead * ln * 0.45 + up * 0.012, ahead * ln * 0.45 - up * 0.006)]
        for i in range(4):
            bm.faces.new((v[i], v[(i + 1) % 4], v[4]))
            bm.faces.new((v[(i + 1) % 4], v[i], v[5]))
    for m, bm in bms.items():
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        smooth(_obj(bm, m, (0, 0, 0), (0, 0, 0), 1.0))


def snake_plant():
    """Upright leaves in a charcoal pot that hangs in a mid-century oak stand."""
    cyl(0.215, 0.2, 0.34, (0, 0.38, 0), mat="charcoal", segs=32, bevel=0.02)
    cyl(0.19, 0.19, 0.02, (0, 0.545, 0), mat="bark", segs=24)
    for k in range(4):
        a = TAU * (k + 0.5) / 4
        cyl(0.02, 0.016, 0.5, (math.sin(a) * 0.245, 0.25, math.cos(a) * 0.245), mat="wood", segs=10, bevel=0.004)
    for r in (0, math.pi / 2):
        box((0.47, 0.04, 0.03), (0, 0.19, 0), (0, r + math.pi / 4, 0), mat="wood", r=0.008)
    rng = random.Random(2)
    for k in range(13):
        ring = 0 if k < 3 else 1
        a = TAU * k / (3 if ring == 0 else 10) + 0.4
        base = 0.045 if ring == 0 else 0.125
        h = rng.uniform(0.85, 1.0) if ring == 0 else rng.uniform(0.5, 0.82)
        lean = 0.03 if ring == 0 else 0.13
        twist = rng.uniform(-0.9, 0.9)
        rows = {"snake": [], "snake_edge": []}
        for i in range(9):
            t = i / 8
            w = 0.052 * (1 - max(0, t - 0.55) ** 2 / 0.2025) * (0.75 + 0.5 * min(t * 2, 1)) + 0.001
            turn = a + twist * t
            c = Vector((math.sin(a) * (base + lean * t * t), 0.54 + h * t, math.cos(a) * (base + lean * t * t)))
            across, out = Vector((math.cos(turn), 0, -math.sin(turn))), Vector((math.sin(turn), 0, math.cos(turn)))
            for m, wide, thick in (("snake", w * 0.78, 0.011), ("snake_edge", w, 0.006)):
                rows[m].append([c + across * wide, c + out * thick, c - across * wide, c - out * thick])
        for m, rings in rows.items():
            loft(rings, m)


def sculpture():
    """Two linked rings on a fluted plinth."""
    cyl(0.21, 0.21, 0.56, (0, 0.3, 0), mat="sand", segs=32)
    ribs(0.21, 0.3, 0.52, 24, "sand", 0.024)
    for y in (0.02, 0.59):
        cyl(0.25, 0.25, 0.04, (0, y, 0), mat="sand", segs=40, bevel=0.012)

    def ring(r, thick, mat, pos, rot):
        pts = [(math.cos(t) * r, math.sin(t) * r * 1.08, 0) for t in (TAU * k / 40 for k in range(40))]
        tube(pts, lambda t: thick * (1 + 0.22 * math.cos(TAU * t + 1.2)), mat, closed=True, segs=18, pos=pos, rot=rot)

    ring(0.215, 0.07, "terracotta", (-0.03, 0.895, 0), (0, math.pi / 4 + 0.1, 0.1))
    ring(0.17, 0.052, "sand", (0.06, 1.19, 0.05), (0, -math.pi / 4 + 0.35, -0.2))


def cactus():
    """A tall ribbed cactus with two arms and a small flower, in a terracotta pot."""
    profile = [(0.16, 0), (0.2, 0.03), (0.245, 0.36), (0.265, 0.37), (0.265, 0.43), (0.22, 0.43), (0.215, 0.39)]
    loft([[(r * math.sin(TAU * k / 32), y, r * math.cos(TAU * k / 32)) for k in range(32)] for r, y in profile], "terracotta")
    cyl(0.215, 0.215, 0.02, (0, 0.39, 0), mat="sand", segs=24)

    def stem(points, r):
        pts = [Vector(p) for p in points]
        rings, side = [], None
        n = len(pts)
        tip = (pts[-1] - pts[-2]).normalized()
        extra = [(pts[-1] + tip * r * math.sin(a), math.cos(a)) for a in (0.45, 0.85, 1.2, 1.45)]
        for i, (p, k) in enumerate([(p, 1.0) for p in pts] + extra):
            j = min(i, n - 1)
            ahead = (pts[min(j + 1, n - 1)] - pts[max(j - 1, 0)]).normalized()
            side = ahead.orthogonal() if side is None else side - ahead * side.dot(ahead)
            side.normalize()
            up = ahead.cross(side)
            rings.append([p + (side * math.cos(a) + up * math.sin(a)) * r * k * (1 + 0.1 * math.cos(9 * a))
                          for a in (TAU * q / 36 for q in range(36))])
        loft(rings, "monstera_light")

    stem([(0, 0.38, 0), (0, 0.6, 0), (0, 0.9, 0), (0, 1.22, 0)], 0.105)
    stem([(0.06, 0.66, 0), (0.17, 0.67, 0), (0.225, 0.73, 0), (0.235, 0.84, 0), (0.235, 0.98, 0)], 0.062)
    stem([(-0.06, 0.8, 0), (-0.15, 0.81, 0), (-0.2, 0.87, 0), (-0.21, 0.96, 0), (-0.21, 1.06, 0)], 0.055)
    for k in range(7):
        a = TAU * k / 7
        sphere(0.03, (math.sin(a) * 0.033, 1.33, math.cos(a) * 0.033), (0, a, 0), mat="rose", segs=10, rings=6, scale=(0.8, 0.55, 1.4))
    sphere(0.022, (0, 1.345, 0), mat="mustard", segs=10, rings=6)


def bonsai():
    """A bonsai with three flat clouds of leaves, on a low oak stand."""
    box((0.58, 0.05, 0.42), (0, 0.44, 0), mat="wood", r=0.015)
    for x in (-0.24, 0.24):
        for z in (-0.16, 0.16):
            box((0.045, 0.42, 0.045), (x, 0.21, z), mat="wood", r=0.008)
    box((0.46, 0.12, 0.3), (0, 0.535, 0), mat="sky_deep", r=0.035)
    box((0.41, 0.02, 0.25), (0, 0.595, 0), mat="bark", r=0.005)
    trunk = [(-0.06, 0.59, 0), (-0.1, 0.72, 0.01), (0.04, 0.83, 0.02), (0.09, 0.96, 0), (-0.01, 1.09, 0), (0.02, 1.2, 0)]
    tube(trunk, lambda t: 0.052 - 0.036 * t, "bark")
    tube(bend((-0.04, 0.79, 0.01), (-0.16, 0.84, 0.03), (-0.24, 0.88, 0.02), 6), 0.015, "bark")
    tube(bend((0.08, 0.94, 0), (0.18, 0.98, -0.02), (0.24, 1.02, 0), 6), 0.013, "bark")
    rng = random.Random(7)
    for (x, y, z), r in (((-0.25, 0.91, 0.02), 0.17), ((0.25, 1.05, 0), 0.155), ((0.01, 1.25, 0), 0.2)):
        for i in range(34):
            a, d = rng.uniform(0, TAU), math.sqrt(rng.random()) * r
            lift = (1 - (d / r) ** 2) * 0.055
            sphere(rng.uniform(0.045, 0.062), (x + math.cos(a) * d, y + lift * rng.random() + 0.01, z + math.sin(a) * d * 0.8),
                   mat=("olive_dark", "monstera", "monstera_light")[i % 3], segs=7, rings=5, scale=(1, 0.62, 1))


def fiddle_fig():
    """A fiddle-leaf fig: big leaves up a thin trunk, in a soft pink pot."""
    profile = [(0.17, 0), (0.21, 0.02), (0.255, 0.4), (0.24, 0.43), (0.22, 0.43), (0.215, 0.39)]
    loft([[(r * math.sin(TAU * k / 32), y, r * math.cos(TAU * k / 32)) for k in range(32)] for r, y in profile], "peach")
    cyl(0.215, 0.215, 0.02, (0, 0.39, 0), mat="bark", segs=24)
    tube(bend((0, 0.38, 0), (0.05, 0.85, 0.02), (0.01, 1.32, 0), 10), lambda t: 0.026 - 0.012 * t, "bark")
    for i in range(17):
        t = i / 16
        a = i * 2.4
        y = 0.66 + 0.72 * t
        x = 0.05 * 2 * t * (1 - t) * 2
        size = 0.34 - 0.08 * t
        with group((x, y, 0), (0, a, 0)):
            tube([(0, 0, 0), (0, 0.035, 0.07)], 0.007, "monstera", segs=5)
            leaf(size, size * 0.74, "monstera" if i % 3 else "monstera_light", (0, 0.035, 0.065), 68 - 48 * t, 0.22, fold=0.16)


# ---------- statues ----------
def balanced_stones():
    """Smooth stones balanced on each other, on a round plinth."""
    cyl(0.25, 0.27, 0.5, (0, 0.25, 0), mat="boucle", segs=40, bevel=0.015)
    cyl(0.29, 0.29, 0.04, (0, 0.52, 0), mat="wood", segs=40, bevel=0.012)
    y = 0.54
    for r, h, dx, tilt, mat in ((0.21, 0.19, 0.0, 0.03, "charcoal"), (0.165, 0.17, 0.025, -0.09, "sage_fabric"),
                                (0.14, 0.14, -0.02, 0.1, "terracotta_soft"), (0.095, 0.13, 0.015, -0.07, "sand"),
                                (0.055, 0.09, 0.0, 0.05, "gold")):
        sphere(1, (dx, y + h / 2, 0), (0, 0, tilt), mat=mat, segs=28, rings=18, scale=(r, h / 2, r * 0.85))
        y += h - 0.012


def moon():
    """A golden crescent moon that holds a small lilac planet, on a dark plinth."""
    cyl(0.2, 0.23, 0.52, (0, 0.26, 0), mat="charcoal", segs=40, bevel=0.015)
    cyl(0.25, 0.25, 0.035, (0, 0.537, 0), mat="gold", segs=40, bevel=0.01)
    with group((0, 0.93, 0), (0, math.pi / 4, 0)):
        pts = [(math.cos(a) * 0.32, math.sin(a) * 0.32, 0) for a in (math.radians(135 + 270 * i / 48) for i in range(49))]
        tube(pts, lambda t: 0.006 + 0.078 * math.sin(math.pi * t) ** 0.8, "gold", segs=20)
        sphere(0.105, (0.01, -0.13, 0), mat="lilac_soft", segs=28, rings=18)


# ---------- paintings: middle at (0, 0), facing +z ----------
def frame(w, h, mat="wood", x=0.0, paper="cream", border=0.035):
    for sy in (-1, 1):
        box((w, border, 0.05), (x, sy * (h - border) / 2, 0.005), mat=mat, r=0.006)
    for sx in (-1, 1):
        box((border, h - 2 * border, 0.05), (x + sx * (w - border) / 2, 0, 0.005), mat=mat, r=0.006)
    box((w - 0.02, h - 0.02, 0.02), (x, 0, -0.005), mat=paper)


def half_ring(cx, cy, r0, r1, turn=0.0, span=math.pi, n=24):
    outer = [(cx + r1 * math.cos(turn + span * k / n), cy + r1 * math.sin(turn + span * k / n)) for k in range(n + 1)]
    inner = [(cx + r0 * math.cos(turn + span * k / n), cy + r0 * math.sin(turn + span * k / n)) for k in range(n, -1, -1)]
    return outer + (inner if r0 > 0 else [])


def art_arches():
    """Mid-century shapes: stacked arches and a sun."""
    frame(1.05, 0.78, "wood", paper="cream")
    for r0, r1, mat in ((0.0, 0.07, "terracotta"), (0.09, 0.16, "mustard"), (0.18, 0.25, "sky_deep")):
        shape([(x, y) for x, y in half_ring(-0.17, -0.12, r0, r1)], mat, 0.008)
        for s in (-1, 1):
            a, b = (-0.17 + s * r0, -0.17 + s * r1)
            shape([(a, -0.3), (b, -0.3), (b, -0.12), (a, -0.12)], mat, 0.008)
    shape(half_ring(0.27, 0.14, 0, 0.13, 0, TAU * 0.999, 36), "peach", 0.007)
    shape(half_ring(0.27, -0.3, 0, 0.17), "olive", 0.008)
    shape(half_ring(0.27, -0.3, 0, 0.09), "sand", 0.010)


def ridge(x0, x1, base, high, phase, waves, bottom, n=30):
    top = [(x0 + (x1 - x0) * k / n, base + high * math.sin(phase + waves * TAU * k / n)) for k in range(n + 1)]
    return [(x0, bottom), *top, (x1, bottom)]


def art_dunes():
    """A soft evening landscape in rose and lilac."""
    frame(1.25, 0.8, "wood", paper="peach")
    x, b = 0.59, -0.365
    shape([(-x, 0.1), (x, 0.1), (x, 0.365), (-x, 0.365)], "rose", 0.0065)
    shape(half_ring(0.2, 0.1, 0, 0.12, 0, TAU * 0.999, 40), "cream", 0.008)
    for i, (y, h, p, m) in enumerate([(0.03, 0.05, 0.5, "lilac_soft"), (-0.08, 0.06, 2.6, "terracotta_soft"), (-0.2, 0.05, 4.4, "plum")]):
        shape(ridge(-x, x, y, h, p, 0.9, b), m, 0.010 + i * 0.002)


def art_botanical():
    """Two pressed leaves, side by side."""
    for x, mat, lean in ((-0.31, "olive", 0.12), (0.31, "monstera", -0.12)):
        frame(0.55, 0.8, "frame", x, "cream", 0.025)
        with group((x, -0.25, 0.009), (0, 0, lean)):
            shape([(-0.004, -0.05), (0.004, -0.05), (0.003, 0.5), (-0.003, 0.5)], "bark", 0.002)
            for k in range(6):
                y, s = 0.03 + k * 0.075, 1 - k * 0.1
                for side in (-1, 1):
                    pts = [(side * (0.17 * s * t), y + 0.09 * t * s + side * 0) for t in (0, 1)]
                    (ax, ay), (bx, by) = pts
                    nx, ny = -(by - ay), bx - ax
                    ln = math.hypot(nx, ny)
                    nx, ny = nx / ln, ny / ln
                    wide = 0.028 * s
                    up = [(ax + (bx - ax) * t + nx * wide * math.sin(math.pi * t), ay + (by - ay) * t + ny * wide * math.sin(math.pi * t)) for t in [i / 8 for i in range(9)]]
                    down = [(ax + (bx - ax) * t - nx * wide * math.sin(math.pi * t), ay + (by - ay) * t - ny * wide * math.sin(math.pi * t)) for t in [i / 8 for i in range(7, 0, -1)]]
                    shape(up + down, mat, 0.004 + k * 0.0003)


def art_waves():
    """One wave that runs through three panels."""
    for i in (-1, 0, 1):
        x = i * 0.42
        frame(0.38, 0.8, "white", x, "sand", 0.02)
        a, b = x - 0.17, x + 0.17
        if i == 1:
            shape(half_ring(x, 0.2, 0, 0.085, 0, TAU * 0.999, 32), "terracotta", 0.008)
        for k, (y, h, p, m) in enumerate([(0.03, 0.09, 0.2, "sky"), (-0.1, 0.08, 1.6, "sky_deep"), (-0.23, 0.05, 3.1, "safe")]):
            top = [(a + (b - a) * n / 14, y + h * math.sin(p + (a + (b - a) * n / 14) * 5.2)) for n in range(15)]
            shape([(a, -0.38), *top, (b, -0.38)], m, 0.010 + k * 0.002)


def art_blue_hour():
    """A moonlit skyline across a river, with a few windows still lit."""
    frame(1.14, 0.8, "wood", paper="safe")
    shape(half_ring(0.29, 0.22, 0, 0.095, 0, TAU * 0.999, 36), "cream", 0.008)
    shape([(-0.52, -0.35), (0.52, -0.35), (0.52, -0.13), (-0.52, -0.13)], "sky_deep", 0.008)
    shape(
        [(-0.52, -0.13), (-0.52, 0.02), (-0.38, 0.02), (-0.38, 0.12), (-0.23, 0.12),
         (-0.23, 0.27), (-0.06, 0.27), (-0.06, 0.03), (0.12, 0.03), (0.12, 0.1),
         (0.26, 0.1), (0.26, -0.015), (0.41, -0.015), (0.41, 0.055), (0.52, 0.055),
         (0.52, -0.13)],
        "charcoal",
        0.010,
    )
    for x, y in ((-0.33, 0.045), (-0.17, 0.195), (-0.12, 0.195), (-0.17, 0.13), (0.19, 0.044), (0.45, -0.035)):
        shape([(x, y), (x + 0.022, y), (x + 0.022, y + 0.032), (x, y + 0.032)], "mustard", 0.012)
    for x, y, w in ((0.24, -0.17, 0.13), (0.19, -0.22, 0.19), (0.27, -0.27, 0.09), (-0.31, -0.28, 0.14)):
        shape([(x, y), (x + w, y), (x + w - 0.02, y + 0.012), (x + 0.02, y + 0.012)], "sky", 0.012)


# ---------- vault: must stay a place where documents live ----------
PIVOTS = {}  # door -> the point it turns around, in the space of its vault
PULLED = {}  # drawer -> how far it is out while its light is baked


def door(name, pivot, pulled=0.0):
    """Everything made inside is a door: a part of its own that the app can open (client/src/modules/office/VaultDoors.tsx)."""
    full = f"{lib.GROUP[-1]}__{name}"
    PIVOTS[full], PULLED[full] = lib.STACK[-1] @ Vector(pivot), pulled
    return group(name=full)


def hollow(size, pos, mat, wall, r):
    """A box that is open at the front."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.normal_update()
    front = [f for f in bm.faces if f.normal.z > 0.9]
    bmesh.ops.inset_region(bm, faces=front, thickness=wall)
    front = bmesh.ops.extrude_discrete_faces(bm, faces=front)["faces"]
    bmesh.ops.translate(bm, vec=(0, 0, wall - size[2]), verts=front[0].verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = _obj(bm, mat, pos, (0, 0, 0), 1.0, r, 3)
    ob.modifiers["bevel"].limit_method = "ANGLE"
    return ob


def folders(x0, x1, y, z, mats, h=0.27, d=0.36):
    """A row of files that stand between x0 and x1; one leans."""
    n = int((x1 - x0) / 0.052)
    for k in range(n):
        tall = h * (1 - (k * 5 % 3) * 0.07)
        box((0.04, tall, d), (x0 + (k + 0.5) * (x1 - x0) / n, y + tall / 2, z), (0, 0, 0.1 if k == n - 1 else 0), mat=mats[k % len(mats)], r=0.006)
        box((0.022, 0.07, 0.004), (x0 + (k + 0.5) * (x1 - x0) / n, y + tall * 0.62, z + d / 2 + 0.002), mat="paper")


def file_cabinet():
    """The cabinet of build_office.py: three drawers full of files. All pulled out, they make a staircase."""
    hollow((0.9, 1.35, 0.75), (0, 0.675, 0), "metal", 0.07, 0.03)
    for y, h in ((0.115, 0.09), (0.52, 0.08), (0.92, 0.08)):
        box((0.78, h, 0.03), (0, y, 0.36), mat="metal")
    for k, (y, out) in enumerate(((0.32, 0.5), (0.72, 0.34), (1.12, 0.18))):
        with door(f"drawer_{k + 1}", (0, y, 0.38), pulled=out), group((0, y, 0.38)):
            box((0.8, 0.36, 0.03), mat="metal", r=0.012)
            box((0.3, 0.04, 0.04), (0, 0.06, 0.03), mat="metal_dark", r=0.01)
            plane(0.2, 0.07, (0, -0.06, 0.017), mat="paper")
            box((0.7, 0.015, 0.6), (0, -0.14, -0.31), mat="metal_dark")
            box((0.7, 0.2, 0.015), (0, -0.05, -0.61), mat="metal_dark")
            for s in (-1, 1):
                box((0.015, 0.2, 0.6), (s * 0.345, -0.05, -0.31), mat="metal_dark")
            for i in range(9):
                box((0.6, 0.25 - (i % 3) * 0.015, 0.03), (0, -0.01, -0.07 - i * 0.06), (-0.08, 0, 0), mat=("cream", "sky", "mustard", "sage_fabric")[(i + k) % 4], r=0.004)
                box((0.12, 0.035, 0.012), (-0.2 + (i % 4) * 0.13, 0.13, -0.08 - i * 0.06), mat="paper")
    for i, c in enumerate(("blue", "yellow", "orange")):
        box((0.06, 0.3, 0.42), (-0.25 + i * 0.09, 1.5, 0), (0, 0, -0.3 if i == 2 else 0), mat=c, r=0.008)


def oak_cabinet():
    """Slatted oak doors on slim black legs."""
    hollow((1.0, 1.1, 0.68), (0, 0.72, 0), "wood", 0.06, 0.018)
    for x in (-0.42, 0.42):
        for z in (-0.26, 0.26):
            cyl(0.018, 0.014, 0.18, (x, 0.09, z), mat="frame", segs=10)
    for y in (0.56, 0.88):
        box((0.88, 0.022, 0.5), (0, y, 0.0), mat="wood")
    folders(-0.42, 0.42, 0.24, 0, ("sky", "cream", "sky_deep", "sand"))
    folders(-0.42, 0.1, 0.575, 0, ("terracotta", "peach", "cream"))
    small_book_stack((0.27, 0.575, 0.08), ("navy", "mustard", "cream"))
    folders(-0.1, 0.42, 0.895, 0, ("sage_fabric", "cream", "mustard"), h=0.25)
    small_book_stack((-0.27, 0.895, 0.08), ("safe", "rose", "cream"))
    for s, name in ((-1, "door_left"), (1, "door_right")):
        with door(name, (s * 0.47, 0.72, 0.345)):
            box((0.46, 0.98, 0.02), (s * 0.24, 0.72, 0.345), mat="wood_dark", r=0.005)
            for k in range(9):
                box((0.028, 0.96, 0.026), (s * 0.24 + (k - 4) * 0.049, 0.72, 0.362), mat="wood", r=0.009)
            box((0.022, 0.26, 0.03), (s * 0.03, 0.75, 0.395), mat="frame", r=0.008)
    vase((-0.28, 1.27, 0.02), "terracotta", 1.05)
    small_book_stack((0.2, 1.27, 0.04), ("safe", "mustard", "cream"))


def safe():
    """A round-edged steel safe with a brass wheel."""
    smooth(hollow((0.95, 1.12, 0.74), (0, 0.64, 0), "safe", 0.11, 0.05))
    for x in (-0.34, 0.34):
        for z in (-0.24, 0.24):
            cyl(0.05, 0.045, 0.1, (x, 0.05, z), mat="metal_dark", segs=14)
    box((0.73, 0.022, 0.5), (0, 0.62, -0.02), mat="metal")
    folders(-0.34, 0.12, 0.635, 0, ("cream", "sky", "mustard", "rose"), h=0.33, d=0.4)
    small_book_stack((0.24, 0.635, 0.08), ("sage_fabric", "cream", "terracotta"))
    folders(-0.34, 0.34, 0.195, 0, ("sky", "cream", "lilac_soft", "sand"), h=0.33, d=0.4)
    for y in (0.36, 0.92):
        cyl(0.026, 0.026, 0.14, (-0.405, y, 0.39), mat="gold", segs=12, bevel=0.005)
    with door("door", (-0.39, 0.64, 0.39)):
        box((0.76, 0.92, 0.05), (0, 0.64, 0.375), mat="safe_door", r=0.024, segs=3)
        box((0.6, 0.76, 0.03), (0, 0.64, 0.34), mat="metal", r=0.012)
        for y in (0.4, 0.64, 0.88):  # the bolts
            cyl(0.02, 0.02, 0.09, (0.31, y, 0.335), (0, 0, math.pi / 2), mat="gold", segs=12, bevel=0.004)
        cyl(0.05, 0.05, 0.03, (0.27, 0.95, 0.4), (math.pi / 2, 0, 0), mat="metal", segs=20, bevel=0.006)
    with door("wheel", (0.02, 0.64, 0.43)), group((0.02, 0.64, 0.43)):
        pts = [(math.cos(t) * 0.15, math.sin(t) * 0.15, 0.05) for t in (TAU * k / 32 for k in range(32))]
        tube(pts, 0.017, "gold", closed=True, segs=10)
        cyl(0.05, 0.06, 0.09, (0, 0, 0.02), (math.pi / 2, 0, 0), mat="gold", segs=20, bevel=0.008)
        for k in range(3):
            box((0.3, 0.02, 0.018), (0, 0, 0.05), (0, 0, k * math.pi / 3), mat="gold", r=0.005)
    for x, y, z in ((-0.13, 1.235, 0.05), (0.09, 1.235, 0.02), (-0.02, 1.305, 0.035)):  # three gold bars
        box((0.2, 0.07, 0.3), (x, y, z), (0, 0.12, 0), mat="gold", r=0.012)


def color_lockers():
    """Three tall lockers in soft colours."""
    box((1.0, 0.08, 0.62), (0, 0.04, 0), mat="charcoal", r=0.01)
    for i, m in enumerate(("sage_fabric", "mustard", "lilac_soft")):
        x = (i - 1) * 0.33
        hollow((0.322, 1.5, 0.64), (x, 0.83, 0), m, 0.055, 0.016)
        for y in (0.52, 0.95):
            box((0.212, 0.018, 0.48), (x, y, 0), mat="cream")
        folders(x - 0.1, x + 0.1, 0.14, 0, ("cream", "sky", "terracotta_soft"), h=0.31)
        folders(x - 0.1, x + 0.1, 0.53, 0, (("rose", "cream"), ("sky", "cream"), ("sand", "sage_fabric"))[i], h=0.31)
        folders(x - 0.1, x + 0.1, 0.96, 0, (("sand", "sky"), ("terracotta_soft", "cream"), ("cream", "mustard"))[i], h=0.33)
        with door(f"door_{i + 1}", (x - 0.135, 0.83, 0.32)):
            box((0.27, 1.4, 0.02), (x, 0.83, 0.325), mat=m, r=0.009)
            for k in range(4):
                box((0.15, 0.012, 0.012), (x, 1.36 - k * 0.045, 0.334), mat="charcoal")
            box((0.022, 0.13, 0.03), (x + 0.095, 0.84, 0.345), mat="gold", r=0.007)
            box((0.09, 0.055, 0.01), (x, 1.1, 0.336), mat="cream", r=0.004)
    small_book_stack((-0.3, 1.58, 0), ("navy", "rose", "cream"))
    sphere(0.1, (0.3, 1.68, 0.02), mat="terracotta", segs=20, rings=14)


# ---------- the lounge: this corner is never empty ----------
def round_rug(r, mat="rug_cream", line="rug_line"):
    cyl(r, r, 0.014, (0, 0.007, 0), mat=mat, segs=64, bevel=0.005)
    pts = [(math.sin(t) * (r - 0.13), 0.0145, math.cos(t) * (r - 0.13)) for t in (TAU * k / 64 for k in range(64))]
    tube(pts, 0.007, line, closed=True, segs=6)


def cup(pos, mat="cream"):
    cyl(0.045, 0.038, 0.09, (pos[0], pos[1] + 0.045, pos[2]), mat=mat, segs=16)
    cyl(0.038, 0.038, 0.002, (pos[0], pos[1] + 0.091, pos[2]), mat="bark", segs=16)


def curved_sofa():
    """A curved boucle sofa around two pebble tables."""
    round_rug(1.8)
    with group((0.1, 0, 0.1)):
        arc_block(1.02, 1.6, 0.03, 0.12, 153, 297, "wood_dark", 0.02)
        arc_block(0.92, 1.66, 0.12, 0.45, 148, 302, "boucle", 0.11)
        arc_block(1.42, 1.74, 0.2, 0.84, 146, 304, "boucle", 0.14)
        for a, m, tilt in ((172, "terracotta", 0.2), (184, "mustard", -0.1), (276, "sage_fabric", 0.12)):
            t = math.radians(a)
            with group((math.sin(t) * 1.33, 0.62, math.cos(t) * 1.33), (0, t + math.pi, 0)):
                soft((0.4, 0.38, 0.15), (0, 0, 0), (-0.25, 0, tilt), m, 0.07)
    with group((0.35, 0, 0.35)):
        slab(pebble(0.52, 0.4, 2.4, 0.05), 0.33, 0.05, "wood")
        for x, z in ((-0.22, 0.05), (0.2, 0.12), (0.03, -0.17)):
            cyl(0.06, 0.06, 0.31, (x, 0.175, z), mat="wood", segs=20, bevel=0.01)
        small_book_stack((-0.16, 0.38, 0.02))
        cup((0.2, 0.38, 0.1))
    with group((0.92, 0, 0.0)):
        slab(pebble(0.27, 0.24, 2.3, 0.05), 0.45, 0.045, "white")
        cyl(0.09, 0.13, 0.44, (0, 0.23, 0), mat="white", segs=24, bevel=0.01)
        vase((0, 0.495, 0), "sky_deep", 0.75)


def corner_sofa():
    """A modular corner sofa in sage, a brass lamp and a low walnut table."""
    box((3.1, 0.014, 2.9), (0.15, 0.007, 0.15), mat="rug_blue", r=0.006)
    for x, z, w, d in ((0.15, 1.42, 2.8, 0.03), (0.15, -1.12, 2.8, 0.03), (1.52, 0.15, 0.03, 2.57), (-1.22, 0.15, 0.03, 2.57)):
        box((w, 0.006, d), (x, 0.0165, z), mat="rug_cream")
    d, w = 0.88, 0.93
    left = [(-1.45, z) for z in (-1.25 + w, -1.25 + 2 * w)]
    back = [(x, -1.25) for x in (-1.45 + w, -1.45 + 2 * w)]
    for x, z in [(-1.45, -1.25), *left, *back]:
        box((w - 0.12, 0.09, d - 0.1), (x, 0.075, z), mat="wood_dark", r=0.01)
        soft((w - 0.01, 0.2, d), (x, 0.21, z), mat="sage_deep", r=0.05)
        soft((w - 0.03, 0.17, d - 0.06), (x + 0.02, 0.38, z + 0.02), mat="sage_fabric", r=0.07)
    for x, z in [(-1.45, -1.25), *left]:
        soft((0.24, 0.5, w - 0.03), (x - 0.36, 0.58, z), (0, 0, 0.1), "sage_fabric", 0.1)
    for x, z in [(-1.42, -1.25), *back]:
        soft((w - 0.03, 0.5, 0.24), (x, 0.58, z - 0.32), (-0.1, 0, 0), "sage_fabric", 0.1)
    soft((0.8, 0.36, 0.2), (-1.42, 0.42, -1.25 + 2 * w + 0.44), mat="sage_fabric", r=0.09)
    for x, z, ry, m in ((-1.12, 0.45, math.pi / 2, "mustard"), (-1.02, -0.85, math.pi / 4, "boucle"), (0.28, -0.93, 0.0, "terracotta")):
        with group((x, 0.62, z), (0, ry, 0)):
            soft((0.42, 0.4, 0.15), (0, 0, 0), (-0.28, 0, 0.08), m, 0.07)
    with group((0.35, 0, 0.35)):
        slab(pebble(0.5, 0.42, 5), 0.27, 0.06, "wood_dark", 0.02)
        slab(pebble(0.42, 0.34, 5), 0.02, 0.05, "wood_dark", 0.01)
        for x in (-0.36, 0.36):
            for z in (-0.28, 0.28):
                cyl(0.022, 0.022, 0.22, (x, 0.16, z), mat="gold", segs=10)
        small_book_stack((-0.18, 0.33, -0.05), ("safe", "sand", "terracotta"), 0.5)
        cup((0.24, 0.33, 0.12), "terracotta")
        cup((0.1, 0.33, -0.2))
    with group((1.05, 0, -1.4)):  # floor lamp
        cyl(0.16, 0.17, 0.03, (0, 0.015, 0), mat="gold", segs=28, bevel=0.006)
        tube([(0, 0.03, 0), (0, 0.7, 0), (0, 1.3, 0)], 0.013, "gold")
        loft([[(r * math.sin(TAU * k / 28), y, r * math.cos(TAU * k / 28)) for k in range(28)] for r, y in ((0.24, 1.24), (0.17, 1.5), (0.03, 1.54))], "cream")


def pebble_table():
    """A big pebble-shaped oak table on a fluted base, with four round tub chairs."""
    slab(pebble(0.98, 0.66, 2.5, 0.03), 0.71, 0.065, "wood", 0.024)
    for x in (-0.42, 0.42):
        cyl(0.2, 0.2, 0.68, (x, 0.36, 0), mat="wood_dark", segs=28)
        with group((x, 0, 0)):
            ribs(0.2, 0.36, 0.68, 20, "wood", 0.024)
    laptop((-0.42, 0.79, 0.12), 0.35)
    vase((0.12, 0.775, -0.1), "sky_deep", 1.0)
    small_book_stack((0.55, 0.775, 0.12), ("terracotta", "cream"), 0.8)
    cup((-0.05, 0.775, 0.3))
    for x, z, turn, m, shade in ((-0.5, 1.12, 180, "terracotta_soft", "terracotta"), (0.5, 1.12, 180, "boucle", "boucle_shade"),
                                 (-0.5, -1.12, 0, "boucle", "boucle_shade"), (0.5, -1.12, 0, "sage_fabric", "sage_deep")):
        with group((x, 0, z), (0, math.radians(turn), 0)):
            for k in range(4):
                a = TAU * (k + 0.5) / 4
                cyl(0.02, 0.014, 0.3, (math.sin(a) * 0.2, 0.15, math.cos(a) * 0.2), mat="wood", segs=10)
            smooth(cyl(0.28, 0.25, 0.15, (0, 0.38, 0), mat=shade, segs=36, bevel=0.05))
            arc_block(0.24, 0.35, 0.33, 0.77, 75, 285, m, 0.05, 22)


# item name -> how to build it. "original" is what the office has today; it comes from build_office.py itself.
# ---------- drinks corner: front is +z ----------
def mug(pos, mat):
    cyl(0.045, 0.04, 0.095, (pos[0], pos[1] + 0.048, pos[2]), mat=mat, segs=16, bevel=0.006)
    cyl(0.035, 0.035, 0.004, (pos[0], pos[1] + 0.096, pos[2]), mat="coffee", segs=16)
    tube(bend((pos[0] + 0.04, pos[1] + 0.075, pos[2]), (pos[0] + 0.095, pos[1] + 0.05, pos[2]), (pos[0] + 0.038, pos[1] + 0.025, pos[2]), 6), 0.008, mat, segs=6)


def coffee_machine():
    """An espresso machine with a bean hopper on a small oak cabinet, with two mugs."""
    box((0.66, 0.72, 0.56), (0, 0.4, 0), mat="wood", r=0.02)
    box((0.7, 0.045, 0.6), (0, 0.782, 0), mat="boucle", r=0.012)
    for x in (-0.16, 0.16):
        box((0.29, 0.6, 0.02), (x, 0.4, 0.285), mat="wood", r=0.008)
        box((0.02, 0.14, 0.03), (x * 0.25, 0.48, 0.305), mat="gold", r=0.006)
    y = 0.805
    box((0.4, 0.42, 0.22), (-0.08, y + 0.21, -0.14), mat="charcoal", r=0.04)  # back
    box((0.4, 0.14, 0.4), (-0.08, y + 0.36, -0.05), mat="terracotta", r=0.04)  # head
    box((0.4, 0.045, 0.4), (-0.08, y + 0.022, -0.05), mat="charcoal", r=0.012)  # drip tray
    box((0.3, 0.008, 0.2), (-0.08, y + 0.048, 0.03), mat="metal", r=0.002)
    cyl(0.06, 0.055, 0.05, (-0.08, y + 0.265, 0.03), mat="metal", segs=20, bevel=0.006)
    box((0.035, 0.028, 0.17), (-0.08, y + 0.25, 0.13), mat="charcoal", r=0.01)  # handle
    mug((-0.08, y + 0.052, 0.035), "boucle")
    for x, m in ((-0.2, "boucle"), (-0.13, "gold"), (0.04, "boucle")):
        cyl(0.022, 0.022, 0.02, (x, y + 0.365, 0.155), (math.pi / 2, 0, 0), mat=m, segs=14)
    cyl(0.105, 0.075, 0.13, (-0.08, y + 0.495, -0.08), mat="bark", segs=24, bevel=0.01)  # beans
    cyl(0.112, 0.112, 0.022, (-0.08, y + 0.57, -0.08), mat="charcoal", segs=24, bevel=0.006)
    mug((0.23, y, 0.08), "sky")
    mug((0.2, y, -0.12), "mustard")


# ---------- shelf spot: 0.55 deep (x) and 2.2 long (z), front is +x ----------
def aquarium():
    """A long fish tank on an oak stand. The app adds the glass in front (DecorModel.tsx)."""
    box((0.55, 0.64, 2.1), (0, 0.36, 0), mat="wood", r=0.02)
    for z in (-0.69, 0, 0.69):
        box((0.02, 0.52, 0.65), (0.278, 0.36, z), mat="wood", r=0.008)
        box((0.025, 0.03, 0.14), (0.295, 0.53, z), mat="gold", r=0.008)
    box((0.53, 0.07, 2.04), (0, 0.715, 0), mat="charcoal", r=0.012)
    for x in (-0.24, 0.24):
        box((0.05, 0.06, 2.04), (x, 1.53, 0), mat="charcoal", r=0.012)
    for z in (-0.995, 0.995):
        box((0.53, 0.06, 0.05), (0, 1.53, z), mat="charcoal", r=0.012)
    box((0.04, 0.76, 1.98), (-0.23, 1.13, 0), mat="water", r=0.004)  # back of the tank
    box((0.01, 0.34, 1.98), (-0.206, 0.92, 0), mat="water_deep", r=0.002)
    for x in (-0.23, 0.23):
        for z in (-0.99, 0.99):
            box((0.035, 0.76, 0.035), (x, 1.13, z), mat="charcoal", r=0.006)
    box((0.46, 0.08, 1.94), (0, 0.785, 0), mat="sand", r=0.02)
    for x, z, r, m in ((0.05, -0.72, 0.13, "charcoal"), (0.11, -0.55, 0.08, "boucle_shade"), (-0.04, 0.6, 0.15, "charcoal"), (0.1, 0.77, 0.07, "boucle_shade")):
        sphere(1, (x, 0.82 + r * 0.4, z), mat=m, segs=16, rings=10, scale=(r, r * 0.7, r))
    rng = random.Random(5)
    for z0, n, h, m in ((-0.85, 6, 0.55, "monstera_light"), (-0.3, 4, 0.3, "olive"), (0.38, 5, 0.42, "monstera"), (0.85, 6, 0.5, "monstera_light")):
        for _ in range(n):
            z, x, tall = z0 + rng.uniform(-0.09, 0.09), rng.uniform(-0.15, 0.05), h * rng.uniform(0.6, 1.0)
            tube(bend((x, 0.82, z), (x, 0.82 + tall * 0.5, z + rng.uniform(-0.12, 0.12)), (x, 0.82 + tall, z + rng.uniform(-0.05, 0.05)), 7),
                 lambda t: 0.018 * (1 - t) + 0.004, m, segs=6)
    for i in range(5):  # coral
        a = -0.9 + i * 0.45
        tube(bend((0.06, 0.82, 0.12), (0.06, 0.93, 0.12 + a * 0.05), (0.06 + 0.02 * i, 0.98 - abs(a) * 0.05, 0.12 + a * 0.13), 5), 0.015, "rose", segs=6)
    for x, y, z, k, m, way in ((0.08, 1.28, -0.55, 1.2, "fish", 1), (0.0, 1.12, -0.15, 0.9, "mustard", 1), (0.1, 1.36, 0.25, 1.0, "fish", -1),
                              (-0.05, 1.19, 0.62, 1.25, "lilac_soft", -1), (0.06, 1.02, 0.38, 0.75, "fish", 1), (-0.08, 1.38, -0.2, 0.7, "mustard", 1)):
        with group((x, y, z), (0, 0 if way > 0 else math.pi, 0), k):
            sphere(1, mat=m, segs=18, rings=12, scale=(0.035, 0.055, 0.095))
            slab_tail = [(0, -0.075), (0.055, -0.15), (-0.055, -0.15)]
            bm = bmesh.new()
            face = bm.faces.new([bm.verts.new((0, a, b)) for a, b in slab_tail])
            up = bmesh.ops.extrude_face_region(bm, geom=[face])
            bmesh.ops.translate(bm, verts=[v for v in up["geom"] if isinstance(v, bmesh.types.BMVert)], vec=(0.008, 0, 0))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            _obj(bm, m, (-0.004, 0, 0), (0, 0, 0), 1.0)
            for side in (-1, 1):
                sphere(0.012, (side * 0.03, 0.012, 0.055), mat="charcoal", segs=8, rings=6)
    for y, z, r in ((1.2, 0.83, 0.016), (1.29, 0.86, 0.022), (1.4, 0.82, 0.028)):
        sphere(r, (0.05, y, z), mat="boucle", segs=10, rings=8)


def trophy(pos, mat="gold", k=1.0):
    with group(pos, scale=k):
        box((0.17, 0.06, 0.17), (0, 0.03, 0), mat="bark", r=0.008)
        profile = [(0.05, 0.06), (0.02, 0.09), (0.018, 0.15), (0.05, 0.18), (0.095, 0.25), (0.108, 0.34), (0.094, 0.34), (0.06, 0.24)]
        loft([[(r * math.sin(TAU * q / 24), y, r * math.cos(TAU * q / 24)) for q in range(24)] for r, y in profile], mat)
        for side in (-1, 1):
            tube(bend((0, 0.32, side * 0.1), (0, 0.29, side * 0.2), (0, 0.22, side * 0.065), 8), 0.011, mat, segs=8)


def star(pos, r, mat="gold"):
    pts = []
    for k in range(10):
        a = math.pi / 2 + TAU * k / 10
        d = r if k % 2 == 0 else r * 0.45
        pts.append((math.cos(a) * d, math.sin(a) * d))
    with group(pos, (0, math.pi / 2, 0)):
        shape(pts, mat, z=-0.015, thick=0.03)


def trophy_shelf():
    """A white shelf with tall spaces for cups, a star, a medal, a small statue and framed awards."""
    for y in (0.06, 0.74, 1.45):
        box((0.55, 0.05, 2.2), (0, y, 0), mat="white", r=0.012)
    for z in (-1.07, 1.07):
        box((0.55, 1.49, 0.05), (0, 0.745, z), mat="white", r=0.012)
    box((0.03, 1.49, 2.2), (-0.26, 0.745, 0), mat="sage_deep")
    # top: the big cup between two smaller ones
    trophy((0.02, 1.475, 0), "gold", 1.55)
    trophy((0.02, 1.475, -0.64), "metal", 1.15)
    trophy((0.02, 1.475, 0.64), "terracotta", 1.15)
    # middle: a statue that holds up a star, a big star award, a cup
    x = 0.13
    with group((x, 0.765, -0.66), scale=1.35):
        box((0.2, 0.07, 0.2), (0, 0.035, 0), mat="charcoal", r=0.01)
        loft([[(r * math.sin(TAU * q / 20), y, r * math.cos(TAU * q / 20)) for q in range(20)]
              for r, y in ((0.07, 0.07), (0.045, 0.155), (0.032, 0.225))], "gold")
        sphere(0.042, (0, 0.265, 0), mat="gold", segs=16, rings=10)
        for side in (-1, 1):
            tube([(0, 0.205, side * 0.03), (0, 0.285, side * 0.085), (0, 0.345, side * 0.03)], 0.012, "gold", segs=8)
        star((0, 0.355, 0), 0.05)
    box((0.18, 0.07, 0.24), (x, 0.8, 0), mat="bark", r=0.01)
    box((0.035, 0.09, 0.035), (x, 0.875, 0), mat="gold", r=0.006)
    star((x, 1.08, 0), 0.19)
    trophy((x, 0.765, 0.66), "gold", 1.35)
    # bottom: framed awards around a medal
    for z, m in ((-0.64, "sky_deep"), (0.64, "plum")):
        with group((0.1, 0.34, z), (0, 0, 0.14)):
            box((0.03, 0.46, 0.38), mat="wood", r=0.008)
            box((0.008, 0.39, 0.31), (0.018, 0, 0), mat="boucle", r=0.002)
            cyl(0.075, 0.075, 0.01, (0.026, 0.03, 0), (0, 0, math.pi / 2), mat=m, segs=20)
    box((0.14, 0.05, 0.22), (0.13, 0.11, 0), mat="bark", r=0.008)
    for side in (-1, 1):
        tube([(0.13, 0.13, side * 0.09), (0.13, 0.55, side * 0.06), (0.13, 0.45, 0)], 0.012, "terracotta", segs=6)
    cyl(0.13, 0.13, 0.03, (0.14, 0.35, 0), (0, 0, math.pi / 2), mat="gold", segs=28, bevel=0.006)
    star((0.16, 0.35, 0), 0.075, "mustard")


PLANTS = {"monstera": monstera, "olive": olive_tree, "snake": snake_plant, "sculpture": sculpture,
          "cactus": cactus, "bonsai": bonsai, "fig": fiddle_fig, "stones": balanced_stones, "moon": moon}
PAINTINGS = {"arches": art_arches, "dunes": art_dunes, "botanical": art_botanical, "waves": art_waves, "blue_hour": art_blue_hour}
VAULTS = {"oak": oak_cabinet, "safe": safe, "lockers": color_lockers}
LOUNGES = {"curved": curved_sofa, "corner": corner_sofa, "pebble": pebble_table}
SHELVES = {"aquarium": aquarium, "trophies": trophy_shelf}
DRINKS = {"coffee": coffee_machine}
