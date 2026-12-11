#!/usr/bin/env python3
"""
Sunset mountain lake with clouds, haze, a reflection and pine trees.
Procedurally generated (no input file), then sent to the FPGA GPU.

  python3 scene_landscape.py --preview          # software preview only
  python3 scene_landscape.py /dev/ttyUSB1       # draw on the board + capture (hold SW7)
  python3 scene_landscape.py --seed 5 --preview # a different landscape

Needs: pip install pyserial pillow   (gpu_link.py must be in the same folder)
"""
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

import gpu_link

SW, SH = 640, 480          # drawn at 2x, then shrunk to 320x240 (free anti-aliasing)
HORIZON = 300


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def smooth(t):
    return t * t * (3 - 2 * t)


def fractal_noise(w, h, rng, octaves=5, base=(4, 2)):
    """Sum of up-scaled random grids -> soft cloud-like noise (mode 'L')."""
    weights = [0.55 ** i for i in range(octaves)]
    total = sum(weights)
    acc = Image.new("L", (w, h), 0)
    gw, gh = base
    for wt in weights:
        g = Image.new("L", (gw + 1, gh + 1))
        g.putdata([rng.randint(0, 255) for _ in range((gw + 1) * (gh + 1))])
        layer = g.resize((w, h), Image.BICUBIC).point(lambda p, k=wt / total: int(p * k))
        acc = ImageChops.add(acc, layer)
        gw, gh = gw * 2, gh * 2
    return acc


def ridge(rng, n, roughness, base, amp):
    """1-D midpoint displacement -> list of n heights."""
    pts = [0.0] * (n + 1)
    pts[0] = rng.uniform(-1, 1) * amp
    pts[n] = rng.uniform(-1, 1) * amp
    step, scale = n, amp
    while step > 1:
        half = step // 2
        for i in range(half, n, step):
            pts[i] = (pts[i - half] + pts[i + half]) / 2 + rng.uniform(-1, 1) * scale
        step = half
        scale *= roughness
    return [base + p for p in pts]


