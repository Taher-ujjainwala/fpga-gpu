"""
Tiny game/app framework for the FPGA GPU (320x240, RGB332, rect + line + page flip).

The game logic runs on your PC; every frame it is turned into rect/line commands, sent to the
board over the UART, and shown with a page flip. Used by pong.py, snake.py, breakout.py and
app_sysmon.py.  Needs: pip install pyserial   (pygame is optional but gives better keyboard input)

Command line shared by every game:
  python3 pong.py /dev/ttyUSB1                  # play on the board (current 115200-baud bitstream)
  python3 pong.py /dev/ttyUSB1 --baud 1000000   # after you rebuild the FPGA with BAUD_RATE = 1_000_000
  python3 pong.py /dev/ttyUSB1 --auto           # demo mode: a bot plays, no keyboard needed
  python3 pong.py --sim 300 --auto              # no board: run 300 frames in a software model, save PNG
"""
import argparse
import sys
import time

W, H = 320, 240
OP_RECT, OP_LINE, OP_FLIP = 0x01, 0x02, 0x04


def rgb(r, g, b):
    """r,g: 0-7  b: 0-3  -> RGB332 byte"""
    return ((r & 7) << 5) | ((g & 7) << 2) | (b & 3)


BLACK, WHITE = rgb(0, 0, 0), rgb(7, 7, 3)
RED, GREEN, BLUE = rgb(7, 0, 0), rgb(0, 7, 0), rgb(0, 0, 3)
YELLOW, CYAN, MAGENTA = rgb(7, 7, 0), rgb(0, 7, 3), rgb(7, 0, 3)
ORANGE, GREY, DARK = rgb(7, 3, 0), rgb(3, 3, 1), rgb(1, 1, 1)
NAVY = rgb(0, 0, 1)

# ---------------------------------------------------------------- 3x5 pixel font
_FONT = {
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
    "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "Q": "010101101111011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
    "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
    "Y": "101101010010010", "Z": "111001010100111",
    "0": "111101101101111", "1": "010110010010111", "2": "110001010100111", "3": "110001010001110",
    "4": "101101111001001", "5": "111100110001110", "6": "011100111101111", "7": "111001010010010",
    "8": "111101111101111", "9": "111101111001110",
    ":": "000010000010000", "-": "000000111000000", "!": "010010010000010", " ": "000000000000000",
    ".": "000000000000010", "/": "001001010100100", "%": "101001010100101",
}


