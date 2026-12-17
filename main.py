#!/usr/bin/env python3
"""A tiny earnest kitchen robot, dusted in flour, proudly holding a
hilariously lopsided sourdough loaf. Pure stdlib cartoon renderer:
shapes are scanline-filled at 2x and downsampled for smooth edges,
then written as a PNG with a hand-rolled encoder."""
import math
import os
import random
import struct
import zlib

S = 2                      # supersample factor
W = H = 1024 * S
buf = bytearray(W * H * 3)

# palette
INK = (58, 36, 28)
WALL = (23, 77, 72)
WALL_D = (17, 60, 57)
ARCH = (250, 227, 178)
ARCH_D = (244, 205, 141)
FLOOR = (176, 92, 58)
FLOOR_D = (150, 74, 46)
CREAM = (253, 243, 222)
METAL = (168, 216, 205)
METAL_D = (110, 176, 164)
METAL_L = (214, 240, 231)
TEAL = (38, 139, 132)
CORAL = (238, 108, 82)
PINK = (248, 164, 150)
LOAF = (222, 152, 72)
LOAF_D = (190, 112, 44)
LOAF_L = (243, 190, 108)
CRUST = (165, 88, 36)
WHITE = (255, 252, 246)
FLOUR = (255, 250, 238)


def _row(y, x0, x1, c):
    if y < 0 or y >= H:
        return
    x0 = max(0, int(x0)); x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(c) * (x1 - x0 + 1)


def rect(x, y, w, h, c):
    for yy in range(int(y * S), int((y + h) * S)):
        _row(yy, x * S, (x + w) * S - 1, c)


def ellipse(cx, cy, rx, ry, c):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _row(yy, cx - dx, cx + dx, c)


def poly(pts, c):
    p = [(x * S, y * S) for x, y in pts]
    ys = [q[1] for q in p]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(p)
        for i in range(n):
            x1, y1 = p[i]; x2, y2 = p[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _row(yy, xs[i], xs[i + 1], c)


def capsule(x1, y1, x2, y2, w, c):
    x1, y1, x2, y2, r = x1 * S, y1 * S, x2 * S, y2 * S, w * S / 2
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy or 1
    for yy in range(int(min(y1, y2) - r), int(max(y1, y2) + r) + 1):
        # solve |point on row - segment| <= r via sampling endpoints of span:
        # project row centre, then widen by checking candidate x range
        lo = int(min(x1, x2) - r); hi = int(max(x1, x2) + r)
        # binary-free: scan with step then refine edges is overkill;
        # rows are short for our strokes, direct scan is fine.
        run = None
        for xx in range(lo, hi + 2):
            t = max(0.0, min(1.0, ((xx - x1) * dx + (yy - y1) * dy) / L2))
            px, py = x1 + t * dx, y1 + t * dy
            inside = (xx - px) ** 2 + (yy - py) ** 2 <= r * r
            if inside and run is None:
                run = xx
            if not inside and run is not None:
                _row(yy, run, xx - 1, c)
                run = None


def stroke(pts, w, c):
    for i in range(len(pts) - 1):
        capsule(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], w, c)
    for x, y in pts:
        ellipse(x, y, w / 2, w / 2, c)


def bez(p0, p1, p2, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        out.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                    (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
    return out


def blob(cx, cy, rx, ry, wobble, phase=0.0, rot=0.0):
    pts = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        r = 1 + sum(amp * math.sin(k * a + phase + j) for j, (k, amp) in enumerate(wobble))
        x, y = rx * r * math.cos(a), ry * r * math.sin(a)
        pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                    cy + x * math.sin(rot) + y * math.cos(rot)))
    return pts


def heart(cx, cy, size, c, rot=0.0):
    pts = []
    for i in range(48):
        t = 2 * math.pi * i / 48
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        x, y = x * size / 16, y * size / 16
        pts.append((cx + x * math.cos(rot) - y * math.sin(rot),
                    cy + x * math.sin(rot) + y * math.cos(rot)))
    poly(pts, c)


def sparkle(cx, cy, r, c):
    pts = []
    for i in range(8):
        a = math.pi * i / 4 - math.pi / 2
        rad = r if i % 2 == 0 else r * 0.28
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    poly(pts, c)


def outlined_ellipse(cx, cy, rx, ry, c, ow=7):
    ellipse(cx, cy, rx + ow, ry + ow, INK)
    ellipse(cx, cy, rx, ry, c)


