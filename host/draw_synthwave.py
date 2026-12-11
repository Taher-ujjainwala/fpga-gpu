#!/usr/bin/env python3
"""
Synthwave sunset for the FPGA GPU (320x240, RGB332, rect + Bresenham line + page flip).

  python3 draw_synthwave.py --preview            # no board: render with a software model, save PNG
  python3 draw_synthwave.py /dev/ttyUSB1         # draw on the board, flip, then read the frame back
  python3 draw_synthwave.py /dev/ttyUSB1 --no-capture   # draw and show on a VGA monitor only

For the capture, press Enter when asked, then hold SW7 for ~1 s.
Needs: pip install pyserial pillow
"""
import argparse
import math
import random
import sys
import time

W, H = 320, 240
OP_RECT, OP_LINE, OP_FLIP = 0x01, 0x02, 0x04
HORIZON = 130


def rgb332(r, g, b):
    return ((r & 7) << 5) | ((g & 7) << 2) | (b & 3)


cmds = []


def rect(x, y, w, h, c):
    cmds.append((OP_RECT, x, y, w, h, c))


def line(x0, y0, x1, y1, c):
    cmds.append((OP_LINE, x0, y0, x1, y1, c))


def flip():
    cmds.append((OP_FLIP, 0, 0, 0, 0, 0))


