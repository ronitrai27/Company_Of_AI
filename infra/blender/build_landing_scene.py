"""Renders the landing page's nature: a flowery hill, clouds and blurred flowers close to the camera.

Everything is modelled here (no downloads, no stock photo), so the pictures are ours to use. Each layer is a
see-through .webp, so the page can move them on their own and the agents can walk between them.

Run from the repo root:
    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \\
        --python infra/blender/build_landing_scene.py -- meadow
Layers: meadow, tufts (grass that hides the agents' feet), front_left, front_right, cloud_a, cloud_b, cloud_c
Options: --preview (small and rough)  --out FOLDER (default client/public/landing)  --cpu

`ground()` and the camera are copied in client/src/modules/landing/hill.ts: change both together.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

REPO = Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("layer")
ap.add_argument("--preview", action="store_true")
ap.add_argument("--cpu", action="store_true")
ap.add_argument("--out", default=str(REPO / "client/public/landing"))
ARGS = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])

T0 = time.time()
rng = np.random.default_rng(11)
CAM = (0.0, -10.0, 2.1)
LENS, SHIFT_Y = 35, 0.0675  # the horizon sits at 62% of the picture's height
SUN = Vector((-0.62, -0.38, 0.62)).normalized()  # towards the sun: left, a little behind us


def log(msg: str) -> None:
    print(f"[landing {time.time() - T0:6.1f}s] {msg}", flush=True)


def lin(h: str) -> np.ndarray:
    """'#rrggbb' -> linear RGB."""
    c = np.array([int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def rgba(h: str) -> tuple:
    return (*lin(h), 1.0)


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- noise: random grids, blown up and added
def fbm(points: list, octaves: int = 4, seed: int = 0) -> np.ndarray:
    """Soft noise from 0 to 1 in 2 or 3 dimensions. points: one array per axis."""
    total, amp, norm = 0.0, 1.0, 0.0
    for o in range(octaves):
        table = np.random.default_rng(seed + o).random((32,) * len(points))
        low, part = [], []
        for p in points:
            q = p * 2**o + 7.7 * o
            i = np.floor(q).astype(int)
            f = q - i
            low.append(i)
            part.append(f * f * (3 - 2 * f))
        value = 0.0
        for corner in range(2 ** len(points)):
            weight, index = 1.0, []
            for axis in range(len(points)):
                up = corner >> axis & 1
                weight = weight * (part[axis] if up else 1 - part[axis])
                index.append((low[axis] + up) % 32)
            value = value + weight * table[tuple(index)]
        total, norm, amp = total + amp * value, norm + amp, amp * 0.5
    return total / norm


# ---------------------------------------------------------------- scene helpers
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mesh(name, verts, faces, mats=(), coll=None, smooth_shade=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    if smooth_shade:
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    (coll or scene.collection).objects.link(ob)
    return ob


def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m, m.node_tree, m.node_tree.nodes.new("ShaderNodeOutputMaterial")


def with_haze(nt, shader, out, reach):
    """Far things fade into the pale blue of the sky."""
    N, ln = nt.nodes.new, nt.links.new
    cam, mul, exp, inv = N("ShaderNodeCameraData"), N("ShaderNodeMath"), N("ShaderNodeMath"), N("ShaderNodeMath")
    mul.operation, exp.operation, inv.operation = "MULTIPLY", "EXPONENT", "SUBTRACT"
    mul.inputs[1].default_value, inv.inputs[0].default_value = -1 / reach, 1
    em, mix = N("ShaderNodeEmission"), N("ShaderNodeMixShader")
    em.inputs["Color"].default_value = rgba("#b5d9ee")
    ln(cam.outputs["View Distance"], mul.inputs[0])
    ln(mul.outputs[0], exp.inputs[0])
    ln(exp.outputs[0], inv.inputs[1])
    ln(inv.outputs[0], mix.inputs[0])
    ln(shader, mix.inputs[1])
    ln(em.outputs[0], mix.inputs[2])
    ln(mix.outputs[0], out.inputs["Surface"])


def leafy(name, root, tip, alt, height, glow=0.45, haze=0.0):
    """Thin plant material: light passes through, colour runs root -> tip and varies per plant."""
    m, nt, out = new_mat(name)
    N, ln = nt.nodes.new, nt.links.new
    tc, sep, up, info = N("ShaderNodeTexCoord"), N("ShaderNodeSeparateXYZ"), N("ShaderNodeMapRange"), N("ShaderNodeObjectInfo")
    up.inputs["From Max"].default_value = height
    tips, col = N("ShaderNodeMix"), N("ShaderNodeMix")
    tips.data_type = col.data_type = "RGBA"
    tips.inputs[6].default_value, tips.inputs[7].default_value = rgba(tip), rgba(alt)
    col.inputs[6].default_value = rgba(root)
    b, tr, mix = N("ShaderNodeBsdfPrincipled"), N("ShaderNodeBsdfTranslucent"), N("ShaderNodeMixShader")
    b.inputs["Roughness"].default_value = 0.5
    b.inputs["Specular IOR Level"].default_value = 0.25
    mix.inputs[0].default_value = glow
    ln(tc.outputs["Object"], sep.inputs[0])
    ln(sep.outputs["Z"], up.inputs["Value"])
    ln(info.outputs["Random"], tips.inputs[0])
    ln(up.outputs[0], col.inputs[0])
    ln(tips.outputs[2], col.inputs[7])
    for target in (b.inputs["Base Color"], tr.inputs["Color"]):
        ln(col.outputs[2], target)
    ln(b.outputs[0], mix.inputs[1])
    ln(tr.outputs[0], mix.inputs[2])
    if haze:
        with_haze(nt, mix.outputs[0], out, haze)
    else:
        ln(mix.outputs[0], out.inputs["Surface"])
    return m


def plain(name, color, haze=0.0, glow=0.0):
    m, nt, out = new_mat(name)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = rgba(color)
    b.inputs["Roughness"].default_value = 0.8
    last = b
    if glow:
        tr, last = nt.nodes.new("ShaderNodeBsdfTranslucent"), nt.nodes.new("ShaderNodeMixShader")
        tr.inputs["Color"].default_value = rgba(color)
        last.inputs[0].default_value = glow
        nt.links.new(b.outputs[0], last.inputs[1])
        nt.links.new(tr.outputs[0], last.inputs[2])
    if haze:
        with_haze(nt, last.outputs[0], out, haze)
    else:
        nt.links.new(last.outputs[0], out.inputs["Surface"])
    return m


# ---------------------------------------------------------------- land
def ground(x, y):
    """Height of the hill. The same formula is in client/src/modules/landing/hill.ts."""
    crest = 2.55 * np.exp(-(((x - 0.8) / 8.5) ** 2))
    rise = smooth(-3.0, 9.0, y) * (1 - 1.3 * smooth(9.0, 20.0, y))
    return crest * rise + 0.1 * np.sin(x * 0.55 + 1.0) * np.cos(y * 0.4)


def grid(xs, ys, zf):
    X, Y = np.meshgrid(xs, ys)
    idx = np.arange(X.size).reshape(X.shape)
    faces = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    return np.stack([X, Y, zf(X, Y)], -1).reshape(-1, 3), faces.tolist()


def weight(ob, name, values):
    ob.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", values.astype(np.float32))


def far_hill(name, y0, y1, half, height, seed, freq, color, haze):
    """A rolling hill behind ours, with bushes on it so it does not look like plastic."""

    def shape(X, Y):
        t = np.clip((Y - y0) / (y1 - y0), 0, 1)
        crest = 0.35 + 1.1 * fbm([X * freq + 40, X * 0 + seed], 3, seed)
        return height * crest * np.sin(t * math.pi / 2) + 0.05 * height * fbm([X * 0.7 + 90, Y * 0.7 + 90], 4, 3) - 0.6

    v, f = grid(np.linspace(-half, half, 300), np.linspace(y0, y1, 60), shape)
    mesh(name, v, f, [plain(name, color, haze)])
    leaf = leafy(f"{name}_leaf", "#3c6a22", "#74a63c", "#94bd4c", 1.0, 0.3, haze)
    quads = []
    for _ in range(46):
        x = rng.uniform(-half * 0.8, half * 0.8)
        y = y0 + (y1 - y0) * rng.uniform(0.55, 1.0)
        z = float(shape(np.array([x]), np.array([y]))[0])
        size = rng.uniform(0.5, 1.25) * height * 0.2
        n = 1100
        d = rng.normal(size=(n, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        lump = 0.8 + 0.4 * fbm([d[:, 0] * 2 + 9, d[:, 1] * 2 + 9, d[:, 2] * 2 + x % 9], 2, 4)
        p = np.array([x, y, z + size * 0.75]) + d * (size * lump * rng.random(n) ** 0.25)[:, None]
        s = size * 0.1
        u = rng.normal(size=(n, 3))
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        w = np.cross(u, d)
        quads.append(np.stack([p - u * s, p + w * s, p + u * s, p - w * s], 1).reshape(-1, 3))
    q = np.concatenate(quads)
    mesh(f"{name}_trees", q, np.arange(len(q)).reshape(-1, 4).tolist(), [leaf], smooth_shade=False)


# ---------------------------------------------------------------- plants
def blade(v, f, base, yaw, h, w, lean, steps=4):
    side = np.array([math.cos(yaw), math.sin(yaw), 0])
    fwd = np.array([-math.sin(yaw), math.cos(yaw), 0])
    start = len(v)
    for i in range(steps):
        t = i / steps
        c = np.array(base) + fwd * lean * t**2 + np.array([0, 0, h * (t - 0.18 * t * t * lean / h)])
        half = side * w * (1 - t**1.6) * 0.5
        v += [c - half, c + half]
    v.append(np.array(base) + fwd * lean + np.array([0, 0, h * (1 - 0.18 * lean / h)]))
    f += [(start + 2 * i, start + 2 * i + 1, start + 2 * i + 3, start + 2 * i + 2) for i in range(steps - 1)]
    f.append((start + 2 * steps - 2, start + 2 * steps - 1, start + 2 * steps))


def tufts(coll, mat, count, blades, hmin, hmax, spread, width):
    for k in range(count):
        v, f = [], []
        for _ in range(blades):
            r, a = spread * math.sqrt(rng.random()), rng.random() * math.tau
            h = rng.uniform(hmin, hmax) * (1 - 0.35 * r / spread)
            blade(v, f, (r * math.cos(a), r * math.sin(a), -0.01), rng.random() * math.tau, h, width * rng.uniform(0.7, 1.3), h * rng.uniform(0.1, 0.75))
        mesh(f"{coll.name}{k}", v, f, [mat], coll)


def head(v, f, slots, at, size, petals, wide, cup, look, detail=5):
    """A flower head facing `look`: petals (slot 1) around a yellow button (slot 2)."""
    q = Vector(look).normalized().to_track_quat("Z", "Y")
    put = lambda x, y, z: np.array(at) + np.array(q @ Vector((x, y, z)))  # noqa: E731
    for p in range(petals):
        a = p * math.tau / petals + rng.uniform(-0.07, 0.07)
        ca, sa, droop = math.cos(a), math.sin(a), rng.uniform(-0.1, 0.12)
        s = len(v)
        for i in range(detail + 1):
            t = i / detail
            half = size * wide * math.sin(math.pi * min(0.94, 0.1 + 0.8 * t**0.75)) ** 0.8
            r = size * (0.12 + 0.88 * t)
            z = size * (cup * t + droop * t * t)
            for off, dip in ((-half, 0.05), (0, 0), (half, 0.05)):
                v.append(put(ca * r - sa * off, sa * r + ca * off, z + dip * size))
        for i in range(detail):
            for c in (0, 1):
                f.append((s + 3 * i + c, s + 3 * i + c + 1, s + 3 * i + c + 4, s + 3 * i + c + 3))
                slots.append(1)
    s, ring = len(v), 10
    for z, r in ((0.02, 0.2), (0.1, 0.17), (0.14, 0.08)):
        v += [put(size * r * math.cos(math.tau * k / ring), size * r * math.sin(math.tau * k / ring), size * (z + cup * 0.15)) for k in range(ring)]
    for j in (0, 1):
        for k in range(ring):
            f.append((s + j * ring + k, s + j * ring + (k + 1) % ring, s + (j + 1) * ring + (k + 1) % ring, s + (j + 1) * ring + k))
            slots.append(2)
    f.append(tuple(s + 2 * ring + k for k in range(ring)))
    slots.append(2)


PETALS = {"pink": "#f48fb8", "rose": "#e8609a", "white": "#fffaf2", "lilac": "#b295ee", "butter": "#ffd75a", "coral": "#ff8a6b"}


def flowers(coll, stem, kinds, per, hmin, hmax, size, spread, haze=0.0):
    heart = plain(f"{coll.name}_heart", "#f5b52e", haze)
    for k, kind in enumerate(kinds):
        petal = plain(f"{coll.name}_{kind}{k}", PETALS[kind], haze, 0.45)
        v, f, slots = [], [], []
        for _ in range(per):
            bx, by = rng.uniform(-spread, spread, 2)
            h, lean, yaw = rng.uniform(hmin, hmax), rng.uniform(0.0, 0.12), rng.random() * math.tau
            n0 = len(f)
            blade(v, f, (bx, by, 0), yaw, h, size * 0.2, lean, 6)
            for _ in range(2):
                blade(v, f, (bx, by, 0), rng.random() * math.tau, h * rng.uniform(0.3, 0.6), size * 0.16, h * 0.3)
            slots += [0] * (len(f) - n0)
            top = np.array([bx - math.sin(yaw) * lean, by + math.cos(yaw) * lean, h - 0.18 * lean])
            head(v, f, slots, top, size * rng.uniform(0.75, 1.2), 8 if kind != "white" else 11, 0.36 if kind != "white" else 0.2, rng.uniform(0.05, 0.35), (rng.uniform(-0.6, 0.4), rng.uniform(-1.0, 0.1), 0.9))
        ob = mesh(f"{coll.name}{k}", v, f, [stem, petal, heart], coll)
        ob.data.polygons.foreach_set("material_index", np.array(slots, dtype=np.int32))


def scatter(ob, coll, attr, density, smin, smax, seed):
    """Geometry nodes: plants from `coll` spread over `ob`, thinned by a vertex attribute."""
    ng = bpy.data.node_groups.new(f"scatter_{coll.name}", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, ln = ng.nodes.new, ng.links.new
    gin, gout, att, mul = N("NodeGroupInput"), N("NodeGroupOutput"), N("GeometryNodeInputNamedAttribute"), N("ShaderNodeMath")
    att.data_type, mul.operation = "FLOAT", "MULTIPLY"
    att.inputs["Name"].default_value, mul.inputs[1].default_value = attr, density
    pts, info, inst = N("GeometryNodeDistributePointsOnFaces"), N("GeometryNodeCollectionInfo"), N("GeometryNodeInstanceOnPoints")
    pts.inputs["Seed"].default_value = seed
    info.inputs["Collection"].default_value = coll
    info.inputs["Separate Children"].default_value = info.inputs["Reset Children"].default_value = True
    inst.inputs["Pick Instance"].default_value = True
    rot, size, join = N("FunctionNodeRandomValue"), N("FunctionNodeRandomValue"), N("GeometryNodeJoinGeometry")
    rot.data_type, size.data_type = "FLOAT_VECTOR", "FLOAT"
    lo, hi = [i for i in rot.inputs if i.type == "VECTOR"]
    lo.default_value, hi.default_value = (-0.12, -0.12, -0.7), (0.12, 0.12, 0.7)
    lo, hi = [i for i in size.inputs if i.type == "VALUE" and i.name in ("Min", "Max")]
    lo.default_value, hi.default_value = smin, smax
    ln(gin.outputs[0], pts.inputs["Mesh"])
    ln(att.outputs[0], mul.inputs[0])
    ln(mul.outputs[0], pts.inputs["Density"])
    ln(pts.outputs["Points"], inst.inputs["Points"])
    ln(info.outputs[0], inst.inputs["Instance"])
    ln(next(o for o in rot.outputs if o.type == "VECTOR"), inst.inputs["Rotation"])
    ln(next(o for o in size.outputs if o.type == "VALUE"), inst.inputs["Scale"])
    ln(gin.outputs[0], join.inputs[0])
    ln(inst.outputs[0], join.inputs[0])
    ln(join.outputs[0], gout.inputs[0])
    ob.modifiers.new(coll.name, "NODES").node_group = ng


def hidden(name):
    return bpy.data.collections.new(name)  # not linked to the scene: only used as instances


GRASS = ("#4c7a22", "#a4d048", "#cbdf62")


def build_meadow():
    v, f = grid(np.linspace(-16, 16, 320), np.linspace(-6, 16, 240), ground)
    land = mesh("hill", v, f, [plain("soil", "#4a7424", 500)])
    x, y, _ = v.T
    seen = (np.abs(x) < 1.2 + (y - CAM[1]) * 0.56).astype(float)
    # flowers grow in drifts, thick at the sides and in front, thin where the agents walk
    drift = smooth(0.5, 0.68, fbm([x * 0.42 + 20, y * 0.6 + 20], 3, 5))
    open_path = 1 - 0.85 * np.exp(-((x / 6.0) ** 4)) * smooth(-0.5, 1.5, y) * (1 - smooth(5.5, 8.5, y))
    weight(land, "grass", seen)
    weight(land, "drift", seen * drift * open_path)
    weight(land, "loose", seen * (0.25 + 0.75 * open_path))
    grass, tall = hidden("grass"), hidden("tall")
    g = leafy("grass", *GRASS, 0.23, haze=500)
    tufts(grass, g, 6, 46, 0.1, 0.23, 0.11, 0.0095)
    tufts(tall, leafy("tall", "#5c8a2c", "#c6dc72", "#e6e08e", 0.36, 0.5, 500), 4, 12, 0.17, 0.35, 0.07, 0.007)
    pinks, mixed = hidden("pinks"), hidden("mixed")
    flowers(pinks, g, ["pink", "rose", "pink", "white"], 4, 0.17, 0.34, 0.05, 0.13, 500)
    flowers(mixed, g, ["white", "lilac", "butter", "white", "coral", "pink"], 2, 0.13, 0.24, 0.036, 0.1, 500)
    scatter(land, grass, "grass", 135, 0.75, 1.3, 1)
    scatter(land, tall, "drift", 16, 0.7, 1.15, 2)
    scatter(land, pinks, "drift", 11, 0.8, 1.3, 3)
    scatter(land, mixed, "loose", 3.4, 0.8, 1.3, 4)
    far_hill("near_hill", 17, 34, 34, 2.6, 5, 0.07, "#8fbf45", 230)
    far_hill("mid_hill", 40, 75, 70, 5.4, 21, 0.035, "#7fb04a", 210)
    far_hill("far_hill", 90, 170, 150, 11.5, 33, 0.018, "#6d9f58", 230)


def build_tufts():
    """Three strips of the same grass, side by side, that stand in front of the agents' feet."""
    g = leafy("grass", *GRASS, 0.19)
    for k in range(3):
        v, f = [], []
        for _ in range(520):
            x = rng.normal(0, 0.27)
            if abs(x) > 0.62:
                continue
            h = rng.uniform(0.09, 0.24) * (1 - 0.75 * (abs(x) / 0.64) ** 2)
            blade(v, f, (x + (k - 1) * 1.5, rng.uniform(-0.07, 0.07), -0.015), rng.random() * math.tau, h, 0.01, h * rng.uniform(0.1, 0.7))
        mesh(f"strip{k}", v, f, [g])
    bloom = hidden("bloom")
    flowers(bloom, g, ["pink", "white", "butter"], 3, 0.15, 0.24, 0.04, 0.17)
    for k, ob in enumerate(list(bloom.objects)):
        scene.collection.objects.link(ob)
        ob.location = ((k - 1) * 1.5 + (-0.22, 0.24, -0.1)[k], -0.06, 0)