def draw():
    # ---- room ----
    rect(0, 0, 1024, 1024, WALL)
    for x in range(0, 1024, 128):            # faint wall panels
        rect(x, 0, 5, 830, WALL_D)
    ellipse(512, 500, 452, 452, ARCH_D)     # big warm arch / window glow
    ellipse(512, 500, 428, 428, ARCH)
    ellipse(512, 500, 428, 428, ARCH)
    # window mullions, soft
    rect(506, 92, 12, 700, ARCH_D)
    rect(120, 430, 784, 12, ARCH_D)
    rect(0, 828, 1024, 196, FLOOR)
    rect(0, 828, 1024, 14, FLOOR_D)
    for x in range(-80, 1100, 170):
        poly([(x, 1024), (x + 60, 842), (x + 78, 842), (x + 40, 1024)], FLOOR_D)
    ellipse(470, 950, 360, 52, FLOOR_D)     # ground shadow
    ellipse(470, 944, 330, 44, (162, 82, 52))

    # hanging lamp, top-left corner
    capsule(120, 0, 120, 92, 8, INK)
    poly([(62, 150), (178, 150), (146, 92), (94, 92)], CORAL)
    poly([(62, 150), (178, 150), (170, 162), (70, 162)], INK)
    ellipse(120, 168, 26, 16, (255, 214, 120))

    # ---- the lopsided loaf (held high, upper right) ----
    loaf_c = (700, 248)
    wob = [(1, 0.16), (2, 0.07), (3, 0.045)]   # one side balloons out
    poly(blob(*loaf_c, 292, 196, [(k, a * 1.06) for k, a in wob], 0.9, -0.30), INK)
    poly(blob(*loaf_c, 278, 184, wob, 0.9, -0.30), LOAF)
    # toasted underside shade
    poly(blob(716, 314, 240, 128, wob, 0.9, -0.30), LOAF_D)
    poly(blob(688, 218, 252, 158, wob, 0.9, -0.30), LOAF)
    # pale flour-dusted crown
    poly(blob(656, 162, 196, 104, [(2, 0.06), (3, 0.04)], 0.4, -0.30), LOAF_L)
    # scoring slashes opening like a grin
    for (x, y, ln, bend) in [(548, 216, 120, 34), (676, 162, 140, 40), (810, 134, 104, 30)]:
        pts = bez((x, y), (x + ln * 0.5, y + bend), (x + ln, y - 26))
        stroke(pts, 30, CRUST)
        stroke([(px, py - 5) for px, py in pts], 17, CREAM)
    # a dough heart that escaped on top
    heart(874, 74, 44, LOAF_L, 0.35)
    heart(874, 74, 34, CREAM, 0.35)
    # steam hearts
    heart(520, 96, 30, PINK, -0.2)
    heart(622, 52, 22, PINK, 0.15)
    heart(956, 300, 26, PINK, 0.3)
    sparkle(452, 168, 30, (255, 205, 92))
    sparkle(958, 430, 26, (255, 205, 92))
    sparkle(128, 700, 24, (255, 205, 92))

    # ---- robot arms reaching up to the loaf (behind head/body top) ----
    for (sx, sy, ex, ey, hx, hy) in [(500, 700, 624, 548, 614, 410),
                                      (545, 695, 718, 522, 804, 364)]:
        stroke([(sx, sy), (ex, ey), (hx, hy)], 64, INK)
        stroke([(sx, sy), (ex, ey), (hx, hy)], 46, METAL_D)
        stroke([(sx, sy), (ex, ey), (hx, hy)], 20, METAL)

    # ---- legs & big shoes, one foot on tiptoe ----
    stroke([(368, 856), (356, 922)], 58, INK)
    stroke([(368, 856), (356, 922)], 42, METAL_D)
    stroke([(486, 856), (540, 908)], 58, INK)
    stroke([(486, 856), (540, 908)], 42, METAL_D)
    outlined_ellipse(330, 940, 84, 36, CORAL)
    ellipse(306, 928, 40, 16, (248, 150, 124))
    poly(blob(578, 936, 74, 34, [(2, 0.05)], 0.2, -0.5), INK)
    poly(blob(578, 936, 64, 26, [(2, 0.05)], 0.2, -0.5), CORAL)

    # ---- body with apron ----
    poly(blob(424, 756, 168, 140, [(2, 0.03)], 0.0, 0.0), INK)
    poly(blob(424, 756, 156, 129, [(2, 0.03)], 0.0, 0.0), TEAL)
    poly(blob(424, 788, 116, 102, [(2, 0.02)], 0.0, 0.0), WHITE)   # apron
    stroke(bez((338, 716), (424, 756), (510, 716)), 10, (226, 214, 192))
    heart(424, 806, 40, CORAL)
    ellipse(424, 694, 17, 17, (255, 205, 92))                        # belly light
    ellipse(424, 694, 17, 17, INK)
    ellipse(424, 694, 11, 11, (255, 214, 120))

    # ---- head ----
    outlined_ellipse(196, 540, 44, 62, TEAL)      # ear caps
    outlined_ellipse(652, 540, 44, 62, TEAL)
    ellipse(196, 540, 18, 30, CORAL)
    ellipse(652, 540, 18, 30, CORAL)
    poly(blob(424, 532, 238, 196, [(2, 0.02)], 0.0, 0.0), INK)
    poly(blob(424, 532, 226, 185, [(2, 0.02)], 0.0, 0.0), METAL)
    poly(blob(424, 566, 196, 150, [(2, 0.02)], 0.0, 0.0), METAL_L)  # face plate
    # rivets
    for x, y in [(248, 420), (600, 420), (248, 656), (600, 656)]:
        ellipse(x, y, 10, 10, METAL_D)
        ellipse(x - 3, y - 3, 4, 4, WHITE)

    # chef hat, tilted, floury
    for (x, y, r) in [(300, 352, 84), (404, 318, 102), (508, 352, 84)]:
        ellipse(x, y, r + 7, r * 0.82 + 7, INK)
    for (x, y, r) in [(300, 352, 84), (404, 318, 102), (508, 352, 84)]:
        ellipse(x, y, r, r * 0.82, WHITE)
    poly([(268, 428), (540, 404), (548, 462), (276, 486)], INK)
    poly([(280, 430), (532, 408), (538, 452), (288, 474)], CREAM)
    ellipse(352, 330, 44, 26, FLOUR)
    ellipse(478, 318, 36, 22, FLOUR)

    # antenna with heart bulb peeking past the hat
    stroke([(288, 366), (224, 298)], 14, INK)
    heart(208, 272, 34, CORAL, -0.25)
    heart(200, 262, 12, PINK, -0.25)

    # ---- face: eyes rolled up at the loaf, proud open grin ----
    stroke(bez((266, 494), (318, 458), (372, 492)), 15, INK)   # raised brows
    stroke(bez((472, 492), (524, 456), (578, 490)), 15, INK)
    outlined_ellipse(320, 562, 56, 68, WHITE)
    outlined_ellipse(524, 562, 56, 68, WHITE)
    ellipse(338, 528, 30, 38, INK)                              # pupils up-right
    ellipse(542, 528, 30, 38, INK)
    ellipse(350, 512, 11, 14, WHITE)
    ellipse(554, 512, 11, 14, WHITE)
    ellipse(326, 544, 6, 8, WHITE)
    ellipse(530, 544, 6, 8, WHITE)
    ellipse(238, 640, 42, 26, PINK)                             # cheeks
    ellipse(610, 640, 42, 26, PINK)
    ellipse(424, 612, 16, 11, CORAL)                            # nose
    # wide proud grin: teeth crescent on top, tongue below
    poly(blob(424, 674, 86, 54, [(2, 0.04)], 0.0, 0.0), INK)
    poly(blob(424, 666, 76, 44, [(2, 0.04)], 0.0, 0.0), (122, 52, 44))
    ellipse(424, 644, 56, 20, WHITE)                            # teeth
    ellipse(424, 674, 62, 32, (122, 52, 44))                    # carve crescent
    poly(blob(424, 696, 44, 24, [(2, 0.03)], 0.0, 0.0), (240, 120, 118))  # tongue

    # flour dust all over the robot (kept off eyes and mouth)
    rng = random.Random(7)
    placed = 0
    while placed < 46:
        x = rng.uniform(230, 620); y = rng.uniform(400, 880)
        if any(((x - ex) / 78) ** 2 + ((y - ey) / 92) ** 2 < 1
               for ex, ey in [(320, 562), (524, 562), (424, 676)]):
            continue
        r = rng.uniform(4, 15)
        ellipse(x, y, r, r * 0.7, FLOUR)
        placed += 1
    ellipse(272, 446, 34, 19, FLOUR)          # smear on the hat band
    ellipse(536, 728, 30, 18, FLOUR)          # shoulder smear
    ellipse(318, 800, 34, 20, FLOUR)

    # hands gripping the loaf (over its underside)
    for hx, hy in [(614, 410), (804, 364)]:
        outlined_ellipse(hx, hy, 46, 40, METAL)
        for fx in (-26, 0, 26):
            stroke([(hx + fx, hy - 30), (hx + fx, hy - 6)], 9, METAL_D)
        ellipse(hx - 14, hy + 12, 18, 12, FLOUR)

    # ---- props: flour sack + rolling pin, low corners ----
    poly([(96, 1024), (110, 884), (150, 852), (226, 852), (262, 884), (272, 1024)], INK)
    poly([(108, 1024), (120, 892), (156, 864), (220, 864), (250, 892), (258, 1024)], CREAM)
    ellipse(188, 858, 62, 26, FLOUR)
    heart(184, 944, 34, LOAF)
    stroke([(764, 958), (936, 912)], 40, INK)          # rolling pin
    stroke([(764, 958), (936, 912)], 28, (232, 190, 140))
    stroke([(724, 968), (766, 957)], 20, CRUST)
    stroke([(934, 913), (976, 902)], 20, CRUST)
    # flour footprints / spill
    for x, y, r in [(300, 986, 30), (520, 996, 24), (660, 972, 18), (150, 806, 16)]:
        ellipse(x, y, r, r * 0.42, FLOUR)
    sparkle(884, 640, 22, (255, 205, 92))
    sparkle(120, 560, 20, (255, 205, 92))


def write_png(path):
    # downsample 2x2
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        r0 = (2 * y) * W * 3
        r1 = r0 + W * 3
        for x in range(1024):
            i = r0 + 6 * x; j = r1 + 6 * x
            raw.append((buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2)
            raw.append((buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4]) >> 2)
            raw.append((buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5]) >> 2)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    draw()
    try:
        os.makedirs("/output", exist_ok=True)
        write_png("/output/entry.png")
    except OSError:
        write_png("entry.png")


if __name__ == "__main__":
    main()
