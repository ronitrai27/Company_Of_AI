"""Bakes the things a user can change in the office (plants, paintings, vault, lounge, shelf, drinks), and the room without them.

The room and today's items come from build_office.py itself, so there is one source for them. After a change
there, run `base` here. How the other items look: decor_items.py. The list the app shows: client/src/modules/office/decor.ts.

Run from the repo root:
    blender.exe -b --factory-startup --python infra/blender/build_decor.py -- <what>
    what: base            the room without the changeable things (about 10 minutes)
          items [slot]    every item of every slot, or of one slot (all: about 25 minutes)
          surfaces [kind] the other walls and floors (surfaces.py), or only "wall" or "floor" (about 12 minutes)
          thumbs          the pictures in the dialog
          look <folder>   quick pictures of the models, to check shapes
Add FAST=1 (environment) for a rough and quick bake.
Output: client/public/models/decor/room.glb, client/public/models/decor/<slot>/<item>.glb (also wall/ and floor/), client/public/decor/*.webp

Why an item is baked inside its slot: light belongs to the place. A plant in the corner is darker than one at the front.
The shadow is a see-through picture on the floor and walls: bake the light there with and without the item, and
the difference is the shadow. So a swapped item never leaves an old shadow behind.
"""
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = REPO / "client" / "public"
WHAT, *REST = sys.argv[sys.argv.index("--") + 1 :]
sys.argv = [sys.argv[0], "--"]  # office_lib reads the arguments too
sys.path.insert(0, str(HERE))

import bpy  # noqa: E402
import decor_items as items  # noqa: E402
import numpy as np  # noqa: E402
import office_lib as lib  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from surfaces import COVERED, SURFACES  # noqa: E402

FAST = "FAST" in os.environ
E = 5.045  # inside of the walls: they stand at 5.05

# slot: place, turn, scale, items, and the flat pieces that catch its shadow.
# A piece is (surface, from, to): floor (x, z), back wall (x, y) or left wall (z, y).
SLOTS = {
    "plant_corner": ((-4.25, 0, -4.25), 0, 1.25, items.PLANTS, [("floor", (-E, -E), (-3.0, -3.0)), ("back", (-E, 0), (-3.0, 2.8)), ("left", (-E, 0), (-3.0, 2.8))]),
    "plant_door": ((2.05, 0, -4.3), 0, 0.9, items.PLANTS, [("floor", (0.9, -E), (3.0, -3.4)), ("back", (0.9, 0), (3.0, 2.0))]),
    "plant_front": ((4.4, 0, 4.4), 0, 1.0, items.PLANTS, [("floor", (3.0, 3.0), (5.15, 5.15))]),
    "plant_manager": ((5.7, 0, -4.7), 0, 0.95, items.PLANTS, [("floor", (5.25, -E), (6.9, -3.7)), ("back", (5.25, 0), (6.9, 2.0))]),
    "painting_manager": ((6.7, 1.9, -5.02), 0, 1.0, items.PAINTINGS, [("back", (5.7, 1.1), (7.7, 2.6))]),
    "painting_lounge": ((-5.02, 1.95, 3.85), math.pi / 2, 1.0, items.PAINTINGS, [("left", (2.9, 1.1), (4.9, 2.7))]),
    "vault": ((4.6, 0, -4.62), 0, 1.0, items.VAULTS, [("floor", (3.2, -E), (5.15, -3.4)), ("back", (3.2, 0), (5.15, 2.4))]),
    "shelf": ((-4.55, 0, -1.6), 0, 1.0, items.SHELVES, [("floor", (-E, -3.2), (-3.4, 0.0)), ("left", (-3.2, 0), (0.0, 2.4))]),
    "drink": ((4.5, 0, 0.6), 0, 1.0, items.DRINKS, [("floor", (3.7, -0.2), (5.15, 1.45))]),
    "lounge": ((-2.55, 0, 1.9), 0, 1.0, items.LOUNGES, [("floor", (-E, -1.0), (-0.2, 4.4)), ("left", (-1.0, 0), (4.4, 1.9))]),
}
EDGES = {("floor", 0, -E), ("floor", 1, -E), ("floor", 0, 5.15), ("floor", 1, 5.15), ("floor", 0, 5.25),
         ("back", 0, -E), ("back", 0, 5.15), ("back", 0, 5.25), ("back", 1, 0), ("left", 0, -E), ("left", 1, 0)}