def build_front(side):
    """Big flowers right in front of the lens: they melt into soft colour."""
    g = leafy("grass", "#2f5220", "#83b244", "#a9c653", 0.5)
    coll = hidden("front")
    flowers(coll, g, ["pink", "white", "rose", "pink", "lilac", "butter"], 1, 0.42, 0.6, 0.062, 0.01)
    kinds = list(coll.objects)
    reeds = hidden("reeds")
    tufts(reeds, g, 4, 16, 0.3, 0.55, 0.1, 0.011)
    for i in range(60):
        d = rng.uniform(1.5, 3.4)
        out = 0.35 + 0.65 * rng.random() ** 0.6  # 1 = the picture's edge
        x = side * d * 0.56 * out
        base = CAM[2] - d * (0.13 + 0.27 * (1 - out)) - 0.5
        src = kinds[int(rng.integers(len(kinds)))] if i % 5 else list(reeds.objects)[i % 4]
        ob = src.copy()
        scene.collection.objects.link(ob)
        ob.location = (x, CAM[1] + d, base)
        ob.rotation_euler = (rng.uniform(-0.2, 0.2), rng.uniform(-0.25, 0.25), rng.uniform(-0.6, 0.6))


# ---------------------------------------------------------------- clouds: a real volume, lit by the sun
CLOUDS = {  # seed, balls, (half width, half depth, height)
    "cloud_a": (5, 90, (4.6, 1.7, 2.7)),
    "cloud_b": (12, 70, (3.9, 1.4, 1.5)),
    "cloud_c": (27, 120, (7.4, 1.8, 1.9)),
}


