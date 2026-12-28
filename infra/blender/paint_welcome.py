"""Makes the picture on the welcome dialog: a meadow and clouds, as a watercolour.

    python infra/blender/paint_welcome.py <folder>   (needs numpy, scipy and Pillow, not Blender)

Reads meadow.webp and cloud_a/b/c.webp from <folder> (see-through layers) and writes client/public/welcome/meadow.webp.
"""

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
from scipy.ndimage import gaussian_filter, uniform_filter

PUBLIC = Path(__file__).resolve().parents[2] / "client/public"
OUT = PUBLIC / "welcome/meadow.webp"
W, H = 1280, 860
rng = np.random.default_rng(11)


def noise(cell):
    """Smooth random clouds, 0 to 1. `cell` is their size in pixels."""
    n = sum(gaussian_filter(rng.random((H, W)), cell / 2**i) * 2 ** -i * cell / 2**i for i in range(3))
    return (n - n.min()) / (n.max() - n.min())


def scene():
    """The layers, put together for this format."""
    t = np.linspace(0, 1, H)[:, None, None] ** 0.8
    sky = np.array([104, 178, 240]) * (1 - t * 1.6).clip(0, 1) + np.array([226, 243, 252]) * (t * 1.6).clip(0, 1)
    img = Image.fromarray(np.broadcast_to(sky, (H, W, 3)).astype("uint8")).convert("RGBA")

    def put(name, width, x, y):
        layer = Image.open(Path(sys.argv[1]) / f"{name}.webp").convert("RGBA")
        layer = layer.resize((width, round(layer.height * width / layer.width)), Image.LANCZOS)
        whole = Image.new("RGBA", (W, H))
        whole.paste(layer, (x, y))
        img.alpha_composite(whole)

    put("cloud_b", 620, 330, 30)
    put("cloud_a", 720, -190, 170)
    put("cloud_a", 760, 760, 130)
    put("cloud_c", 460, 420, 250)
    put("meadow", 1560, -140, -90)
    img = ImageEnhance.Color(img.convert("RGB")).enhance(1.25)
    return np.asarray(ImageEnhance.Brightness(img).enhance(1.1), float) / 255


def brushed(img, size):
    """Kuwahara filter: every pixel takes the calmest of its four neighbourhoods, which looks like brush strokes."""
    light = img.mean(axis=2)
    mean = np.stack([uniform_filter(img[..., c], size) for c in range(3)], axis=2)
    spread = uniform_filter(light**2, size) - uniform_filter(light, size) ** 2
    h = size // 2
    moves = [(-h, -h), (-h, h), (h, -h), (h, h)]
    spreads = np.stack([np.roll(spread, m, (0, 1)) for m in moves])
    means = np.stack([np.roll(mean, m, (0, 1)) for m in moves])
    return np.take_along_axis(means, spreads.argmin(0)[None, ..., None], 0)[0]


def watercolour(img):
    # the paper is uneven, so the edges of the paint wander a little
    dy, dx = (noise(14) - 0.5) * 22, (noise(14) - 0.5) * 22
    y, x = np.mgrid[0:H, 0:W]
    img = img[(y + dy).clip(0, H - 1).astype(int), (x + dx).clip(0, W - 1).astype(int)]
    fine, broad = brushed(img, 7), brushed(brushed(img, 15), 11)
    out = fine * 0.55 + broad * 0.45
    edge = np.abs(broad - gaussian_filter(broad, (5, 5, 0))).mean(axis=2, keepdims=True)
    out = out * (1 - edge * 1.6)  # pigment dries darker at the edges
    wet = noise(60)[..., None]
    out = 1 - (1 - out) * (0.72 + 0.5 * wet)  # more water here, more colour there
    grain = (rng.random((H, W)) - 0.5) * 0.05 + (noise(3) - 0.5) * 0.1
    return np.clip(out * (1 + grain[..., None]), 0, 1)


def blob(x, y, rx, ry, points=26):
    """A ragged round shape."""
    r = 1 + gaussian_filter(rng.normal(0, 1, points), 1, mode="wrap") * 0.42
    a = np.arange(points) / points * math.tau
    return [(x + math.cos(t) * rx * k, y + math.sin(t) * ry * k) for t, k in zip(a, r)]


def wash(img, x, y, rx, ry, color, strength):
    """One see-through brush of colour: soft in the middle, darker where it dried at the rim."""
    x0, y0 = max(0, int(x - rx * 2.2)), max(0, int(y - ry * 2.2))
    x1, y1 = min(W, int(x + rx * 2.2)), min(H, int(y + ry * 2.2))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return
    cover = np.zeros((y1 - y0, x1 - x0))
    for _ in range(6):
        mask = Image.new("L", (x1 - x0, y1 - y0))
        ImageDraw.Draw(mask).polygon([(a - x0, b - y0) for a, b in blob(x, y, rx, ry)], fill=255)
        cover += np.asarray(mask, float) / 255 / 6
    cover = gaussian_filter(cover, 1)
    rim = np.clip(cover - gaussian_filter(cover, 7), 0, 1)
    a = np.clip(cover * strength + rim * 0.35, 0, 1)[..., None]
    img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * (1 - a) + np.array(color) / 255 * a


def gouache(img, draw_on, blur=0.5):
    """Thick colour that covers what is under it."""
    layer = Image.new("RGBA", (W, H))
    draw_on(ImageDraw.Draw(layer))
    layer = np.asarray(layer.convert("RGBa").filter(ImageFilter.GaussianBlur(blur)), float) / 255
    img[:] = img * (1 - layer[..., 3:]) + layer[..., :3]


