"""Big plush pictures of the agents: <folder>/<name>.webp.

Run: blender -b -P infra/blender/build_agents.py -- <folder> portraits [draft] [<agent> ...]
`draft` is a quick look: small pictures with little light sampling.
The bodies are the same as in the office. Only here they get short, soft fur, which is far too heavy for the browser.
"""
import math

import bpy
from mathutils import Color, Vector
from mathutils.bvhtree import BVHTree

SIZE = (960, 840)
# (width of the picture in metres, height of its top edge, turn to the side in degrees, middle from left to right)
FRAMES = {
    "rox": (1.36, 1.38, 16, 0), "riya": (1.2, 1.51, 14, 0), "karan": (1.12, 1.13, -14, 0), "sara": (1.34, 1.36, 12, 0.08),
    "dev": (1.36, 1.5, -14, 0), "maya": (1.44, 1.2, 13, 0), "simran": (1.34, 1.25, 15, 0.05),
}
EYES = 1.35  # a little bigger than in the office, because these are close-ups
# fur that should not simply follow the skin: thick fur makes these three look too red or too brown
FUR = {"sara": "#FF9A5E", "dev": "#FFE070", "maya": "#FFABC9"}
HAIR = 0.034  # length in metres


def fur_material(skin):
    """The colour of the skin, but lighter: hairs shade each other, so the same colour would look much darker."""
    m = skin.copy()
    m.name = f"{skin.name}_fur"
    color = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]
    hue = Color(color.default_value[:3])
    hue.v = min(1, hue.v * 1.7)
    hue.s *= 0.93
    if skin.name in FUR:
        hue = Color([int(FUR[skin.name][i : i + 2], 16) / 255 for i in (1, 3, 5)]).from_srgb_to_scene_linear()
    color.default_value = (*hue, 1)
    return m


def surface(ob):
    points = [ob.matrix_world @ v.co for v in ob.data.vertices]
    return BVHTree.FromPolygons(points, [tuple(p.vertices) for p in ob.data.polygons])


def fur(ob, keep_clear):
    """Short hair all over `ob`, except close to the surfaces in `keep_clear` (eyes, tie, glasses)."""
    smooth = ob.modifiers.new("smooth", "SUBSURF")
    smooth.levels = smooth.render_levels = 2
    with bpy.context.temp_override(object=ob, active_object=ob):
        bpy.ops.object.modifier_apply(modifier=smooth.name)

    group = ob.vertex_groups.new(name="fur")
    for v in ob.data.vertices:
        near = min(tree.find_nearest(ob.matrix_world @ v.co)[3] for tree in keep_clear)
        group.add([v.index], min(max((near - 0.016) / 0.03, 0), 1), "REPLACE")

    ob.modifiers.new("fur", "PARTICLE_SYSTEM")
    system = ob.particle_systems[-1]
    system.vertex_group_density = system.vertex_group_length = "fur"
    s = system.settings
    s.type = "HAIR"
    ob.data.materials.append(fur_material(ob.data.materials[0]))
    s.material = 2
    area = sum(p.area for p in ob.data.polygons)
    s.count = int(area * 3500)
    s.hair_length = HAIR
    s.hair_step = 3
    s.brownian_factor = 0.006
    s.child_type = "INTERPOLATED"
    s.child_percent = s.rendered_child_count = 20
    s.clump_factor = 0.25
    s.roughness_1, s.roughness_1_size = 0.008, 0.2
    s.roughness_endpoint = 0.012
    s.root_radius, s.tip_radius, s.radius_scale = 1, 0.3, 0.0022
    s.render_step = 2


def soft_light():
    """Fur swallows light: one more lamp from the front, and a bright rim from behind."""
    for pos, size, power in (((1.5, -6, 3), 5, 260), ((-3, 3, 3), 2, 160), ((3, 3, 3), 2, 160)):
        lamp = bpy.data.lights.new("soft", "AREA")
        lamp.size, lamp.energy = size, power
        ob = bpy.data.objects.new("soft", lamp)
        bpy.context.collection.objects.link(ob)
        ob.location = pos
        ob.rotation_euler = (Vector((0, 0, 0.7)) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()


def portraits(names, folder, show_only, render, draft=False):
    folder.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.film_transparent = True
    scene.cycles_curves.shape = "RIBBONS"  # flat hairs: much faster, and nobody can tell at this size
    image = scene.render.image_settings
    image.file_format, image.quality, image.color_mode = "WEBP", 80, "RGBA"
    bpy.data.objects["floor"].hide_render = True
    soft_light()
    size = (SIZE[0] // 3, SIZE[1] // 3) if draft else SIZE
    for who in names:
        width, top, turn, x = FRAMES[who]
        root = bpy.data.objects[who]
        root.location.x = 0
        root.rotation_euler.z = math.radians(turn)
        for ob in root.children:
            if "_eye_" in ob.name:
                ob.scale = (EYES, EYES, EYES)
        bpy.context.view_layer.update()
        skin = [ob for ob in root.children if ob.name.startswith((f"{who}_body", f"{who}_arm", f"{who}_foot", f"{who}_leaves"))]
        details = [ob for ob in root.children if ob not in skin]
        if who in FUR:  # the skin shows around the eyes, so it gets the same colour
            skin[0].data.materials[0] = fur_material(skin[0].data.materials[0])
            skin[0].data.materials[0].name = who
        clear = [surface(ob) for ob in details]
        for ob in skin:
            fur(ob, clear)
        show_only([who])
        middle = top - width * SIZE[1] / SIZE[0] / 2
        render(folder / f"{who}.webp", Vector((x, -8, middle + 0.5)), Vector((x, 0, middle)), width, size, 10 if draft else 24)
        print(f"PORTRAIT {who}", flush=True)
