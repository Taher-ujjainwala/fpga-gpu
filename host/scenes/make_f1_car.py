#!/usr/bin/env python3
"""
Draws a stylized original F1 car (side view, dusk, city skyline, kerbs, speed streaks).
No input files needed.

  python3 make_f1_car.py        # writes f1_car.png (1920x1080) in the current folder
  xdg-open f1_car.png           # view it

Needs: pip install pillow
Tip: change RED_TOP / RED_BOT for another livery colour, or GROUND / wheel() positions for a different car.
"""
from PIL import Image, ImageDraw, ImageFilter, ImageChops
import math, random

S = 2                      # supersampling
FW, FH = 1920, 1080
W, H = FW * S, FH * S
random.seed(4)

def P(pts):
    return [(x * S, y * S) for x, y in pts]

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))

img = Image.new("RGBA", (W, H))
d = ImageDraw.Draw(img)

# ---------------- background: dusk sky, stands, track ----------------
HZ = 660
for y in range(H):
    t = y / (HZ * S)
    if y < HZ * S:
        col = lerp((12, 18, 48), (255, 140, 70), min(1, t ** 1.6))
    else:
        col = lerp((52, 54, 60), (26, 27, 31), min(1, (y - HZ * S) / (420 * S)))
    d.line((0, y, W, y), fill=col + (255,))

# distant grandstand silhouette with lights
for i in range(0, FW, 14):
    h = random.randint(28, 60)
    d.rectangle((i * S, (HZ - h) * S, (i + 12) * S, HZ * S), fill=(18, 20, 34, 255))
    if random.random() < 0.55:
        d.rectangle((i * S + 4, (HZ - h + 6) * S, i * S + 10, (HZ - h + 9) * S), fill=(255, 220, 140, 255))
d.rectangle((0, (HZ - 6) * S, W, HZ * S + 6 * S), fill=(30, 32, 40, 255))

# kerb stripes along the near edge of the track and a pit wall line
for i in range(-2, 40):
    x0 = i * 60
    col = (210, 20, 30, 255) if i % 2 == 0 else (240, 240, 240, 255)
    d.polygon(P([(x0, 868), (x0 + 60, 868), (x0 + 74, 900), (x0 + 14, 900)]), fill=col)
d.rectangle((0, 900 * S, W, 918 * S), fill=(18, 18, 22, 255))

# asphalt texture (only on the track)
tex = Image.effect_noise((W // 2, H // 2), 22).resize((W, H)).convert("L")
mask_ground = Image.new("L", (W, H), 0)
ImageDraw.Draw(mask_ground).rectangle((0, HZ * S, W, 868 * S), fill=255)
tex_a = mask_ground.point(lambda p: 30 if p else 0)
img = Image.alpha_composite(img, Image.merge("RGBA", (tex, tex, tex, tex_a)))
d = ImageDraw.Draw(img)

# speed streaks behind the car
streaks = Image.new("RGBA", (W, H), (0, 0, 0, 0))
sd = ImageDraw.Draw(streaks)
for _ in range(70):
    y = random.randint(300, 860)
    x1 = random.randint(380, 900)
    ln = random.randint(300, 1100)
    a = random.randint(25, 90)
    col = random.choice([(255, 255, 255), (255, 190, 120), (170, 200, 255)])
    sd.line((max(0, x1 - ln) * S, y * S, x1 * S, y * S), fill=col + (a,), width=random.randint(1, 4) * S)
streaks = streaks.filter(ImageFilter.GaussianBlur(2 * S))
img = Image.alpha_composite(img, streaks)
d = ImageDraw.Draw(img)

# ---------------- car ----------------
GROUND = 856
RED_TOP, RED_BOT = (235, 36, 44), (120, 10, 22)

# shadow
sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(sh).ellipse(P([(380, GROUND - 14), (1560, GROUND + 40)]), fill=(0, 0, 0, 190))
img = Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(14 * S)))
d = ImageDraw.Draw(img)

