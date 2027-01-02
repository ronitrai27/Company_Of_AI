"""What the walls and the floor can be covered with besides the originals. build_decor.py bakes them (`surfaces`).

Each one is a Blender material. Walls are drawn in metres along the wall and up, floors in metres across the room.
The wood uses the oak picture from fetch_textures.py, all the rest is drawn by Blender itself.
"""
import bpy
import office_lib as lib


class Nodes:
    """Short names for the few shader nodes used here."""

    def __init__(self, name):
        self.material = bpy.data.materials.new(name)
        self.tree = lib._tree(self.material)
        self.place = self.add("ShaderNodeTexCoord").outputs["Object"]

    def add(self, kind, **settings):
        node = self.tree.nodes.new(kind)
        for key, value in settings.items():
            setattr(node, key, value)
        return node

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def math(self, operation, *values):
        node = self.add("ShaderNodeMath", operation=operation)
        for socket, value in zip(node.inputs, values):
            self.put(socket, value)
        return node.outputs[0]

    def split(self):
        node = self.add("ShaderNodeSeparateXYZ")
        self.put(node.inputs[0], self.place)
        return node.outputs

    def join(self, x, y, z=0.0):
        node = self.add("ShaderNodeCombineXYZ")
        for socket, value in zip(node.inputs, (x, y, z)):
            self.put(socket, value)
        return node.outputs[0]

    def noise(self, at, scale, detail=5.0, distortion=0.0):
        node = self.add("ShaderNodeTexNoise")
        self.put(node.inputs["Vector"], at)
        for key, value in (("Scale", scale), ("Detail", detail), ("Distortion", distortion)):
            node.inputs[key].default_value = value
        return node.outputs[0]

    def mix(self, amount, a, b, blend="MIX"):
        node = self.add("ShaderNodeMix", data_type="RGBA", blend_type=blend)
        inputs = {s.identifier: s for s in node.inputs}
        for key, value in (("Factor_Float", amount), ("A_Color", a), ("B_Color", b)):
            self.put(inputs[key], lib.hexc(value) if isinstance(value, str) else value)
        return next(s for s in node.outputs if s.identifier == "Result_Color")

    def bricks(self, at, width, height, gap, offset=0.5):
        """Returns (a random number 0 to 1 per brick, 1 in the gaps)."""
        node = self.add("ShaderNodeTexBrick", offset=offset)
        self.put(node.inputs["Vector"], at)
        for key, value in (("Scale", 1.0), ("Brick Width", width), ("Row Height", height), ("Mortar Size", gap), ("Mortar Smooth", 0.15), ("Bias", 0.0)):
            node.inputs[key].default_value = value
        for key, value in (("Color1", (0, 0, 0, 1)), ("Color2", (1, 1, 1, 1)), ("Mortar", (0.5, 0.5, 0.5, 1))):
            node.inputs[key].default_value = value
        return node.outputs["Color"], node.outputs["Fac"]

    def done(self, color, height=None, strength=0.4):
        """`height`: bumps that catch the light."""
        b = lib._bsdf(self.tree)
        self.put(b.inputs["Base Color"], color)
        b.inputs["Roughness"].default_value = 0.7
        if height is not None:
            bump = self.add("ShaderNodeBump")
            bump.inputs["Strength"].default_value = strength
            bump.inputs["Distance"].default_value = 0.02
            self.put(bump.inputs["Height"], height)
            self.put(b.inputs["Normal"], bump.outputs["Normal"])
        return self.material


def on_wall(n):
    """Metres along the wall, and up. Every wall runs along x or along y, so their sum is enough."""
    x, y, z = n.split()
    return n.math("ADD", x, y), z


def brick():
    n = Nodes("brick")
    along, up = on_wall(n)
    at = n.join(along, up)
    each, gap = n.bricks(at, 0.42, 0.145, 0.011)
    color = n.mix(each, "#b87f69", "#d0a18a")
    spots = n.noise(at, 9.0)
    color = n.mix(n.math("MULTIPLY", spots, 0.55), color, "#946150")
    color = n.mix(gap, color, "#d9d1c6")
    return n.done(color, n.math("ADD", n.math("MULTIPLY", gap, -1.0), n.math("MULTIPLY", spots, 0.35)), 0.6)


