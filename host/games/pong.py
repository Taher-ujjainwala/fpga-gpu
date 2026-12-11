#!/usr/bin/env python3
"""Pong for the FPGA GPU. You: left paddle (W/S or Up/Down). First to 7 wins. Space restarts."""
import math
import random

from gpu_game import *


class Pong:
    PH, PW, BS = 36, 6, 6

    def __init__(self):
        self.reset()

    def reset(self):
        self.l = self.r = H / 2 - self.PH / 2
        self.score = [0, 0]
        self.over = False
        self.serve(random.choice([-1, 1]))

    def serve(self, d):
        self.bx, self.by = W / 2 - 3, H / 2 - 3
        a = random.uniform(-0.45, 0.45)
        self.vx, self.vy = 135 * d * math.cos(a), 135 * math.sin(a)
        self.pause = 0.8

    def update(self, dt, keys):
        if self.over:
            if "space" in keys:
                self.reset()
            return
        mv = 175 * dt
        if "up" in keys:
            self.l -= mv
        if "down" in keys:
            self.l += mv
        # computer opponent (deliberately a bit slower than the ball can get)
        target = (self.by + self.BS / 2 - self.PH / 2) if self.vx > 0 else (H / 2 - self.PH / 2)
        self.r += max(-112 * dt, min(112 * dt, target - self.r))
        self.l = max(10, min(H - 10 - self.PH, self.l))
        self.r = max(10, min(H - 10 - self.PH, self.r))
        if self.pause > 0:
            self.pause -= dt
            return
        self.bx += self.vx * dt
        self.by += self.vy * dt
        if self.by < 10:
            self.by, self.vy = 10, abs(self.vy)
        if self.by > H - 10 - self.BS:
            self.by, self.vy = H - 10 - self.BS, -abs(self.vy)
        # paddles
        lx, rx = 10, W - 10 - self.PW
        if self.vx < 0 and self.bx <= lx + self.PW and self.bx + self.BS >= lx \
                and self.by + self.BS >= self.l and self.by <= self.l + self.PH:
            off = ((self.by + self.BS / 2) - (self.l + self.PH / 2)) / (self.PH / 2)
            self.bx = lx + self.PW
            sp = min(250, math.hypot(self.vx, self.vy) * 1.06)
            self.vy = off * 150
            self.vx = math.sqrt(max(sp * sp - self.vy * self.vy, 40 * 40))
        elif self.vx > 0 and self.bx + self.BS >= rx and self.bx <= rx + self.PW \
                and self.by + self.BS >= self.r and self.by <= self.r + self.PH:
            off = ((self.by + self.BS / 2) - (self.r + self.PH / 2)) / (self.PH / 2)
            self.bx = rx - self.BS
            sp = min(250, math.hypot(self.vx, self.vy) * 1.06)
            self.vy = off * 150
            self.vx = -math.sqrt(max(sp * sp - self.vy * self.vy, 40 * 40))
        if self.bx < -12:
            self.score[1] += 1
            self.serve(-1)
        elif self.bx > W + 6:
            self.score[0] += 1
            self.serve(1)
        if max(self.score) >= 7:
            self.over = True

    def draw(self, f):
        f.clear(NAVY)
        f.rect(0, 6, W, 3, GREY)
        f.rect(0, H - 9, W, 3, GREY)
        for y in range(14, H - 14, 24):
            f.rect(W // 2 - 1, y, 3, 12, rgb(3, 3, 2))
        f.text(W // 2 - 62, 18, self.score[0], CYAN, 5)
        f.text(W // 2 + 40, 18, self.score[1], ORANGE, 5)
        f.rect(10, self.l, self.PW, self.PH, CYAN)
        f.rect(W - 10 - self.PW, self.r, self.PW, self.PH, ORANGE)
        f.rect(self.bx, self.by, self.BS, self.BS, WHITE)
        if self.over:
            f.center_text(100, "YOU WIN!" if self.score[0] > self.score[1] else "GAME OVER", YELLOW, 4)
            f.center_text(140, "PRESS SPACE", WHITE, 2)

    def bot(self):
        c = self.l + self.PH / 2
        t = self.by + self.BS / 2
        if self.over:
            return {"space"}
        return {"up"} if c > t + 6 else {"down"} if c < t - 6 else set()


if __name__ == "__main__":
    run(Pong, "Pong")