GREENS = [(46, 122, 62), (28, 98, 74), (92, 164, 66), (20, 78, 66), (132, 190, 72), (52, 140, 104)]
PINKS = [(244, 104, 158), (250, 142, 178), (232, 78, 136), (255, 186, 206)]
WARMS = [(255, 158, 60), (255, 200, 72), (252, 126, 76)]
WHITES = [(255, 255, 255), (255, 246, 224), (240, 236, 255)]
VIOLETS = [(150, 116, 226), (186, 150, 240), (120, 130, 236)]


def ground(x):
    """Where the painted plants start: high at both sides, low in the middle, so the hill stays open."""
    return 640 - 230 * (abs(x - W / 2) / (W / 2)) ** 1.8


def plants(img):
    def spot():
        x = rng.uniform(-20, W + 20)
        level = ground(x)
        return x, level + rng.random() ** 0.8 * (H - 60 - level)

    for _ in range(90):
        x, y = spot()
        near = 0.4 + (y - 380) / 480
        color = GREENS[rng.integers(len(GREENS))]
        wash(img, x, y + 30, rng.uniform(40, 110) * near, rng.uniform(26, 70) * near, color, rng.uniform(0.35, 0.75))

    def grass(d):
        for _ in range(1100):
            x, y = spot()
            size = rng.uniform(26, 96) * (0.4 + (y - 380) / 480)
            lean = rng.uniform(-0.5, 0.5)
            color = [(16, 70, 56), (30, 104, 60), (160, 212, 92), (214, 238, 150), (70, 150, 90)][rng.integers(5)]
            line = [(x + lean * size * t * t, y - size * t) for t in (0, 0.3, 0.6, 0.85, 1)]
            d.line(line, fill=(*color, int(rng.integers(120, 230))), width=int(rng.integers(1, 4)) if y > 560 else 1)
    gouache(img, grass)

    groups = [(*spot(), kind) for kind in [PINKS, PINKS, WHITES, WARMS, VIOLETS] * 13]
    for x, y, colors in sorted(groups, key=lambda g: g[1]):  # the nearest ones last
        near = 0.35 + (y - 380) / 480
        wash(img, x, y, 40 * near, 26 * near, colors[0], 0.3)

        def petals(d, x=x, y=y, near=near, colors=colors):
            for _ in range(int(rng.integers(8, 20))):
                fx, fy, r = x + rng.normal(0, 40 * near), y + rng.normal(0, 24 * near), rng.uniform(5, 12) * near
                d.line([(fx, fy), (fx + rng.uniform(-8, 8), fy + 46 * near)], fill=(24, 84, 56, 150), width=1)
                color = colors[rng.integers(len(colors))]
                for a in np.arange(5) / 5 * math.tau + rng.random():
                    px, py = fx + math.cos(a) * r * 0.75, fy + math.sin(a) * r * 0.6
                    d.ellipse([px - r * 0.62, py - r * 0.5, px + r * 0.62, py + r * 0.5], fill=(*color, 235))
                d.ellipse([fx - r * 0.32, fy - r * 0.3, fx + r * 0.32, fy + r * 0.3], fill=(255, 206, 70, 240))
        gouache(img, petals, 0.6)
    return img


def torn_edge():
    """How much paint there is: a ragged wet edge at the bottom, with a few drops under it."""
    x = np.arange(W)
    wave = sum(a * np.sin(x / W * math.tau * f + s) for a, f, s in ((30, 1.5, 0.4), (20, 3.4, 2.0), (11, 7.3, 1.1)))
    edge = 748 + wave
    depth = edge[None, :] - np.arange(H)[:, None] + (noise(24) - 0.5) * 90 + (noise(5) - 0.5) * 34
    alpha = np.clip(depth / 5, 0, 1) * (0.4 + 0.6 * np.clip(depth / 110 + (noise(40) - 0.5) * 0.5, 0, 1))
    drops = Image.new("L", (W, H))
    d = ImageDraw.Draw(drops)
    for _ in range(24):
        dx, r = rng.uniform(40, W - 40), rng.uniform(1.5, 6)
        dy = edge[int(dx)] + rng.uniform(26, 70)
        d.ellipse([dx - r, dy - r * 1.6, dx + r, dy + r * 1.6], fill=int(rng.integers(60, 150)))
    drops = np.asarray(drops.filter(ImageFilter.GaussianBlur(0.8)), float) / 255
    rim = np.exp(-((depth - 4) ** 2) / 26) * (depth > 0)
    return np.clip(np.maximum(alpha + rim * 0.35, drops), 0, 1), rim


if __name__ == "__main__":
    color = plants(watercolour(scene()))
    color = np.clip(color * (1 + (rng.random((H, W, 1)) - 0.5) * 0.05), 0, 1)
    alpha, rim = torn_edge()
    low = np.clip((np.arange(H)[:, None] - 640) / 200, 0, 1)[..., None] * 0.3  # the wet edge runs into green
    color = color * (1 - low) + np.array([104, 160, 84]) / 255 * low
    rgba = np.dstack([color * (1 - 0.3 * rim[..., None]), alpha])
    rgba = rgba[12:, 14:-14]  # the filters leave a thin border
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(rgba, 0, 1) * 255).astype("uint8"), "RGBA").save(OUT, quality=88, method=6)
    print(OUT, OUT.stat().st_size // 1024, "KB")
