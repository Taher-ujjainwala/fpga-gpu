"""
Shared helper for the scene scripts: converts any RGB picture into commands for the
FPGA GPU (320x240, RGB332), previews it in software, sends it over the UART, and
captures the frame back from the board.

Not meant to be run directly - the scene_*.py scripts import it.
Needs: pip install pyserial pillow
"""
import argparse
import time
from collections import Counter

W, H = 320, 240
OP_RECT, OP_FLIP = 0x01, 0x04


def rgb332_palette():
    pal = []
    for v in range(256):
        pal += [((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3]
    return pal


def to_screen(img):
    """Resize/crop any picture to exactly 320x240."""
    from PIL import Image
    img = img.convert("RGB")
    if img.size == (W, H):
        return img
    target = W / H
    w, h = img.size
    if w / h > target:
        nw = int(h * target)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    elif w / h < target:
        nh = int(w / target)
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return img.resize((W, H), Image.LANCZOS)


def quantize(img, dither=True):
    """RGB picture -> 'P' image whose pixel values ARE the board's RGB332 bytes."""
    from PIL import Image
    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(rgb332_palette())
    d = getattr(Image, "Dither", None)
    if d is not None:
        flag = d.FLOYDSTEINBERG if dither else d.NONE
    else:
        flag = Image.FLOYDSTEINBERG if dither else Image.NONE
    return to_screen(img).quantize(palette=pal_img, dither=flag)


def build_cmds(q):
    """Most common colour as a full-screen fill, then one rect per run of identical pixels
    (identical runs on neighbouring rows are merged into taller rects), then a page flip."""
    data = q.tobytes()
    bg = Counter(data).most_common(1)[0][0]
    cmds = [(OP_RECT, 0, 0, W, H, bg)]
    open_runs = {}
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
            if key not in runs:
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
        x2 = min(x + w, W)
        for yy in range(y, min(y + h, H)):
            fb[yy * W + x: yy * W + x2] = bytes([c]) * (x2 - x)
    return fb


def save_fb(fb, name, scale=3):
    from PIL import Image
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        for x in range(W):
            v = fb[y * W + x]
            px[x, y] = (((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3)
    img.resize((W * scale, H * scale), Image.NEAREST).save(name)
    print(f"saved {name}")


def pack(cmd):
    op, x0, y0, x1w, y1h, color = cmd
    b0 = (op & 0x3F) | (((x0 >> 8) & 1) << 6) | (((x1w >> 8) & 1) << 7)
    return bytes([b0, x0 & 255, y0 & 255, x1w & 255, y1h & 255, color & 255])


def _est(cmd):
    op, x, y, w, h, _ = cmd
    if op == OP_RECT:
        return max(1, min(x + w, W) - x) * max(1, min(y + h, H) - y) * 20e-9
    return 0.02            # page flip waits for the next vsync


def send(port, cmds):
    import serial
    ser = serial.Serial(port, 115200, timeout=1)
    time.sleep(0.3)
    ser.reset_input_buffer()
    t0 = time.time()
    for i, cmd in enumerate(cmds):
        ser.write(pack(cmd))
        ser.flush()
        time.sleep(max(0.0, _est(cmd) - 0.0004))      # keep the 16-entry command FIFO from overflowing
        if i and i % 5000 == 0:
            print(f"  {i}/{len(cmds)} commands sent ({time.time() - t0:.0f} s)")
    time.sleep(0.2)
    print("drawn and flipped (visible on a VGA monitor now)")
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
        save_fb(data, name)


def run(name, make_image, extra_args=None):
    """Common command line for every scene script."""
    ap = argparse.ArgumentParser(description=f"{name} scene for the FPGA GPU")
    ap.add_argument("port", nargs="?", default=None, help="serial port, e.g. /dev/ttyUSB1")
    ap.add_argument("--preview", action="store_true", help="software preview only, no board")
    ap.add_argument("--no-capture", action="store_true", help="draw only, skip the readback")
    ap.add_argument("--no-dither", action="store_true", help="faster, but visible colour banding")
    if extra_args:
        extra_args(ap)
    a = ap.parse_args()

    print(f"[{name}] generating the picture (this can take a little while) ...")
    t0 = time.time()
    img = make_image(a)
    print(f"[{name}] picture ready in {time.time() - t0:.1f} s")
    img.save(f"{name}_source.png")

    q = quantize(img, dither=not a.no_dither)
    cmds = build_cmds(q)
    print(f"[{name}] {len(cmds)} commands, about {len(cmds) * 6 * 10 / 115200:.0f} s to send at 115200 baud")

    if a.preview or not a.port:
        save_fb(render(cmds), f"{name}_preview_x3.png")
        if not a.port:
            return
    if a.port and not a.preview:
        ser = send(a.port, cmds)
        if not a.no_capture:
            capture(ser, f"{name}_capture_x3.png")
        ser.close()
