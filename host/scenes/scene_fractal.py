#!/usr/bin/env python3
"""
Fractal explorer: Mandelbrot zooms and a Julia set with smooth colouring.
Pure Python (no numpy needed).

  python3 scene_fractal.py --preview                       # default: seahorse valley
  python3 scene_fractal.py --preset full --preview         # the whole Mandelbrot set
  python3 scene_fractal.py --preset julia --preview        # a Julia set
  python3 scene_fractal.py --preset spiral /dev/ttyUSB1    # draw on the board + capture (hold SW7)
  python3 scene_fractal.py --center -0.7436 0.1318 --width 0.004 --iters 600 --preview

Needs: pip install pyserial pillow   (gpu_link.py must be in the same folder)
"""
import math

from PIL import Image

import gpu_link

W, H = gpu_link.W, gpu_link.H

# name: (kind, centre_x, centre_y, width, max_iter, palette)
PRESETS = {
    "seahorse": ("m", -0.7453, 0.1127, 0.0090, 400, "fire"),
    "spiral":   ("m", -0.7436, 0.1318, 0.0040, 500, "ocean"),
    "full":     ("m", -0.5000, 0.0000, 3.2000, 120, "fire"),
    "julia":    ("j", 0.0000, 0.0000, 3.2000, 220, "ocean"),
}


def palette(name):
    """256-entry smooth cosine palettes (Inigo Quilez style)."""
    if name == "ocean":
        a, b, c, d = (0.05, 0.25, 0.45), (0.45, 0.55, 0.55), (1.0, 1.0, 1.0), (0.55, 0.65, 0.80)
    else:  # fire
        a, b, c, d = (0.50, 0.30, 0.20), (0.55, 0.45, 0.40), (1.0, 1.0, 1.0), (0.00, 0.12, 0.22)
    pal = []
    for i in range(256):
        t = i / 255
        pal.append(tuple(
            int(255 * max(0.0, min(1.0, a[k] + b[k] * math.cos(6.28318 * (c[k] * t + d[k])))))
            for k in range(3)))
    return pal


def make_image(args):
    if args.center:
        kind, cx, cy, width, iters, pal_name = "m", args.center[0], args.center[1], args.width or 0.01, args.iters or 400, "fire"
    else:
        kind, cx, cy, width, iters, pal_name = PRESETS[args.preset]
        if args.width:
            width = args.width
        if args.iters:
            iters = args.iters
    pal = palette(args.palette or pal_name)
    height = width * H / W
    x0, y0 = cx - width / 2, cy + height / 2
    jc = complex(-0.8, 0.156)
    log2 = math.log(2.0)

    img = Image.new("RGB", (W, H))
    px = img.load()
    for j in range(H):
        for i in range(W):
            re = x0 + width * i / W
            im = y0 - height * j / H
            if kind == "m":
                z = 0j
                c = complex(re, im)
            else:
                z = complex(re, im)
                c = jc
            n = 0
            while n < iters and z.real * z.real + z.imag * z.imag <= 256.0:
                z = z * z + c
                n += 1
            if n >= iters:
                px[i, j] = (0, 0, 0)
            else:
                # smooth iteration count removes colour banding
                mu = n + 1 - math.log(math.log(abs(z)) / log2) / log2
                px[i, j] = pal[int(mu * 6.0) % 256]
    return img


def extra(ap):
    ap.add_argument("--preset", choices=sorted(PRESETS), default="seahorse")
    ap.add_argument("--center", type=float, nargs=2, metavar=("RE", "IM"))
    ap.add_argument("--width", type=float, help="width of the view in the complex plane")
    ap.add_argument("--iters", type=int, help="maximum iterations (more = more detail, slower)")
    ap.add_argument("--palette", choices=["fire", "ocean"])


if __name__ == "__main__":
    gpu_link.run("fractal", make_image, extra)
