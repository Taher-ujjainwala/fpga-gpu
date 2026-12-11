#!/usr/bin/env python3
"""Breakout for the FPGA GPU. Left/Right (or A/D) move the paddle, Space launches the ball."""
import random

from gpu_game import *

ROW_COLORS = [RED, ORANGE, YELLOW, GREEN, CYAN]


class Breakout:
    COLS, ROWS = 10, 5
    BX0, BY0, BW, BH, PITCH_X, PITCH_Y = 10, 34, 28, 9, 30, 11
    PW, PH, PY, BS = 44, 6, 220, 5

    def __init__(self):
        self.level = 1
        self.lives, self.score, self.over = 3, 0, False
        self.new_bricks()
        self.paddle = W / 2 - self.PW / 2
        self.stick()

    def new_bricks(self):
        self.bricks = [[True] * self.COLS for _ in range(self.ROWS)]

    def stick(self):
        self.serve = True
        self.bx, self.by = self.paddle + self.PW / 2 - self.BS / 2, self.PY - self.BS - 1
        self.vx = self.vy = 0.0

    def update(self, dt, keys):
        if self.over:
            if "space" in keys:
                self.__init__()
            return
        mv = 230 * dt
        if "left" in keys:
            self.paddle -= mv
        if "right" in keys:
            self.paddle += mv
        self.paddle = max(4, min(W - 4 - self.PW, self.paddle))
        if self.serve:
            self.bx = self.paddle + self.PW / 2 - self.BS / 2
            if "space" in keys:
                self.serve = False
                self.vx, self.vy = random.choice([-70, 70]), -(150 + 15 * self.level)
            return
        self.bx += self.vx * dt
        self.by += self.vy * dt
        if self.bx < 4:
            self.bx, self.vx = 4, abs(self.vx)
        if self.bx > W - 4 - self.BS:
            self.bx, self.vx = W - 4 - self.BS, -abs(self.vx)
        if self.by < 20:
            self.by, self.vy = 20, abs(self.vy)
        # paddle
        if self.vy > 0 and self.PY - self.BS <= self.by <= self.PY + self.PH \
                and self.paddle - self.BS <= self.bx <= self.paddle + self.PW:
            off = ((self.bx + self.BS / 2) - (self.paddle + self.PW / 2)) / (self.PW / 2)
            self.vy = -abs(self.vy)
            self.vx = off * 190
            self.by = self.PY - self.BS
        # bricks
        cx, cy = self.bx + self.BS / 2, self.by + self.BS / 2
        col = int((cx - self.BX0) // self.PITCH_X)
        row = int((cy - self.BY0) // self.PITCH_Y)
        if 0 <= row < self.ROWS and 0 <= col < self.COLS and self.bricks[row][col]:
            self.bricks[row][col] = False
            self.vy = -self.vy
            self.score += 10 * (self.ROWS - row)
            if not any(any(r) for r in self.bricks):
                self.level += 1
                self.new_bricks()
                self.stick()
        if self.by > H:
            self.lives -= 1
            if self.lives <= 0:
                self.over = True
            else:
                self.stick()

    def draw(self, f):
        f.clear(rgb(0, 0, 1))
        f.text(6, 5, f"SCORE {self.score}", WHITE, 2)
        f.text(W - 6 - f.text_width(f"LIVES {self.lives}", 2), 5, f"LIVES {self.lives}", WHITE, 2)
        f.rect(0, 18, W, 2, GREY)
        for r in range(self.ROWS):
            for c in range(self.COLS):
                if self.bricks[r][c]:
                    f.rect(self.BX0 + c * self.PITCH_X, self.BY0 + r * self.PITCH_Y, self.BW, self.BH, ROW_COLORS[r])
        f.rect(self.paddle, self.PY, self.PW, self.PH, CYAN)
        f.rect(self.bx, self.by, self.BS, self.BS, WHITE)
        if self.over:
            f.center_text(110, "GAME OVER", RED, 4)
            f.center_text(150, "PRESS SPACE", WHITE, 2)
        elif self.serve:
            f.center_text(160, "PRESS SPACE", GREY, 2)

    def bot(self):
        if self.over:
            return {"space"}
        keys = set()
        target = self.bx + self.BS / 2
        mid = self.paddle + self.PW / 2
        if target > mid + 5:
            keys.add("right")
        elif target < mid - 5:
            keys.add("left")
        if self.serve:
            keys.add("space")
        return keys


if __name__ == "__main__":
    run(Breakout, "Breakout")