# ---------- geometry ----------
def real_office():
    """Runs the real build script without its last step, with a name on each swappable thing."""
    path = HERE / "build_office.py"
    text = path.read_text(encoding="utf-8")
    text = text[: text.index("\nfinish(\n")]

    def name(old, new):
        nonlocal text
        assert text.count(old) == 1, f"build_office.py changed: {old}"
        text = text.replace(old, new)

    name("with group((-2.55, 0, 1.9)):", 'with group((-2.55, 0, 1.9), name="lounge__original"):')
    name('name="obj_vault"', 'name="vault__original"')
    name("with group((-4.55, 0, -1.6)):", 'with group((-4.55, 0, -1.6), name="shelf__original"):')
    name("with group((4.5, 0, 0.6)):", 'with group((4.5, 0, 0.6), name="drink__original"):')
    name("with group((-0.6, 1.9, -FLOOR / 2 + WALL_T / 2 + 0.03 - CZ)):", 'with group((-0.6, 1.9, -FLOOR / 2 + WALL_T / 2 + 0.03 - CZ), name="painting_manager__original"):')
    name("    plant((-1.6, 0, -1.65), 0.95)", '    with group(name="plant_manager__original"):\n        plant((-1.6, 0, -1.65), 0.95)')
    for slot, line in (("corner", "plant((-4.25, 0, -4.25), 1.25)"), ("door", "plant((2.05, 0, -4.3), 0.9)"), ("front", "plant((4.4, 0, 4.4), 1.0)")):
        name(line, f'with group(name="plant_{slot}__original"):\n    {line}')
    exec(compile(text, str(path), "exec"), {"__name__": "office", "__file__": str(path)})


def alternatives(wanted):
    for slot, (pos, turn, scale, choices, _) in SLOTS.items():
        if slot in wanted:
            for item, build in choices.items():
                with lib.group(pos, (0, turn, 0), scale, name=f"{slot}__{item}"):
                    build()


def original_for_empty_wall():
    """The lounge wall can also have the painting the manager has today."""
    pos, turn, *_ = SLOTS["painting_lounge"]
    with lib.group(pos, (0, turn, 0), name="painting_lounge__original"):
        lib.box((1.0, 0.75, 0.04), mat="frame", r=0.01)
        lib.plane(0.88, 0.63, (0, 0, 0.022), mat="print_bg")
        items.shape([(-0.225, -0.21), (0.225, -0.21), (0, 0.18)], "print", 0.027)


def show_only(name):
    """Every fixed thing, plus one swappable item (or none)."""
    for n, ob in lib.FINAL.items():
        ob.hide_render = "__" in n and item_of(n) != name


def item_of(name):
    """vault__safe__door -> vault__safe: a door belongs to its vault."""
    return "__".join(name.split("__")[:2])


def bake_with_doors(name):
    """The thing itself, and its doors as parts that can open. With the doors shut it would be black inside and
    on their backs, so each is baked without the other. Drawers are baked pulled out. Returns the parts."""
    doors = [n for n in lib.FINAL if n.startswith(f"{name}__")]
    for d in doors:
        lib.FINAL[d].hide_render = True
    if doors:
        quality(768, 72)
    body = lib.bake_sheet(name, [name])
    parts = [dress(lib.FINAL[name], "item", baked_material("baked", body))]
    parts[0].hide_render = True
    if doors:
        drawers = any(items.PULLED[d] for d in doors)
        lib.FINAL[name].hide_render = not drawers
        for d in doors:
            lib.FINAL[d].hide_render = False
            lib.FINAL[d].location = lib.ROOT @ Vector((0, 0, items.PULLED[d]))
        bpy.context.view_layer.update()
        quality(512, 72)
        m = baked_material("baked_doors", lib.bake_sheet(f"{name}_doors", doors))
        for d in doors:
            lib.FINAL[d].location = (0, 0, 0)
            bpy.context.view_layer.update()
            part = dress(lib.FINAL[d], d.split("__")[2], m)
            pivot = lib.ROOT @ items.PIVOTS[d]
            part.data.transform(Matrix.Translation(-pivot))
            part.matrix_world = Matrix.Translation(pivot)
            parts.append(part)
    return parts


