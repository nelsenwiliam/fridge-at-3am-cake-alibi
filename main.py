#!/usr/bin/env python3
"""The Fridge at 3 A.M. — one procedural PNG, pure standard library.

The gag: a slice of cake caught in the fridge bulb's spotlight with a bite
missing, frosting smeared round its mouth and a fork hidden behind its back,
while the milk, the pickles, the cheese and the ketchup all point at it.
A wall clock reads three. No text: the food tells the story.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersample factor, averaged down for clean edges
W = H = 1024
INK = (18, 24, 48)          # outline navy


def C(hexstr):
    h = hexstr.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.px = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, col, alpha=255):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(col) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = col
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(px[i] * ia + r * a)
                px[i + 1] = int(px[i + 1] * ia + g * a)
                px[i + 2] = int(px[i + 2] * ia + b * a)

    def rect(self, x, y, w, h, col, alpha=255):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(yy, int(x * s), int((x + w) * s) - 1, col, alpha)

    def rrect(self, x, y, w, h, rad, col, alpha=255):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            cy = yy / s
            dy = max(y + rad - cy, cy - (y + h - rad), 0.0)
            inset = rad - math.sqrt(max(rad * rad - dy * dy, 0.0)) if dy else 0.0
            self._span(yy, int((x + inset) * s), int((x + w - inset) * s) - 1,
                       col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        s = self.ss
        for yy in range(int((cy - ry) * s), int((cy + ry) * s) + 1):
            t = (yy / s - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int((cx - dx) * s), int((cx + dx) * s), col, alpha)

    def circle(self, cx, cy, r, col, alpha=255):
        self.ellipse(cx, cy, r, r, col, alpha)

    def poly(self, pts, col, alpha=255):
        s = self.ss
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * s), int(max(ys) * s) + 1):
            cy = yy / s
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= cy < y2) or (y2 <= cy < y1):
                    xs.append(x1 + (cy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i] * s), int(xs[i + 1] * s), col, alpha)

    def line(self, x1, y1, x2, y2, width, col, alpha=255):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, col, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, col, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev:
                self.line(prev[0], prev[1], p[0], p[1], width, col, alpha)
            prev = p

    def outline_poly(self, pts, width=7, col=INK):
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            self.line(x1, y1, x2, y2, width, col)

    def outline_ellipse(self, cx, cy, rx, ry, width=7, col=INK):
        self.arc(cx, cy, rx, ry, 0, math.tau, width, col)

    def outline_rrect(self, x, y, w, h, rad, width=7, col=INK):
        self.line(x + rad, y, x + w - rad, y, width, col)
        self.line(x + rad, y + h, x + w - rad, y + h, width, col)
        self.line(x, y + rad, x, y + h - rad, width, col)
        self.line(x + w, y + rad, x + w, y + h - rad, width, col)
        for cx, cy, a0 in ((x + rad, y + rad, math.pi),
                           (x + w - rad, y + rad, -math.pi / 2),
                           (x + w - rad, y + h - rad, 0),
                           (x + rad, y + h - rad, math.pi / 2)):
            self.arc(cx, cy, rad, rad, a0, a0 + math.pi / 2, width, col)

    def downsample(self):
        s, w, h, px = self.ss, self.w, self.h, self.px
        ow, oh = w // s, h // s
        out = bytearray(ow * oh * 3)
        for y in range(oh):
            for x in range(ow):
                acc = [0, 0, 0]
                for dy in range(s):
                    base = ((y * s + dy) * w + x * s) * 3
                    for dx in range(s):
                        i = base + dx * 3
                        acc[0] += px[i]
                        acc[1] += px[i + 1]
                        acc[2] += px[i + 2]
                o = (y * ow + x) * 3
                n = s * s
                out[o], out[o + 1], out[o + 2] = (acc[0] // n, acc[1] // n,
                                                  acc[2] // n)
        return ow, oh, bytes(out)


def write_png(path, w, h, rgb):
    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b''.join(b'\x00' + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(raw, 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------- faces
def eyes(cv, cx, cy, gap, r, look_x=0, look_y=0, lid=0.0):
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        cv.ellipse(ex, cy, r, r * 1.18, C('#ffffff'))
        cv.outline_ellipse(ex, cy, r, r * 1.18, 5)
        cv.circle(ex + look_x, cy + look_y, r * 0.46, INK)
        cv.circle(ex + look_x + r * 0.16, cy + look_y - r * 0.18, r * 0.15,
                  C('#ffffff'))
        if lid:
            cv.ellipse(ex, cy - r * 1.18 + lid, r, lid, C('#f2c14e'))


def brow(cv, x, y, dx, dy, col=INK, w=7):
    cv.line(x - dx, y - dy, x + dx, y + dy, w, col)


def cheek(cv, x, y, r=16):
    cv.ellipse(x, y, r, r * 0.62, C('#ff9d9d'), 150)


def pointing_arm(cv, sx, sy, hx, hy, col, skin):
    cv.line(sx, sy, hx, hy, 26, INK)
    cv.line(sx, sy, hx, hy, 17, col)
    cv.circle(hx, hy, 17, INK)
    cv.circle(hx, hy, 13, skin)
    # accusing finger, extended past the hand toward the cake
    d = math.hypot(hx - sx, hy - sy) or 1
    fx, fy = hx + (hx - sx) / d * 34, hy + (hy - sy) / d * 34
    cv.line(hx, hy, fx, fy, 15, INK)
    cv.line(hx, hy, fx, fy, 9, skin)


# ---------------------------------------------------------------- scene
def draw():
    cv = Canvas(W, H, SS)

    # night kitchen beyond the open door
    for y in range(H):
        t = y / H
        col = tuple(int(a + (b - a) * t)
                    for a, b in zip(C('#131c3d'), C('#070b1d')))
        cv.rect(0, y, W, 1, col)
    for sx, sy, sr in ((38, 120, 3), (70, 300, 2), (985, 180, 3),
                       (955, 420, 2), (30, 640, 2), (992, 700, 3)):
        cv.circle(sx, sy, sr, C('#cfe4ff'), 180)

    # fridge cabinet + interior
    cv.rrect(64, 34, 896, 956, 44, C('#9fc6c0'))
    cv.outline_rrect(64, 34, 896, 956, 44, 8)
    cv.rrect(104, 74, 816, 876, 30, C('#1d4257'))
    for y in range(74, 950):
        t = (y - 74) / 876
        col = tuple(int(a + (b - a) * t)
                    for a, b in zip(C('#2a5a72'), C('#122c3e')))
        cv.rect(104, y, 816, 1, col)
    # side walls catching the light
    cv.poly([(104, 104), (168, 150), (168, 900), (104, 920)], C('#3d748c'), 160)
    cv.poly([(920, 104), (856, 150), (856, 900), (920, 920)], C('#3d748c'), 160)

    # bulb + warm cone of light on the cake
    cv.poly([(512, 118), (300, 830), (724, 830)], C('#ffd98a'), 42)
    cv.poly([(512, 118), (380, 830), (644, 830)], C('#ffe9b0'), 36)
    for r, a in ((150, 26), (105, 34), (68, 46), (40, 70)):
        cv.circle(512, 122, r, C('#ffdf96'), a)
    cv.rrect(488, 74, 48, 26, 8, C('#5b6b7a'))
    cv.outline_rrect(488, 74, 48, 26, 8, 5)
    cv.circle(512, 126, 30, C('#fff3c4'))
    cv.outline_ellipse(512, 126, 30, 30, 6)
    cv.circle(502, 116, 9, C('#ffffff'))

    # clock on the back wall: three o'clock
    cx, cy = 786, 196
    cv.circle(cx, cy, 62, INK)
    cv.circle(cx, cy, 55, C('#f4ecd8'))
    for k in range(12):
        a = k * math.tau / 12
        r1 = 42 if k % 3 else 38
        cv.line(cx + r1 * math.sin(a), cy - r1 * math.cos(a),
                cx + 48 * math.sin(a), cy - 48 * math.cos(a), 5, INK)
    cv.line(cx, cy, cx, cy - 40, 8, INK)          # minute hand up
    cv.line(cx, cy, cx + 34, cy, 10, C('#d64545'))  # hour hand on three
    cv.circle(cx, cy, 7, INK)

    # top shelf with sleeping eggs and jars (the night shift rests)
    cv.rect(150, 316, 724, 14, C('#bfe3dd'))
    cv.rect(150, 330, 724, 8, C('#7fb3ac'))
    for i, ex in enumerate((218, 282, 346)):
        cv.ellipse(ex, 282, 27, 34, C('#f6ead2'))
        cv.outline_ellipse(ex, 282, 27, 34, 5)
        cv.arc(ex - 11, 282, 8, 6, 0.15 * math.pi, 0.85 * math.pi, 4, INK)
        cv.arc(ex + 11, 282, 8, 6, 0.15 * math.pi, 0.85 * math.pi, 4, INK)
    cv.rrect(410, 238, 62, 78, 10, C('#c94f4f'))
    cv.outline_rrect(410, 238, 62, 78, 10, 5)
    cv.rect(404, 224, 74, 18, C('#e8b64c'))
    cv.rrect(560, 252, 54, 64, 10, C('#7fae4c'))
    cv.outline_rrect(560, 252, 54, 64, 10, 5)
    cv.rect(554, 238, 66, 18, C('#e8b64c'))

    # main shelf the cast stands on
    cv.rect(120, 826, 784, 18, C('#cfeae4'))
    cv.rect(120, 844, 784, 10, C('#7fb3ac'))
    # crisper drawer below, lettuce dreaming behind frosted plastic
    cv.rrect(150, 866, 724, 72, 16, C('#2e5d72'))
    cv.outline_rrect(150, 866, 724, 72, 16, 6)
    for lx in (260, 380, 520, 650):
        cv.ellipse(lx, 916, 66, 30, C('#5d9c59'), 130)
    cv.rrect(430, 880, 164, 16, 8, C('#bfe3dd'))

    # ground shadows
    for sx, sw in ((205, 95), (512, 215), (772, 105), (884, 52)):
        cv.ellipse(sx, 832, sw, 17, C('#081826'), 120)

    # ---------------------------------------------------------- milk carton
    mx = 205
    cv.poly([(mx - 72, 470), (mx, 398), (mx + 72, 470)], C('#dfeef7'))
    cv.outline_poly([(mx - 72, 470), (mx, 398), (mx + 72, 470)], 7)
    cv.rrect(mx - 72, 466, 144, 360, 12, C('#f4f9fc'))
    cv.outline_rrect(mx - 72, 466, 144, 360, 12, 7)
    cv.rect(mx - 72, 640, 144, 96, C('#3e7fbf'))
    cv.circle(mx, 688, 30, C('#ffffff'))
    cv.circle(mx - 10, 680, 7, C('#3e7fbf'))
    cv.circle(mx + 12, 696, 6, C('#3e7fbf'))
    cv.circle(mx, 398, 13, C('#d64545'))          # cap
    cv.outline_ellipse(mx, 398, 13, 13, 5)
    eyes(cv, mx, 548, 30, 17, look_x=7)
    brow(cv, mx - 30, 512, 16, -8)
    brow(cv, mx + 30, 512, 16, 8)
    cv.ellipse(mx, 596, 15, 19, INK)             # shocked O
    cv.ellipse(mx, 602, 9, 10, C('#a33b3b'))
    cheek(cv, mx - 48, 588, 13)
    pointing_arm(cv, mx + 66, 560, mx + 132, 512, C('#3e7fbf'), C('#ffd9b3'))

    # ---------------------------------------------------------- pickle jar
    jx, jy = 300, 700
    cv.rrect(jx - 62, jy - 92, 124, 218, 22, C('#bfe0d8'), 90)
    for px_, tilt in ((jx - 34, -8), (jx + 2, 4), (jx + 36, 10)):
        cv.ellipse(px_, jy + 18, 21, 88, C('#4e8f3a'))
        cv.outline_ellipse(px_, jy + 18, 21, 88, 5)
        for by in (-46, -6, 34, 70):
            cv.circle(px_ + tilt // 3, jy + by, 5, C('#79b85c'))
    cv.rrect(jx - 62, jy - 92, 124, 218, 22, C('#dff3ec'), 46)
    cv.outline_rrect(jx - 62, jy - 92, 124, 218, 22, 7)
    cv.rrect(jx - 68, jy - 122, 136, 34, 10, C('#d64545'))
    cv.outline_rrect(jx - 68, jy - 122, 136, 34, 10, 6)
    eyes(cv, jx + 2, jy - 22, 24, 14, look_x=6)
    cv.arc(jx + 2, jy + 26, 17, 13, 1.12 * math.pi, 1.88 * math.pi, 6, INK)

    # ---------------------------------------------------------- cheese wedge
    ch = [(700, 826), (700, 628), (868, 826)]
    cv.poly(ch, C('#f2c14e'))
    cv.outline_poly(ch, 8)
    for hx, hy, hr in ((726, 786, 20), (776, 806, 14), (724, 700, 13),
                       (800, 762, 10)):
        cv.circle(hx, hy, hr, C('#d99a2b'))
        cv.outline_ellipse(hx, hy, hr, hr, 4, C('#b97e1e'))
    eyes(cv, 762, 722, 27, 16, look_x=-7)
    brow(cv, 735, 688, 15, 9)
    brow(cv, 789, 688, 15, -9)
    cv.arc(762, 774, 20, 14, 1.15 * math.pi, 1.85 * math.pi, 7, INK)

    # ---------------------------------------------------------- ketchup bottle
    kx = 884
    cv.poly([(kx - 26, 520), (kx - 13, 462), (kx + 13, 462), (kx + 26, 520)],
            C('#c93a3a'))
    cv.outline_poly([(kx - 26, 520), (kx - 13, 462), (kx + 13, 462),
                     (kx + 26, 520)], 6)
    cv.rrect(kx - 17, 424, 34, 42, 8, C('#f4ecd8'))
    cv.outline_rrect(kx - 17, 424, 34, 42, 8, 6)
    cv.rrect(kx - 42, 514, 84, 312, 20, C('#d64545'))
    cv.outline_rrect(kx - 42, 514, 84, 312, 20, 7)
    cv.rrect(kx - 42, 668, 84, 74, 8, C('#f4ecd8'))
    cv.circle(kx, 705, 20, C('#d64545'))
    cv.poly([(kx, 684), (kx + 13, 706), (kx - 13, 706)], C('#7fae4c'))
    eyes(cv, kx, 586, 20, 13, look_x=-6)
    brow(cv, kx - 20, 558, 12, 7)
    brow(cv, kx + 20, 558, 12, -7)
    cv.ellipse(kx, 624, 11, 14, INK)
    pointing_arm(cv, kx - 38, 618, kx - 104, 636, C('#a82e2e'), C('#ffd9b3'))

    # ---------------------------------------------------------- THE CAKE
    # fork hidden behind its back, tines peeking out for the viewer
    cv.line(648, 742, 706, 640, 13, INK)
    cv.line(648, 742, 706, 640, 7, C('#c9d4dd'))
    for off in (-13, 0, 13):
        cv.line(706 + off, 640, 716 + off, 596, 10, INK)
        cv.line(706 + off, 640, 716 + off, 596, 5, C('#c9d4dd'))
    cv.line(693, 640, 719, 640, 12, INK)
    cv.line(693, 640, 719, 640, 6, C('#c9d4dd'))

    # plate
    cv.ellipse(512, 812, 228, 34, INK)
    cv.ellipse(512, 806, 228, 34, C('#eef4f2'))
    cv.ellipse(512, 804, 176, 24, C('#cfdedd'))

    # wedge with a bite scalloped out of its tip: the missing mouthful
    wedge = [(386, 438), (612, 578), (588, 606), (620, 632), (586, 662),
             (614, 692), (572, 722), (386, 786)]
    cv.poly(wedge, C('#f7d774'))
    # sponge layers as trapezoids that stay inside the wedge
    def right_x(y):
        if y < 632:
            return 386 + (620 - 386) * (y - 438) / (632 - 438)
        return 620 - (620 - 386) * (y - 632) / (786 - 632)
    for y0, y1, col in ((540, 586, '#ef8fb5'), (618, 660, '#fff3d6'),
                        (692, 734, '#ef8fb5')):
        cv.poly([(386, y0), (right_x(y0) - 6, y0), (right_x(y1) - 6, y1),
                 (386, y1)], C(col))
    # pink frosting along the sloped top, dripping over the layers
    cv.poly([(386, 438), (612, 578), (588, 606), (386, 492)], C('#ff7fae'))
    for dx, dl in ((436, 46), (498, 64), (556, 42)):
        top_y = 438 + (dx - 386) * (612 - 438) / (612 - 386)
        cv.ellipse(dx, top_y + 18 + dl // 2, 17, dl // 2, C('#ff7fae'))
    cv.rect(386, 438, 34, 348, C('#ff7fae'))     # frosted back edge
    for dy in (510, 600, 690):
        cv.ellipse(403, dy, 15, 30, C('#ff9dbf'))
    cv.outline_poly(wedge, 8)
    # pale crumb along the bite, so the scallops read as teeth marks
    for bx, by in ((600, 592), (604, 646), (594, 706)):
        cv.circle(bx, by, 10, C('#fff3d6'))
        cv.circle(bx - 14, by + 6, 6, C('#e8b64c'))
    # sprinkles on the frosting
    for sx, sy, col in ((452, 486, '#3e7fbf'), (508, 518, '#7fae4c'),
                        (556, 548, '#ffffff'), (476, 532, '#d64545'),
                        (424, 512, '#ffffff')):
        cv.line(sx - 9, sy, sx + 9, sy + 6, 7, C(col))
    # cherry on top, stem askew
    cv.arc(428, 392, 26, 30, -0.4, 1.5, 6, C('#4e8f3a'))
    cv.circle(420, 428, 34, INK)
    cv.circle(420, 428, 29, C('#d62f4b'))
    cv.circle(408, 416, 10, C('#ff8fa5'))

    # guilty face: eyes sliding sideways, frosting smeared round the mouth
    eyes(cv, 492, 612, 42, 26, look_x=11, look_y=2)
    brow(cv, 450, 562, 24, -13, w=9)
    brow(cv, 534, 562, 24, 13, w=9)
    cv.ellipse(492, 694, 56, 36, C('#ff7fae'))   # frosting smear
    cv.ellipse(450, 680, 26, 18, C('#ff9dbf'))
    cv.ellipse(536, 684, 24, 16, C('#ff9dbf'))
    cv.ellipse(492, 700, 30, 19, INK)           # caught mid-chew
    cv.ellipse(492, 708, 20, 11, C('#a33b3b'))
    cv.rrect(472, 684, 40, 12, 5, C('#ffffff'))  # top teeth
    cv.ellipse(492, 736, 13, 18, C('#ff7fae'))   # drip on the chin
    cheek(cv, 420, 672, 20)
    cheek(cv, 566, 672, 20)
    # sweat drop flying off
    cv.poly([(606, 500), (590, 536), (622, 536)], C('#8fd0f2'))
    cv.circle(606, 536, 16, C('#8fd0f2'))
    cv.circle(600, 530, 5, C('#ffffff'))
    # one palm up in surrender; the other hand grips the fork behind its back
    cv.line(398, 716, 340, 652, 26, INK)
    cv.line(398, 716, 340, 652, 17, C('#f7d774'))
    cv.circle(336, 646, 19, INK)
    cv.circle(336, 646, 15, C('#ffd9b3'))
    for fx, fy in ((314, 616), (338, 608), (360, 620)):
        cv.line(336, 638, fx, fy, 13, INK)
        cv.line(336, 638, fx, fy, 8, C('#ffd9b3'))
    cv.line(592, 742, 650, 744, 24, INK)
    cv.line(592, 742, 650, 744, 15, C('#f7d774'))
    cv.circle(652, 744, 15, INK)
    cv.circle(652, 744, 11, C('#ffd9b3'))


    # crumbs + frosting footprints: the trail of evidence
    for cx_, cy_, r in ((664, 812, 9), (706, 826, 7), (626, 830, 6),
                        (356, 820, 7), (742, 812, 5)):
        cv.circle(cx_, cy_, r, C('#e8b64c'))
        cv.circle(cx_ - 2, cy_ - 2, r // 2, C('#f7d774'))
    for fx, fy in ((700, 796), (748, 806)):
        cv.ellipse(fx, fy, 13, 7, C('#ff7fae'), 190)

    # cold mist pooling at the bottom + dust in the light
    for mx_, my_, mr in ((250, 856, 150), (520, 868, 190), (790, 856, 150)):
        cv.ellipse(mx_, my_, mr, 26, C('#cfe8f2'), 52)
    for dx, dy in ((470, 300), (548, 356), (500, 420), (578, 268),
                   (438, 372)):
        cv.circle(dx, dy, 4, C('#fff3c4'), 170)

    # door frame edge + hinges, so it reads as looking INTO the fridge
    cv.outline_rrect(104, 74, 816, 876, 30, 7, C('#6fa8a0'))
    cv.rrect(84, 250, 26, 64, 8, C('#5b6b7a'))
    cv.rrect(84, 640, 26, 64, 8, C('#5b6b7a'))
    cv.rrect(914, 250, 26, 64, 8, C('#5b6b7a'))
    cv.rrect(914, 640, 26, 64, 8, C('#5b6b7a'))

    return cv


def main():
    cv = draw()
    w, h, rgb = cv.downsample()
    out = os.environ.get('OUTPUT_PATH', '/output/entry.png')
    try:
        os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
        size = write_png(out, w, h, rgb)
    except OSError:
        out = os.path.join(os.getcwd(), 'entry.png')
        size = write_png(out, w, h, rgb)
    print(f'wrote {out} {w}x{h} {size} bytes')


if __name__ == '__main__':
    main()
