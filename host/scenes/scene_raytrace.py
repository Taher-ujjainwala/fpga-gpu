#!/usr/bin/env python3
"""
Ray-traced scene: chrome, glossy and matte spheres on a checkered floor with a sky,
a point light, real shadows and mirror reflections. Pure Python (no numpy needed).

  python3 scene_raytrace.py --preview            # software preview only (tracing takes a few seconds to about a minute)
  python3 scene_raytrace.py /dev/ttyUSB1         # draw on the board + capture (hold SW7)
  python3 scene_raytrace.py --aa --preview       # 2x2 anti-aliasing (4x slower, smoother edges)

Needs: pip install pyserial pillow   (gpu_link.py must be in the same folder)
"""
import math
import sys

from PIL import Image

import gpu_link

W, H = gpu_link.W, gpu_link.H

# (centre, radius, colour, reflectivity, shininess)
SPHERES = [
    ((-1.45, 0.75, 1.3), 0.75, (0.90, 0.12, 0.10), 0.18, 80.0),     # glossy red
    ((0.30, 1.05, 2.7), 1.05, (0.95, 0.95, 1.00), 0.78, 220.0),     # chrome ball (back, centre)
    ((1.60, 0.55, 0.95), 0.55, (0.15, 0.45, 0.95), 0.10, 40.0),     # blue
    ((-0.15, 0.32, 0.10), 0.32, (0.95, 0.80, 0.15), 0.25, 120.0),   # small gold
]
LIGHT = (-4.5, 6.0, -3.0)
CAM = (0.0, 1.45, -4.1)


def sky(dx, dy, dz):
    t = max(0.0, min(1.0, dy * 1.4 + 0.15))
    return (0.62 + (0.12 - 0.62) * t, 0.78 + (0.30 - 0.78) * t, 0.95 + (0.65 - 0.95) * t)


def hit_sphere(ox, oy, oz, dx, dy, dz, sph):
    (cx, cy, cz), r = sph[0], sph[1]
    lx, ly, lz = ox - cx, oy - cy, oz - cz
    b = lx * dx + ly * dy + lz * dz
    c = lx * lx + ly * ly + lz * lz - r * r
    disc = b * b - c
    if disc < 0:
        return None
    sq = math.sqrt(disc)
    t = -b - sq
    if t > 1e-4:
        return t
    t = -b + sq
    return t if t > 1e-4 else None


def nearest(ox, oy, oz, dx, dy, dz):
    best_t, best = 1e30, None
    for s in SPHERES:
        t = hit_sphere(ox, oy, oz, dx, dy, dz, s)
        if t is not None and t < best_t:
            best_t, best = t, ("s", s)
    if dy < -1e-6:
        t = -oy / dy
        if 1e-4 < t < best_t:
            best_t, best = t, ("p", None)
    return best_t, best


def in_shadow(px, py, pz):
    lx, ly, lz = LIGHT[0] - px, LIGHT[1] - py, LIGHT[2] - pz
    dist = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / dist, ly / dist, lz / dist
    for s in SPHERES:
        t = hit_sphere(px, py, pz, lx, ly, lz, s)
        if t is not None and t < dist:
            return True
    return False


def trace(ox, oy, oz, dx, dy, dz, depth):
    t, obj = nearest(ox, oy, oz, dx, dy, dz)
    if obj is None:
        return sky(dx, dy, dz)

    px, py, pz = ox + dx * t, oy + dy * t, oz + dz * t
    if obj[0] == "s":
        s = obj[1]
        cx, cy, cz = s[0]
        nx, ny, nz = (px - cx) / s[1], (py - cy) / s[1], (pz - cz) / s[1]
        col, refl, shin = s[2], s[3], s[4]
    else:
        nx, ny, nz = 0.0, 1.0, 0.0
        check = (math.floor(px) + math.floor(pz)) & 1
        col = (0.92, 0.90, 0.84) if check else (0.10, 0.11, 0.16)
        refl, shin = 0.22, 60.0

    # lighting
    lx, ly, lz = LIGHT[0] - px, LIGHT[1] - py, LIGHT[2] - pz
    ld = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ld, ly / ld, lz / ld
    diff = max(0.0, nx * lx + ny * ly + nz * lz)
    if diff > 0 and in_shadow(px + nx * 1e-3, py + ny * 1e-3, pz + nz * 1e-3):
        diff = 0.0
    # reflected view direction
    dn = dx * nx + dy * ny + dz * nz
    rx, ry, rz = dx - 2 * dn * nx, dy - 2 * dn * ny, dz - 2 * dn * nz
    spec = max(0.0, rx * lx + ry * ly + rz * lz) ** shin if diff > 0 else 0.0
    ambient = 0.13 + 0.10 * ny
    r = col[0] * (ambient + 0.85 * diff) + 0.9 * spec
    g = col[1] * (ambient + 0.85 * diff) + 0.9 * spec
    b = col[2] * (ambient + 0.85 * diff) + 0.9 * spec

    if depth > 0 and refl > 0.02:
        rr = trace(px + nx * 1e-3, py + ny * 1e-3, pz + nz * 1e-3, rx, ry, rz, depth - 1)
        r = r * (1 - refl) + rr[0] * refl
        g = g * (1 - refl) + rr[1] * refl
        b = b * (1 - refl) + rr[2] * refl

    if obj[0] == "p":                         # fade the floor into the sky near the horizon
        f = min(1.0, t / 38.0) ** 1.4
        sk = sky(dx, 0.0, dz)
        r, g, b = r * (1 - f) + sk[0] * f, g * (1 - f) + sk[1] * f, b * (1 - f) + sk[2] * f
    return (r, g, b)


def to8(v):
    v = max(0.0, min(1.0, v))
    return int((v ** (1 / 2.2)) * 255 + 0.5)          # gamma correction


def make_image(args):
    img = Image.new("RGB", (W, H))
    px = img.load()
    fov = 0.82
    aspect = W / H
    n = 2 if args.aa else 1
    pitch = -0.11                                       # look slightly down
    cp, sp = math.cos(pitch), math.sin(pitch)
    for y in range(H):
        if y % 20 == 0:
            print(f"  tracing row {y}/{H}", file=sys.stderr)
        for x in range(W):
            ar = ag = ab = 0.0
            for j in range(n):
                for i in range(n):
                    u = ((x + (i + 0.5) / n) / W * 2 - 1) * aspect * fov
                    v = (1 - (y + (j + 0.5) / n) / H * 2) * fov
                    dx, dy, dz = u, v * cp + sp, cp - v * sp
                    inv = 1 / math.sqrt(dx * dx + dy * dy + dz * dz)
                    c = trace(CAM[0], CAM[1], CAM[2], dx * inv, dy * inv, dz * inv, 3)
                    ar += c[0]; ag += c[1]; ab += c[2]
            k = 1 / (n * n)
            px[x, y] = (to8(ar * k), to8(ag * k), to8(ab * k))
    return img


def extra(ap):
    ap.add_argument("--aa", action="store_true", help="2x2 anti-aliasing (4x slower)")


if __name__ == "__main__":
    gpu_link.run("raytrace", make_image, extra)