def make_image(args):
    rng = random.Random(args.seed)

    # ---------------- sky ----------------
    top, mid, low = (22, 38, 96), (150, 96, 130), (255, 176, 108)
    sky = Image.new("RGB", (SW, SH))
    d = ImageDraw.Draw(sky)
    for y in range(HORIZON + 1):
        t = y / HORIZON
        col = lerp(top, mid, smooth(min(1, t / 0.65))) if t < 0.65 else lerp(mid, low, smooth((t - 0.65) / 0.35))
        d.line((0, y, SW, y), fill=col)

    # sun glow
    sx, sy = 440, HORIZON - 105
    glow = Image.new("L", (SW, SH), 0)
    gd = ImageDraw.Draw(glow)
    gd.ellipse((sx - 170, sy - 120, sx + 170, sy + 120), fill=150)
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    sky = Image.composite(Image.new("RGB", (SW, SH), (255, 205, 130)), sky, glow)
    core = Image.new("L", (SW, SH), 0)
    ImageDraw.Draw(core).ellipse((sx - 26, sy - 26, sx + 26, sy + 26), fill=255)
    core = core.filter(ImageFilter.GaussianBlur(3))
    sky = Image.composite(Image.new("RGB", (SW, SH), (255, 246, 214)), sky, core)

    # clouds: noise thresholded into soft shapes, lit warm from below
    n = fractal_noise(SW, 280, rng, octaves=5, base=(3, 2))
    cloud = n.point(lambda p: max(0, min(255, (p - 128) * 4)))
    cloud = cloud.filter(ImageFilter.GaussianBlur(2))
    fade = Image.new("L", (SW, 280), 0)
    fd = ImageDraw.Draw(fade)
    for y in range(280):
        fd.line((0, y, SW, y), fill=int(255 * min(1.0, y / 40) * max(0.0, 1 - max(0, y - 150) / 130)))
    cloud = ImageChops.multiply(cloud, fade)
    shade = Image.new("RGB", (SW, 280))
    sd = ImageDraw.Draw(shade)
    for y in range(280):
        sd.line((0, y, SW, y), fill=lerp((70, 60, 120), (255, 190, 150), min(1, y / 220)))
    cloud_mask = Image.new("L", (SW, SH), 0)
    cloud_mask.paste(cloud.point(lambda p: int(p * 0.85)), (0, 0))
    cloud_rgb = Image.new("RGB", (SW, SH))
    cloud_rgb.paste(shade, (0, 0))
    sky = Image.composite(cloud_rgb, sky, cloud_mask)

    # ---------------- mountains (far -> near, fading into haze) ----------------
    scene = sky.copy()
    haze = (235, 150, 120)
    layers = [(0.80, 128, 0.52, (110, 84, 128)), (0.60, 98, 0.55, (84, 62, 104)),
              (0.45, 70, 0.55, (54, 42, 78)), (0.30, 44, 0.5, (30, 26, 48))]
    for fog, height, rough, col in layers:
        pts = ridge(rng, 256, rough, HORIZON - height * 0.8, height * 0.55)
        poly = [(int(i * SW / 256), min(HORIZON, int(p))) for i, p in enumerate(pts)] + [(SW, HORIZON), (0, HORIZON)]
        layer = Image.new("RGB", (SW, SH), (0, 0, 0))
        m = Image.new("L", (SW, SH), 0)
        md = ImageDraw.Draw(m)
        md.polygon(poly, fill=255)
        ld = ImageDraw.Draw(layer)
        base_col = lerp(col, haze, fog * 0.55)
        for y in range(HORIZON):
            t = max(0.0, 1 - (HORIZON - y) / max(1, height * 1.2))
            ld.line((0, y, SW, y), fill=lerp(base_col, lerp(col, haze, 0.9 * fog), t))
        scene = Image.composite(layer, scene, m)
        # sun-lit rim along the ridge
        rim = [(int(i * SW / 256), min(HORIZON, int(p))) for i, p in enumerate(pts)]
        ImageDraw.Draw(scene).line(rim, fill=lerp(base_col, (255, 200, 150), 0.35), width=2)

    # ---------------- lake with reflection ----------------
    lake_h = SH - HORIZON
    refl = scene.crop((0, HORIZON - lake_h, SW, HORIZON)).transpose(Image.FLIP_TOP_BOTTOM)
    out = scene.copy()
    for y in range(lake_h):
        shift = int(5 * math.sin(y * 0.55) * (0.4 + y / lake_h))
        row = refl.crop((0, y, SW, y + 1))
        row = ImageChops.offset(row, shift, 0)
        out.paste(row, (0, HORIZON + y))
    water = out.crop((0, HORIZON, SW, SH))
    water = Image.blend(water, Image.new("RGB", water.size, (20, 36, 70)), 0.42)
    # sun glitter column
    glit = Image.new("L", water.size, 0)
    gd = ImageDraw.Draw(glit)
    for y in range(0, lake_h, 3):
        wdt = int((10 + y * 0.30) * rng.uniform(0.35, 1.0))
        cxg = sx + rng.randint(-8, 8)
        gd.line((cxg - wdt, y, cxg + wdt, y), fill=int(190 * (1 - y / lake_h * 0.6)))
    glit = glit.filter(ImageFilter.GaussianBlur(1))
    water = Image.composite(Image.new("RGB", water.size, (255, 214, 150)), water, glit)
    out.paste(water, (0, HORIZON))
    ImageDraw.Draw(out).line((0, HORIZON, SW, HORIZON), fill=(255, 190, 140), width=1)

    # ---------------- foreground: shore + pines ----------------
    fg = ImageDraw.Draw(out)
    shore = ridge(rng, 128, 0.5, SH - 34, 16)
    fg.polygon([(int(i * SW / 128), int(p)) for i, p in enumerate(shore)] + [(SW, SH), (0, SH)], fill=(14, 18, 22))

    def pine(cx, base_y, h, col):
        w = h * 0.34
        fg.rectangle((cx - 2, base_y - 6, cx + 2, base_y), fill=col)
        tiers = 6
        for i in range(tiers):
            ty = base_y - h * (i + 1) / (tiers + 0.7)
            tw = w * (1 - i / (tiers + 0.5)) * 1.0
            th = h / tiers * 1.6
            fg.polygon([(cx - tw, ty + th * 0.55), (cx, ty - th * 0.45), (cx + tw, ty + th * 0.55)], fill=col)

    for _ in range(9):
        x = rng.randint(10, SW - 10)
        h = rng.randint(55, 120)
        pine(x, int(shore[min(len(shore) - 1, x * 128 // SW)]) + 6, h, (12, 20, 22))
    for _ in range(3):
        x = rng.choice([rng.randint(10, 150), rng.randint(500, SW - 10)])
        pine(x, SH + 4, rng.randint(130, 190), (7, 12, 14))

    return out.filter(ImageFilter.GaussianBlur(0.6))


def extra(ap):
    ap.add_argument("--seed", type=int, default=11, help="random seed (different landscape)")


if __name__ == "__main__":
    gpu_link.run("landscape", make_image, extra)