# ---------- shadows ----------
def shadow_mesh(slot):
    """All pieces of a slot side by side in one picture. Returns (object, faces per surface)."""
    pieces = SLOTS[slot][4]
    verts, faces, uvs = [], [], []
    for i, (surface, (a0, b0), (a1, b1)) in enumerate(pieces):
        for a, b, u, v in ((a0, b0, 0, 0), (a1, b0, 1, 0), (a1, b1, 1, 1), (a0, b1, 0, 1)):
            p = {"floor": (a, 0.004, b), "back": (a, b, -E), "left": (-E, b, a)}[surface]
            verts.append(lib.ROOT.to_3x3() @ Vector(p))
            uvs.append(((i + u) / len(pieces), v))
        k = i * 4
        # floor and left wall need the other winding to face into the room
        faces.append((k, k + 1, k + 2, k + 3) if surface == "back" else (k + 3, k + 2, k + 1, k))
    me = bpy.data.meshes.new("shadow")
    me.from_pydata(verts, [], faces)
    layer = me.uv_layers.new(name="bake")
    for loop in me.loops:
        layer.data[loop.index].uv = uvs[loop.vertex_index]
    ob = bpy.data.objects.new("shadow", me)
    lib.COLL.objects.link(ob)
    me.materials.append(lib.flat("catcher", "#a9a7a3", 0.8))
    return ob


def light_on(ob, size, samples):
    """How bright the surface looks on screen (same tone curve as office_lib)."""
    img = bpy.data.images.new("shadow_light", size[0], size[1], alpha=False, float_buffer=True)
    nt = ob.data.materials[0].node_tree
    for n in [n for n in nt.nodes if n.name == "BAKE_TARGET"]:
        nt.nodes.remove(n)
    n = nt.nodes.new("ShaderNodeTexImage")
    n.name, n.image = "BAKE_TARGET", img
    nt.nodes.active = n
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.context.scene.cycles.samples = samples
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, margin=0, use_clear=True, target="IMAGE_TEXTURES")
    x = lib.denoise(img)[:, :3].mean(axis=1).reshape(size[1], size[0]) * 0.38
    bpy.data.images.remove(img)
    return x * (1 + x / 2.56) / (1 + x)


def fill_covered(part):
    """Under a rug it is pitch black. Nobody sees that, but its edge would show as a dark line around the rug.
    So covered pixels (and 2 around them) take the light shadow next to them instead."""
    todo = part > 0.6
    for _ in range(2):
        p = np.pad(todo, 1)
        todo = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    while todo.any() and not todo.all():
        known = np.pad(~todo, 1).astype(np.float32)
        light = np.pad(np.where(todo, 0, part), 1)
        near = lambda a: a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:]  # noqa: E731
        ready = todo & (near(known) > 0)
        part[ready] = (near(light) / np.maximum(near(known), 1))[ready]
        todo &= ~ready


def shadow_image(slot, with_item, without):
    pieces = SLOTS[slot][4]
    alpha = np.clip(1 - with_item / np.maximum(without, 1e-3), 0, 0.92)
    alpha = np.clip((alpha - 0.012) / 0.988, 0, 1)  # the bake's noise is not a shadow
    h, w = alpha.shape
    side = w // len(pieces)
    ramp = np.linspace(0, 1, side)
    for i, (surface, lo, hi) in enumerate(pieces):
        part = alpha[:, i * side : (i + 1) * side]
        fill_covered(part)
        for axis in (0, 1):  # fade out where the piece ends in the middle of a surface
            line = np.ones(side)
            if (surface, axis, lo[axis]) not in EDGES:
                line *= np.clip(ramp / 0.12, 0, 1)
            if (surface, axis, hi[axis]) not in EDGES:
                line *= np.clip((1 - ramp) / 0.12, 0, 1)
            part *= line[None, :] if axis == 0 else line[:, None]
    px = np.zeros((h, w, 4), np.float32)
    px[..., 3] = alpha
    img = bpy.data.images.new(f"shadow_{slot}", w, h, alpha=True)
    img.pixels.foreach_set(px.ravel())
    return img


