"""Renders the login page background: a calm lake at sunset with an old computer in the grass.

Everything is modelled here (no downloads, no stock photo), so the image is ours to use.
The computer's screen shows client/public/brand/aikya-logo-dark.png.

Run from the repo root (about 1 min for --preview, several minutes for the full 2560x1440):
    "C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup \\
        --python infra/blender/build_auth_scene.py
It writes client/src/modules/auth/sunset.webp, which the auth page imports.
Options (after `--`): --out FILE  --preview  --samples 80  --blend FILE
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

REPO = Path(__file__).resolve().parents[2]
LOGO = REPO / "client" / "public" / "brand" / "aikya-logo-dark.png"

argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=str(REPO / "client" / "src" / "modules" / "auth" / "sunset.webp"))
ap.add_argument("--preview", action="store_true")
ap.add_argument("--samples", type=int, default=80)
ap.add_argument("--blend", default="")
ARGS = ap.parse_args(argv)

T0 = time.time()
rng = np.random.default_rng(7)


def log(msg: str) -> None:
    print(f"[auth {time.time() - T0:6.1f}s] {msg}", flush=True)


def lin(h: str) -> np.ndarray:
    """'#rrggbb' -> linear RGB."""
    c = np.array([int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def smooth(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- noise
_P = rng.permutation(256)
_V = rng.random(256)


def noise(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    xf, yf = x - xi, y - yi
    u, v = xf**3 * (xf * (xf * 6 - 15) + 10), yf**3 * (yf * (yf * 6 - 15) + 10)

    def h(i, j):
        return _V[_P[(_P[i & 255] + j) & 255]]

    top = h(xi, yi) * (1 - u) + h(xi + 1, yi) * u
    bot = h(xi, yi + 1) * (1 - u) + h(xi + 1, yi + 1) * u
    return top * (1 - v) + bot * v


def fbm(x: np.ndarray, y: np.ndarray, octaves: int = 5) -> np.ndarray:
    total, amp, norm = np.zeros(np.broadcast(x, y).shape), 1.0, 0.0
    for o in range(octaves):
        total += amp * noise(x * 2**o + 17.3 * o, y * 2**o - 9.1 * o)
        norm += amp
        amp *= 0.5
    return total / norm


# ---------------------------------------------------------------- scene
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

SUN_AZ, SUN_EL = math.radians(18.5), math.radians(4.2)  # azimuth measured from +Y towards +X
SUN = np.array([math.sin(SUN_AZ) * math.cos(SUN_EL), math.cos(SUN_AZ) * math.cos(SUN_EL), math.sin(SUN_EL)])
CAM = (0.0, -6.0, 0.95)
WATER_Z = -0.75
PC_AT = (1.12, 0.0)


def mesh(name: str, verts, faces, mat=None, smooth_shade: bool = True, coll=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    if smooth_shade:
        me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
    ob = bpy.data.objects.new(name, me)
    (coll or scene.collection).objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


# ---------------------------------------------------------------- sky (painted into an equirect image)
def build_sky() -> None:
    w, h = (2048, 1024) if ARGS.preview else (6144, 3072)
    lon = (np.arange(w) + 0.5) / w * 2 * math.pi - math.pi
    lat = (np.arange(h) + 0.5) / h * math.pi - math.pi / 2
    lon, lat = np.meshgrid(lon, lat)
    # Blender's equirect: centre of the image looks towards -Y... we undo that with the lookup below
    dx, dy, dz = np.cos(lat) * np.sin(lon), np.cos(lat) * np.cos(lon), np.sin(lat)

    stops = [(-0.2, "#8d86a8"), (0.0, "#ffc9a0"), (0.05, "#fbb8a2"), (0.12, "#e9a8b4"), (0.22, "#bda3cb"), (0.36, "#8fa0d2"), (0.6, "#6d8bc6"), (1.0, "#4f70ad")]
    keys = [s[0] for s in stops]
    cols = np.array([lin(s[1]) for s in stops])
    img = np.stack([np.interp(dz, keys, cols[:, i]) for i in range(3)], -1)

    cos_sun = np.clip(dx * SUN[0] + dy * SUN[1] + dz * SUN[2], -1, 1)
    ang = np.degrees(np.arccos(cos_sun))
    # away from the sun the horizon is cooler
    away = smooth(25, 120, ang)[..., None]
    img = img * (1 - 0.35 * away) + lin("#8c93c4") * 0.35 * away

    # long, soft evening clouds on a flat layer far above
    k = 1 / (np.maximum(dz, 0) + 0.075)
    px, py = dx * k, dy * k
    warp = fbm(px * 0.35 + 4, py * 0.5, 3)
    c = fbm(px * 0.42 + warp * 1.6 + 2.0, py * 1.25 + warp * 1.2, 6)
    cover = smooth(0.5, 0.78, c) * smooth(0.02, 0.1, dz) * (1 - 0.55 * smooth(0.35, 0.8, dz))
    lit = np.exp(-ang / 26)[..., None]
    cloud = lin("#e9a9bd") * (1 - lit) + lin("#ffd0a0") * 1.35 * lit
    img = img * (1 - 0.72 * cover[..., None]) + cloud * 0.72 * cover[..., None]

    img += lin("#ffb878") * (0.85 * np.exp(-ang / 9))[..., None]
    img += lin("#ffdcb0") * (1.6 * np.exp(-((ang / 2.6) ** 2)))[..., None]
    img += lin("#fff0d4") * (14 * (1 - smooth(0.85, 1.05, ang)))[..., None]

    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :3] = img
    im = bpy.data.images.new("sky", w, h, float_buffer=True)
    im.colorspace_settings.name = "Linear Rec.709"
    im.pixels.foreach_set(rgba.ravel())
    im.pack()

    world = bpy.data.worlds.new("sky")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    geo = nt.nodes.new("ShaderNodeTexCoord")
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = im
    env.interpolation = "Cubic"
    # our image has +Y in the centre and +X to the right, which is Blender's layout turned by 90 degrees
    rot = nt.nodes.new("ShaderNodeMapping")
    rot.inputs["Rotation"].default_value = (0, 0, math.radians(-90))
    bg = nt.nodes.new("ShaderNodeBackground")
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(geo.outputs["Generated"], rot.inputs["Vector"])
    nt.links.new(rot.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs[0], out.inputs[0])


# ---------------------------------------------------------------- materials
def new_mat(name: str):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    return m, nt, nt.nodes.new("ShaderNodeOutputMaterial")


def rgba(h: str) -> tuple:
    return (*lin(h), 1.0)


def with_haze(nt, shader, out, reach: float) -> None:
    """Evening air: far things fade into a warm haze near the sun and a lilac one elsewhere."""
    cam = nt.nodes.new("ShaderNodeCameraData")
    fade = nt.nodes.new("ShaderNodeMath")
    fade.operation = "MULTIPLY"
    fade.inputs[1].default_value = -1 / reach
    exp = nt.nodes.new("ShaderNodeMath")
    exp.operation = "EXPONENT"
    inv = nt.nodes.new("ShaderNodeMath")
    inv.operation = "SUBTRACT"
    inv.inputs[0].default_value = 1
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = tuple(-SUN)
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs["From Min"].default_value = 0.82
    ramp.inputs["From Max"].default_value = 1.0
    col = nt.nodes.new("ShaderNodeMix")
    col.data_type = "RGBA"
    col.inputs[6].default_value = rgba("#b9a2c6")
    col.inputs[7].default_value = rgba("#ffbf95")
    em = nt.nodes.new("ShaderNodeEmission")
    mix = nt.nodes.new("ShaderNodeMixShader")
    ln = nt.links.new
    ln(cam.outputs["View Distance"], fade.inputs[0])
    ln(fade.outputs[0], exp.inputs[0])
    ln(exp.outputs[0], inv.inputs[1])
    ln(geo.outputs["Incoming"], dot.inputs[0])
    ln(dot.outputs["Value"], ramp.inputs["Value"])
    ln(ramp.outputs[0], col.inputs[0])
    ln(col.outputs[2], em.inputs["Color"])
    ln(inv.outputs[0], mix.inputs[0])
    ln(shader, mix.inputs[1])
    ln(em.outputs[0], mix.inputs[2])
    ln(mix.outputs[0], out.inputs["Surface"])


def plain(name: str, color: str, rough: float = 0.6, haze: float = 0.0, coat: float = 0.0):
    m, nt, out = new_mat(name)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = rgba(color)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    if haze:
        with_haze(nt, b.outputs[0], out, haze)
    else:
        nt.links.new(b.outputs[0], out.inputs["Surface"])
    return m


def leafy(name: str, root: str, tip: str, alt: str, height: float, glow: float = 0.45):
    """Thin plant material: light passes through, colour runs root -> tip and varies per plant."""
    m, nt, out = new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    rng_ = nt.nodes.new("ShaderNodeMapRange")
    rng_.inputs["From Max"].default_value = height
    info = nt.nodes.new("ShaderNodeObjectInfo")
    tips = nt.nodes.new("ShaderNodeMix")
    tips.data_type = "RGBA"
    tips.inputs[6].default_value = rgba(tip)
    tips.inputs[7].default_value = rgba(alt)
    col = nt.nodes.new("ShaderNodeMix")
    col.data_type = "RGBA"
    col.inputs[6].default_value = rgba(root)
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = 0.55
    b.inputs["Specular IOR Level"].default_value = 0.25
    tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = glow
    ln = nt.links.new
    ln(tc.outputs["Object"], sep.inputs[0])
    ln(sep.outputs["Z"], rng_.inputs["Value"])
    ln(info.outputs["Random"], tips.inputs[0])
    ln(rng_.outputs[0], col.inputs[0])
    ln(tips.outputs[2], col.inputs[7])
    ln(col.outputs[2], b.inputs["Base Color"])
    ln(col.outputs[2], tr.inputs["Color"])
    ln(b.outputs[0], mix.inputs[1])
    ln(tr.outputs[0], mix.inputs[2])
    with_haze(nt, mix.outputs[0], out, 90)
    return m


# ---------------------------------------------------------------- land and water
def ground(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Height of the near shore. Flat where the computer stands, sliding into the lake behind it."""
    z = 0.34 * (fbm(x * 0.32 + 3.0, y * 0.32 + 8.0, 3) - 0.5) * 2
    z += 0.42 * np.exp(-(((x - PC_AT[0]) / 2.1) ** 2 + ((y - 0.2) / 1.7) ** 2))  # the knoll
    z -= 0.30 * np.exp(-(((x + 1.6) / 2.2) ** 2 + ((y - 2.0) / 3.0) ** 2))  # a dip that opens the view
    z += 0.35 * smooth(-2.5, -6.0, x) + 0.28 * smooth(3.6, 7.5, x)
    z -= 2.4 * smooth(2.4, 9.5, y + 0.6 * np.sin(x * 0.6))
    flat = np.exp(-(((x - PC_AT[0]) / 0.75) ** 4 + ((y - 0.25) / 0.75) ** 4))
    return z * (1 - flat) + PC_Z * flat


