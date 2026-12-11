#!/usr/bin/env python3
"""
Image round trip through the FPGA GPU: send an image, read the frame back, compare.

  python3 image_roundtrip.py /dev/ttyUSB1                 # built-in test pattern: all 256 colours
  python3 image_roundtrip.py /dev/ttyUSB1 photo.jpg       # your own image
  python3 image_roundtrip.py /dev/ttyUSB1 photo.jpg --baud 1000000   # after rebuilding with 1 Mbaud
  python3 image_roundtrip.py --sim [photo.jpg]            # no board: software model plays the FPGA

What happens:
  1. The image is resized to 320x240 and reduced to the 256 colours the board can show (RGB332).
  2. It is sent to the board as rectangle commands, then page-flipped onto the screen.
  3. You press Enter, then HOLD SW7 for ~1 s: the board sends the frame it is displaying back.
  4. Every returned byte is compared with the byte that was sent. A PASS means the whole
     path (UART, FIFO, drawing engine, framebuffer, page flip, dump) is bit-exact.

Outputs: roundtrip_result.png (original | sent | returned | differences) and returned_frame.bin
Needs: pip install pyserial pillow
"""
import argparse
import os
import sys
import time
from collections import Counter

W, H = 320, 240
OP_RECT, OP_FLIP = 0x01, 0x04