# ---------- export ----------
def baked_material(name, img, see_through=False):
    m = bpy.data.materials.new(name)
    nt = lib._tree(m)
    b = lib._bsdf(nt)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    if see_through:
        nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
        m.surface_render_method = "BLENDED"
    return m


def dress(ob, name, material):
    """A copy with only the baked picture on it; the real one keeps its materials for the next bake."""
    me = ob.data.copy()
    me.materials.clear()
    me.materials.append(material)
    for uv in [u for u in me.uv_layers if u.name != "bake"]:
        me.uv_layers.remove(uv)
    copy = bpy.data.objects.new(name, me)
    copy.matrix_world = ob.matrix_world
    lib.COLL.objects.link(copy)
    return copy


def export(path, obs):
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_normals=False,
                              export_texcoords=True, export_materials="EXPORT", export_image_format="WEBP", export_image_quality=82)
    for o in obs:
        bpy.data.objects.remove(o, do_unlink=True)
    lib.log(f"DONE {path.relative_to(OUT)} {path.stat().st_size // 1024} KB")


def quality(res, samples):
    lib.ARGS.res, lib.ARGS.samples = (res // 2, 24) if FAST else (res, samples)


def bake_base():
    show_only(None)
    quality(2048, 128)
    fixed = [n for n in lib.FINAL if "__" not in n]
    shell = ["floor", "wall_back", "wall_left", "wall_mgr", "glass_frames"]
    sheets = {"shell": shell, "props": [n for n in fixed if n not in shell]}
    # bake both before dressing: the real colours must keep bouncing light around
    images = {sheet: lib.bake_sheet(sheet, names) for sheet, names in sheets.items()}
    out = []
    for sheet, names in sheets.items():
        m = baked_material(f"baked_{sheet}", images[sheet])
        for n in names:
            ob = lib.FINAL[n]
            ob.name = f"{n}_real"
            out.append(dress(ob, n, m))
    export(OUT / "models/decor/room.glb", out)


def cover(ob, side, material):
    """Puts the material on the big faces towards the room; edges, skirting boards and windows stay as they are.
    The big faces on the other side are never seen, so they go: that leaves more of the picture for the rest."""
    import bmesh

    me = ob.data
    plain = {i for i, m in enumerate(me.materials) if m.name in ("wall", "floor")}
    for i in plain:
        if me.materials[i].name == "floor":
            me.materials[i] = lib.flat("floor_edge", "#9c9a96")  # no grey tile lines around a wooden floor
    me.materials.append(material)
    bm = bmesh.new()
    bm.from_mesh(me)
    facing = [(f, f.normal.dot(Vector(side))) for f in bm.faces if f.material_index in plain]
    for face, amount in facing:
        if amount > 0.99:
            face.material_index = len(me.materials) - 1
    bmesh.ops.delete(bm, geom=[f for f, amount in facing if amount < -0.99], context="FACES")
    bm.to_mesh(me)
    bm.free()


def bake_surfaces(kinds):
    show_only(None)
    for kind in kinds:
        names = list(COVERED[kind])
        for choice, build in SURFACES[kind].items():
            real = {n: lib.FINAL[n].data for n in names}
            material = build()
            for n in names:
                lib.FINAL[n].data = real[n].copy()
                cover(lib.FINAL[n], COVERED[kind][n], material)
            quality(2048, 64)
            m = baked_material("baked", lib.bake_sheet(choice, names))
            out = []
            for n in names:
                ob = lib.FINAL[n]
                ob.name = f"{n}_real"
                out.append(dress(ob, n, m))
                ob.data = real[n]
            export(OUT / f"models/decor/{kind}/{choice}.glb", out)


def bake_items(wanted):
    for slot in wanted:
        shadow = shadow_mesh(slot)
        n = len(SLOTS[slot][4])
        side = 384 if slot == "lounge" else 192
        size = (side * n, side)
        samples = 24 if FAST else 80
        show_only(None)
        empty = light_on(shadow, size, samples)
        for name in [f for f in lib.FINAL if f.startswith(f"{slot}__") and f == item_of(f)]:
            item = name.split("__")[1]
            show_only(name)
            shadow.hide_render = False
            img = shadow_image(slot, light_on(shadow, size, samples), empty)
            shadow.hide_render = True
            quality(1024 if slot in ("lounge", "shelf") else 512, 72)
            things = bake_with_doors(name)
            m = baked_material("shadow", img, see_through=True)
            parts = []
            left = [i for i, p in enumerate(SLOTS[slot][4]) if p[0] == "left"]
            for part, drop in (("shadow", left), ("shadow_left", [i for i in range(n) if i not in left])):
                if len(drop) < n:  # the left wall can be hidden, so its shadow is a piece of its own
                    ob = dress(shadow, part, m)
                    keep_faces(ob, [i for i in range(n) if i not in drop])
                    shrink_uv(ob, n, side)
                    parts.append(ob)
            export(OUT / f"models/decor/{slot}/{item}.glb", [*things, *parts])
        bpy.data.objects.remove(shadow, do_unlink=True)


def shrink_uv(ob, n, side):
    """Stay 1.5 pixels away from the next piece in the picture, or its dark edge shows as a thin line on the wall."""
    layer = ob.data.uv_layers["bake"].data
    for face in ob.data.polygons:
        mid = (int(sum(layer[k].uv.x for k in face.loop_indices) / 4 * n) + 0.5) / n
        for k in face.loop_indices:
            u, v = layer[k].uv
            layer[k].uv = (mid + (u - mid) * (1 - 3 / side), 0.5 + (v - 0.5) * (1 - 3 / side))


def keep_faces(ob, keep):
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.index not in keep], context="FACES")
    bm.to_mesh(ob.data)
    bm.free()