def build_cloud(name):
    import openvdb

    seed, count, (wide, deep, high) = CLOUDS[name]
    r = np.random.default_rng(seed)
    step = 0.09 if ARGS.preview else 0.055
    axes = [np.arange(-wide - 1.2, wide + 1.2, step), np.arange(-deep - 1.1, deep + 1.1, step), np.arange(-0.5, high + 1.3, step)]
    X, Y, Z = np.meshgrid(*axes, indexing="ij")
    body = np.full(X.shape, -9.0, dtype=np.float32)
    towers = [(r.uniform(-0.5, 0.5) * wide, r.uniform(0.7, 1.0)) for _ in range(4)]
    for _ in range(count):
        x = float(np.clip(r.normal(0, 0.42), -1, 1)) * wide
        top = high * max(0.34 * (1 - abs(x) / wide / 1.3), *(t * math.exp(-(((x - c) / (wide * 0.3)) ** 2)) for c, t in towers))
        size = r.uniform(0.38, 0.62) * (0.45 + 0.75 * top / high) * min(1.5, high * 0.62)
        z = size * 0.45 + r.random() ** 0.8 * max(0, top - size * 0.8)
        c = (x, r.uniform(-0.6, 0.6) * deep * (1 - 0.5 * abs(x) / wide), z)
        np.maximum(body, 1 - np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2 + ((Z - c[2]) * 1.08) ** 2) / size, out=body)
    puffs = 1 - np.abs(2 * fbm([X * 1.5 + 30, Y * 1.5 + 30, Z * 1.5 + 30], 5, seed) - 1)
    wisps = fbm([X * 3.2 + 50, Y * 3.2 + 50, Z * 3.2 + 50], 4, seed + 9)
    edge = body + 1.15 * (puffs - 0.84) + 0.6 * (wisps - 0.5)
    density = smooth(0.0, 0.16, edge) * smooth(-0.12, 0.3, Z + 0.25 * (wisps - 0.5))
    vdb = openvdb.FloatGrid()
    vdb.copyFromArray(density.astype(np.float32), tolerance=0.004)
    vdb.transform = openvdb.createLinearTransform(voxelSize=step)
    vdb.name, vdb.gridClass = "density", openvdb.GridClass.FOG_VOLUME
    file = Path(bpy.app.tempdir) / f"{name}.vdb"
    openvdb.write(str(file), grids=[vdb])
    vol = bpy.data.volumes.new(name)
    vol.filepath = str(file)
    ob = bpy.data.objects.new(name, vol)
    scene.collection.objects.link(ob)
    ob.location = (axes[0][0], axes[1][0], axes[2][0])
    m, nt, out = new_mat("cloud")
    pv = nt.nodes.new("ShaderNodeVolumePrincipled")
    pv.inputs["Color"].default_value = (0.985, 0.988, 0.995, 1)
    pv.inputs["Density"].default_value = 9
    pv.inputs["Anisotropy"].default_value = 0.35
    nt.links.new(pv.outputs[0], out.inputs["Volume"])
    vol.materials.append(m)
    return wide, high