# ---------------------------------------------------------------- colours / images
def rgb332_palette():
    pal = []
    for v in range(256):
        pal += [((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3]
    return pal


def byte_to_rgb(v):
    return (((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3)


def fb_to_image(fb):
    from PIL import Image
    img = Image.new("RGB", (W, H))
    img.putdata([byte_to_rgb(v) for v in fb])
    return img


def pattern_palette():
    """16x16 grid of 20x15 blocks: block number = RGB332 value, so every colour the board can show is tested."""
    data = bytearray(W * H)
    for y in range(H):
        for x in range(W):
            data[y * W + x] = (y // 15) * 16 + (x // 20)
    return bytes(data)


def load_image(path, dither):
    """Returns (screen-sized original RGB image, bytes of RGB332 pixels)."""
    from PIL import Image
    img = Image.open(path).convert("RGB")
    target = W / H
    w, h = img.size
    if w / h > target:
        nw = int(h * target)
        img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    elif w / h < target:
        nh = int(w / target)
        img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    img = img.resize((W, H), Image.LANCZOS)
    pal_img = Image.new("P", (1, 1))
    pal_img.putpalette(rgb332_palette())
    d = getattr(Image, "Dither", None)
    flag = (d.FLOYDSTEINBERG if dither else d.NONE) if d else (Image.FLOYDSTEINBERG if dither else Image.NONE)
    return img, img.quantize(palette=pal_img, dither=flag).tobytes()


# ---------------------------------------------------------------- GPU commands
def build_cmds(data):
    """Most common colour as a full-screen fill, then one rect per run of identical pixels
    (identical runs on neighbouring rows are merged), then a page flip."""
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


def pack(cmd):
    op, x0, y0, x1w, y1h, color = cmd
    b0 = (op & 0x3F) | (((x0 >> 8) & 1) << 6) | (((x1w >> 8) & 1) << 7)
    return bytes([b0, x0 & 255, y0 & 255, x1w & 255, y1h & 255, color & 255])


def est(cmd):
    return cmd[3] * cmd[4] * 20e-9 if cmd[0] == OP_RECT else 0.0


def render(cmds):
    fb = bytearray(W * H)
    for op, x, y, w, h, c in cmds:
        if op == OP_RECT:
            x2 = min(x + w, W)
            for yy in range(y, min(y + h, H)):
                fb[yy * W + x: yy * W + x2] = bytes([c]) * (x2 - x)
    return fb


def send(ser, cmds, baud):
    tx = 60.0 / baud
    t0 = time.time()
    for i in range(0, len(cmds), 8):                 # 8-command chunks: the GPU's FIFO holds 16
        chunk = cmds[i:i + 8]
        ser.write(b"".join(pack(c) for c in chunk))
        ser.flush()
        busy = sum(est(c) for c in chunk) - len(chunk) * tx
        if busy > 0.0002:
            time.sleep(busy)
        if i and (i // 8) % 500 == 0:
            print(f"  {i}/{len(cmds)} commands ({time.time() - t0:.0f} s)")
    time.sleep(0.3)                                  # let the flip happen at the next vsync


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
    return bytes(data)


# ---------------------------------------------------------------- comparison and report
def compare(sent, got):
    bad = [i for i in range(W * H) if sent[i] != got[i]]
    print("\n================ RESULT ================")
    print(f" pixels compared : {W * H}")
    print(f" identical       : {W * H - len(bad)}  ({100.0 * (W * H - len(bad)) / (W * H):.3f} %)")
    print(f" different       : {len(bad)}")
    if bad:
        print(" first differences (x, y: sent -> returned):")
        for i in bad[:8]:
            print(f"   ({i % W:3d},{i // W:3d}): 0x{sent[i]:02X} -> 0x{got[i]:02X}")
    print(" VERDICT         :", "PASS - the frame came back bit-exact" if not bad else "FAIL")
    print("========================================")
    return bad


def save_report(original, sent, got, bad, name="roundtrip_result.png"):
    from PIL import Image, ImageDraw
    sent_img = fb_to_image(sent)
    got_img = fb_to_image(got)
    diff = Image.new("RGB", (W, H), (25, 25, 25))
    dp = diff.load()
    for i in bad:
        dp[i % W, i // W] = (255, 40, 40)
    sheet = Image.new("RGB", (W * 2 + 30, H * 2 + 70), (245, 245, 245))
    d = ImageDraw.Draw(sheet)
    cells = [("original", original, 10, 20), ("sent (256 colours)", sent_img, W + 20, 20),
             ("returned from the FPGA", got_img, 10, H + 50),
             (f"differences ({len(bad)} red pixels)", diff, W + 20, H + 50)]
    for title, im, x, y in cells:
        d.text((x, y - 14), title, fill=(0, 0, 0))
        sheet.paste(im, (x, y))
    sheet = sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST)
    sheet.save(name)
    open("returned_frame.bin", "wb").write(got)
    print(f"saved {name} and returned_frame.bin")


def main():
    ap = argparse.ArgumentParser(description="send an image to the FPGA GPU and read it back")
    ap.add_argument("port", nargs="?", default=None, help="serial port, e.g. /dev/ttyUSB1")
    ap.add_argument("image", nargs="?", default=None, help="image file (default: 256-colour test pattern)")
    ap.add_argument("--baud", type=int, default=115200, help="must match BAUD_RATE in the FPGA build")
    ap.add_argument("--no-dither", action="store_true")
    ap.add_argument("--sim", action="store_true", help="no board: a software model plays the FPGA")
    a = ap.parse_args()

    # with --sim the only positional argument is the optional image
    if a.sim and a.port and not a.image:
        a.image, a.port = a.port, None
    if not a.sim and not a.port:
        ap.error("give a serial port (e.g. /dev/ttyUSB1) or use --sim")

    if a.image and not os.path.isfile(a.image):
        sys.exit(f"[ERROR] image file not found: {a.image}\n"
                 f"        (current folder: {os.getcwd()})\n"
                 "        Give the real path of an image, or leave the image out to use the built-in test pattern.")
    if a.image:
        original, sent = load_image(a.image, not a.no_dither)
        print(f"image: {a.image}")
    else:
        sent = pattern_palette()
        from PIL import Image
        original = fb_to_image(sent)
        print("image: built-in pattern (all 256 RGB332 colours, one block each)")

    cmds = build_cmds(sent)
    print(f"{len(cmds)} commands, about {len(cmds) * 60 / a.baud:.1f} s on the wire at {a.baud} baud")

    if a.sim:
        got = bytes(render(cmds))
    else:
        import serial
        ser = serial.Serial(a.port, a.baud, timeout=1)
        time.sleep(0.3)
        ser.reset_input_buffer()
        send(ser, cmds, a.baud)
        print("image drawn and flipped (visible on a VGA monitor now)")
        got = capture(ser)
        ser.close()

    if len(got) != W * H:
        print("capture incomplete - hold SW7 a little longer and run again")
        sys.exit(1)
    bad = compare(sent, got)
    save_report(original, sent, got, bad)
    sys.exit(0 if not bad else 2)


if __name__ == "__main__":
    main()
