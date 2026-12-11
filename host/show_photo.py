#!/usr/bin/env python3
"""
Show a photo on the FPGA GPU (320x240, 256 colours = RGB332).

  python3 show_photo.py photo.jpg --preview            # no board: see what it will look like
  python3 show_photo.py photo.jpg /dev/ttyUSB1         # draw it on the board, then capture the frame
  python3 show_photo.py photo.jpg /dev/ttyUSB1 --no-capture   # draw only (for a VGA monitor)

Options:
  --fit fill|contain   fill = crop to 4:3 (default), contain = keep whole photo, black bars
  --no-dither          faster and flatter; default uses Floyd-Steinberg dithering (looks much better)

How it works: the photo is resized to 320x240, quantised to the 256 RGB332 colours the board
can show, and sent as rectangles: the most common colour is filled first, then every run of
identical pixels becomes one rect command (identical runs on neighbouring rows are merged).

Needs: pip install pyserial pillow
"""
import argparse
import sys
import time
from collections import Counter

W, H = 320, 240
OP_RECT, OP_FLIP = 0x01, 0x04


def rgb332_palette():
    pal = []
    for v in range(256):
        pal += [((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3]
    return pal


def load_quantized(path, fit, dither):
    from PIL import Image
    img = Image.open(path).convert("RGB")
    if fit == "fill":
        # centre-crop to 4:3, then resize
        target = W / H
        w, h = img.size
        if w / h > target:
            nw = int(h * target)
            img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = int(w / target)
            img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        img = img.resize((W, H), Image.LANCZOS)
    else:
        img.thumbnail((W, H), Image.LANCZOS)
        canvas = Image.new("RGB", (W, H), (0, 0, 0))
        canvas.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
        img = canvas

    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(rgb332_palette())
    d = getattr(Image, "Dither", None)
    if d is not None:
        flag = d.FLOYDSTEINBERG if dither else d.NONE
    else:
        flag = Image.FLOYDSTEINBERG if dither else Image.NONE
    q = img.quantize(palette=pal_img, dither=flag)
    return q                      # mode "P": pixel value == RGB332 byte


def build_cmds(q):
    data = q.tobytes()
    bg = Counter(data).most_common(1)[0][0]
    cmds = [(OP_RECT, 0, 0, W, H, bg)]
    open_runs = {}                # (x, length, colour) -> first row
    for y in range(H + 1):
        runs = set()
        if y < H:
            row = data[y * W:(y + 1) * W]
            x = 0
            while x < W:
                v = row[x]
                e = x + 1
                while e < W and row[e] == v:
                    e += 1
                if v != bg:
                    runs.add((x, e - x, v))
                x = e
        for key in list(open_runs):
            if key not in runs:                       # run ended on the previous row
                x, ln, v = key
                y0 = open_runs.pop(key)
                cmds.append((OP_RECT, x, y0, ln, y - y0, v))
        for key in runs:
            open_runs.setdefault(key, y)
    cmds.append((OP_FLIP, 0, 0, 0, 0, 0))
    return cmds


def render(cmds):
    fb = bytearray(W * H)
    for op, x, y, w, h, c in cmds:
        if op != OP_RECT:
            continue
        for yy in range(y, min(y + h, H)):
            fb[yy * W + x: yy * W + min(x + w, W)] = bytes([c]) * (min(x + w, W) - x)
    return fb


def save_png(fb, name, scale=3):
    from PIL import Image
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        for x in range(W):
            v = fb[y * W + x]
            px[x, y] = (((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3)
    big = img.resize((W * scale, H * scale), Image.NEAREST)
    big.save(name)
    print(f"saved {name}")


def pack(cmd):
    op, x0, y0, x1w, y1h, color = cmd
    b0 = (op & 0x3F) | (((x0 >> 8) & 1) << 6) | (((x1w >> 8) & 1) << 7)
    return bytes([b0, x0 & 255, y0 & 255, x1w & 255, y1h & 255, color & 255])


def est_seconds(cmd):
    op, x, y, w, h, _ = cmd
    if op == OP_RECT:
        return max(1, min(x + w, W) - x) * max(1, min(y + h, H) - y) * 20e-9
    return 0.02


def send(port, cmds):
    import serial
    ser = serial.Serial(port, 115200, timeout=1)
    time.sleep(0.3)
    ser.reset_input_buffer()
    t0 = time.time()
    for i, cmd in enumerate(cmds):
        ser.write(pack(cmd))
        ser.flush()
        time.sleep(max(0.0, est_seconds(cmd) - 0.0004))      # never overflow the 16-entry FIFO
        if i % 2000 == 0 and i:
            print(f"  {i}/{len(cmds)} commands sent ({time.time() - t0:.0f} s)")
    time.sleep(0.2)
    print("photo drawn and flipped (visible on a VGA monitor now)")
    return ser


def capture(ser, name):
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
        save_png(data, name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("port", nargs="?", default=None)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--no-capture", action="store_true")
    ap.add_argument("--no-dither", action="store_true")
    ap.add_argument("--fit", choices=["fill", "contain"], default="fill")
    a = ap.parse_args()

    q = load_quantized(a.image, a.fit, not a.no_dither)
    cmds = build_cmds(q)
    link_s = len(cmds) * 6 * 10 / 115200
    print(f"{len(cmds)} commands, about {link_s:.0f} s to send over the 115200-baud link")

    if a.preview or not a.port:
        save_png(render(cmds), "photo_preview_x3.png")
        if not a.port:
            return
    if a.port and not a.preview:
        ser = send(a.port, cmds)
        if not a.no_capture:
            capture(ser, "photo_capture_x3.png")
        ser.close()


if __name__ == "__main__":
    main()