PC_Z = 0.0
PC_Z = float(ground(np.array([PC_AT[0]]), np.array([0.2]))[0]) + 0.28


def grid(xs: np.ndarray, ys: np.ndarray, zf):
    X, Y = np.meshgrid(xs, ys)
    Z = zf(X, Y)
    nx, ny = len(xs), len(ys)
    idx = np.arange(nx * ny).reshape(ny, nx)
    faces = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    return np.stack([X, Y, Z], -1).reshape(-1, 3), faces.tolist()


def build_land() -> object:
    soil = plain("soil", "#2c3320", 0.95, haze=90)
    v, f = grid(np.linspace(-11, 11, 260), np.linspace(-6.5, 12, 220), ground)
    near = mesh("near", v, f, soil)
    # where plants may grow: above the waterline, not under the computer, only where the camera sees
    x, y, z = v.T
    dens = smooth(WATER_Z + 0.03, WATER_Z + 0.2, z)
    under = (np.abs(x - PC_AT[0] - 0.12) < 0.44) & (y > -0.12) & (y < 0.8)
    dens[under] = 0
    dens[np.abs(x) > 1.5 + (y - CAM[1]) * 0.72] = 0
    a = near.data.attributes.new("dens", "FLOAT", "POINT")
    a.data.foreach_set("value", dens.astype(np.float32))
    patches = dens * smooth(0.5, 0.72, fbm(x * 0.75 + 40, y * 0.75, 3))
    a = near.data.attributes.new("patch", "FLOAT", "POINT")
    a.data.foreach_set("value", patches.astype(np.float32))

    # far shores, each paler than the one before
    for i, (dist, height, seed, freq) in enumerate([(70, 5.0, 5, 0.03), (130, 14, 21, 0.017), (230, 31, 33, 0.0095), (400, 62, 58, 0.0055)]):
        mat = plain(f"ridge{i}", ["#33402f", "#3a4550", "#46506a", "#535c80"][i], 1.0, haze=[120, 125, 170, 260][i])

        def ridge(X, Y, dist=dist, height=height, seed=seed, freq=freq):
            t = (Y - dist) / (dist * 0.28)
            crest = 0.25 + 0.95 * fbm(X * freq + seed, np.full_like(X, seed * 1.7), 5) ** 1.35
            rough = 0.09 * (fbm(X * freq * 9, Y * freq * 9 + seed, 4) - 0.5)
            return WATER_Z - 0.4 + height * (crest * np.sin(np.clip(t, 0, 1) * math.pi / 2) + rough * np.clip(t * 3, 0, 1))

        half = dist * 1.05
        v, f = grid(np.linspace(-half, half, 700), np.linspace(dist, dist * 1.3, 40), ridge)
        mesh(f"ridge{i}", v, f, mat)

    m, nt, out = new_mat("water")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = rgba("#24304a")
    b.inputs["Roughness"].default_value = 0.06
    b.inputs["IOR"].default_value = 1.33
    b.inputs["Specular IOR Level"].default_value = 0.9
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.55, 1.9, 1)
    tex = nt.nodes.new("ShaderNodeTexNoise")
    tex.inputs["Scale"].default_value = 1.3
    tex.inputs["Detail"].default_value = 3
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.12
    nt.links.new(tc.outputs["Object"], mp.inputs[0])
    nt.links.new(mp.outputs[0], tex.inputs["Vector"])
    nt.links.new(tex.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    with_haze(nt, b.outputs[0], out, 210)
    mesh("water", [(-500, 2, WATER_Z), (500, 2, WATER_Z), (500, 520, WATER_Z), (-500, 520, WATER_Z)], [(0, 1, 2, 3)], m)
    return near


# ---------------------------------------------------------------- plants
def blade(verts, faces, base, yaw, h, w, lean):
    """One grass blade: four narrowing segments that bend over."""
    side = np.array([math.cos(yaw), math.sin(yaw), 0])
    fwd = np.array([-math.sin(yaw), math.cos(yaw), 0])
    start = len(verts)
    for i in range(4):
        t = i / 4
        c = np.array(base) + fwd * lean * t**2 + np.array([0, 0, h * (t - 0.18 * t * t * (lean / h))])
        half = side * w * (1 - t**1.6) * 0.5
        verts += [c - half, c + half]
    verts.append(np.array(base) + fwd * lean + np.array([0, 0, h * (1 - 0.18 * lean / h)]))
    for i in range(3):
        a = start + 2 * i
        faces.append((a, a + 1, a + 3, a + 2))
    faces.append((start + 6, start + 7, start + 8))


def tufts(coll, mat, count: int, blades: int, hmin: float, hmax: float, spread: float, width: float) -> None:
    for k in range(count):
        v, f = [], []
        for _ in range(blades):
            r, a = spread * math.sqrt(rng.random()), rng.random() * 2 * math.pi
            h = rng.uniform(hmin, hmax) * (1 - 0.35 * r / spread)
            blade(v, f, (r * math.cos(a), r * math.sin(a), -0.01), rng.random() * 2 * math.pi, h, width * rng.uniform(0.7, 1.3), h * rng.uniform(0.1, 0.75))
        mesh(f"{coll.name}{k}", v, f, mat, coll=coll)


def flowers(coll, stem_mat) -> None:
    """Small six-petal flowers in the logo's colours."""
    for k, color in enumerate(["#f7a8c4", "#c9a2f2", "#9fc0ff", "#ffb489", "#fff1e6", "#f58fd0"]):
        petal = plain(f"petal{k}", color, 0.6)
        nt = petal.node_tree
        # a little light through the petals
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        tr = nt.nodes.new("ShaderNodeBsdfTranslucent")
        tr.inputs["Color"].default_value = rgba(color)
        mix = nt.nodes.new("ShaderNodeMixShader")
        mix.inputs[0].default_value = 0.5
        out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
        nt.links.new(b.outputs[0], mix.inputs[1])
        nt.links.new(tr.outputs[0], mix.inputs[2])
        nt.links.new(mix.outputs[0], out.inputs["Surface"])

        v, f = [], []
        slots = []
        for _ in range(3):
            bx, by = rng.uniform(-0.09, 0.09, 2)
            h = rng.uniform(0.13, 0.24)
            n0 = len(f)
            blade(v, f, (bx, by, 0), rng.random() * 6.28, h, 0.006, 0.01)
            slots += [0] * (len(f) - n0)
            tilt = rng.uniform(0.1, 0.55)
            ta = rng.random() * 6.28
            cx, cy = bx, by
            size = rng.uniform(0.013, 0.021)
            for p in range(6):
                a = p * math.pi / 3
                s = len(v)
                for rr, off in ((0.12, 0.0), (0.65, -0.42), (1.0, -0.22), (1.0, 0.22), (0.65, 0.42)):
                    px, py = size * rr * math.cos(a + off), size * rr * math.sin(a + off)
                    pz = 0.25 * size * rr + tilt * (px * math.cos(ta) + py * math.sin(ta))
                    v.append(np.array([cx + px, cy + py, h + pz]))
                f.append((s, s + 1, s + 2, s + 3, s + 4))
                slots.append(1)
        ob = mesh(f"{coll.name}{k}", v, f, stem_mat, coll=coll)
        ob.data.materials.append(petal)
        ob.data.polygons.foreach_set("material_index", np.array(slots, dtype=np.int32))


def scatter(ob, coll, attr: str, density: float, smin: float, smax: float, seed: int) -> None:
    """Geometry nodes: plants from `coll` spread over `ob`, thinned by a vertex attribute."""
    ng = bpy.data.node_groups.new(f"scatter_{coll.name}", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = ng.nodes.new
    gin, gout = N("NodeGroupInput"), N("NodeGroupOutput")
    att = N("GeometryNodeInputNamedAttribute")
    att.data_type = "FLOAT"
    att.inputs["Name"].default_value = attr
    mul = N("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = density
    pts = N("GeometryNodeDistributePointsOnFaces")
    pts.inputs["Seed"].default_value = seed
    info = N("GeometryNodeCollectionInfo")
    info.inputs["Collection"].default_value = coll
    info.inputs["Separate Children"].default_value = True
    info.inputs["Reset Children"].default_value = True
    inst = N("GeometryNodeInstanceOnPoints")
    inst.inputs["Pick Instance"].default_value = True
    rot = N("FunctionNodeRandomValue")
    rot.data_type = "FLOAT_VECTOR"
    lo, hi = [i for i in rot.inputs if i.type == "VECTOR"]
    lo.default_value, hi.default_value = (-0.12, -0.12, 0), (0.12, 0.12, 6.283)
    size = N("FunctionNodeRandomValue")
    size.data_type = "FLOAT"
    lo, hi = [i for i in size.inputs if i.type == "VALUE" and i.name in ("Min", "Max")]
    lo.default_value, hi.default_value = smin, smax
    join = N("GeometryNodeJoinGeometry")
    ln = ng.links.new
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


def build_plants(near) -> None:
    def hidden(name):
        return bpy.data.collections.new(name)  # not linked to the scene: only used as instances

    grass, tall, bloom = hidden("grass"), hidden("tall"), hidden("bloom")
    g = leafy("grass", "#2a3a1a", "#93a94c", "#c4ad5c", 0.17)
    t = leafy("tall", "#2b3318", "#b89a58", "#d8b27a", 0.34, 0.5)
    tufts(grass, g, 6, 46, 0.07, 0.17, 0.10, 0.0075)
    tufts(tall, t, 4, 12, 0.16, 0.33, 0.07, 0.006)
    flowers(bloom, g)
    scatter(near, grass, "dens", 190, 0.75, 1.35, 1)
    scatter(near, tall, "patch", 26, 0.7, 1.2, 2)
    scatter(near, bloom, "patch", 30, 0.8, 1.35, 3)


def build_tree(x: float, y: float, height: float, radius: float) -> None:
    """A leafy tree that frames the left edge."""
    bark = plain("bark", "#2a211d", 0.9)
    leaf = leafy("leaf", "#434d22", "#7f8a3c", "#c98a48", 1.0, 0.5)
    base = float(ground(np.array([x]), np.array([y]))[0])
    v, f = [], []

    def limb(p0, p1, r0, r1):
        p0, p1 = np.array(p0, float), np.array(p1, float)
        d = p1 - p0
        d /= np.linalg.norm(d)
        u = np.cross(d, [0.3, 0.9, 0.1])
        u /= np.linalg.norm(u)
        w = np.cross(d, u)
        s = len(v)
        for p, r in ((p0, r0), (p1, r1)):
            v.extend(p + r * (math.cos(a) * u + math.sin(a) * w) for a in np.linspace(0, 2 * math.pi, 9)[:-1])
        f.extend((s + i, s + (i + 1) % 8, s + 8 + (i + 1) % 8, s + 8 + i) for i in range(8))

    top = (x + 0.15, y, base + height * 0.5)
    limb((x, y, base - 0.2), top, 0.15, 0.09)
    blobs = []
    for _ in range(46):
        a, e = rng.random() * 6.283, rng.uniform(-0.45, 1.0)
        r = radius * rng.uniform(0.35, 1.0)
        c = np.array([x + r * math.cos(a) * math.sqrt(1 - 0.6 * e * e), y + r * 0.8 * math.sin(a), base + height * 0.62 + e * height * 0.36])
        blobs.append((c, rng.uniform(0.25, 0.5)))
        if len(blobs) % 4 == 0:
            limb(top, c - np.array([0, 0, 0.12]), 0.03, 0.004)
    mesh("tree", v, f, bark)

    per = 1500
    c = np.repeat(np.array([b[0] for b in blobs]), per, 0)
    rad = np.repeat([b[1] for b in blobs], per)
    d = rng.normal(size=c.shape)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    p = c + d * (rad * rng.random(len(rad)) ** 0.4)[:, None] * [1.15, 1.15, 0.8]
    s = rng.uniform(0.022, 0.045, len(p))[:, None]
    u = rng.normal(size=p.shape)
    u /= np.linalg.norm(u, axis=1, keepdims=True)
    w = np.cross(u, rng.normal(size=p.shape))
    w /= np.linalg.norm(w, axis=1, keepdims=True)
    quads = np.stack([p - u * s, p + w * s * 0.45, p + u * s, p - w * s * 0.45], 1).reshape(-1, 3)
    mesh("leaves", quads, np.arange(len(quads)).reshape(-1, 4).tolist(), leaf, smooth_shade=False)


# ---------------------------------------------------------------- the computer (1 unit wide, front faces -Y)
def loop(w: float, h: float, r: float, y: float, cz: float, segs: int = 10) -> np.ndarray:
    """Rounded rectangle in the XZ plane."""
    pts = []
    for cx, cy, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for i in range(segs + 1):
            a = math.radians(a0 + 90 * i / segs)
            pts.append((cx * (w / 2 - r) + r * math.cos(a), y, cz + cy * (h / 2 - r) + r * math.sin(a)))
    return np.array(pts)


def loft(name: str, loops: list[np.ndarray], mat, cap: bool = False, parent=None):
    n = len(loops[0])
    v = np.concatenate(loops)
    f = [(k * n + i, k * n + (i + 1) % n, (k + 1) * n + (i + 1) % n, (k + 1) * n + i) for k in range(len(loops) - 1) for i in range(n)]
    if cap:
        f.append(tuple((len(loops) - 1) * n + i for i in range(n)))
    ob = mesh(name, v, f, mat)
    ob.parent = parent
    # keep crisp edges between the flat parts
    ob.data.set_sharp_from_angle(angle=math.radians(35))
    return ob


def build_computer() -> None:
    shell = plain("shell", "#7f93b8", 0.4, coat=0.2)
    trim = plain("trim", "#f0936f", 0.45)
    dark = plain("dark", "#1b1c26", 0.6)
    grey = plain("grey", "#3e4c68", 0.5)
    root = bpy.data.objects.new("computer", None)
    scene.collection.objects.link(root)
    root.location = (PC_AT[0], PC_AT[1], PC_Z + 0.025)
    root.rotation_euler = (math.radians(-1.0), math.radians(0.8), math.radians(-21))

    S = 0.77  # centre height of the screen
    B = 0.61  # centre height of the case
    loft(
        "case",
        [
            loop(0.83, 0.70, 0.055, 0.03, S),
            loop(0.83, 0.70, 0.055, 0.006, S),
            loop(0.842, 0.712, 0.06, 0.0, S),
            loop(0.965, 1.185, 0.05, 0.0, B),
            loop(0.988, 1.208, 0.058, 0.006, B),
            loop(1.0, 1.22, 0.06, 0.02, B),
            loop(1.0, 1.22, 0.06, 0.33, B),
            loop(0.985, 1.205, 0.055, 0.345, B),
            loop(0.93, 1.10, 0.07, 0.352, B - 0.02),
            loop(0.92, 1.09, 0.08, 0.37, B - 0.02),
            loop(0.74, 0.84, 0.09, 0.86, B - 0.05),
            loop(0.70, 0.80, 0.08, 0.88, B - 0.05),
        ],
        shell,
        cap=True,
        parent=root,
    )
    loft("bezel", [loop(0.83, 0.70, 0.055, 0.008, S), loop(0.80, 0.67, 0.055, 0.004, S), loop(0.785, 0.655, 0.06, 0.012, S), loop(0.735, 0.605, 0.065, 0.055, S)], trim, parent=root)

    # screen: a slightly bulging sheet with the logo on it
    nx, nz, w, h = 48, 40, 0.75, 0.62
    u, t = np.meshgrid(np.linspace(-1, 1, nx), np.linspace(-1, 1, nz))
    v = np.stack([u * w / 2, 0.062 - 0.045 * (1 - 0.5 * (u**2 + t**2)), S + t * h / 2], -1).reshape(-1, 3)
    idx = np.arange(nx * nz).reshape(nz, nx)
    f = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    m, nt, out = new_mat("screen")
    scr = mesh("screen", v, f.tolist(), m)
    scr.parent = root
    uv = scr.data.uv_layers.new(name="uv")
    corner = np.empty(len(scr.data.loops), dtype=np.int32)
    scr.data.loops.foreach_get("vertex_index", corner)
    uv.data.foreach_set("uv", np.stack([(u + 1) / 2, (t + 1) / 2], -1).reshape(-1, 2)[corner].astype(np.float32).ravel())

    logo = bpy.data.images.load(str(LOGO))
    lw = 0.62  # share of the screen width
    lh = lw * w / h * logo.size[1] / logo.size[0]
    uvn = nt.nodes.new("ShaderNodeUVMap")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.vector_type = "TEXTURE"
    mp.inputs["Location"].default_value = (0.5 - lw / 2, 0.5 - lh / 2, 0)
    mp.inputs["Scale"].default_value = (lw, lh, 1)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = logo
    tex.extension = "CLIP"
    # warm glow, a touch darker towards the corners like a real tube
    grad = nt.nodes.new("ShaderNodeTexGradient")
    grad.gradient_type = "SPHERICAL"
    gm = nt.nodes.new("ShaderNodeMapping")
    gm.inputs["Location"].default_value = (-0.5, -0.5, 0)
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = rgba("#f3cf9f")
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = rgba("#fff0d2")
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = 1.0
    gloss = nt.nodes.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Roughness"].default_value = 0.12
    add = nt.nodes.new("ShaderNodeMixShader")
    add.inputs[0].default_value = 0.04
    ln = nt.links.new
    ln(uvn.outputs[0], mp.inputs[0])
    ln(mp.outputs[0], tex.inputs[0])
    ln(uvn.outputs[0], gm.inputs[0])
    ln(gm.outputs[0], grad.inputs[0])
    ln(grad.outputs[0], ramp.inputs[0])
    ln(tex.outputs["Alpha"], mix.inputs[0])
    ln(ramp.outputs[0], mix.inputs[6])
    ln(tex.outputs["Color"], mix.inputs[7])
    ln(mix.outputs[2], em.inputs[0])
    ln(em.outputs[0], add.inputs[1])
    ln(gloss.outputs[0], add.inputs[2])
    ln(add.outputs[0], out.inputs["Surface"])

    def slab(name, x0, x1, y0, y1, z0, z1, mat):
        w_, h_ = x1 - x0, z1 - z0
        r = min(w_, h_) * 0.18
        cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
        loops = [loop(w_ - 2 * r * k, h_ - 2 * r * k, r, y, cz, 5) for y, k in ((y0, 0.5), (y0 + r * 0.5, 0), (y1, 0))]
        for lp in loops:
            lp[:, 0] += cx
        front = mesh(f"{name}_face", loops[0], [tuple(range(len(loops[0])))], mat)
        front.parent = root
        loft(name, loops, mat, cap=True, parent=root)

    slab("drive", -0.13, 0.13, -0.004, 0.02, 0.135, 0.265, grey)
    slab("slot", -0.105, 0.105, -0.007, 0.02, 0.205, 0.222, dark)
    slab("eject", 0.06, 0.105, -0.012, 0.02, 0.155, 0.18, trim)
    slab("power", 0.34, 0.39, -0.010, 0.02, 0.17, 0.22, grey)
    slab("plinth", -0.42, 0.42, 0.05, 0.62, -0.07, 0.03, grey)
    for i in range(9):  # vents down the side
        z = 0.22 + i * 0.045
        slab(f"vent{i}", 0.49, 0.5015, 0.10, 0.26, z, z + 0.016, dark)

    led, nt, out = new_mat("led")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = rgba("#ffb060")
    em.inputs["Strength"].default_value = 6
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    slab("led", 0.295, 0.31, -0.006, 0.02, 0.187, 0.202, led)


# ---------------------------------------------------------------- light, camera, render
def light_and_camera() -> None:
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 8.0
    sun.angle = math.radians(2.5)
    sun.color = tuple(lin("#ffb27a"))
    ob = bpy.data.objects.new("sun", sun)
    scene.collection.objects.link(ob)
    # a lamp shines along its -Z; lift it a little above the painted sun so light reaches the grass
    from mathutils import Vector

    up = Vector((SUN[0], SUN[1], SUN[2] + 0.10))
    ob.rotation_euler = up.to_track_quat("Z", "Y").to_euler()

    # soft light from behind the camera, so the front of the computer is not a silhouette
    fill = bpy.data.lights.new("fill", "AREA")
    fill.energy = 190
    fill.size = 5
    fill.color = tuple(lin("#ffd9cf"))
    ob = bpy.data.objects.new("fill", fill)
    scene.collection.objects.link(ob)
    ob.location = (-3.5, -7.5, 4.5)
    ob.rotation_euler = (Vector((-3.5, -7.5, 4.5)) - Vector((1.0, 0, 0.6))).to_track_quat("Z", "Y").to_euler()

    cam = bpy.data.cameras.new("cam")
    cam.lens = 35
    cam.clip_end = 2000
    cam.shift_y = 0.012
    cam.dof.use_dof = True
    cam.dof.focus_distance = 6.1
    cam.dof.aperture_fstop = 1.6
    ob = bpy.data.objects.new("cam", cam)
    scene.collection.objects.link(ob)
    ob.location = CAM
    ob.rotation_euler = (math.radians(90), 0, 0)
    scene.camera = ob


def render() -> None:
    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.samples = 24 if ARGS.preview else ARGS.samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.02
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces = 6
    c.transparent_max_bounces = 4
    c.sample_clamp_indirect = 4
    r = scene.render
    r.resolution_x, r.resolution_y = (960, 540) if ARGS.preview else (2560, 1440)
    r.image_settings.file_format = "PNG" if ARGS.out.endswith(".png") else "WEBP"
    r.image_settings.color_mode = "RGB"
    r.image_settings.quality = 92
    r.filepath = str(Path(ARGS.out).resolve())
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    if ARGS.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(ARGS.blend).resolve()))
    log("render")
    bpy.ops.render.render(write_still=True)
    log(f"wrote {r.filepath}")


log("sky")
build_sky()
log("land")
land = build_land()
log("plants")
build_plants(land)
build_tree(-4.15, 1.6, 4.0, 1.55)
log("computer")
build_computer()
light_and_camera()
render()