def build_scene():
    random.seed(7)

    # --- sky: horizontal bands, deep purple -> hot pink/orange at the horizon ---
    sky = [(0, 0, 1), (1, 0, 1), (1, 0, 2), (2, 0, 2), (3, 0, 2),
           (4, 0, 2), (5, 0, 2), (6, 1, 2), (7, 1, 1), (7, 2, 1)]
    band_h = HORIZON // len(sky)
    for i, (r, g, b) in enumerate(sky):
        h = band_h if i < len(sky) - 1 else HORIZON - i * band_h
        rect(0, i * band_h, W, h, rgb332(r, g, b))

    # --- stars (only in the dark upper sky) ---
    for _ in range(28):
        x, y = random.randint(2, W - 3), random.randint(2, 62)
        rect(x, y, 1, 1, rgb332(7, 7, 3))

    # --- sun: scanline slices with retro stripes cut out of the lower half ---
    cx, cy, R = 160, 98, 48
    sun_cols = [(7, 7, 0), (7, 6, 0), (7, 5, 0), (7, 4, 0),
                (7, 3, 1), (7, 2, 1), (7, 1, 2), (6, 0, 2)]
    for dy in range(-R, R + 1, 2):
        hw = int(math.sqrt(R * R - dy * dy))
        if dy > 4:
            period, gap = 8, min(6, 1 + dy // 8)
            if dy % period < gap:
                continue                      # stripe gap shows the sky
        t = (dy + R) / (2 * R)
        col = sun_cols[min(len(sun_cols) - 1, int(t * len(sun_cols)))]
        rect(cx - hw, cy + dy, 2 * hw + 1, 2, rgb332(*col))

    # --- mountains: triangles built from centred scanline rectangles ---
    def mountain(cx_, peak_y, half_base, col):
        rows = HORIZON - peak_y
        for y in range(peak_y, HORIZON, 2):
            hw = int((y - peak_y) / rows * half_base)
            rect(cx_ - hw, y, 2 * hw + 1, 2, rgb332(*col))

    mountain(55, 88, 62, (1, 0, 1))
    mountain(120, 106, 40, (2, 0, 2))
    mountain(268, 82, 72, (1, 0, 1))
    mountain(215, 104, 42, (2, 0, 2))

    # --- ground ---
    rect(0, HORIZON, W, H - HORIZON, rgb332(0, 0, 1))
    rect(0, HORIZON - 1, W, 2, rgb332(7, 2, 3))          # glowing horizon line

    # --- perspective grid: horizontal lines get further apart towards the viewer ---
    grid = rgb332(7, 0, 3)
    for k in range(1, 11):
        y = HORIZON + int(110 * (k / 10) ** 2)
        rect(0, min(y, H - 1), W, 1, grid)
    vp = (160, HORIZON)
    for i in range(-3, 4):
        line(vp[0], vp[1], 160 + i * 52, H - 1, grid)
    line(vp[0], vp[1], 0, 215, grid)
    line(vp[0], vp[1], W - 1, 215, grid)

    flip()


# ---------------------------------------------------------------- software model
def render(cmd_list):
    fb = bytearray(W * H)
    for op, a, b, c, d, col in cmd_list:
        if op == OP_RECT:
            x, y, w, h = a, b, c, d
            if w == 0 or h == 0 or x >= W or y >= H:
                continue
            x2, y2 = min(x + w, W) - 1, min(y + h, H) - 1
            for yy in range(y, y2 + 1):
                for xx in range(x, x2 + 1):
                    fb[yy * W + xx] = col
        elif op == OP_LINE:
            x0, y0 = min(a, W - 1), min(b, H - 1)
            x1, y1 = min(c, W - 1), min(d, H - 1)
            dx, dy = abs(x1 - x0), -abs(y1 - y0)
            sx, sy = (1 if x1 >= x0 else -1), (1 if y1 >= y0 else -1)
            err = dx + dy
            while True:
                fb[y0 * W + x0] = col
                if x0 == x1 and y0 == y1:
                    break
                e2 = 2 * err
                if e2 >= dy and e2 <= dx:
                    err += dy + dx; x0 += sx; y0 += sy
                elif e2 >= dy:
                    err += dy; x0 += sx
                else:
                    err += dx; y0 += sy
    return fb


def save_png(fb, name, scale=3):
    from PIL import Image
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        for x in range(W):
            v = fb[y * W + x]
            px[x, y] = (((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3)
    img.save(name)
    big = img.resize((W * scale, H * scale), Image.NEAREST)
    big_name = name.replace(".png", f"_x{scale}.png")
    big.save(big_name)
    print(f"saved {name} and {big_name}")


# ---------------------------------------------------------------- board link
def pack(cmd):
    op, x0, y0, x1w, y1h, color = cmd
    b0 = (op & 0x3F) | (((x0 >> 8) & 1) << 6) | (((x1w >> 8) & 1) << 7)
    return bytes([b0, x0 & 255, y0 & 255, x1w & 255, y1h & 255, color & 255])


def est_seconds(cmd):
    op, a, b, c, d, _ = cmd
    if op == OP_RECT:
        return max(1, min(a + c, W) - a) * max(1, min(b + d, H) - b) * 20e-9
    if op == OP_LINE:
        return (max(abs(a - c), abs(b - d)) + 4) * 20e-9
    return 0.02          # page flip waits for the next vsync


def draw_on_board(port):
    import serial
    ser = serial.Serial(port, 115200, timeout=1)
    time.sleep(0.3)
    ser.reset_input_buffer()
    print(f"sending {len(cmds)} commands ...")
    for cmd in cmds:
        ser.write(pack(cmd))
        ser.flush()                              # wait until the 6 bytes have left the PC
        time.sleep(max(0.0, est_seconds(cmd) - 0.0004))   # keep the 16-entry FIFO from overflowing
    time.sleep(0.2)
    print("scene drawn and flipped (visible on a VGA monitor now)")
    return ser


def capture(ser):
    ser.reset_input_buffer()
    input("Press Enter, then HOLD SW7 for ~1 s ... ")
    data = bytearray()
    deadline = time.time() + 40
    while len(data) < W * H and time.time() < deadline:
        chunk = ser.read(4096)
        if chunk:
            data += chunk
    print(f"received {len(data)} / {W * H} bytes")
    if len(data) == W * H:
        save_png(data, "synthwave_capture.png")
    else:
        print("capture incomplete - hold SW7 a little longer and run again")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?", default=None)
    ap.add_argument("--preview", action="store_true", help="render with the software model only")
    ap.add_argument("--no-capture", action="store_true")
    args = ap.parse_args()

    build_scene()

    if args.preview or not args.port:
        save_png(render(cmds), "synthwave_preview.png")
        if not args.port:
            return
    if args.port and not args.preview:
        ser = draw_on_board(args.port)
        if not args.no_capture:
            capture(ser)
        ser.close()


if __name__ == "__main__":
    main()
