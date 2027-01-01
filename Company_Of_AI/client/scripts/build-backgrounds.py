"""Paints the calm nature pictures that can be behind the office: client/public/backgrounds/<name>.webp

Run: uv run --no-project --with numpy --with pillow python client/scripts/build-backgrounds.py [lavender|lake|dunes|aurora|meadow ...]

Everything is math, no photos, so there is nothing to license. All pictures stay light and soft:
the room in front must stand out. `sky` and `sunrise` are older and not made here.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "public/backgrounds"
W, H = 1920, 1080
X, Y = np.meshgrid(np.linspace(0, 1, W), np.linspace(0, 1, H))  # 0,0 is top left


def rgb(color):
    return np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)], float)


def fade(*stops, along=Y):
    """A soft gradient through (position, colour) stops."""
    at = [p for p, _ in stops]
    colors = np.array([rgb(c) for _, c in stops])
    return np.stack([np.interp(along, at, colors[:, i]) for i in range(3)], -1)


def smooth(low, high, v):
    t = np.clip((v - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def cover(picture, color, amount):
    """Paints a colour (or a whole picture) over it. `amount` is 0 to 1 for every pixel."""
    color = rgb(color) if isinstance(color, str) else color
    return picture + (color - picture) * amount[..., None]


def line(seed, waves, start=1.0, rough=0.5):
    """A random soft line across the picture, about -1 to 1: a few sine waves on top of each other."""
    rng = np.random.default_rng(seed)
    x, out, size, total = X[0], np.zeros(W), 1.0, 0.0
    for i in range(waves):
        out += size * np.sin(2 * np.pi * (start * 1.9**i * x + rng.random()))
        total += size
        size *= rough
    return out / total


def glow(x, y, size):
    """A round light. Sizes are in picture widths."""
    return np.exp(-(((X - x) ** 2 + ((Y - y) * H / W) ** 2) / size**2))


def disc(x, y, r):
    return 1 - smooth(r - 0.0012, r + 0.0012, np.hypot(X - x, (Y - y) * H / W))


def hill(picture, ridge, top, bottom, deep=0.3):
    """Fills everything under a ridge. It gets paler further down, like mist in a valley."""
    under = smooth(-0.0009, 0.0009, Y - ridge)
    return cover(picture, fade((0, top), (1, bottom), along=np.clip((Y - ridge) / deep, 0, 1)), under)


def lavender():
    """Purple mountains, one behind the other, in the morning mist."""
    p = fade((0, "#D9D3F5"), (0.35, "#EAE0F6"), (0.6, "#FBEDF1"))
    p = cover(p, "#FFFFFF", 0.75 * glow(0.7, 0.3, 0.16))
    p = cover(p, "#FFFDFB", disc(0.7, 0.3, 0.032))
    for i, (top, bottom) in enumerate([("#DDD2F1", "#F2E9F8"), ("#CEC1EC", "#EBE1F7"), ("#BDADE4", "#E2D6F4"), ("#AC9ADA", "#D3C5EE")]):
        p = hill(p, 0.47 + i * 0.135 + (0.075 - i * 0.008) * line(11 + i, 6, 1.1 + i * 0.15, 0.48), top, bottom)
    return p


def lake():
    """Still water at dusk with a low sun and its reflection."""
    shore = 0.56
    p = fade((0, "#C9D3F6"), (0.3, "#DDD6F5"), (0.47, "#F6DDE9"), (shore, "#FFE9DC"))
    water = fade((shore, "#F8DFE4"), (0.7, "#DDD5F2"), (1, "#BCC8F1"))
    p = cover(p, "#FFF6EA", 0.85 * glow(0.32, 0.47, 0.13))
    p = cover(p, "#FFFAF1", disc(0.32, 0.47, 0.036))
    p = hill(p, shore - 0.075 - 0.05 * line(5, 6, 1.2), "#CFC5EC", "#EBDCEF", 0.14)
    p = hill(p, shore - 0.022 - 0.026 * line(8, 6, 1.6), "#B7AEE2", "#D3C6EA", 0.08)
    p = cover(p, water, smooth(shore - 0.001, shore + 0.001, Y))
    # the sun on the water: short flat streaks that get wider and calmer towards us
    near = np.clip((Y - shore) / (1 - shore), 0, 1)
    streaks = 0.5 + 0.5 * np.sin(2 * np.pi * 34 * near**0.55 + 2.2 * np.sin(9 * X + 14 * near))
    path = np.exp(-(((X - 0.32) / (0.028 + 0.1 * near)) ** 2))
    p = cover(p, "#FFFAF0", (Y > shore) * path * smooth(0.35, 0.9, streaks) * (0.85 - 0.6 * near))
    calm = 0.5 + 0.5 * np.sin(2 * np.pi * 15 * near**0.6 + 1.6 * np.sin(5 * X + 3) + 1.1 * np.sin(11 * X))
    return cover(p, "#FFFFFF", (Y > shore) * 0.16 * smooth(0.75, 1, calm) * smooth(0, 0.15, near))


def dunes():
    """Rose dunes with a soft light on every crest."""
    p = fade((0, "#F8DCE8"), (0.35, "#FCE9EA"), (0.6, "#FFF4EA"))
    p = cover(p, "#FFFFFF", 0.7 * glow(0.22, 0.2, 0.2))
    for i, (top, bottom) in enumerate([("#FADFE0", "#FDF0EB"), ("#F5CDD8", "#FBE4E6"), ("#EDBBD0", "#F7D7E1"), ("#DFA9CB", "#F0C9DC")]):
        ridge = 0.5 + i * 0.135 + 0.085 * line(41 + i, 2, 0.75 + i * 0.1, 0.35)
        p = hill(p, ridge, top, bottom, 0.34)
        crest = np.exp(-np.clip((Y - ridge) / 0.012, 0, None)) * (Y > ridge)
        p = cover(p, "#FFFFFF", 0.4 * crest)
    return p


def aurora():
    """Abstract: slow ribbons of violet, blue and pink light."""
    p = fade((0, "#E3E0FB"), (0.5, "#F2EAFB"), (1, "#FDEFF4"))
    ribbons = [("#B9B4F5", 0.2, 0.2, 3), ("#F6C6E2", 0.42, 0.17, 9), ("#B5D8FA", 0.6, 0.2, 16), ("#CDB4F3", 0.8, 0.19, 22), ("#FFD9CF", 0.98, 0.16, 30)]
    for color, middle, wide, seed in ribbons:
        away = Y - (middle + 0.17 * line(seed, 2, 0.6, 0.35) + 0.12 * (X - 0.5))
        # one side of a ribbon is a clear fold, the other melts away
        p = cover(p, color, 0.8 * smooth(-0.035, 0.02, away) * np.exp(-((np.clip(away, 0, None) / wide) ** 1.5)))
        p = cover(p, "#FFFFFF", 0.45 * np.exp(-((away - 0.012) / 0.016) ** 2))
    return p


def meadow():
    """A bright spring meadow: soft clouds, green hills one behind the other, small round trees on the far ones."""
    p = fade((0, "#AEDBF7"), (0.3, "#CFEBFA"), (0.52, "#F2F8EC"))
    p = cover(p, "#FFF6D8", 0.8 * glow(0.82, 0.16, 0.16))
    p = cover(p, "#FFFCEE", disc(0.82, 0.16, 0.03))
    for x, y, s in [(0.16, 0.17, 1.0), (0.52, 0.09, 0.7), (0.93, 0.36, 0.8)]:  # clouds: round puffs on a flat bottom
        puffs = 0
        for dx, dy, r in [(-0.052, 0.004, 0.026), (-0.02, -0.018, 0.038), (0.022, -0.01, 0.032), (0.055, 0.006, 0.022), (0, 0.008, 0.035)]:
            puffs = np.maximum(puffs, smooth(1.25, 0.75, np.hypot(X - x - dx * s, (Y - y - dy * s) * H / W) / (r * s)))
        p = cover(p, "#FFFFFF", 0.92 * puffs * smooth(0.04, -0.002, Y - y - 0.022 * s))
    hills = [("#BFE0C8", "#DDEFD9", 0.53), ("#A6D59B", "#D0EAB9", 0.63), ("#8CC978", "#BFE29C", 0.76), ("#74B862", "#A9D784", 0.89)]
    rng = np.random.default_rng(7)
    for i, (top, bottom, height) in enumerate(hills):
        ridge = height + (0.055 - i * 0.005) * line(91 + i, 3, 0.8 + i * 0.2, 0.4)
        p = hill(p, ridge, top, bottom, 0.26)
        if i < 3:  # little groups of trees standing on the ridge
            for middle in rng.random(4):
                for k in range(rng.integers(2, 4)):
                    r = (0.006 + 0.0028 * i) * rng.uniform(0.7, 1.2)
                    x = middle + (2.6 * k + rng.uniform(-0.4, 0.4)) * (0.006 + 0.0028 * i)
                    foot = np.interp(x, X[0], ridge)
                    crown = smooth(r + 0.001, r - 0.001, np.hypot(X - x, (Y - (foot - 1.5 * r * W / H)) * H / W / 1.25))
                    trunk = smooth(0.0014, 0.0006, np.abs(X - x)) * ((Y > foot - 1.2 * r * W / H) & (Y < foot + 0.006))
                    shade = ["#8FC3A0", "#6FAE6C", "#549A52"][i]
                    p = cover(p, shade, np.maximum(crown, trunk))
    for color, count, size in [("#FFFFFF", 260, 0.0022), ("#FFE27A", 150, 0.0019), ("#F7A8C4", 90, 0.0019)]:  # flowers in front
        for x, y in zip(rng.random(count), 0.87 + 0.13 * rng.random(count) ** 0.7, strict=True):
            near = size * (0.6 + 3 * (y - 0.87))
            left, right = max(int((x - 0.01) * W), 0), min(int((x + 0.01) * W) + 1, W)
            up, down = max(int((y - 0.02) * H), 0), min(int((y + 0.02) * H) + 1, H)
            if right <= left or down <= up:
                continue
            here = (slice(up, down), slice(left, right))
            dot = 1 - smooth(near - 0.0008, near + 0.0008, np.hypot(X[here] - x, (Y[here] - y) * H / W * 1.4))
            p[here] = p[here] + (rgb(color) - p[here]) * dot[..., None]
    return p


def save(name, picture):
    grain = np.random.default_rng(1).normal(0, 0.8, (H, W, 1))  # hides the steps in long soft gradients
    image = Image.fromarray(np.clip(picture + grain, 0, 255).round().astype("uint8"))
    image.save(OUT / f"{name}.webp", quality=88, method=6)
    print(f"{name}: {(OUT / f'{name}.webp').stat().st_size // 1024} KB")


PICTURES = {"lavender": lavender, "lake": lake, "dunes": dunes, "aurora": aurora, "meadow": meadow}

for name in sys.argv[1:] or PICTURES:
    save(name, PICTURES[name]())