class Frame:
    """Collects the draw commands of one frame (clipped to the screen)."""

    def __init__(self):
        self.cmds = []

    def rect(self, x, y, w, h, c):
        x, y, w, h = int(x), int(y), int(w), int(h)
        x2, y2 = min(x + w, W), min(y + h, H)
        x, y = max(x, 0), max(y, 0)
        if x2 > x and y2 > y:
            self.cmds.append((OP_RECT, x, y, x2 - x, y2 - y, c))

    def line(self, x0, y0, x1, y1, c):
        cl = lambda v, m: max(0, min(m, int(v)))
        self.cmds.append((OP_LINE, cl(x0, W - 1), cl(y0, H - 1), cl(x1, W - 1), cl(y1, H - 1), c))

    def clear(self, c):
        self.cmds.append((OP_RECT, 0, 0, W, H, c))

    def text(self, x, y, s, c, scale=2):
        """Draw text; horizontal runs of lit pixels are merged into single rects."""
        cx = x
        for ch in str(s).upper():
            g = _FONT.get(ch, _FONT[" "])
            for row in range(5):
                col = 0
                while col < 3:
                    if g[row * 3 + col] == "1":
                        end = col
                        while end < 3 and g[row * 3 + end] == "1":
                            end += 1
                        self.rect(cx + col * scale, y + row * scale, (end - col) * scale, scale, c)
                        col = end
                    else:
                        col += 1
            cx += 4 * scale

    def text_width(self, s, scale=2):
        return len(str(s)) * 4 * scale - scale

    def center_text(self, y, s, c, scale=2):
        self.text((W - self.text_width(s, scale)) // 2, y, s, c, scale)


# ---------------------------------------------------------------- software model of the GPU
def apply_cmd(fb, cmd):
    op, a, b, c, d, col = cmd
    if op == OP_RECT:
        for yy in range(b, min(b + d, H)):
            x2 = min(a + c, W)
            fb[yy * W + a: yy * W + x2] = bytes([col]) * (x2 - a)
    elif op == OP_LINE:
        x0, y0, x1, y1 = a, b, c, d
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


def save_png(fb, name, scale=3):
    from PIL import Image
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):
        for x in range(W):
            v = fb[y * W + x]
            px[x, y] = (((v >> 5) & 7) * 255 // 7, ((v >> 2) & 7) * 255 // 7, (v & 3) * 255 // 3)
    img.resize((W * scale, H * scale), Image.NEAREST).save(name)
    print(f"saved {name}")


class SimLink:
    """Mimics the board: draws into a back buffer, a flip swaps it with the front buffer."""

    def __init__(self):
        self.front, self.back = bytearray(W * H), bytearray(W * H)

    def frame(self, cmds):
        for c in cmds:
            if c[0] == OP_FLIP:
                self.front, self.back = self.back, self.front
            else:
                apply_cmd(self.back, c)

    def close(self):
        pass


def pack(cmd):
    op, x0, y0, x1w, y1h, color = cmd
    b0 = (op & 0x3F) | (((x0 >> 8) & 1) << 6) | (((x1w >> 8) & 1) << 7)
    return bytes([b0, x0 & 255, y0 & 255, x1w & 255, y1h & 255, color & 255])


def est(cmd):
    op, a, b, c, d, _ = cmd
    if op == OP_RECT:
        return c * d * 20e-9
    if op == OP_LINE:
        return (max(abs(a - c), abs(b - d)) + 4) * 20e-9
    return 0.0


class SerialLink:
    def __init__(self, port, baud):
        import serial
        self.ser = serial.Serial(port, baud, timeout=0)
        self.tx = 60.0 / baud                  # seconds on the wire per 6-byte command
        self.t_flip = 0.0
        time.sleep(0.3)

    def frame(self, cmds):
        # a page flip stalls the GPU's command queue until the next vsync (<= 16.7 ms),
        # so wait for the previous flip before sending more (keeps the 16-entry FIFO safe)
        wait = self.t_flip + 0.0185 - time.time()
        if wait > 0:
            time.sleep(wait)
        for i in range(0, len(cmds), 8):
            chunk = cmds[i:i + 8]
            self.ser.write(b"".join(pack(c) for c in chunk))
            self.ser.flush()
            busy = sum(est(c) for c in chunk) - len(chunk) * self.tx
            if busy > 0.0002:
                time.sleep(busy)
        self.t_flip = time.time()

    def close(self):
        self.ser.close()


# ---------------------------------------------------------------- keyboard input
class PygameInput:
    def __init__(self):
        import pygame
        self.pg = pygame
        pygame.init()
        self.screen = pygame.display.set_mode((420, 110))
        pygame.display.set_caption("GPU controller - keep this window focused")
        try:
            font = pygame.font.Font(None, 24)
            self.screen.fill((20, 20, 40))
            for i, t in enumerate(["Arrows / WASD = move   Space = action/restart",
                                   "Q or Esc = quit   (keep this window focused)"]):
                self.screen.blit(font.render(t, True, (230, 230, 255)), (12, 24 + i * 28))
            pygame.display.flip()
        except Exception:
            pass

    def poll(self):
        pg = self.pg
        for e in pg.event.get():
            if e.type == pg.QUIT:
                return {"quit"}
        k = pg.key.get_pressed()
        keys = set()
        if k[pg.K_UP] or k[pg.K_w]: keys.add("up")
        if k[pg.K_DOWN] or k[pg.K_s]: keys.add("down")
        if k[pg.K_LEFT] or k[pg.K_a]: keys.add("left")
        if k[pg.K_RIGHT] or k[pg.K_d]: keys.add("right")
        if k[pg.K_SPACE] or k[pg.K_RETURN]: keys.add("space")
        if k[pg.K_q] or k[pg.K_ESCAPE]: keys.add("quit")
        pg.event.pump()
        return keys

    def close(self):
        self.pg.quit()


class CursesInput:
    """Fallback without pygame: key repeat of the terminal is used, so movement can stutter."""

    def __init__(self):
        import curses
        self.curses = curses
        self.scr = curses.initscr()
        curses.noecho(); curses.cbreak()
        self.scr.keypad(True); self.scr.nodelay(True)
        self.last = {}
        self.names = {curses.KEY_UP: "up", curses.KEY_DOWN: "down", curses.KEY_LEFT: "left",
                      curses.KEY_RIGHT: "right", ord("w"): "up", ord("s"): "down", ord("a"): "left",
                      ord("d"): "right", ord(" "): "space", 10: "space", ord("q"): "quit"}
        self.scr.addstr(0, 0, "GPU game: arrows/WASD move, space = action, q = quit")

    def poll(self):
        now = time.time()
        while True:
            ch = self.scr.getch()
            if ch == -1:
                break
            if ch in self.names:
                self.last[self.names[ch]] = now
        return {k for k, t in self.last.items() if now - t < 0.25}

    def close(self):
        self.curses.endwin()


def make_input():
    try:
        return PygameInput()
    except Exception:
        return CursesInput()


# ---------------------------------------------------------------- main loop
def run(game_cls, title, default_fps=30):
    ap = argparse.ArgumentParser(description=title)
    ap.add_argument("port", nargs="?", default=None, help="serial port, e.g. /dev/ttyUSB1")
    ap.add_argument("--baud", type=int, default=115200, help="must match BAUD_RATE in the FPGA build")
    ap.add_argument("--fps", type=float, default=default_fps)
    ap.add_argument("--auto", action="store_true", help="a bot plays (demo mode, no keyboard)")
    ap.add_argument("--sim", type=int, default=0, metavar="FRAMES", help="software model, no board")
    ap.add_argument("--save", default=None, help="PNG name for --sim")
    a = ap.parse_args()
    if not a.sim and not a.port:
        ap.error("give a serial port, or use --sim FRAMES")

    game = game_cls()
    dt = 1.0 / a.fps

    if a.sim:
        link = SimLink()
        worst_sim = 0
        for _ in range(a.sim):
            keys = game.bot() if a.auto else set()
            game.update(dt, keys)
            f = Frame(); game.draw(f)
            f.cmds.append((OP_FLIP, 0, 0, 0, 0, 0))
            worst_sim = max(worst_sim, len(f.cmds))
            link.frame(f.cmds)
        print(f"{a.sim} frames simulated, up to {worst_sim} commands per frame "
              f"(~{worst_sim * 0.52:.0f} ms of UART time at 115200 baud, ~{worst_sim * 0.06:.0f} ms at 1 Mbaud)")
        save_png(link.front, a.save or f"{game_cls.__name__.lower()}_sim.png")
        return

    link = SerialLink(a.port, a.baud)
    inp = None if (a.auto or not getattr(game, "NEEDS_INPUT", True)) else make_input()
    print(f"{title}: running at up to {a.fps:.0f} fps, baud {a.baud}. Ctrl+C to stop.")
    nxt = time.time()
    frames, t0, worst = 0, time.time(), 0
    try:
        while True:
            keys = game.bot() if a.auto else (inp.poll() if inp else set())
            if "quit" in keys:
                break
            game.update(dt, keys)
            f = Frame(); game.draw(f)
            f.cmds.append((OP_FLIP, 0, 0, 0, 0, 0))
            worst = max(worst, len(f.cmds))
            link.frame(f.cmds)
            frames += 1
            nxt += dt
            slack = nxt - time.time()
            if slack > 0:
                time.sleep(slack)
            else:
                nxt = time.time()
    except KeyboardInterrupt:
        pass
    finally:
        if inp:
            inp.close()
        link.close()
        el = time.time() - t0
        print(f"{frames} frames in {el:.1f} s = {frames / max(el, 1e-9):.1f} fps, up to {worst} commands/frame")
