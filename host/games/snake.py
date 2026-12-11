#!/usr/bin/env python3
"""Snake for the FPGA GPU. Arrows / WASD steer, eat the red apples, don't hit the walls or yourself."""
import random

from gpu_game import *


class Snake:
    CELL, GW, GH, OX, OY = 8, 38, 26, 8, 24

    def __init__(self):
        self.reset()

    def reset(self):
        self.body = [(10, 13), (9, 13), (8, 13)]
        self.dir = self.pending = (1, 0)
        self.score, self.acc, self.over = 0, 0.0, False
        self.apple = self.place()

    def place(self):
        free = [(x, y) for x in range(self.GW) for y in range(self.GH) if (x, y) not in self.body]
        return random.choice(free)

    def update(self, dt, keys):
        if self.over:
            if "space" in keys:
                self.reset()
            return
        want = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
        for k, d in want.items():
            if k in keys and (d[0] + self.dir[0], d[1] + self.dir[1]) != (0, 0):
                self.pending = d
        self.acc += dt
        step = max(0.055, 0.13 - 0.004 * self.score)
        while self.acc >= step and not self.over:
            self.acc -= step
            self.step()

    def step(self):
        self.dir = self.pending
        nx, ny = self.body[0][0] + self.dir[0], self.body[0][1] + self.dir[1]
        if not (0 <= nx < self.GW and 0 <= ny < self.GH) or (nx, ny) in self.body[:-1]:
            self.over = True
            return
        self.body.insert(0, (nx, ny))
        if (nx, ny) == self.apple:
            self.score += 1
            self.apple = self.place()
        else:
            self.body.pop()

    def draw(self, f):
        c, ox, oy = self.CELL, self.OX, self.OY
        f.clear(rgb(0, 0, 1))
        f.text(8, 6, "SNAKE", YELLOW, 2)
        f.text(W - 8 - f.text_width(f"SCORE {self.score}", 2), 6, f"SCORE {self.score}", WHITE, 2)
        f.rect(ox - 2, oy - 2, self.GW * c + 4, self.GH * c + 4, GREY)
        f.rect(ox, oy, self.GW * c, self.GH * c, rgb(0, 1, 0))
        # body drawn as horizontal runs (far fewer commands than one rect per cell)
        rows = {}
        for x, y in self.body[1:]:
            rows.setdefault(y, []).append(x)
        for y, xs in rows.items():
            xs.sort()
            start = prev = xs[0]
            for x in xs[1:] + [None]:
                if x is None or x != prev + 1:
                    f.rect(ox + start * c, oy + y * c + 1, (prev - start + 1) * c, c - 2, rgb(0, 5, 1))
                    start = x
                prev = x if x is not None else prev
        hx, hy = self.body[0]
        f.rect(ox + hx * c, oy + hy * c, c, c, YELLOW)
        ax, ay = self.apple
        f.rect(ox + ax * c + 1, oy + ay * c + 1, c - 2, c - 2, RED)
        if self.over:
            f.center_text(95, "GAME OVER", RED, 4)
            f.center_text(135, "PRESS SPACE", WHITE, 2)

    def bot(self):
        if self.over:
            return {"space"}
        hx, hy = self.body[0]
        ax, ay = self.apple
        best, pick = None, None
        for name, d in (("up", (0, -1)), ("down", (0, 1)), ("left", (-1, 0)), ("right", (1, 0))):
            if (d[0] + self.dir[0], d[1] + self.dir[1]) == (0, 0):
                continue
            nx, ny = hx + d[0], hy + d[1]
            if not (0 <= nx < self.GW and 0 <= ny < self.GH) or (nx, ny) in self.body[:-1]:
                continue
            dist = abs(nx - ax) + abs(ny - ay)
            if best is None or dist < best:
                best, pick = dist, name
        return {pick} if pick else set()


if __name__ == "__main__":
    run(Snake, "Snake")