# ---------- pictures ----------
def picture(path, name, size, samples, wall_item):
    """One item from the office's own angle, on nothing."""
    s = bpy.context.scene
    for n, ob in lib.FINAL.items():
        ob.hide_render = item_of(n) != name
    pts = [ob.matrix_world @ v.co for n, ob in lib.FINAL.items() if item_of(n) == name for v in ob.data.vertices]
    ahead = Vector((0.12, -1, 0.05) if wall_item else (0.592, -0.592, 0.548)).normalized()
    quat = ahead.to_track_quat("Z", "Y")
    flat = [quat.inverted() @ p for p in pts]
    lo = Vector([min(p[i] for p in flat) for i in range(3)])
    hi = Vector([max(p[i] for p in flat) for i in range(3)])
    cam = bpy.data.objects.get("cam")
    if not cam:
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
        lib.COLL.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(hi.x - lo.x, (hi.y - lo.y)) * 1.12
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = quat
    cam.location = quat @ Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, hi.z + 5))
    s.camera = cam
    s.render.film_transparent = True
    s.render.resolution_x = s.render.resolution_y = size
    s.render.image_settings.file_format = "WEBP"
    s.render.image_settings.color_mode = "RGBA"
    s.render.image_settings.quality = 88
    s.view_settings.view_transform = "Raw"  # the bakes are shown without the usual curve, so the pictures too
    s.view_settings.exposure = -0.75
    s.cycles.samples, s.cycles.use_denoising = samples, True
    s.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def pictures(folder, size, samples):
    done = set()
    for name in [n for n in lib.FINAL if "__" in n and n == item_of(n)]:
        slot, item = name.split("__")
        key = f"{slot.split('_')[0]}_{item}"
        if key in done or slot == "painting_lounge":
            continue
        done.add(key)
        picture(folder / f"{key}.webp", name, size, samples, slot.startswith("painting"))


real_office()
if WHAT not in ("base", "surfaces"):
    todo = REST if WHAT == "items" and REST else list(SLOTS)
    alternatives(todo)
    original_for_empty_wall()
lib.join_parts()
for name, ob in lib.FINAL.items():
    if "__" in name:
        lib.log(f"ITEM {name}: {sum(len(p.vertices) - 2 for p in ob.data.polygons)} triangles")
lib.setup_lighting(1.8)
if WHAT == "base":
    bake_base()
elif WHAT == "surfaces":
    bake_surfaces(REST or list(SURFACES))
elif WHAT == "items":
    bake_items(todo)
elif WHAT == "thumbs":
    (OUT / "decor").mkdir(parents=True, exist_ok=True)
    pictures(OUT / "decor", 320, 48)
elif WHAT == "look":
    pictures(Path(REST[0]), 360, 12)