def shaded(poly, top, bot, outline=(14, 14, 18), width=3):
    """Polygon filled with a vertical gradient + outline."""
    pts = P(poly)
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    for y in range(y0, y1 + 1):
        gd.line((0, y, W, y), fill=lerp(top, bot, (y - y0) / max(1, y1 - y0)) + (255,))
    layer = Image.composite(g, Image.new("RGBA", (W, H), (0, 0, 0, 0)), m)
    out = Image.alpha_composite(img, layer)
    if outline:
        ImageDraw.Draw(out).line(pts + [pts[0]], fill=outline + (255,), width=width * S)
    return out

# rear wing (behind the body)
img = shaded([(392, 600), (455, 600), (462, 770), (410, 770)], (30, 30, 36), (10, 10, 14))        # end plate
img = shaded([(398, 610), (560, 598), (566, 624), (402, 640)], (60, 60, 70), (20, 20, 26))        # top flap
img = shaded([(404, 648), (548, 640), (552, 664), (408, 676)], RED_TOP, RED_BOT)                 # main plane
img = shaded([(520, 640), (548, 640), (552, 724), (530, 724)], (40, 40, 48), (14, 14, 18))      # pylon

# rear wheel behind body is drawn after; first the main body
body = [(470, 782), (462, 736), (492, 706), (580, 676), (676, 654), (722, 646), (742, 650),
        (752, 676), (806, 694), (878, 700), (940, 694), (1010, 706), (1120, 730), (1240, 752),
        (1372, 770), (1380, 790), (1250, 800), (1000, 806), (740, 806), (560, 806)]
img = shaded(body, RED_TOP, RED_BOT, width=4)
d = ImageDraw.Draw(img)

# floor / skirt
img = shaded([(520, 806), (1250, 806), (1262, 818), (510, 822)], (40, 40, 46), (8, 8, 10), width=2)

# sidepod (darker) + intake + vent lines
img = shaded([(760, 724), (1010, 726), (1040, 800), (770, 806)], (170, 22, 34), (80, 8, 16), width=3)
d = ImageDraw.Draw(img)
d.polygon(P([(1006, 726), (1050, 738), (1056, 796), (1034, 800)]), fill=(10, 10, 14, 255))
for i in range(6):
    x = 800 + i * 20
    d.line(P([(x, 748), (x + 6, 776)]), fill=(20, 4, 10, 255), width=3 * S)

# white livery stripe along the engine cover and nose
d.line(P([(500, 704), (588, 676), (676, 656), (724, 650)]), fill=(250, 250, 250, 255), width=7 * S)
d.line(P([(1020, 714), (1130, 738), (1250, 760), (1362, 774)]), fill=(250, 250, 250, 255), width=7 * S)

# airbox intake
img = shaded([(700, 650), (746, 648), (752, 676), (716, 678)], (12, 12, 16), (30, 30, 36), width=2)
d = ImageDraw.Draw(img)

# cockpit opening, driver helmet, halo
d.polygon(P([(790, 700), (880, 706), (936, 700), (930, 716), (806, 716)]), fill=(8, 8, 12, 255))
d.ellipse(P([(820, 656), (868, 704)]), fill=(255, 205, 40, 255), outline=(20, 20, 20, 255), width=2 * S)
d.pieslice(P([(836, 668), (874, 704)]), 300, 80, fill=(20, 24, 34, 255))                      # visor
d.arc(P([(780, 636), (936, 744)]), 200, 340, fill=(30, 30, 36, 255), width=9 * S)               # halo hoop
d.line(P([(930, 690), (902, 650), (850, 648)]), fill=(30, 30, 36, 255), width=8 * S)           # halo strut
d.line(P([(1006, 706), (930, 690)]), fill=(30, 30, 36, 255), width=7 * S)

