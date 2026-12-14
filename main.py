#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted robot's first sourdough.

Deterministic procedural PNG renderer, Python standard library only.
Anti-aliased signed-distance shapes composited onto a 1024x1024 canvas.
Writes only to (MAKEFUN_OUTPUT_DIR or OUTPUT_DIR or /output)/entry.png.
"""
import math
import os
import struct
import zlib

W = H = 1024
px = bytearray(W * H * 3)


def clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v


def lerp(c1, c2, t):
    return (c1[0] + (c2[0] - c1[0]) * t,
            c1[1] + (c2[1] - c1[1]) * t,
            c1[2] + (c2[2] - c1[2]) * t)


def shade(c, f):
    return (c[0] * f, c[1] * f, c[2] * f)


def blend(x, y, col, a):
    if a <= 0.0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    if a > 1.0:
        a = 1.0
    i = (y * W + x) * 3
    ia = 1.0 - a
    px[i] = max(0, min(255, int(px[i] * ia + col[0] * a)))
    px[i + 1] = max(0, min(255, int(px[i + 1] * ia + col[1] * a)))
    px[i + 2] = max(0, min(255, int(px[i + 2] * ia + col[2] * a)))


def paint(x0, y0, x1, y1, sdf, col, alpha=1.0):
    """Fill pixels whose signed distance sdf(x,y) < 0, AA edge ~1px.
    col is an RGB tuple or a function (x, y) -> RGB."""
    fn = col if callable(col) else None
    for y in range(max(0, int(y0)), min(H, int(y1) + 1)):
        for x in range(max(0, int(x0)), min(W, int(x1) + 1)):
            d = sdf(x + 0.5, y + 0.5)
            if d < 0.75:
                blend(x, y, fn(x, y) if fn else col,
                      alpha * clamp(0.5 - d))


def ellipse(cx, cy, rx, ry, col, alpha=1.0, rot=0.0):
    ca, sa = math.cos(rot), math.sin(rot)
    ex = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 2
    ey = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 2
    m = min(rx, ry)

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        u = (dx * ca + dy * sa) / rx
        v = (-dx * sa + dy * ca) / ry
        return (math.sqrt(u * u + v * v) - 1.0) * m
    paint(cx - ex, cy - ey, cx + ex, cy + ey, sdf, col, alpha)


def rrect(cx, cy, w, h, r, col, alpha=1.0, rot=0.0):
    ca, sa = math.cos(rot), math.sin(rot)
    hw, hh = w / 2.0, h / 2.0
    ex = abs(hw * ca) + abs(hh * sa) + 2
    ey = abs(hw * sa) + abs(hh * ca) + 2

    def sdf(x, y):
        dx, dy = x - cx, y - cy
        u = abs(dx * ca + dy * sa) - (hw - r)
        v = abs(-dx * sa + dy * ca) - (hh - r)
        ax, ay = max(u, 0.0), max(v, 0.0)
        return math.sqrt(ax * ax + ay * ay) + min(max(u, v), 0.0) - r
    paint(cx - ex, cy - ey, cx + ex, cy + ey, sdf, col, alpha)


def capsule(x1, y1, x2, y2, r, col, alpha=1.0):
    dx, dy = x2 - x1, y2 - y1
    ln2 = dx * dx + dy * dy or 1.0

    def sdf(x, y):
        t = clamp(((x - x1) * dx + (y - y1) * dy) / ln2)
        ex, ey = x - (x1 + dx * t), y - (y1 + dy * t)
        return math.sqrt(ex * ex + ey * ey) - r
    paint(min(x1, x2) - r - 2, min(y1, y2) - r - 2,
          max(x1, x2) + r + 2, max(y1, y2) + r + 2, sdf, col, alpha)


def poly(pts, col, alpha=1.0):
    n = len(pts)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]

    def sdf(x, y):
        inside = False
        dmin = 1e18
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                inside = not inside
            dx, dy = bx - ax, by - ay
            t = clamp(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy or 1.0))
            ex, ey = x - (ax + dx * t), y - (ay + dy * t)
            dmin = min(dmin, ex * ex + ey * ey)
        d = math.sqrt(dmin)
        return -d if inside else d
    paint(min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2, sdf, col, alpha)


def arc(cx, cy, r, a0, a1, width, col, alpha=1.0):
    """Stroked circular arc, angles in radians (y down)."""
    def sdf(x, y):
        dx, dy = x - cx, y - cy
        ang = math.atan2(dy, dx)
        while ang < a0:
            ang += 2 * math.pi
        if ang > a1:  # clamp to nearest end cap
            ex = cx + r * math.cos(a0 if ang - a1 > 2 * math.pi - (ang - a0) else a1)
            ey = cy + r * math.sin(a0 if ang - a1 > 2 * math.pi - (ang - a0) else a1)
            return math.hypot(x - ex, y - ey) - width / 2.0
        return abs(math.hypot(dx, dy) - r) - width / 2.0
    paint(cx - r - width, cy - r - width, cx + r + width, cy + r + width,
          sdf, col, alpha)


def bezier(p0, p1, p2, p3, width, col, alpha=1.0, taper=False):
    pts = []
    for i in range(41):
        t = i / 40.0
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    for i in range(len(pts) - 1):
        w = width * (1.0 - 0.55 * i / len(pts)) if taper else width
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                w / 2.0, col, alpha)


def star(cx, cy, r, col, alpha=1.0):
    pts = []
    for i in range(8):
        ang = i * math.pi / 4 - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    poly(pts, col, alpha)


def vgrad(y0, y1, c_top, c_bot):
    def fn(x, y):
        return lerp(c_top, c_bot, clamp((y - y0) / (y1 - y0)))
    return fn


# ---------------------------------------------------------------- palette
INK = (74, 44, 32)          # warm brown outline
WALL_T, WALL_B = (255, 230, 188), (240, 172, 120)
CREAM = (255, 243, 222)
MINT = (168, 216, 196)
MINT_D = (110, 176, 154)
CORAL = (238, 106, 84)
CORAL_D = (205, 76, 60)
TEAL = (38, 74, 84)
TEAL_D = (22, 46, 58)
AMBER = (255, 196, 64)
PINK = (255, 140, 140)
WOOD = (196, 138, 86)
WOOD_D = (150, 96, 56)
CRUST_T, CRUST_B = (232, 164, 84), (176, 104, 44)
CRUMB = (252, 226, 170)
FLOUR = (255, 252, 246)


def background():
    # vertical wall gradient + smooth radial glow behind the hero +
    # gentle corner vignette, all in one per-pixel pass (no banding)
    for y in range(H):
        base = lerp(WALL_T, WALL_B, y / H)
        dy = y - 470
        row = bytearray(W * 3)
        for x in range(W):
            dx = x - 512
            d = math.sqrt(dx * dx + dy * dy)
            g = max(0.0, 1.0 - d / 580.0)
            c = lerp(base, (255, 243, 212), g * g * 0.42)
            v = 1.0 - 0.16 * max(0.0, (d - 430.0) / 430.0) ** 2
            i = x * 3
            row[i] = int(c[0] * v)
            row[i + 1] = int(c[1] * v)
            row[i + 2] = int(c[2] * v)
        px[y * W * 3:(y + 1) * W * 3] = row
    # wallpaper dots, faint
    for gy in range(60, 820, 92):
        for gx in range(46 + (46 if (gy // 92) % 2 else 0), 1024, 92):
            ellipse(gx, gy, 5, 5, (255, 255, 255), 0.16)


def window():
    # arched window, upper left, morning light
    rrect(178, 238, 216, 330, 100, INK)
    rrect(178, 238, 196, 310, 90, vgrad(90, 390, (255, 246, 205), (255, 214, 150)))
    ellipse(138, 168, 58, 58, (255, 220, 130), 0.35)
    ellipse(138, 168, 42, 42, (255, 205, 92))            # sun
    # hills, clipped to the window by drawing bounded polygons
    poly([(86, 392), (86, 356), (112, 336), (148, 326), (184, 340),
          (208, 360), (208, 392)], (176, 205, 140))
    poly([(148, 392), (182, 352), (216, 340), (246, 352), (270, 366),
          (270, 392)], (146, 190, 122))
    capsule(178, 92, 178, 392, 7, WOOD_D)                # frame bars
    capsule(84, 238, 272, 238, 7, WOOD_D)
    # gingham curtain scallops tucked inside the arch
    for i in range(5):
        ellipse(104 + i * 38, 100, 21, 26, CORAL if i % 2 else (250, 160, 140))
    # light rays spilling in
    poly([(250, 150), (640, 420), (560, 500), (260, 300)], (255, 244, 200), 0.16)
    poly([(240, 320), (520, 640), (430, 690), (230, 420)], (255, 244, 200), 0.12)
    # sill + tiny plant
    rrect(178, 412, 248, 24, 10, WOOD)
    rrect(178, 412, 248, 24, 10, WOOD_D, 0.0)
    poly([(262, 412), (300, 412), (292, 372), (270, 372)], CORAL_D)
    for dx, dy in ((-16, -34), (0, -46), (16, -34), (-8, -52), (10, -54)):
        ellipse(281 + dx, 372 + dy, 13, 20, (96, 168, 104), 1.0, dx * 0.02)


def shelf_and_utensils():
    # shelf with jars, upper right
    rrect(848, 252, 272, 22, 9, WOOD_D)
    rrect(848, 246, 272, 14, 7, WOOD)
    jars = [(766, 58, 92, (250, 238, 214), CORAL),
            (840, 46, 74, (244, 214, 160), MINT_D),
            (906, 52, 84, (252, 244, 226), (232, 170, 70))]
    for cx, w, h, body, lid in jars:
        rrect(cx, 240 - h / 2, w, h, 14, shade(body, 0.82))
        rrect(cx, 240 - h / 2, w - 8, h - 6, 12, vgrad(240 - h, 240, shade(body, 1.04), body))
        rrect(cx, 240 - h - 8, w * 0.72, 18, 7, lid)
        ellipse(cx - w * 0.22, 240 - h * 0.62, 7, h * 0.26, (255, 255, 255), 0.5)
    # hanging rail with utensils
    capsule(742, 392, 972, 392, 6, WOOD_D)
    # ladle
    capsule(782, 392, 782, 478, 6, (140, 140, 148))
    ellipse(782, 502, 30, 34, (168, 172, 180))
    ellipse(782, 498, 21, 25, (196, 200, 208))
    # whisk
    capsule(856, 392, 856, 448, 7, WOOD_D)
    for s in (-1, 0, 1):
        bezier((856, 448), (856 + s * 30, 492), (856 + s * 30, 530),
               (856, 548), 5, (150, 154, 162))
    # spatula
    capsule(930, 392, 930, 472, 6, WOOD)
    rrect(930, 506, 46, 64, 16, CORAL)
    rrect(930, 506, 34, 52, 12, (246, 128, 106))
    # string lights across the top
    pts = [(x, 26 + 44 * math.sin(x / 1024 * math.pi)) for x in range(0, 1025, 32)]
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], 2.5, INK, 0.55)
    for i, x in enumerate(range(64, 1024, 96)):
        y = 26 + 44 * math.sin(x / 1024 * math.pi)
        capsule(x, y, x, y + 16, 2.5, INK, 0.6)
        glow = [(255, 205, 92), (255, 150, 130), (170, 225, 190)][i % 3]
        ellipse(x, y + 28, 17, 17, glow, 0.35)
        ellipse(x, y + 28, 10, 12, glow)


def counter():
    rrect(512, 868, 1100, 66, 18, vgrad(838, 900, (222, 166, 108), WOOD))
    capsule(0, 840, 1024, 840, 4, (240, 192, 132))
    for x in range(70, 1024, 150):                       # plank seams
        capsule(x, 848, x - 26, 898, 3, WOOD_D, 0.5)
    # cabinet front
    poly([(0, 898), (1024, 898), (1024, 1024), (0, 1024)],
         vgrad(898, 1024, (172, 116, 72), (138, 88, 52)))
    for cx in (170, 512, 854):
        rrect(cx, 962, 280, 96, 14, (122, 76, 44))
        rrect(cx, 962, 262, 80, 12, vgrad(922, 1002, (186, 130, 84), (158, 106, 64)))
        ellipse(cx, 962, 11, 11, (232, 184, 96))
    # flour spill + tiny footprints on the counter
    ellipse(512, 862, 250, 26, FLOUR, 0.55)
    ellipse(330, 872, 90, 15, FLOUR, 0.5)
    ellipse(700, 874, 105, 16, FLOUR, 0.5)


def props():
    # flour sack, left
    ellipse(158, 866, 96, 20, (120, 70, 40), 0.35)
    poly([(96, 862), (104, 742), (128, 712), (192, 712), (216, 742), (222, 862)],
         vgrad(712, 862, (250, 238, 216), (228, 206, 172)))
    poly([(104, 742), (216, 742), (210, 780), (110, 780)], (238, 220, 188))
    ellipse(160, 716, 52, 20, FLOUR)                     # flour heaped on top
    ellipse(160, 706, 34, 15, FLOUR)
    rrect(160, 812, 84, 56, 8, CORAL, 0.92)              # label
    rrect(160, 812, 72, 44, 6, CREAM)
    for i, dx in enumerate((-24, -8, 8, 24)):            # wheat marks
        capsule(160 + dx, 828, 160 + dx, 798, 3, (216, 160, 70))
        ellipse(160 + dx, 796, 6, 10, (232, 180, 84))
    # rolling pin resting on the counter, front left
    capsule(252, 856, 398, 840, 18, INK)
    capsule(252, 854, 398, 838, 16, (236, 202, 154))
    capsule(252, 848, 398, 832, 7, (250, 226, 186))
    capsule(218, 860, 254, 855, 10, CORAL_D)
    capsule(396, 839, 430, 834, 10, CORAL_D)
    ellipse(325, 834, 72, 10, FLOUR, 0.55)
    # mixing bowl with eggs, right
    ellipse(862, 868, 104, 20, (120, 70, 40), 0.35)
    poly([(770, 792), (954, 792), (922, 858), (802, 858)],
         vgrad(792, 858, (120, 196, 188), (78, 156, 150)))
    ellipse(862, 792, 94, 20, (150, 220, 210))
    ellipse(862, 790, 82, 15, (250, 240, 218))           # batter
    ellipse(830, 782, 17, 13, (255, 196, 80))            # yolk
    capsule(906, 786, 958, 724, 8, WOOD)                 # spoon
    ellipse(964, 716, 15, 21, WOOD, 1.0, 0.6)
    for cx in (742, 972):                                # eggs beside bowl
        ellipse(cx, 852, 22, 28, (252, 244, 230))
        ellipse(cx - 7, 842, 7, 10, (255, 255, 255), 0.8)


def loaf_and_board():
    # steam curls
    for sx, ph in ((330, 0), (512, 2), (690, 4)):
        bezier((sx, 108), (sx - 26, 74), (sx + 26, 48), (sx - 6, 16),
               13, (255, 255, 255), 0.5, taper=True)
    # board (tilted, downhill to the right), drawn before the loaf so
    # the loaf rests on it; its front edge stays visible below the crust
    rrect(512, 342, 664, 42, 20, INK, 1.0, 0.045)
    rrect(512, 340, 656, 36, 17, vgrad(322, 360, (228, 178, 116), WOOD), 1.0, 0.045)
    for dy in (-8, 5):
        capsule(210, 340 + dy - 13, 814, 340 + dy + 14, 2.5, WOOD_D, 0.45)
    ellipse(856, 358, 17, 17, WOOD_D)                    # handle hole end
    ellipse(856, 358, 9, 9, (240, 180, 128))
    # loaf silhouette: union of domes, right side sagging
    domes = [(500, 214, 292, 118, 0.06), (378, 182, 158, 108, -0.10),
              (648, 228, 168, 100, 0.22), (300, 238, 96, 76, 0.1)]
    for cx, cy, rx, ry, rot in domes:
        ellipse(cx, cy + 4, rx + 7, ry + 7, INK, 1.0, rot)
    for cx, cy, rx, ry, rot in domes:
        ellipse(cx, cy, rx, ry,
                vgrad(cy - ry, cy + ry, CRUST_T, CRUST_B), 1.0, rot)
    # toasted patches + flour dusting on top
    ellipse(372, 142, 92, 40, (196, 122, 54), 0.55, -0.15)
    ellipse(640, 186, 84, 36, (196, 122, 54), 0.5, 0.25)
    ellipse(470, 124, 130, 34, FLOUR, 0.75, -0.06)
    ellipse(610, 154, 80, 24, FLOUR, 0.6, 0.18)
    ellipse(330, 172, 62, 22, FLOUR, 0.55, -0.2)
    # scored slashes: dark groove + pale crumb lip
    slashes = [((300, 190), (372, 152), (452, 158)),
               ((452, 144), (530, 114), (612, 128)),
               ((600, 172), (668, 148), (734, 172))]
    for (x0, y0), (x1, y1), (x2, y2) in slashes:
        bezier((x0, y0 + 7), (x1, y1 + 7), (x2, y2 + 7), (x2, y2 + 7),
               17, (150, 84, 36), 0.85)
        bezier((x0, y0), (x1, y1), (x2, y2), (x2, y2), 15, CRUMB)
        bezier((x0 + 8, y0 - 3), (x1, y1 - 5), (x2 - 8, y2 - 3),
               (x2 - 8, y2 - 3), 6, (255, 240, 205))
    # sagging droop sliding off the right edge, in front of the board
    ellipse(768, 318, 70, 92, INK, 1.0, 0.18)
    ellipse(768, 314, 63, 85, vgrad(234, 400, (226, 152, 76), (172, 100, 42)),
            1.0, 0.18)
    ellipse(746, 278, 32, 46, (240, 178, 102), 0.8, 0.18)
    ellipse(784, 384, 20, 26, (188, 116, 52), 0.9, 0.1)  # drip tip
    # little flag of triumph
    capsule(404, 128, 404, 44, 4, WOOD_D)
    poly([(404, 42), (556, 52), (556, 96), (404, 90)], CORAL)
    poly([(404, 42), (556, 52), (556, 62), (404, 54)], (246, 128, 106))
    text(416, 54, "TA-DA!", 3.6, (255, 250, 238))
    # sparkles + flour puffs around the loaf
    for cx, cy, r in ((196, 150, 26), (838, 150, 30), (884, 262, 20),
                      (150, 286, 18), (700, 84, 20)):
        star(cx, cy, r, (255, 206, 92), 0.95)
        star(cx, cy, r * 0.45, (255, 240, 190))
    puff(214, 356, 1.0)
    puff(806, 392, 0.85)
    puff(512, 372, 0.6)


def puff(cx, cy, s):
    for dx, dy, r in ((0, 0, 34), (-34, 8, 24), (34, 8, 26), (-14, -16, 22),
                      (16, -14, 20)):
        ellipse(cx + dx * s, cy + dy * s, r * s, r * 0.82 * s, FLOUR, 0.85)


FONT = {
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
}


def text(x, y, s, scale, col):
    cx = x
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "1":
                    rrect(cx + gx * scale + scale / 2, y + gy * scale + scale / 2,
                          scale + 0.6, scale + 0.6, scale * 0.32, col)
        cx += 6 * scale


def robot():
    # soft shadow on the counter
    ellipse(512, 866, 215, 30, (120, 70, 40), 0.4)
    # legs + shoes
    capsule(452, 796, 446, 846, 26, MINT_D)
    capsule(572, 796, 578, 846, 26, MINT_D)
    ellipse(438, 856, 52, 24, INK)
    ellipse(586, 856, 52, 24, INK)
    ellipse(438, 850, 50, 23, CORAL_D)
    ellipse(586, 850, 50, 23, CORAL_D)
    ellipse(420, 842, 20, 9, (255, 170, 150), 0.8)
    ellipse(568, 842, 20, 9, (255, 170, 150), 0.8)
    # arms hoisting the board (drawn before body so shoulders tuck in)
    for sx, ex, ey, hx, hy in ((372, 272, 528, 302, 368),
                               (652, 758, 540, 722, 384)):
        capsule(sx, 648, ex, ey, 30, INK)
        capsule(ex, ey, hx, hy, 27, INK)
        capsule(sx, 648, ex, ey, 24, MINT)
        capsule(ex, ey, hx, hy, 21, MINT)
        ellipse(ex, ey, 30, 30, CORAL)                   # elbow joint
        ellipse(ex, ey, 15, 15, CORAL_D)
        ellipse(ex - 8, ey - 9, 7, 7, (255, 190, 170))
    # body: plump enamel egg
    ellipse(512, 716, 168, 150, INK)
    ellipse(512, 712, 160, 143, vgrad(575, 855, (255, 248, 230), (240, 222, 192)))
    ellipse(430, 640, 52, 84, (255, 255, 255), 0.55, 0.35)   # sheen
    # belly dial peeking above the apron
    ellipse(512, 628, 30, 30, TEAL)
    ellipse(512, 628, 23, 23, (255, 238, 200))
    capsule(512, 628, 526, 614, 5, CORAL_D)
    ellipse(512, 628, 6, 6, CORAL_D)
    # apron: bib + skirt, gingham trim, pocket, flour handprints
    poly([(444, 652), (580, 652), (622, 838), (402, 838)], INK)
    poly([(448, 656), (576, 656), (616, 834), (408, 834)],
         vgrad(656, 834, (255, 251, 242), (246, 232, 210)))
    capsule(448, 656, 576, 656, 9, CORAL)               # bib trim
    capsule(408, 834, 616, 834, 9, CORAL)               # hem trim
    capsule(446, 640, 428, 596, 8, CORAL)               # straps
    capsule(578, 640, 596, 596, 8, CORAL)
    for x in range(448, 584, 24):                        # gingham dots on trim
        ellipse(x, 656, 5, 5, (255, 255, 255), 0.85)
    rrect(512, 782, 104, 76, 14, CORAL)                  # pocket
    rrect(512, 778, 92, 64, 12, (246, 128, 106))
    # heart on the pocket
    ellipse(496, 772, 17, 17, (255, 244, 230))
    ellipse(528, 772, 17, 17, (255, 244, 230))
    poly([(481, 780), (543, 780), (512, 818)], (255, 244, 230))
    # flour smudges + handprint on the apron
    ellipse(466, 716, 34, 22, FLOUR, 0.9, 0.4)
    ellipse(566, 706, 26, 17, FLOUR, 0.85, -0.3)
    ellipse(540, 812, 30, 15, FLOUR, 0.8, 0.2)
    ellipse(478, 768, 13, 16, FLOUR, 0.95)
    for dx in (-14, -5, 4, 13):
        ellipse(478 + dx, 748 - abs(dx) * 0.3, 5, 10, FLOUR, 0.95)
    # neck
    rrect(512, 588, 84, 40, 16, MINT_D)
    # ear knobs + antenna with glowing bulb
    ellipse(336, 512, 34, 44, INK)
    ellipse(688, 512, 34, 44, INK)
    ellipse(338, 512, 28, 38, CORAL)
    ellipse(686, 512, 28, 38, CORAL)
    ellipse(338, 512, 14, 20, CORAL_D)
    ellipse(686, 512, 14, 20, CORAL_D)
    bezier((362, 432), (306, 404), (262, 398), (240, 402), 9, MINT_D)
    ellipse(236, 404, 27, 27, AMBER, 0.4)
    ellipse(236, 404, 17, 17, AMBER)
    ellipse(230, 398, 6, 6, (255, 246, 210))
    # head: big rounded enamel dome
    rrect(512, 498, 356, 248, 104, INK)
    rrect(512, 494, 344, 238, 98, vgrad(378, 612, (255, 250, 236), (243, 226, 196)))
    ellipse(404, 430, 66, 40, (255, 255, 255), 0.6, -0.5)   # sheen
    # chef-scarf knot on top corner
    ellipse(640, 396, 30, 22, CORAL, 1.0, 0.5)
    ellipse(612, 388, 24, 18, (246, 128, 106), 1.0, -0.4)
    ellipse(628, 404, 13, 13, CORAL_D)
    # face screen
    rrect(512, 502, 292, 182, 76, shade(TEAL_D, 0.8))
    rrect(512, 498, 282, 174, 72, vgrad(414, 586, (52, 96, 108), TEAL_D))
    ellipse(430, 452, 84, 34, (255, 255, 255), 0.14, -0.35)  # screen gloss
    # left eye: big, glowing, gazing up at the loaf
    ellipse(448, 488, 52, 52, AMBER, 0.35)
    ellipse(448, 488, 36, 40, AMBER)
    ellipse(448, 488, 36, 40, (255, 220, 120), 0.0)
    ellipse(458, 476, 17, 20, TEAL_D)                    # pupil up-right
    ellipse(464, 468, 7, 8, (255, 255, 255))
    ellipse(438, 502, 5, 5, (255, 246, 210), 0.9)
    # right eye: squinting shut with pride (happy arc)
    arc(580, 500, 30, math.pi * 1.08, math.pi * 1.92, 13, AMBER, 0.35)
    arc(580, 500, 30, math.pi * 1.08, math.pi * 1.92, 9, (255, 214, 110))
    # rosy cheek lights
    ellipse(404, 540, 30, 19, PINK, 0.75)
    ellipse(622, 540, 30, 19, PINK, 0.75)
    ellipse(404, 540, 18, 11, (255, 176, 168), 0.8)
    ellipse(622, 540, 18, 11, (255, 176, 168), 0.8)
    # proud little open smile
    arc(512, 524, 32, math.pi * 0.10, math.pi * 0.90, 9, (255, 226, 160))
    ellipse(512, 552, 18, 13, (120, 52, 44))
    ellipse(512, 558, 12, 7, (244, 130, 130))
    # flour dusted all over the face and head
    ellipse(392, 408, 58, 30, FLOUR, 0.92, -0.35)        # big smudge, top-left
    ellipse(430, 392, 34, 18, FLOUR, 0.9, -0.2)
    ellipse(618, 442, 30, 17, FLOUR, 0.75, 0.4)          # on the screen corner
    ellipse(398, 566, 26, 14, FLOUR, 0.8, 0.3)
    speckles(512, 494, 165, 112, 26, 7)
    speckles(512, 740, 140, 105, 20, 11)
    # mitten hands gripping the board from below
    for hx, hy in ((302, 368), (722, 384)):
        ellipse(hx, hy, 37, 33, INK)
        ellipse(hx, hy - 3, 32, 28, MINT)
        for dx in (-18, 0, 18):
            capsule(hx + dx, hy - 26, hx + dx, hy - 6, 7, MINT_D, 0.65)
        ellipse(hx - 10, hy - 16, 12, 8, FLOUR, 0.9, -0.3)   # floury fingers


def speckles(cx, cy, rx, ry, n, seed):
    """Deterministic flour speckles inside an ellipse."""
    s = seed * 2654435761 % (2 ** 32)
    for _ in range(n):
        s = (s * 1664525 + 1013904223) % (2 ** 32)
        a = (s % 6283) / 1000.0
        s = (s * 1664525 + 1013904223) % (2 ** 32)
        rr = math.sqrt((s % 1000) / 1000.0)
        s = (s * 1664525 + 1013904223) % (2 ** 32)
        rad = 2.5 + (s % 55) / 10.0
        ellipse(cx + rx * rr * math.cos(a), cy + ry * rr * math.sin(a),
                rad, rad * 0.8, FLOUR, 0.75)


def falling_flour():
    s = 987654321
    for _ in range(90):
        s = (s * 1664525 + 1013904223) % (2 ** 32)
        x = 150 + s % 730
        s = (s * 1664525 + 1013904223) % (2 ** 32)
        y = 300 + s % 520
        s = (s * 1664525 + 1013904223) % (2 ** 32)
        r = 2.0 + (s % 40) / 10.0
        ellipse(x, y, r, r, FLOUR, 0.55)


def vignette():
    # corner shading is folded into background(); kept as a no-op hook
    pass


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    background()
    window()
    shelf_and_utensils()
    counter()
    props()
    robot()          # arms reach up behind the board
    loaf_and_board()  # board + loaf over the hands' wrists
    # re-grip: fingers wrap the board's front edge
    for hx, hy in ((302, 368), (722, 384)):
        for dx in (-18, 0, 18):
            capsule(hx + dx, hy - 24, hx + dx, hy - 4, 8, MINT)
            capsule(hx + dx, hy - 24, hx + dx, hy - 4, 8, MINT_D, 0.25)
    falling_flour()
    vignette()
    out = (os.environ.get("MAKEFUN_OUTPUT_DIR")
           or os.environ.get("OUTPUT_DIR") or "/output")
    os.makedirs(out, exist_ok=True)
    write_png(os.path.join(out, "entry.png"))


if __name__ == "__main__":
    main()