# ---------------------------------------------------------------- light, camera, render
def light(sky, sky_power, sun_power):
    world = scene.world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value, bg.inputs[1].default_value = rgba(sky), sky_power
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy, sun.angle, sun.color = sun_power, math.radians(3), tuple(lin("#fff0d2"))
    ob = bpy.data.objects.new("sun", sun)
    scene.collection.objects.link(ob)
    ob.rotation_euler = SUN.to_track_quat("Z", "Y").to_euler()


def camera(at=CAM, ortho=0.0, blur=0.0):
    cam = bpy.data.cameras.new("cam")
    ob = bpy.data.objects.new("cam", cam)
    scene.collection.objects.link(ob)
    ob.location, ob.rotation_euler = at, (math.radians(90), 0, 0)
    scene.camera = ob
    cam.clip_start, cam.clip_end = 0.05, 1000
    if ortho:
        cam.type, cam.ortho_scale = "ORTHO", ortho
    else:
        cam.lens, cam.shift_y = LENS, SHIFT_Y
    if blur:
        cam.dof.use_dof = True
        cam.dof.focus_distance, cam.dof.aperture_fstop = 12, blur


def render(name, size, samples, quality=86):
    scene.render.engine = "CYCLES"
    c = scene.cycles
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in () if ARGS.cpu else ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            c.device = "GPU"
            break
    c.samples = max(12, samples // 5) if ARGS.preview else samples
    c.use_adaptive_sampling, c.adaptive_threshold = True, 0.02
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    c.max_bounces, c.transparent_max_bounces, c.volume_bounces = 14, 6, 14
    c.sample_clamp_indirect = 6
    r = scene.render
    k = 0.4 if ARGS.preview else 1
    r.resolution_x, r.resolution_y = int(size[0] * k), int(size[1] * k)
    r.film_transparent = True
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.quality = "WEBP", "RGBA", quality
    scene.view_settings.view_transform = "Standard"
    Path(ARGS.out).mkdir(parents=True, exist_ok=True)
    r.filepath = str(Path(ARGS.out).resolve() / f"{name}.webp")
    log(f"render {name}")
    bpy.ops.render.render(write_still=True)
    log("done")


layer = ARGS.layer
if layer == "meadow":
    build_meadow()
    light("#b4d6f2", 0.95, 5.4)
    camera()
    render(layer, (2048, 1152), 24)
elif layer == "tufts":
    build_tufts()
    light("#b4d6f2", 0.95, 5.4)
    camera((0, -8, 0.13), ortho=4.5)
    render(layer, (1536, 128), 96, 90)
elif layer.startswith("front_"):
    build_front(-1 if layer.endswith("left") else 1)
    light("#a9d2f5", 0.8, 3.6)
    camera(blur=1.1)
    render(layer, (1600, 900), 96, 80)
elif layer in CLOUDS:
    half, tall = build_cloud(layer)
    light("#b9d8f6", 1.15, 7.0)
    width, height = 2 * half + 2, tall + 1.8
    camera((0, -20, height / 2 - 0.55), ortho=width)
    render(layer, (1400, int(1400 * height / width)), 56, 84)
else:
    sys.exit(f"unknown layer {layer}")
