#!/usr/bin/env python3
"""
System monitor app for the FPGA GPU: CPU history graph, per-core bars, memory bar and a clock.
Linux (reads /proc). Updates twice a second, so it needs almost no UART bandwidth.

  python3 app_sysmon.py /dev/ttyUSB1
  python3 app_sysmon.py --sim 12          # no board, saves a PNG
"""
import random
import time

from gpu_game import *


def read_cpu():
    try:
        out = []
        with open("/proc/stat") as fh:
            for line in fh:
                if line.startswith("cpu"):
                    p = line.split()
                    v = list(map(int, p[1:9]))
                    out.append((v[3] + v[4], sum(v)))        # idle+iowait, total
        return out
    except OSError:
        return None


def read_mem():
    try:
        d = {}
        with open("/proc/meminfo") as fh:
            for line in fh:
                k, v = line.split(":")
                d[k] = int(v.split()[0])
        return d["MemTotal"] / 1048576, (d["MemTotal"] - d["MemAvailable"]) / 1048576
    except (OSError, KeyError):
        return 16.0, 6.0 + random.random()


def level_color(p):
    return GREEN if p < 50 else YELLOW if p < 80 else RED


class SysMon:
    NEEDS_INPUT = False
    HIST = 60

    def __init__(self):
        self.prev = read_cpu()
        self.cpu = 0.0
        self.cores = []
        self.hist = [0.0] * self.HIST
        self.mem_total, self.mem_used = read_mem()
        self.t = 1.0

    def update(self, dt, keys):
        self.t += dt
        if self.t < 0.45:
            return
        self.t = 0.0
        cur = read_cpu()
        if cur and self.prev and len(cur) == len(self.prev):
            use = []
            for (i0, t0), (i1, t1) in zip(self.prev, cur):
                use.append(100.0 * (1 - (i1 - i0) / max(1, t1 - t0)))
            self.cpu, self.cores = use[0], use[1:9]
            self.prev = cur
        else:
            self.cpu = max(0, min(100, self.cpu + random.uniform(-15, 15)))
            self.cores = [max(0, min(100, self.cpu + random.uniform(-25, 25))) for _ in range(8)]
        self.hist = self.hist[1:] + [self.cpu]
        self.mem_total, self.mem_used = read_mem()

    def draw(self, f):
        f.clear(rgb(0, 0, 1))
        f.text(10, 6, "SYSTEM MONITOR", CYAN, 2)
        f.text(W - 10 - f.text_width(time.strftime("%H:%M:%S"), 2), 6, time.strftime("%H:%M:%S"), WHITE, 2)
        # CPU
        f.text(10, 26, "CPU", WHITE, 2)
        f.text(60, 24, f"{self.cpu:.0f}%", level_color(self.cpu), 3)
        f.rect(8, 48, 244, 84, GREY)
        f.rect(10, 50, 240, 80, rgb(0, 0, 1))
        for i, v in enumerate(self.hist):
            h = int(v * 0.8)
            if h > 0:
                f.rect(10 + i * 4, 130 - h, 4, h, level_color(v))
        # per-core bars
        for i, v in enumerate(self.cores[:8]):
            h = int(v * 0.8)
            f.rect(258 + i * 7, 50, 6, 80, DARK)
            if h > 0:
                f.rect(258 + i * 7, 130 - h, 6, h, level_color(v))
        f.text(258, 136, "CORES", GREY, 1)
        # memory
        pct = 100 * self.mem_used / max(self.mem_total, 0.01)
        f.text(10, 152, "MEM", WHITE, 2)
        f.text(60, 150, f"{pct:.0f}%", level_color(pct), 3)
        f.text(W - 10 - f.text_width(f"{self.mem_used:.1f}/{self.mem_total:.1f} GB", 2), 152,
               f"{self.mem_used:.1f}/{self.mem_total:.1f} GB", GREY, 2)
        f.rect(8, 176, W - 16, 22, GREY)
        f.rect(10, 178, W - 20, 18, rgb(0, 0, 1))
        f.rect(10, 178, int((W - 20) * pct / 100), 18, level_color(pct))
        f.text(10, 214, "FPGA GPU  320X240  60 HZ", rgb(3, 3, 2), 2)

    def bot(self):
        return set()


if __name__ == "__main__":
    run(SysMon, "System monitor", default_fps=2)