# nose cone highlight
hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ImageDraw.Draw(hl).line(P([(1040, 716), (1180, 744), (1340, 764)]), fill=(255, 255, 255, 120), width=6 * S)
img = Image.alpha_composite(img, hl.filter(ImageFilter.GaussianBlur(3 * S)))
d = ImageDraw.Draw(img)

# front wing
img = shaded([(1290, 812), (1490, 824), (1492, 838), (1286, 828)], (50, 50, 58), (10, 10, 14), width=3)
img = shaded([(1300, 796), (1486, 804), (1488, 816), (1296, 810)], RED_TOP, RED_BOT, width=3)
img = shaded([(1470, 780), (1496, 782), (1498, 842), (1472, 840)], (36, 36, 42), (8, 8, 10), width=3)
d = ImageDraw.Draw(img)

# suspension arms
for (x0, y0, x1, y1) in [(1250, 752, 1230, 780), (1262, 764, 1236, 790), (640, 740, 600, 770), (660, 750, 616, 780)]:
    d.line(P([(x0, y0), (x1, y1)]), fill=(20, 20, 24, 255), width=5 * S)

# ---------------- wheels ----------------
def wheel(cx, cy, r):
    global img, d
    cxs, cys, rs = cx * S, cy * S, r * S
    # tyre
    d.ellipse((cxs - rs, cys - rs, cxs + rs, cys + rs), fill=(14, 14, 16, 255), outline=(0, 0, 0, 255), width=3 * S)
    # red compound sidewall ring
    d.ellipse((cxs - rs * 0.86, cys - rs * 0.86, cxs + rs * 0.86, cys + rs * 0.86), outline=(235, 30, 36, 255), width=5 * S)
    # tyre tread highlight
    d.arc((cxs - rs * 0.96, cys - rs * 0.96, cxs + rs * 0.96, cys + rs * 0.96), 200, 250, fill=(70, 70, 78, 255), width=4 * S)
    # rim
    rr = rs * 0.62
    d.ellipse((cxs - rr, cys - rr, cxs + rr, cys + rr), fill=(168, 172, 182, 255), outline=(40, 40, 46, 255), width=3 * S)
    d.ellipse((cxs - rr * 0.82, cys - rr * 0.82, cxs + rr * 0.82, cys + rr * 0.82), fill=(88, 92, 102, 255))
    # spokes
    for k in range(5):
        a = math.radians(k * 72 + 18)
        d.line((cxs, cys, cxs + rr * 0.9 * math.cos(a), cys + rr * 0.9 * math.sin(a)), fill=(215, 218, 228, 255), width=6 * S)
    # hub
    hb = rs * 0.16
    d.ellipse((cxs - hb, cys - hb, cxs + hb, cys + hb), fill=(240, 200, 40, 255), outline=(30, 30, 30, 255), width=2 * S)

wheel(604, GROUND - 98, 98)      # rear
wheel(1252, GROUND - 90, 90)     # front

# exhaust glow / rear light
glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
gd = ImageDraw.Draw(glow)
gd.ellipse(P([(432, 740), (468, 764)]), fill=(255, 90, 30, 200))
img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(10 * S)))
d = ImageDraw.Draw(img)
d.rectangle(P([(452, 690), (466, 716)]), fill=(255, 30, 30, 255))

# vignette
vig = Image.new("L", (W, H), 0)
ImageDraw.Draw(vig).ellipse((-W * 0.15, -H * 0.25, W * 1.15, H * 1.25), fill=255)
vig = vig.filter(ImageFilter.GaussianBlur(220 * S))
dark = Image.new("RGBA", (W, H), (0, 0, 0, 120))
img = Image.composite(img, Image.alpha_composite(img, dark), vig)

# crop the empty sky at the supersampled size so the car fills more of the frame, then shrink (stays sharp)
img = img.crop((320, 360, 3520, 2160))
out = img.convert("RGB").resize((FW, FH), Image.LANCZOS)
out.save("f1_car.png")
print("saved", out.size)