def navy():
    """Painted boards, standing upright."""
    n = Nodes("navy")
    along, up = on_wall(n)
    board = n.math("FRACT", n.math("DIVIDE", along, 0.26))
    groove = n.math("SMOOTH_MIN", board, n.math("SUBTRACT", 1.0, board), 0.02)
    inside = n.math("MINIMUM", n.math("DIVIDE", n.math("MAXIMUM", groove, 0.0), 0.07), 1.0)
    grain = n.noise(n.join(n.math("MULTIPLY", along, 14.0), up), 1.6)
    color = n.mix(grain, "#46546d", "#596a86")
    color = n.mix(inside, "#2a3448", color)
    return n.done(color, inside, 0.5)


def wood():
    """Oak planks, laid along the room."""
    n = Nodes("wood_floor")
    x, y, _ = n.split()
    each, gap = n.bricks(n.place, 2.1, 0.21, 0.004, 0.37)
    # every plank is cut from another part of the picture
    picture = n.add("ShaderNodeTexImage", image=bpy.data.images.load(str(lib.TEX / "oak_veneer_01/oak_veneer_01_diff_1k.jpg"), check_existing=True))
    shift = n.math("MULTIPLY", each, 17.3)
    n.put(picture.inputs["Vector"], n.join(n.math("ADD", n.math("DIVIDE", y, 1.1), shift), n.math("ADD", n.math("DIVIDE", x, 2.4), shift)))
    color = n.mix(1.0, picture.outputs["Color"], n.mix(each, "#d3b79b", "#ffffff"), "MULTIPLY")
    color = n.mix(0.5, color, "#cdb598")
    color = n.mix(gap, color, "#6b5542")
    return n.done(color, n.math("MULTIPLY", gap, -1.0), 0.4)


def marble():
    """Black and white squares. The veins stop at the edge of a square, as in real stone."""
    n = Nodes("marble")
    size = 0.8
    x, y, _ = n.split()
    col = n.math("DIVIDE", n.math("ADD", x, 5.2), size)
    row = n.math("DIVIDE", n.math("ADD", y, 5.2), size)
    c, r = n.math("FLOOR", col), n.math("FLOOR", row)
    black = n.math("PINGPONG", n.math("ADD", c, r), 1.0)
    at = n.join(n.math("ADD", x, n.math("MULTIPLY", c, 3.7)), n.math("ADD", y, n.math("MULTIPLY", r, 5.3)))

    def veins(scale, thin):
        far = n.math("ABSOLUTE", n.math("SUBTRACT", n.noise(at, scale, 6.0, 0.9), 0.5))
        return n.math("MAXIMUM", n.math("SUBTRACT", 1.0, n.math("DIVIDE", far, thin)), 0.0)

    vein = n.math("MAXIMUM", veins(1.1, 0.03), n.math("MULTIPLY", veins(2.3, 0.02), 0.5))
    cloud = n.noise(at, 1.3)
    white = n.mix(n.math("MULTIPLY", vein, 0.55), n.mix(cloud, "#cbc8c2", "#e2dfd9"), "#8f8c8a")
    dark = n.mix(n.math("MULTIPLY", vein, 0.5), n.mix(cloud, "#3d3d43", "#505057"), "#9c9893")
    color = n.mix(black, white, dark)
    edge = lambda v: n.math("LESS_THAN", n.math("PINGPONG", v, 0.5), 0.006)  # noqa: E731
    color = n.mix(n.math("MAXIMUM", edge(col), edge(row)), color, "#77746f")
    return n.done(color)


# what is covered: the objects of build_office.py, each with the side that faces the room (Blender's axes, z is up)
COVERED = {
    "wall": {"wall_back": (0, -1, 0), "wall_left": (1, 0, 0), "wall_mgr": (-1, 0, 0)},
    "floor": {"floor": (0, 0, 1)},
}
SURFACES = {"wall": {"brick": brick, "navy": navy}, "floor": {"wood": wood, "marble": marble}}
