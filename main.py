#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

A warm storybook gouache scene rendered with the Python standard library
only. The PNG encoder is written by hand (zlib + struct); every shape is
rasterised into an RGB framebuffer. Output is fully deterministic.
"""

import math
import os
import random
import struct
import zlib

W = H = 1024
FB = bytearray(W * H * 3)
RNG = random.Random(9180970)

# ---------------------------------------------------------------- palette
INK = (74, 42, 38)          # warm brown outline
CREAM = (250, 236, 205)
PAPER = (246, 226, 188)
WALL_HI = (252, 231, 193)
WALL_LO = (238, 196, 143)
WOOD = (146, 90, 52)
WOOD_D = (110, 64, 36)
WOOD_L = (186, 124, 74)
INDIGO = (43, 58, 110)
INDIGO_D = (30, 40, 84)
CORAL = (232, 106, 74)
CORAL_D = (198, 76, 52)
CORAL_L = (247, 148, 106)
PINK = (244, 150, 138)
RED = (190, 52, 44)
BRICK = (168, 74, 52)
GOLD = (238, 178, 62)
GOLD_L = (252, 214, 120)
BROTH = (246, 196, 96)
NOODLE = (252, 226, 150)
GREEN = (92, 158, 76)
GREEN_L = (140, 196, 96)
WHITE = (255, 250, 238)
STEEL = (150, 158, 168)
STEEL_D = (104, 112, 124)
NIGHT = (34, 44, 86)
MOON = (250, 238, 190)


def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    return tuple(clamp(v * f) for v in c)


# ------------------------------------------------------------ raster core
def _span(y, x0, x1, color, alpha):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    base = (y * W + x0) * 3
    if alpha >= 255:
        FB[base:base + (x1 - x0 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
    else:
        ia = 255 - alpha
        r, g, b = color
        for x in range(x0, x1 + 1):
            i = (y * W + x) * 3
            FB[i] = (r * alpha + FB[i] * ia) // 255
            FB[i + 1] = (g * alpha + FB[i + 1] * ia) // 255
            FB[i + 2] = (b * alpha + FB[i + 2] * ia) // 255


def rect(x0, y0, x1, y1, color, alpha=255):
    for y in range(int(y0), int(y1) + 1):
        _span(y, x0, x1, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255):
    if rx <= 0 or ry <= 0:
        return
    for y in range(int(cy - ry), int(cy + ry) + 1):
        t = (y - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1.0 - t * t)
        _span(y, cx - dx, cx + dx, color, alpha)


def circle(cx, cy, r, color, alpha=255):
    ellipse(cx, cy, r, r, color, alpha)


def ring(cx, cy, r, wdt, color, alpha=255, a0=0.0, a1=math.tau):
    steps = max(24, int(r * abs(a1 - a0)))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        circle(cx + r * math.cos(a), cy + r * math.sin(a), wdt / 2, color, alpha)


def poly(points, color, alpha=255):
    ys = [p[1] for p in points]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, xs[i], xs[i + 1], color, alpha)


def line(p1, p2, wdt, color, alpha=255):
    dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    steps = max(2, int(dist / max(2.0, wdt * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(p1[0] + (p2[0] - p1[0]) * t,
               p1[1] + (p2[1] - p1[1]) * t, wdt / 2, color, alpha)


def bez(p0, p1, p2, p3, t):
    u = 1 - t
    return (u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
            3 * u * t * t * p2[0] + t ** 3 * p3[0],
            u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
            3 * u * t * t * p2[1] + t ** 3 * p3[1])


def curve(p0, p1, p2, p3, w0, w1, color, alpha=255, outline=False):
    steps = 64
    pts = [bez(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]
    if outline:
        for i, (x, y) in enumerate(pts):
            t = i / steps
            circle(x, y, (w0 + (w1 - w0) * t) / 2 + 4, INK, alpha)
    for i, (x, y) in enumerate(pts):
        t = i / steps
        circle(x, y, (w0 + (w1 - w0) * t) / 2, color, alpha)
    return pts


def rrect(x0, y0, x1, y1, r, color, alpha=255):
    rect(x0 + r, y0, x1 - r, y1, color, alpha)
    rect(x0, y0 + r, x1, y1 - r, color, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(cx, cy, r, color, alpha)


def steam(cx, cy, scale, alpha=120):
    for k, off in enumerate((-26, 0, 26)):
        pts = []
        for i in range(25):
            t = i / 24
            x = cx + off * scale + math.sin(t * 5.2 + k * 1.7) * 13 * scale
            y = cy - t * 92 * scale
            pts.append((x, y))
        for i in range(len(pts) - 1):
            line(pts[i], pts[i + 1], (7 - 3 * i / len(pts)) * scale,
                 WHITE, int(alpha * (1 - i / len(pts) * 0.75)))


# ------------------------------------------------------------- background
def background():
    for y in range(H):
        rect(0, y, W - 1, y, mix(WALL_HI, WALL_LO, y / H))
    # uneven gouache washes on the wall
    for _ in range(260):
        x = RNG.uniform(-40, W + 40)
        y = RNG.uniform(0, 700)
        r = RNG.uniform(24, 110)
        col = RNG.choice([(255, 240, 205), (240, 204, 150),
                          (232, 180, 128), (250, 222, 176)])
        ellipse(x, y, r, r * RNG.uniform(0.35, 0.7), col, 26)
    # floor boards peeking at the bottom corners
    rect(0, 946, W - 1, H - 1, shade(WOOD, 0.82))
    for x in range(0, W, 128):
        line((x, 946), (x - 30, H), 4, WOOD_D, 160)


def noren():
    # indigo noren curtain across the top, behind the chef
    for i in range(5):
        x0 = 118 + i * 158
        x1 = x0 + 146
        drop = 196 + (26 if i % 2 else 0)
        rect(x0, 0, x1, drop, INDIGO)
        rect(x0, 0, x0 + 10, drop, INDIGO_D, 150)
        rect(x1 - 8, 0, x1, drop, mix(INDIGO, WHITE, 0.16), 120)
        ring((x0 + x1) / 2, 92, 36, 6, mix(INDIGO, WHITE, 0.42), 170)
        circle((x0 + x1) / 2, 92, 8, mix(INDIGO, WHITE, 0.42), 170)
        for dot_y in (36, 152):
            circle((x0 + x1) / 2, dot_y, 5, mix(INDIGO, WHITE, 0.35), 140)
        # wavy hem
        for x in range(x0, x1, 6):
            circle(x, drop + math.sin(x * 0.09 + i) * 5, 7, INDIGO)
    rect(96, 0, 928, 16, WOOD_D)


def window_night():
    x0, y0, x1, y1 = 796, 238, 986, 448
    rrect(x0 - 10, y0 - 10, x1 + 10, y1 + 10, 14, WOOD_D)
    rect(x0, y0, x1, y1, NIGHT)
    for _ in range(46):
        sx = RNG.uniform(x0 + 8, x1 - 8)
        sy = RNG.uniform(y0 + 8, y1 - 8)
        circle(sx, sy, RNG.uniform(1.2, 2.8), MOON, 220)
    circle(918, 300, 34, MOON)
    circle(902, 290, 30, NIGHT)  # crescent bite
    ellipse(856, 392, 52, 16, mix(NIGHT, WHITE, 0.22), 170)
    ellipse(940, 418, 60, 18, mix(NIGHT, WHITE, 0.18), 150)
    line(((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1), 9, WOOD_D)
    line((x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2), 9, WOOD_D)


def shelf_and_menu():
    # left shelf with bottles and stacked bowls
    rect(36, 300, 252, 314, WOOD)
    rect(36, 314, 252, 322, WOOD_D)
    bottle_cols = [(150, 70, 60), (70, 120, 90), (196, 140, 60),
                   (90, 90, 150), (170, 90, 110)]
    for i, col in enumerate(bottle_cols):
        bx = 62 + i * 42
        bh = 62 + (i * 17) % 34
        rrect(bx - 14, 300 - bh, bx + 14, 300, 8, col)
        rect(bx - 6, 300 - bh - 22, bx + 6, 300 - bh + 4, shade(col, 0.85))
        rect(bx - 6, 300 - bh - 27, bx + 6, 300 - bh - 20, GOLD)
        rect(bx - 10, 300 - bh + 22, bx + 10, 300 - 16, CREAM, 220)
        line((bx - 9, 300 - bh + 8), (bx - 9, 300 - 10), 5, WHITE, 90)
    rect(36, 430, 252, 444, WOOD)
    rect(36, 444, 252, 452, WOOD_D)
    for i in range(3):
        bx = 78 + i * 66
        for k in range(3):
            by = 428 - k * 17
            ellipse(bx, by, 30, 11, WHITE)
            ellipse(bx, by - 3, 30, 10, mix(INDIGO, WHITE, 0.25))
            ellipse(bx, by - 4, 22, 7, WHITE)
    # menu board with unreadable scribbles, right of the apron
    rrect(716, 498, 800, 618, 8, WOOD_D)
    rrect(726, 508, 790, 608, 6, (84, 62, 48))
    for row in range(5):
        y = 526 + row * 18
        x = 736
        while x < 760:
            seg = RNG.uniform(8, 18)
            line((x, y + RNG.uniform(-2, 2)), (x + seg, y + RNG.uniform(-2, 2)),
                 4, CREAM, 200)
            x += seg + 7
        circle(778, y, 4, GOLD_L, 220)
    # wall clock, upper left
    circle(84, 120, 46, WOOD_D)
    circle(84, 120, 39, CREAM)
    for k in range(12):
        a = k * math.tau / 12
        circle(84 + 31 * math.cos(a), 120 + 31 * math.sin(a), 3, INK)
    line((84, 120), (84 + 16, 120 - 18), 6, INK)
    line((84, 120), (84 - 6, 120 - 28), 5, RED)
    circle(84, 120, 5, INK)


def lantern(cx, cy, r, col):
    for k in range(6, 0, -1):
        ellipse(cx, cy, r * (1 + k * 0.55), r * (1 + k * 0.55),
                (255, 196, 110), 13)
    line((cx, cy - r - 66), (cx, cy - r + 4), 5, INK)
    ellipse(cx, cy, r, r * 0.86, col)
    ellipse(cx - r * 0.3, cy - r * 0.28, r * 0.42, r * 0.3,
            mix(col, WHITE, 0.45), 170)
    for t in (-0.62, -0.3, 0, 0.3, 0.62):
        ring(cx, cy, r * 0.86, 3, shade(col, 0.78), 160,
             math.pi * (0.5 + t * 0.0), math.pi * 1.5) if False else None
        # vertical ribs as soft arcs
        pts = []
        for i in range(21):
            a = -math.pi / 2 + math.pi * i / 20
            pts.append((cx + r * t * math.cos(a) * 1.55, cy + r * 0.86 * math.sin(a)))
        for i in range(len(pts) - 1):
            line(pts[i], pts[i + 1], 3, shade(col, 0.8), 130)
    rect(cx - 16, cy - r * 0.86 - 8, cx + 16, cy - r * 0.86 + 4, WOOD_D)
    rect(cx - 16, cy + r * 0.86 - 4, cx + 16, cy + r * 0.86 + 8, WOOD_D)
    line((cx, cy + r * 0.86 + 8), (cx, cy + r * 0.86 + 34), 4, RED)
    circle(cx, cy + r * 0.86 + 40, 7, GOLD)


# ------------------------------------------------------------------- props
def bowl(cx, cy, s=1.0, broth=BROTH, empty=False):
    """Ramen bowl seen slightly from above; cy is the rim centre."""
    # foot + body
    ellipse(cx, cy + 52 * s, 34 * s, 10 * s, INDIGO_D)
    poly([(cx - 88 * s, cy), (cx + 88 * s, cy),
          (cx + 46 * s, cy + 52 * s), (cx - 46 * s, cy + 52 * s)], WHITE)
    poly([(cx - 88 * s, cy), (cx + 88 * s, cy),
          (cx + 78 * s, cy + 20 * s), (cx - 78 * s, cy + 20 * s)], INDIGO)
    for k in range(-2, 3):
        circle(cx + k * 34 * s, cy + 10 * s, 6 * s, WHITE, 230)
    ellipse(cx, cy + 34 * s, 58 * s, 13 * s, mix(INDIGO, WHITE, 0.3), 90)
    # rim + broth
    ellipse(cx, cy, 90 * s, 30 * s, WHITE)
    ellipse(cx, cy, 80 * s, 24 * s, INDIGO if empty else broth)
    if empty:
        ellipse(cx, cy, 62 * s, 16 * s, mix(INDIGO, WHITE, 0.35))
        return
    ellipse(cx - 24 * s, cy - 6 * s, 40 * s, 12 * s,
            mix(broth, WHITE, 0.4), 150)
    # noodle swirls
    for k in range(7):
        a = k * 2.4
        nx = cx + math.cos(a) * 34 * s
        ny = cy + math.sin(a) * 9 * s
        ring(nx, ny, 13 * s, 5 * s, NOODLE, 255, 0, math.tau)
    # chashu slices
    for dx in (-46, -30):
        ellipse(cx + dx * s, cy + 4 * s, 19 * s, 10 * s, (196, 128, 92))
        ellipse(cx + dx * s, cy + 4 * s, 11 * s, 6 * s, (226, 172, 128))
    # halved egg
    ellipse(cx + 44 * s, cy - 2 * s, 17 * s, 12 * s, WHITE)
    circle(cx + 44 * s, cy - 2 * s, 8 * s, (244, 164, 52))
    circle(cx + 41 * s, cy - 5 * s, 3 * s, GOLD_L)
    # narutomaki
    circle(cx + 14 * s, cy + 9 * s, 12 * s, WHITE)
    ring(cx + 14 * s, cy + 9 * s, 7 * s, 4 * s, (240, 130, 150))
    circle(cx + 14 * s, cy + 9 * s, 2.6 * s, (240, 130, 150))
    # nori sheet standing at the back
    poly([(cx - 8 * s, cy - 8 * s), (cx + 30 * s, cy - 14 * s),
          (cx + 34 * s, cy - 52 * s), (cx - 2 * s, cy - 46 * s)],
         (38, 66, 52))
    poly([(cx - 2 * s, cy - 46 * s), (cx + 34 * s, cy - 52 * s),
          (cx + 30 * s, cy - 44 * s), (cx + 2 * s, cy - 39 * s)],
         (56, 92, 70))
    # scallion flecks
    for _ in range(16):
        a = RNG.uniform(0, math.tau)
        rr = RNG.uniform(0.15, 0.9)
        circle(cx + math.cos(a) * 66 * s * rr, cy + math.sin(a) * 17 * s * rr,
               3.2 * s, RNG.choice([GREEN, GREEN_L]))


def giant_pot(cx, cy):
    ellipse(cx, cy + 96, 104, 20, (0, 0, 0), 60)
    poly([(cx - 104, cy), (cx + 104, cy), (cx + 88, cy + 92),
          (cx - 88, cy + 92)], STEEL_D)
    poly([(cx - 104, cy), (cx - 40, cy), (cx - 34, cy + 92),
          (cx - 88, cy + 92)], mix(STEEL_D, WHITE, 0.28))
    ellipse(cx, cy, 106, 30, STEEL)
    ellipse(cx, cy, 94, 24, (236, 176, 92))
    ellipse(cx - 30, cy - 5, 44, 12, (250, 210, 130), 170)
    for k in range(9):  # bubbling broth
        a = RNG.uniform(0, math.tau)
        rr = RNG.uniform(0.1, 0.85)
        circle(cx + math.cos(a) * 80 * rr, cy + math.sin(a) * 18 * rr,
               RNG.uniform(4, 9), (252, 224, 156), 200)
    ring(cx - 112, cy + 34, 20, 9, STEEL_D, 255, math.pi * 0.4, math.pi * 1.6)
    ring(cx + 112, cy + 34, 20, 9, STEEL_D, 255, -math.pi * 0.6, math.pi * 0.6)
    steam(cx - 20, cy - 34, 1.25, 110)


def ticket(cx, cy, ang, s=1.0):
    ca, sa = math.cos(ang), math.sin(ang)
    def pt(dx, dy):
        return (cx + (dx * ca - dy * sa) * s, cy + (dx * sa + dy * ca) * s)
    poly([pt(-34, -48), pt(34, -48), pt(34, 48), pt(-34, 48)], CREAM)
    poly([pt(-34, -48), pt(34, -48), pt(34, -34), pt(-34, -34)], RED)
    for row in range(4):
        y = -18 + row * 17
        line(pt(-24, y), pt(RNG.uniform(2, 24), y), 5 * s, (120, 100, 84), 220)
    circle(*pt(20, 34), 8 * s, GOLD)


def teapot(cx, cy):
    ellipse(cx, cy + 8, 56, 46, BRICK)
    ellipse(cx - 18, cy - 12, 26, 18, mix(BRICK, WHITE, 0.3), 160)
    poly([(cx + 44, cy - 6), (cx + 92, cy - 34), (cx + 98, cy - 22),
          (cx + 52, cy + 14)], BRICK)                      # spout
    ring(cx - 52, cy + 2, 26, 11, shade(BRICK, 0.8), 255,
         math.pi * 0.45, math.pi * 1.55)                   # handle
    ellipse(cx, cy - 40, 30, 12, shade(BRICK, 0.85))
    circle(cx, cy - 52, 10, GOLD)
    ring(cx, cy + 10, 30, 5, CREAM, 190)
    # pouring stream
    curve((cx + 96, cy - 26), (cx + 118, cy + 30), (cx + 112, cy + 96),
          (cx + 104, cy + 150), 7, 4, (250, 224, 160), 220)


def strainer(cx, cy):
    # handle runs up-right into the gripping hand
    line((cx + 70, cy - 22), (cx + 18, cy - 6), 12, WOOD)
    ellipse(cx, cy, 62, 26, STEEL)
    ellipse(cx, cy - 3, 54, 20, STEEL_D)
    for k in range(6):  # mesh arcs
        ring(cx, cy - 2, 12 + k * 8, 3, STEEL, 200, 0, math.pi)
    # lifted noodles mounding out
    for k in range(8):
        a = k * 1.9
        ring(cx + math.cos(a) * 30, cy - 14 + math.sin(a) * 7,
             15, 6, NOODLE)
    for dx in (-38, -14, 12, 36):  # drips
        line((cx + dx, cy + 18), (cx + dx, cy + 44), 4, (250, 224, 160), 210)
        circle(cx + dx, cy + 52, 5, (250, 224, 160), 220)
    steam(cx, cy - 44, 0.8, 100)


def bell(cx, cy):
    ellipse(cx, cy + 34, 44, 12, (0, 0, 0), 55)
    ellipse(cx, cy + 30, 46, 14, shade(GOLD, 0.8))
    ellipse(cx, cy, 42, 34, GOLD)
    ellipse(cx - 14, cy - 14, 18, 12, GOLD_L, 220)
    circle(cx, cy - 38, 11, shade(GOLD, 0.85))
    circle(cx, cy - 38, 5, GOLD_L)
    for a in (-0.9, -0.45, 0.45, 0.9):  # ringing arcs
        ring(cx, cy - 6, 58, 5, GOLD, 200,
             -math.pi / 2 + a - 0.22, -math.pi / 2 + a + 0.22)


def towel(cx, cy):
    poly([(cx - 46, cy - 30), (cx + 30, cy - 48), (cx + 52, cy + 6),
          (cx + 18, cy + 58), (cx - 30, cy + 44), (cx - 54, cy - 2)], WHITE)
    poly([(cx - 46, cy - 30), (cx + 30, cy - 48), (cx + 38, cy - 26),
          (cx - 34, cy - 8)], mix(WHITE, INDIGO, 0.18))
    line((cx - 38, cy + 30), (cx + 26, cy + 44), 7, (120, 160, 210), 200)
    line((cx - 30, cy + 12), (cx + 36, cy + 24), 5, (120, 160, 210), 160)


def timer(cx, cy):
    circle(cx, cy, 30, RED)
    circle(cx, cy, 24, CREAM)
    for k in range(4):
        a = k * math.tau / 4 + 0.4
        circle(cx + 17 * math.cos(a), cy + 17 * math.sin(a), 3, INK)
    line((cx, cy), (cx + 12, cy - 12), 5, INK)
    circle(cx, cy, 4, INK)
    ellipse(cx - 22, cy - 30, 14, 9, GOLD)
    ellipse(cx + 22, cy - 30, 14, 9, GOLD)
    for a in (-2.4, -0.7):
        ring(cx, cy, 42, 4, RED, 190, a - 0.25, a + 0.25)


# ---------------------------------------------------------------- octopus
def arm(p0, p1, p2, p3, suckers=True, w0=58, w1=30):
    pts = curve(p0, p1, p2, p3, w0, w1, CORAL, 255, outline=True)
    # warm lantern-side shading + pale underside
    curve(p0, (p1[0], p1[1] - 12), (p2[0], p2[1] - 12), (p3[0], p3[1] - 6),
          w0 * 0.45, w1 * 0.4, CORAL_L, 110)
    if suckers:
        for i in range(8, 60, 7):
            x, y = pts[i]
            circle(x, y + 13 - i * 0.08, 6.5, PINK, 220)
            circle(x, y + 13 - i * 0.08, 3, CORAL_D, 200)
    # hand blob at the tip
    circle(p3[0], p3[1], 19, CORAL)
    ring(p3[0], p3[1], 19, 5, INK, 160, 0, math.tau)
    return pts


def octopus():
    cx, cy = 512, 392
    # body + apron behind the counter
    poly([(cx - 150, cy + 96), (cx + 150, cy + 96),
          (cx + 178, cy + 300), (cx - 178, cy + 300)], CORAL_D)
    poly([(cx - 104, cy + 130), (cx + 104, cy + 130),
          (cx + 128, cy + 300), (cx - 128, cy + 300)], CREAM)
    poly([(cx - 104, cy + 130), (cx + 104, cy + 130),
          (cx + 108, cy + 168), (cx - 108, cy + 168)],
         mix(CREAM, BRICK, 0.25))
    rrect(cx - 52, cy + 216, cx + 52, cy + 282, 10, mix(CREAM, WOOD, 0.18))
    line((cx - 104, cy + 130), (cx - 60, cy + 66), 13, CREAM)
    line((cx + 104, cy + 130), (cx + 60, cy + 66), 13, CREAM)
    # head
    ellipse(cx, cy, 178, 162, INK)
    ellipse(cx, cy - 4, 170, 154, CORAL)
    ellipse(cx - 62, cy - 66, 84, 62, CORAL_L, 150)          # lit side
    ellipse(cx + 96, cy + 40, 66, 96, CORAL_D, 120)          # shade side
    for _ in range(26):                                       # freckle spots
        a = RNG.uniform(0, math.tau)
        rr = RNG.uniform(0.55, 0.95)
        x = cx + math.cos(a) * 158 * rr
        y = cy - 4 + math.sin(a) * 142 * rr
        if y < cy - 58:
            continue
        circle(x, y, RNG.uniform(4, 9), CORAL_D, 130)
    # headband with flying tails
    curve((cx - 164, cy - 68), (cx - 220, cy - 88), (cx - 238, cy - 34),
          (cx - 264, cy - 40), 21, 11, WHITE, 255, outline=True)
    curve((cx + 164, cy - 68), (cx + 216, cy - 94), (cx + 232, cy - 38),
          (cx + 258, cy - 48), 21, 11, WHITE, 255, outline=True)
    for i in range(41):
        t = i / 40
        x = cx - 164 + 328 * t
        y = cy - 96 + 44 * (2 * t - 1) ** 2
        circle(x, y, 27, WHITE)
    for i in range(41):
        t = i / 40
        x = cx - 164 + 328 * t
        y = cy - 96 + 44 * (2 * t - 1) ** 2
        circle(x, y - 24, 5, INK, 120)
        circle(x, y + 24, 5, INK, 90)
    circle(cx, cy - 96, 25, RED)
    circle(cx - 7, cy - 104, 8, mix(RED, WHITE, 0.4), 200)
    # brows: slanted, focused
    line((cx - 108, cy - 30), (cx - 40, cy - 8), 15, INK)
    line((cx + 108, cy - 34), (cx + 42, cy - 10), 15, INK)
    # eyes glancing toward the teapot side
    for ex in (cx - 72, cx + 72):
        ellipse(ex, cy + 26, 34, 40, INK)
        ellipse(ex, cy + 24, 29, 35, WHITE)
        circle(ex + 11, cy + 30, 15, INK)
        circle(ex + 16, cy + 23, 5.5, WHITE)
        circle(ex + 5, cy + 38, 3, WHITE, 200)
    # tense wavy mouth
    pts = []
    for i in range(25):
        t = i / 24
        pts.append((cx - 34 + 68 * t, cy + 92 + math.sin(t * math.tau * 2.2) * 7))
    for i in range(len(pts) - 1):
        line(pts[i], pts[i + 1], 9, INK)
    ellipse(cx, cy + 66, 12, 8, CORAL_D, 160)                # nose bump
    # blush + sweat
    ellipse(cx - 122, cy + 66, 34, 20, PINK, 170)
    ellipse(cx + 122, cy + 66, 34, 20, PINK, 170)
    for sx, sy, s in ((cx - 196, cy - 6, 1.0), (cx + 188, cy + 22, 0.8),
                      (cx - 172, cy + 66, 0.7)):
        poly([(sx, sy - 20 * s), (sx + 13 * s, sy + 12 * s),
              (sx - 13 * s, sy + 12 * s)], (140, 196, 232))
        circle(sx, sy + 12 * s, 13 * s, (140, 196, 232))
        circle(sx - 4 * s, sy + 6 * s, 4 * s, WHITE, 220)


# ---------------------------------------------------------------- counter
def counter():
    # top surface
    poly([(28, 664), (996, 664), (1024, 716), (0, 716)], WOOD_L)
    for i in range(9):
        y = 674 + i * 5
        line((30, y), (994, y), 3, mix(WOOD_L, WOOD_D, 0.35), 130)
    rect(0, 712, W - 1, 726, WOOD_D)
    # front face with planks
    rect(0, 726, W - 1, 962, WOOD)
    for x in range(0, W, 86):
        line((x, 730), (x, 958), 5, WOOD_D, 170)
    for _ in range(60):
        x = RNG.uniform(0, W)
        y = RNG.uniform(736, 950)
        line((x, y), (x + RNG.uniform(30, 90), y + RNG.uniform(-3, 3)),
             3, mix(WOOD, WOOD_D, 0.5), 110)
    rect(0, 726, W - 1, 742, mix(WOOD, GOLD_L, 0.22), 160)
    # hanging indigo cloth strip on the front
    for i in range(6):
        x0 = 70 + i * 152
        rect(x0, 742, x0 + 128, 824, INDIGO)
        ring(x0 + 64, 782, 24, 6, mix(INDIGO, WHITE, 0.5), 200)
        for x in range(x0, x0 + 128, 6):
            circle(x, 824 + math.sin(x * 0.1) * 4, 6, INDIGO)


# -------------------------------------------------------------- customers
def cat_customer():
    cx, cy = 208, 918
    # slurped noodle strand from the left bowl to the cat
    curve((330, 648), (292, 724), (268, 800), (252, 872), 7, 5, NOODLE)
    curve((344, 652), (306, 730), (282, 806), (264, 876), 6, 4, NOODLE)
    # ears + head (back view)
    poly([(cx - 84, cy - 52), (cx - 96, cy - 138), (cx - 28, cy - 92)],
         (232, 148, 76))
    poly([(cx + 84, cy - 52), (cx + 96, cy - 138), (cx + 28, cy - 92)],
         (232, 148, 76))
    poly([(cx - 76, cy - 66), (cx - 84, cy - 118), (cx - 42, cy - 88)], PINK)
    poly([(cx + 76, cy - 66), (cx + 84, cy - 118), (cx + 42, cy - 88)], PINK)
    ellipse(cx, cy, 104, 96, INK)
    ellipse(cx, cy - 4, 97, 89, (240, 164, 88))
    for dx in (-52, -18, 18, 52):  # tabby stripes
        line((cx + dx, cy - 84), (cx + dx * 1.15, cy - 44), 11, (196, 110, 52))
    ellipse(cx - 40, cy - 40, 52, 40, mix((240, 164, 88), WHITE, 0.3), 130)
    # shoulders + raised paw with chopsticks
    ellipse(cx, cy + 118, 118, 66, (84, 110, 140))
    curve((cx + 84, cy + 66), (cx + 140, cy + 6), (cx + 138, cy - 66),
          (cx + 122, cy - 118), 40, 30, (240, 164, 88), 255, outline=True)
    circle(cx + 122, cy - 124, 24, (240, 164, 88))
    line((cx + 122, cy - 130), (cx + 158, cy - 196), 7, WOOD_D)
    line((cx + 134, cy - 124), (cx + 176, cy - 182), 7, WOOD_D)


def rabbit_customer():
    cx, cy = 572, 940
    for dx, tilt in ((-38, -20), (38, 24)):  # long ears, splayed clear of the bowls
        curve((cx + dx, cy - 70), (cx + dx + tilt, cy - 152),
              (cx + dx + tilt * 1.7, cy - 208), (cx + dx + tilt * 2.0, cy - 238),
              42, 28, WHITE, 255, outline=True)
        curve((cx + dx, cy - 84), (cx + dx + tilt, cy - 150),
              (cx + dx + tilt * 1.7, cy - 198), (cx + dx + tilt * 1.95, cy - 220),
              17, 10, PINK)
    ellipse(cx, cy, 96, 88, INK)
    ellipse(cx, cy - 4, 89, 81, (250, 242, 228))
    ellipse(cx - 34, cy - 36, 46, 36, WHITE, 160)
    circle(cx, cy - 66, 17, PINK, 160)  # bow-ish tuft shadow
    poly([(cx - 30, cy - 78), (cx, cy - 58), (cx - 34, cy - 40)], RED)
    poly([(cx + 30, cy - 78), (cx, cy - 58), (cx + 34, cy - 40)], RED)
    circle(cx, cy - 59, 10, shade(RED, 0.85))
    ellipse(cx, cy + 112, 112, 62, (196, 110, 128))
    # arm raised high, eager for more
    curve((cx + 78, cy + 58), (cx + 146, cy - 6), (cx + 150, cy - 96),
          (cx + 138, cy - 168), 38, 28, (250, 242, 228), 255, outline=True)
    circle(cx + 138, cy - 178, 25, (250, 242, 228))
    for dx in (-14, 0, 14):
        line((cx + 138 + dx, cy - 196), (cx + 138 + dx * 1.4, cy - 218),
             8, (250, 242, 228))


def tanuki_customer():
    cx, cy = 852, 924
    # striped tail curling in from the right
    curve((1010, 1010), (972, 918), (986, 846), (946, 792),
          66, 44, (146, 104, 70), 255, outline=True)
    for t in (0.25, 0.5, 0.75):
        x, y = bez((1010, 1010), (972, 918), (986, 846), (946, 792), t)
        circle(x, y, 30 - t * 8, (104, 72, 46), 200)
    for dx in (-72, 72):
        circle(cx + dx, cy - 74, 34, (146, 104, 70))
        circle(cx + dx, cy - 74, 19, PINK)
    ellipse(cx, cy, 102, 94, INK)
    ellipse(cx, cy - 4, 95, 87, (164, 120, 82))
    ellipse(cx, cy - 30, 58, 44, (196, 156, 112), 170)
    for dx in (-40, 0, 40):
        line((cx + dx, cy - 86), (cx + dx * 1.2, cy - 52), 10, (120, 84, 52))
    ellipse(cx, cy + 116, 116, 64, (96, 128, 96))
    # both paws lifting an empty bowl high for a refill
    curve((cx - 80, cy + 60), (cx - 150, cy - 6), (cx - 156, cy - 96),
          (cx - 128, cy - 156), 40, 30, (164, 120, 82), 255, outline=True)
    curve((cx + 80, cy + 60), (cx + 134, cy - 8), (cx + 118, cy - 92),
          (cx + 82, cy - 148), 40, 30, (164, 120, 82), 255, outline=True)
    bowl(cx - 23, cy - 176, 0.82, empty=True)
    circle(cx - 128, cy - 160, 23, (164, 120, 82))
    circle(cx + 82, cy - 152, 23, (164, 120, 82))


# ------------------------------------------------------------------- scene
def scene():
    background()
    noren()
    window_night()
    shelf_and_menu()
    lantern(64, 548, 40, (244, 166, 84))
    lantern(956, 512, 38, (240, 120, 92))

    # ---- eight arms, spread wide, each with its own job
    arm((392, 452), (268, 392), (196, 352), (140, 338))          # 1 ticket
    arm((376, 516), (300, 548), (296, 486), (302, 430))          # 2 strainer
    arm((404, 580), (310, 632), (252, 624), (208, 594))          # 3 stir pot
    arm((612, 596), (742, 664), (838, 668), (884, 640))          # 5 serve
    arm((640, 520), (768, 540), (826, 520), (844, 472))          # 6 teapot
    arm((636, 452), (780, 396), (862, 366), (902, 348))          # 7 bell

    octopus()

    # arms 4 and 8 cross in front of the apron / headband so their
    # hands visibly connect to the scallions and the towel
    arm((394, 614), (406, 556), (456, 546), (500, 576))          # 4 sprinkle
    arm((650, 506), (796, 452), (806, 306), (712, 246),
        w0=46, w1=24)                                           # 8 towel

    # props held in the air
    ticket(128, 300, -0.28)
    strainer(232, 452)
    teapot(852, 436)
    bell(908, 318)
    towel(676, 206)

    counter()

    # on the counter: giant pot, three ramen bowls, served bowl
    giant_pot(168, 622)
    # stirring spoon gripped by arm 3, dipping into the pot
    line((214, 586), (150, 640), 13, WOOD)
    ellipse(146, 644, 22, 12, WOOD_L)
    circle(208, 594, 17, CORAL)
    ring(208, 594, 17, 5, INK, 150, 0, math.tau)
    bowl(352, 656, 0.94)
    bowl(524, 664, 1.0)
    bowl(700, 656, 0.94, broth=(240, 168, 84))
    steam(352, 612, 0.8, 78)
    steam(524, 618, 0.9, 84)
    steam(700, 612, 0.8, 78)
    timer(428, 688)
    # scallions raining from arm 4 onto the centre bowl
    for _ in range(30):
        x = 500 + RNG.gauss(0, 22)
        y = RNG.uniform(586, 646)
        circle(x, y, RNG.uniform(2.6, 4.4), RNG.choice([GREEN, GREEN_L]))
    # served bowl riding on arm 5, hand underneath
    bowl(888, 612, 0.8)
    steam(888, 572, 0.7, 95)
    circle(884, 652, 20, CORAL)
    # teapot stream lands in the right bowl area cup
    rrect(928, 640, 976, 684, 8, INDIGO)
    ellipse(952, 642, 24, 8, (250, 224, 160))

    # flying order tickets + a leaping narutomaki
    ticket(300, 250, 0.5, 0.62)
    ticket(742, 168, -0.7, 0.55)
    ticket(196, 168, 0.9, 0.5)
    circle(826, 548, 16, WHITE)
    ring(826, 548, 9, 6, (240, 130, 150))
    circle(826, 548, 4, (240, 130, 150))
    ring(826, 548, 29, 4, GOLD, 170, -2.6, -0.6)

    # foreground customers, backs to us
    cat_customer()
    rabbit_customer()
    tanuki_customer()

    # warm lantern light wash over the whole scene
    for cx, cy, r in ((120, 560, 330), (904, 560, 320), (512, 300, 460)):
        for k in range(5, 0, -1):
            ellipse(cx, cy, r * k / 5, r * k / 5, (255, 190, 110), 7)


def finish():
    """Paper grain + soft vignette, deterministic.

    Grain is constant over 2x2 blocks and colours are gently posterised,
    which keeps the gouache tooth while letting the PNG stay small.
    """
    tile = [RNG.randrange(-6, 7, 3) for _ in range(512 * 512)]
    for y in range(H):
        dy = (y - 512) / 512
        row = y * W * 3
        trow = (y // 2) * 512
        for x in range(W):
            dx = (x - 512) / 512
            vig = 1.0 - 0.16 * max(0.0, dx * dx + dy * dy - 0.55)
            n = tile[trow + (x // 2)]
            i = row + x * 3
            for k in range(3):
                v = clamp(FB[i + k] * vig)
                FB[i + k] = clamp((v // 4) * 4 + 2 + n)


def _filtered(kind):
    stride = W * 3
    raw = bytearray()
    prev = bytes(stride)
    for y in range(H):
        row = FB[y * stride:(y + 1) * stride]
        raw.append(kind)
        if kind == 0:
            raw += row
        elif kind == 1:  # Sub
            raw += bytes((row[i] - (row[i - 3] if i >= 3 else 0)) & 0xFF
                         for i in range(stride))
        else:            # Up
            raw += bytes((row[i] - prev[i]) & 0xFF for i in range(stride))
        prev = bytes(row)
    return bytes(raw)


def write_png(path):
    # deterministic: keep whichever fixed filter compresses smallest
    best = min((zlib.compress(_filtered(k), 9) for k in (0, 1, 2)), key=len)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", best)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def main():
    scene()
    finish()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png")
    except OSError:
        write_png(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "entry.png"))


if __name__ == "__main__":
    main()
