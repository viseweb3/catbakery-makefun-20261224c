#!/usr/bin/env python3
"""A Cat Secretly Running a Christmas Bakery: Picture Contest.

Midnight. The bakery is closed, snow is falling past the window, the
oven glows -- and a ginger cat in a tall chef hat and flour-dusted apron
stands on a stool behind the counter, one paw pressed to its lips
shushing the viewer, the other holding a tray of fresh gingerbread.
A CLOSED / NO HUMANS sign hangs crooked, flour pawprints cross the
counter, and the night's only customer, a tiny mouse in a scarf,
waits below with a coin. Pure-stdlib raster canvas (the grader
image has no Pillow), 2x supersample.
"""
import math
import os
import random
import struct
import zlib

S = 2
W = H = 1024
random.seed(20261226)


# --- Tiny pure-stdlib RGBA raster canvas with a Pillow-shaped API ---
# Scanline-filled shapes, source-over alpha, downsample blur for soft
# glows/shadows, nearest-neighbour rotation for crooked signs, PNG out.
def _rgba(col):
    return col if len(col) == 4 else (col[0], col[1], col[2], 255)


class _Img:
    def __init__(self, size, color=(0, 0, 0, 0)):
        self.size = size
        self.w, self.h = size
        self.buf = bytearray(bytes(_rgba(color)) * (self.w * self.h))
        self.bbox = None  # dirty region [x0, y0, x1, y1] inclusive

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= self.h or col is None:
            return
        r, g, b, a = _rgba(col)
        if a == 0:
            return
        x0 = max(0, int(math.ceil(x0)))
        x1 = min(self.w - 1, int(math.floor(x1)))
        if x1 < x0:
            return
        if self.bbox is None:
            self.bbox = [x0, y, x1, y]
        else:
            bb = self.bbox
            if x0 < bb[0]:
                bb[0] = x0
            if x1 > bb[2]:
                bb[2] = x1
            if y < bb[1]:
                bb[1] = y
            if y > bb[3]:
                bb[3] = y
        base = (y * self.w + x0) * 4
        n = x1 - x0 + 1
        if a >= 255:
            self.buf[base:base + n * 4] = bytes((r, g, b, 255)) * n
            return
        ia = 255 - a
        buf = self.buf
        for i in range(base, base + n * 4, 4):
            da = buf[i + 3]
            if da >= 255:
                buf[i] = (r * a + buf[i] * ia) // 255
                buf[i + 1] = (g * a + buf[i + 1] * ia) // 255
                buf[i + 2] = (b * a + buf[i + 2] * ia) // 255
            elif da == 0:
                buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = r, g, b, a
            else:
                oa = a + da * ia // 255
                buf[i] = (r * a + buf[i] * da * ia // 255) // oa
                buf[i + 1] = (g * a + buf[i + 1] * da * ia // 255) // oa
                buf[i + 2] = (b * a + buf[i + 2] * da * ia // 255) // oa
                buf[i + 3] = oa

    def rectangle(self, b, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [int(round(v)) for v in b]
        if fill:
            for y in range(y0, y1 + 1):
                self._span(y, x0, x1, fill)
        if outline:
            wdt = int(width)
            for y in range(y0, min(y1, y0 + wdt - 1) + 1):
                self._span(y, x0, x1, outline)
            for y in range(max(y0, y1 - wdt + 1), y1 + 1):
                self._span(y, x0, x1, outline)
            for y in range(y0 + wdt, y1 - wdt + 1):
                self._span(y, x0, x0 + wdt - 1, outline)
                self._span(y, x1 - wdt + 1, x1, outline)

    def ellipse(self, b, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            t = 1 - ((y - cy) / ry) ** 2
            if t < 0:
                continue
            dx = rx * math.sqrt(t)
            if fill:
                self._span(y, cx - dx, cx + dx, fill)
            if outline:
                irx, iry = max(0.0, rx - width), max(0.0, ry - width)
                it = 1 - ((y - cy) / iry) ** 2 if iry else -1
                idx = irx * math.sqrt(it) if it >= 0 else -1
                if idx < 0:
                    self._span(y, cx - dx, cx + dx, outline)
                else:
                    self._span(y, cx - dx, cx - idx, outline)
                    self._span(y, cx + idx, cx + dx, outline)

    def rounded_rectangle(self, b, radius=0, fill=None, outline=None,
                          width=1):
        x0, y0, x1, y1 = b
        r = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)

        def half(y, inset):
            yy0, yy1 = y0 + inset, y1 - inset
            rr = max(0.0, r - inset)
            if y < yy0 or y > yy1:
                return None
            dy = max(yy0 + rr - y, y - (yy1 - rr), 0)
            dx = rr - math.sqrt(max(0.0, rr * rr - dy * dy)) if rr else 0
            return x0 + inset + dx, x1 - inset - dx

        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            seg = half(y, 0)
            if not seg:
                continue
            if fill:
                self._span(y, seg[0], seg[1], fill)
            if outline:
                inner = half(y, width)
                if not inner or y < y0 + width or y > y1 - width:
                    self._span(y, seg[0], seg[1], outline)
                else:
                    self._span(y, seg[0], inner[0], outline)
                    self._span(y, inner[1], seg[1], outline)

    def polygon(self, pts, fill=None, outline=None, width=1):
        if fill:
            ys = [p[1] for p in pts]
            for y in range(int(math.floor(min(ys))),
                           int(math.ceil(max(ys))) + 1):
                nodes = []
                for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
                    if (ay <= y < by) or (by <= y < ay):
                        nodes.append(ax + (y - ay) * (bx - ax) / (by - ay))
                nodes.sort()
                for i in range(0, len(nodes) - 1, 2):
                    self._span(y, nodes[i], nodes[i + 1], fill)
        if outline:
            self.line(list(pts) + [pts[0]], fill=outline, width=width)

    def line(self, pts, fill=None, width=1, joint=None):
        if fill is None:
            return
        r = max(0.6, width / 2)
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if abs(by - ay) <= 2 * r and abs(bx - ax) > 4 * abs(by - ay):
                cy = (ay + by) / 2
                self.rectangle([min(ax, bx), cy - r, max(ax, bx), cy + r],
                               fill=fill)
                continue
            if abs(bx - ax) <= 2 * r and abs(by - ay) > 4 * abs(bx - ax):
                cx = (ax + bx) / 2
                self.rectangle([cx - r, min(ay, by), cx + r, max(ay, by)],
                               fill=fill)
                continue
            length = math.hypot(bx - ax, by - ay)
            steps = max(1, int(length / max(1.5, r * 1.1)))
            for i in range(steps + 1):
                t = i / steps
                cx, cy = ax + (bx - ax) * t, ay + (by - ay) * t
                self.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill)

    def _ring(self, b, a0, a1, fill, width, pie=False):
        x0, y0, x1, y1 = b
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
        irx, iry = max(0.0, rx - width), max(0.0, ry - width)
        sweep = (a1 - a0) % 360 or 360
        for y in range(int(math.floor(y0)), int(math.ceil(y1)) + 1):
            t = 1 - ((y - cy) / ry) ** 2
            if t < 0:
                continue
            dx = rx * math.sqrt(t)
            it = 1 - ((y - cy) / iry) ** 2 if iry and not pie else -1
            idx = irx * math.sqrt(it) if it >= 0 else -1
            for x in range(int(math.ceil(cx - dx)),
                           int(math.floor(cx + dx)) + 1):
                if idx >= 0 and cx - idx < x < cx + idx:
                    continue
                ang = math.degrees(math.atan2(y - cy, x - cx)) % 360
                if (ang - a0) % 360 <= sweep:
                    self._span(y, x, x, fill)

    def arc(self, b, a0, a1, fill=None, width=1):
        if fill:
            self._ring(b, a0, a1, fill, width)

    def pieslice(self, b, a0, a1, fill=None, outline=None, width=1):
        if fill:
            self._ring(b, a0, a1, fill, 0, pie=True)

    def alpha_composite(self, other):
        if other.bbox is None:
            return
        x0, y0, x1, y1 = other.bbox
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(self.w - 1, x1), min(self.h - 1, y1)
        src, dst = other.buf, self.buf
        for y in range(y0, y1 + 1):
            base = (y * self.w + x0) * 4
            aplane = bytes(src[base + 3:base + (x1 - x0 + 1) * 4:4])
            if not any(aplane):
                continue
            lo = len(aplane) - len(aplane.lstrip(b"\x00"))
            hi = len(aplane.rstrip(b"\x00"))
            for i in range(base + lo * 4, base + hi * 4, 4):
                a = src[i + 3]
                if a == 0:
                    continue
                if a >= 255 or dst[i + 3] == 0:
                    dst[i:i + 4] = src[i:i + 4]
                else:
                    ia = 255 - a
                    dst[i] = (src[i] * a + dst[i] * ia) // 255
                    dst[i + 1] = (src[i + 1] * a + dst[i + 1] * ia) // 255
                    dst[i + 2] = (src[i + 2] * a + dst[i + 2] * ia) // 255
                    dst[i + 3] = a + dst[i + 3] * ia // 255

    def filter(self, radius):
        # Approximate Gaussian blur: box-downsample the dirty region,
        # box-blur the small copy twice, nearest-upscale back.
        out = _Img(self.size)
        if self.bbox is None or radius <= 0:
            out.buf[:] = self.buf
            out.bbox = self.bbox
            return out
        pad = int(radius * 2)
        x0 = max(0, self.bbox[0] - pad)
        y0 = max(0, self.bbox[1] - pad)
        x1 = min(self.w - 1, self.bbox[2] + pad)
        y1 = min(self.h - 1, self.bbox[3] + pad)
        f = 2 if radius < 16 else 6
        sw = (x1 - x0 + f) // f
        sh = (y1 - y0 + f) // f
        small = bytearray(sw * sh * 4)
        buf = self.buf
        for sy in range(sh):
            for sx in range(sw):
                sr = sg = sb = sa = cnt = 0
                for dy in range(f):
                    yy = y0 + sy * f + dy
                    if yy > y1:
                        break
                    i = (yy * self.w + x0 + sx * f) * 4
                    for dx in range(f):
                        if x0 + sx * f + dx > x1:
                            break
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                        sa += buf[i + 3]
                        cnt += 1
                        i += 4
                o = (sy * sw + sx) * 4
                if cnt:
                    small[o] = sr // cnt
                    small[o + 1] = sg // cnt
                    small[o + 2] = sb // cnt
                    small[o + 3] = sa // cnt
        r2 = max(1, int(round(radius / f)))
        for _ in range(2):
            tmp = bytearray(len(small))
            for sy in range(sh):  # horizontal sliding-window pass
                acc = [0, 0, 0, 0]
                row = sy * sw * 4
                for k in range(min(sw, r2 + 1)):
                    i = row + k * 4
                    for c in range(4):
                        acc[c] += small[i + c]
                for sx in range(sw):
                    cnt = min(sw, sx + r2 + 1) - max(0, sx - r2)
                    o = row + sx * 4
                    for c in range(4):
                        tmp[o + c] = acc[c] // cnt
                    add = sx + r2 + 1
                    if add < sw:
                        i = row + add * 4
                        for c in range(4):
                            acc[c] += small[i + c]
                    sub = sx - r2
                    if sub >= 0:
                        i = row + sub * 4
                        for c in range(4):
                            acc[c] -= small[i + c]
            small, tmp = tmp, bytearray(len(small))
            for sx in range(sw):  # vertical sliding-window pass
                acc = [0, 0, 0, 0]
                for k in range(min(sh, r2 + 1)):
                    i = (k * sw + sx) * 4
                    for c in range(4):
                        acc[c] += small[i + c]
                for sy in range(sh):
                    cnt = min(sh, sy + r2 + 1) - max(0, sy - r2)
                    o = (sy * sw + sx) * 4
                    for c in range(4):
                        tmp[o + c] = acc[c] // cnt
                    add = sy + r2 + 1
                    if add < sh:
                        i = (add * sw + sx) * 4
                        for c in range(4):
                            acc[c] += small[i + c]
                    sub = sy - r2
                    if sub >= 0:
                        i = (sub * sw + sx) * 4
                        for c in range(4):
                            acc[c] -= small[i + c]
            small = tmp
        for sy in range(sh):  # nearest upscale into out
            row = bytearray()
            for sx in range(sw):
                i = (sy * sw + sx) * 4
                row += bytes(small[i:i + 4]) * f
            row = row[:(x1 - x0 + 1) * 4]
            for dy in range(f):
                yy = y0 + sy * f + dy
                if yy > y1:
                    break
                o = (yy * self.w + x0) * 4
                out.buf[o:o + len(row)] = row
        out.bbox = [x0, y0, x1, y1]
        return out

    def rotate(self, angle, resample=None, center=None):
        out = _Img(self.size)
        if self.bbox is None:
            return out
        cx, cy = center or (self.w / 2, self.h / 2)
        rad = math.radians(angle)  # Pillow: counter-clockwise
        cosr, sinr = math.cos(rad), math.sin(rad)
        bx0, by0, bx1, by1 = self.bbox
        reach = int(math.hypot(max(cx - bx0, bx1 - cx),
                               max(cy - by0, by1 - cy))) + 2
        dx0, dx1 = max(0, int(cx - reach)), min(self.w - 1, int(cx + reach))
        dy0, dy1 = max(0, int(cy - reach)), min(self.h - 1, int(cy + reach))
        src, dst = self.buf, out.buf
        for y in range(dy0, dy1 + 1):
            for x in range(dx0, dx1 + 1):
                ox, oy = x - cx, y - cy
                sx = int(round(cx + ox * cosr - oy * sinr))
                sy = int(round(cy + ox * sinr + oy * cosr))
                if bx0 <= sx <= bx1 and by0 <= sy <= by1:
                    i = (sy * self.w + sx) * 4
                    if src[i + 3]:
                        o = (y * self.w + x) * 4
                        dst[o:o + 4] = src[i:i + 4]
        out.bbox = [dx0, dy0, dx1, dy1]
        return out

    def convert(self, mode):
        return self

    def resize(self, size, resample=None):
        ow, oh = size
        out = _Img(size)
        fx, fy = self.w // ow, self.h // oh
        if fx <= 1 and fy <= 1:
            out.buf[:] = self.buf[:len(out.buf)]
            return out
        buf = self.buf
        for oy in range(oh):
            for ox in range(ow):
                sr = sg = sb = 0
                for dy in range(fy):
                    i = ((oy * fy + dy) * self.w + ox * fx) * 4
                    for dx in range(fx):
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                        i += 4
                n = fx * fy
                o = (oy * ow + ox) * 4
                out.buf[o:o + 4] = bytes((sr // n, sg // n, sb // n, 255))
        return out

    def save(self, path, optimize=None):
        rows = []
        for y in range(self.h):
            row = bytearray(b"\x00")
            base = y * self.w * 4
            for x in range(self.w):
                i = base + x * 4
                row += self.buf[i:i + 3]
            rows.append(bytes(row))

        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data +
                    struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

        png = b"\x89PNG\r\n\x1a\n"
        png += chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h,
                                          8, 2, 0, 0, 0))
        png += chunk(b"IDAT", zlib.compress(b"".join(rows), 6))
        png += chunk(b"IEND", b"")
        with open(path, "wb") as fh:
            fh.write(png)


class Image:
    BICUBIC = 3
    LANCZOS = 1

    @staticmethod
    def new(mode, size, color=(0, 0, 0, 0)):
        return _Img(size, color)


class ImageDraw:
    @staticmethod
    def Draw(img):
        return img


class ImageFilter:
    @staticmethod
    def GaussianBlur(radius):
        return radius

FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 11011 10001",
    "X": "10001 01010 00100 00100 00100 01010 10001",
    "Y": "10001 01010 00100 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def P(v):
    return int(round(v * S))


def box(x0, y0, x1, y1):
    return [P(x0), P(y0), P(x1), P(y1)]


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(img, top, bottom, y0=0, y1=H):
    d = ImageDraw.Draw(img)
    for y in range(y0, y1):
        d.line([(0, P(y)), (P(W), P(y) + S)],
               fill=lerp(top, bottom, (y - y0) / max(1, y1 - y0)), width=S)


def ell(d, cx, cy, rx, ry, fill, outline=None, width=1):
    d.ellipse(box(cx - rx, cy - ry, cx + rx, cy + ry),
              fill=fill, outline=outline, width=P(width))


def poly(d, pts, fill, outline=None, width=1):
    d.polygon([(P(x), P(y)) for x, y in pts], fill=fill,
              outline=outline, width=P(width))


def line(d, pts, fill, width=3, joint="curve"):
    d.line([(P(x), P(y)) for x, y in pts], fill=fill, width=P(width), joint=joint)


def rrect(d, x0, y0, x1, y1, r, fill, outline=None, width=1):
    d.rounded_rectangle(box(x0, y0, x1, y1), radius=P(r), fill=fill,
                        outline=outline, width=P(width))


def blob(d, cx, cy, rx, ry, wobble, seed, fill):
    rnd = random.Random(seed)
    pts = []
    for i in range(56):
        a = i / 56 * math.tau
        r = 1 + wobble * math.sin(a * 3 + seed) + rnd.uniform(-wobble, wobble) * 0.55
        pts.append((cx + math.cos(a) * rx * r, cy + math.sin(a) * ry * r))
    poly(d, pts, fill)


def soft(img, draw_fn, blur):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(P(blur))))


def paw(d, cx, cy, size, angle, fill):
    ca, sa = math.cos(angle), math.sin(angle)

    def rot(dx, dy):
        return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)

    pad = [rot(math.cos(a) * size * 0.62, math.sin(a) * size * 0.5)
           for a in [i / 28 * math.tau for i in range(28)]]
    poly(d, pad, fill)
    for dx, dy, r in [(-0.78, -0.62, 0.30), (-0.27, -0.92, 0.33),
                      (0.27, -0.92, 0.33), (0.78, -0.62, 0.30)]:
        x, y = rot(dx * size, dy * size)
        ell(d, x, y, r * size, r * size * 1.25, fill)


def star(d, cx, cy, r, fill, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        a = rot + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    poly(d, pts, fill)


def text(d, cx, cy, s, px, fill):
    s = s.upper()
    w = len(s) * 6 * px - px
    x = cx - w / 2
    y = cy - 3.5 * px
    for ch in s:
        rows = FONT.get(ch, FONT[" "]).split()
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1":
                    d.rectangle(box(x + rx * px, y + ry * px,
                                    x + (rx + 1) * px - px * 0.03,
                                    y + (ry + 1) * px - px * 0.03), fill=fill)
        x += 6 * px
    return w


def gingerbread(d, cx, cy, s, fill=(172, 104, 58)):
    ell(d, cx, cy - s * 0.72, s * 0.34, s * 0.34, fill)
    line(d, [(cx - s * 0.62, cy - s * 0.18), (cx + s * 0.62, cy - s * 0.18)],
         fill, max(3, int(s * 0.34)))
    line(d, [(cx, cy - s * 0.4), (cx, cy + s * 0.3)], fill,
         max(3, int(s * 0.42)))
    line(d, [(cx, cy + s * 0.28), (cx - s * 0.42, cy + s * 0.85)], fill,
         max(3, int(s * 0.34)))
    line(d, [(cx, cy + s * 0.28), (cx + s * 0.42, cy + s * 0.85)], fill,
         max(3, int(s * 0.34)))
    ell(d, cx - s * 0.12, cy - s * 0.78, s * 0.055, s * 0.055, (255, 248, 235))
    ell(d, cx + s * 0.12, cy - s * 0.78, s * 0.055, s * 0.055, (255, 248, 235))
    for by, c in [(-0.22, (232, 90, 90)), (0.02, (120, 205, 150)),
                  (0.26, (255, 214, 110))]:
        ell(d, cx, cy + s * by, s * 0.09, s * 0.09, c)


def main():
    img = Image.new("RGBA", (P(W), P(H)), (0, 0, 0, 255))
    vgrad(img, (58, 48, 84), (38, 32, 62), 0, 860)
    d = ImageDraw.Draw(img)
    soft(img, lambda dd: ell(dd, 500, 520, 400, 400, (255, 196, 120, 74)), 64)
    d = ImageDraw.Draw(img)

    # string lights
    for cx in range(70, 1024, 150):
        pts = [(cx - 75 + i * 15, 30 + 30 * math.sin(i / 10 * math.pi))
               for i in range(11)]
        line(d, pts, (40, 34, 58), 3)
        for i, (x, y) in enumerate(pts):
            c = [(255, 190, 90), (255, 120, 120), (150, 230, 180),
                 (150, 195, 255)][i % 4]
            ell(d, x, y + 10, 8, 10, c)
            ell(d, x - 2, y + 6, 2.5, 3.5, (255, 255, 240))

    # ---- window with moon + snow, left ----
    rrect(d, 52, 108, 318, 470, 22, (30, 42, 84), (122, 84, 58), 12)
    ell(d, 238, 196, 44, 44, (250, 240, 196))
    ell(d, 222, 184, 38, 38, (30, 42, 84))
    rnd = random.Random(4)
    for _ in range(70):
        x, y = rnd.uniform(70, 302), rnd.uniform(126, 452)
        r = rnd.uniform(2.5, 5.5)
        ell(d, x, y, r, r, (240, 246, 255))
    poly(d, [(52, 470), (140, 404), (226, 446), (318, 398), (318, 470)],
         (226, 236, 248))
    line(d, [(185, 108), (185, 470)], (122, 84, 58), 10)
    line(d, [(52, 289), (318, 289)], (122, 84, 58), 10)
    # wreath on the window
    d.arc(box(96, 330, 196, 430), 0, 360, fill=(52, 128, 76), width=P(24))
    for i in range(10):
        a = i / 10 * math.tau
        ell(d, 146 + math.cos(a) * 50, 380 + math.sin(a) * 50, 8, 8,
            (224, 76, 76))
    poly(d, [(146, 432), (118, 462), (146, 452)], (206, 54, 60))
    poly(d, [(146, 432), (174, 462), (146, 452)], (206, 54, 60))

    # ---- crooked CLOSED sign, top centre-right ----
    sign = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sign)
    rrect(sd, 598, 104, 916, 244, 16, (250, 240, 216), (150, 96, 52), 8)
    text(sd, 757, 152, "CLOSED", 8, (178, 48, 52))
    text(sd, 757, 208, "NO HUMANS", 5, (96, 70, 52))
    line(sd, [(650, 104), (712, 58)], (90, 64, 44), 4)
    line(sd, [(864, 104), (802, 58)], (90, 64, 44), 4)
    img.alpha_composite(sign.rotate(-4, resample=Image.BICUBIC,
                                     center=(P(757), P(174))))
    d = ImageDraw.Draw(img)

    # midnight clock, right of window, clear of the chef hat
    ell(d, 404, 182, 54, 54, (252, 246, 230), (122, 84, 58), 9)
    for i in range(12):
        a = i / 12 * math.tau
        line(d, [(404 + math.cos(a) * 40, 182 + math.sin(a) * 40),
                 (404 + math.cos(a) * 47, 182 + math.sin(a) * 47)],
             (90, 70, 54), 4)
    line(d, [(404, 182), (404, 142)], (60, 48, 40), 8)
    line(d, [(404, 182), (416, 148)], (206, 72, 60), 6)
    ell(d, 404, 182, 8, 8, (206, 72, 60))

    # ---- glowing oven, right ----
    rrect(d, 756, 356, 992, 812, 26, (112, 74, 62))
    rrect(d, 756, 356, 992, 812, 26, None, (84, 54, 46), 8)
    for gy in range(404, 800, 56):
        line(d, [(764, gy), (984, gy)], (94, 60, 50), 4)
    soft(img, lambda dd: ell(dd, 874, 584, 150, 170, (255, 150, 70, 110)), 40)
    d = ImageDraw.Draw(img)
    d.pieslice(box(792, 452, 956, 716), 180, 360, fill=(66, 36, 30))
    rrect(d, 792, 584, 956, 716, 10, (66, 36, 30))
    d.pieslice(box(812, 476, 936, 700), 180, 360, fill=(255, 158, 74))
    rrect(d, 812, 588, 936, 700, 8, (255, 158, 74))
    ell(d, 874, 660, 66, 34, (255, 206, 110))
    for fx, fh in [(838, 74), (874, 104), (910, 66)]:
        poly(d, [(fx - 20, 692), (fx, 692 - fh), (fx + 20, 692)],
             (255, 120, 52))
        poly(d, [(fx - 10, 692), (fx, 692 - fh * 0.62), (fx + 10, 692)],
             (255, 214, 120))
    rrect(d, 806, 596, 942, 614, 6, (90, 58, 44))
    gingerbread(d, 848, 566, 30)
    gingerbread(d, 902, 566, 30)
    rrect(d, 838, 726, 910, 748, 10, (70, 46, 40))
    ell(d, 874, 737, 12, 12, (214, 220, 226))

    # bread shelf, left under window
    rrect(d, 52, 560, 330, 582, 8, (150, 104, 64))
    for i, (cx, c) in enumerate([(104, (222, 164, 96)), (188, (206, 142, 78)),
                                 (268, (232, 180, 110))]):
        blob(d, cx, 528, 42, 30, 0.05, 30 + i, c)
        for sx in (-18, 0, 18):
            line(d, [(cx + sx - 8, 512), (cx + sx + 6, 528)], (176, 116, 62), 5)
    rrect(d, 52, 676, 330, 698, 8, (150, 104, 64))
    for i, cx in enumerate((96, 160, 224, 288)):
        blob(d, cx, 650, 30, 24, 0.06, 40 + i, (238, 196, 140))
        star(d, cx, 644, 11, (206, 120, 70))

    # ---- THE CAT on its stool ----
    fur, fur_d, cream = (238, 156, 84), (206, 120, 58), (255, 240, 220)
    # tail curling round the stool, striped
    pts = [(620, 800), (712, 830), (748, 772), (720, 712)]
    line(d, pts, fur, 40)
    for tx, ty in [(700, 824), (738, 786), (736, 740)]:
        line(d, [(tx - 16, ty - 8), (tx + 14, ty + 10)], fur_d, 10)
    ell(d, 718, 706, 24, 24, cream)
    # stool (mostly hidden behind counter later)
    ell(d, 500, 852, 120, 26, (150, 104, 64))
    for lx in (430, 548):
        line(d, [(lx, 866), (lx - 14, 960)], (122, 84, 52), 18)
    # body + apron
    blob(d, 500, 712, 168, 168, 0.03, 51, fur)
    poly(d, [(404, 618), (596, 618), (632, 866), (368, 866)], (250, 244, 230))
    poly(d, [(404, 618), (596, 618), (606, 690), (394, 690)], (255, 250, 240))
    line(d, [(404, 618), (452, 536)], (250, 244, 230), 18)
    line(d, [(596, 618), (548, 536)], (250, 244, 230), 18)
    rrect(d, 446, 752, 554, 836, 12, (238, 228, 208))
    paw(d, 500, 792, 28, 0, (206, 120, 58))
    # flour dust on the apron
    for fx, fy, fr in [(430, 700, 26), (566, 724, 20), (492, 664, 16)]:
        blob(d, fx, fy, fr, fr * 0.6, 0.3, fx, (255, 255, 252))
    # ears, poking out either side of the chef hat
    poly(d, [(374, 428), (330, 276), (470, 368)], fur)
    poly(d, [(626, 428), (670, 276), (530, 368)], fur)
    poly(d, [(386, 396), (360, 316), (448, 374)], (250, 190, 180))
    poly(d, [(614, 396), (640, 316), (552, 374)], (250, 190, 180))
    # head
    blob(d, 500, 462, 172, 156, 0.025, 52, fur)
    blob(d, 500, 540, 116, 84, 0.03, 53, cream)
    # tabby stripes
    for sx in (452, 500, 548):
        line(d, [(sx, 330), (sx, 372)], fur_d, 11)
    for sx, sy in [(356, 470), (644, 470)]:
        line(d, [(sx, sy), (sx + (26 if sx < 500 else -26), sy + 8)], fur_d, 9)
    # chef hat, tall and slightly squashed
    blob(d, 500, 272, 112, 80, 0.05, 54, (255, 252, 246))
    blob(d, 432, 300, 54, 50, 0.06, 55, (255, 252, 246))
    blob(d, 568, 300, 54, 50, 0.06, 56, (255, 252, 246))
    rrect(d, 416, 322, 584, 384, 18, (250, 246, 238), (222, 212, 196), 4)
    blob(d, 556, 300, 30, 18, 0.3, 57, (255, 255, 255))
    # huge caught-in-the-act eyes, looking at viewer
    for ex in (438, 562):
        ell(d, ex, 462, 40, 48, (255, 252, 244))
        ell(d, ex, 466, 24, 32, (86, 168, 104))
        ell(d, ex, 466, 9, 26, (26, 34, 28))
        ell(d, ex - 9, 448, 8, 10, (255, 255, 255))
        ell(d, ex + 11, 484, 4, 5, (255, 255, 255))
    line(d, [(402, 402), (452, 388)], fur_d, 11)
    line(d, [(598, 402), (548, 388)], fur_d, 11)
    # flour on the nose + muzzle
    blob(d, 500, 522, 30, 18, 0.3, 58, (255, 255, 252))
    poly(d, [(484, 530), (516, 530), (500, 546)], (238, 130, 140))
    line(d, [(500, 546), (500, 562)], (170, 110, 84), 6)
    # whiskers
    for sgn in (-1, 1):
        for wy, tilt in [(532, -14), (550, 2), (568, 18)]:
            line(d, [(500 + sgn * 52, wy), (500 + sgn * 158, wy + tilt)],
                 (255, 250, 240), 4)
    soft(img, lambda dd: (ell(dd, 398, 528, 34, 20, (244, 150, 130, 105)),
                          ell(dd, 602, 528, 34, 20, (244, 150, 130, 105))), 12)
    d = ImageDraw.Draw(img)
    # shushing paw pressed to the lips, finger up: "shhh"
    poly(d, [(388, 656), (446, 640), (498, 592), (458, 556)], fur)
    ell(d, 488, 592, 36, 40, fur)
    ell(d, 488, 604, 26, 27, cream)
    line(d, [(502, 574), (504, 516)], fur, 24)
    ell(d, 504, 508, 13, 18, cream)
    for tx in (468, 488, 508):
        line(d, [(tx, 616), (tx, 630)], fur_d, 5)
    # other paw holding the gingerbread tray out to the side
    poly(d, [(596, 640), (656, 664), (700, 724), (646, 748)], fur)
    ell(d, 692, 736, 34, 30, cream)
    ell(d, 724, 714, 128, 26, (196, 206, 214))
    ell(d, 724, 706, 114, 20, (226, 234, 240))
    gingerbread(d, 668, 664, 34)
    gingerbread(d, 730, 656, 38)
    gingerbread(d, 788, 664, 34)

    # ---- counter ----
    poly(d, [(0, 846), (1024, 846), (1024, 1024), (0, 1024)], (104, 66, 44))
    for gx in range(80, 1024, 160):
        line(d, [(gx, 866), (gx, 1024)], (86, 52, 34), 5)
    poly(d, [(0, 808), (1024, 808), (1024, 858), (0, 858)], (168, 116, 72))
    poly(d, [(0, 808), (1024, 808), (1024, 826), (0, 826)], (198, 144, 94))
    # flour dust + pawprints across the counter
    for fx, fy in [(180, 830), (420, 838), (640, 828)]:
        blob(d, fx, fy, 74, 13, 0.3, fx, (252, 248, 238))
    paw(d, 250, 834, 22, -0.4, (255, 255, 252))
    paw(d, 330, 842, 22, 0.4, (255, 255, 252))
    paw(d, 560, 836, 22, -0.3, (255, 255, 252))
    # cake dome, left foreground
    ell(d, 158, 900, 128, 30, (240, 244, 246))
    poly(d, [(84, 896), (232, 896), (216, 820), (100, 820)], (246, 196, 206))
    poly(d, [(92, 856), (224, 856), (220, 832), (96, 832)], (255, 240, 238))
    for cx in (116, 158, 200):
        ell(d, cx, 818, 14, 14, (224, 76, 76))
        ell(d, cx - 4, 813, 4, 4, (255, 255, 255))
    d.arc(box(48, 742, 268, 912), 180, 360, fill=(210, 232, 240), width=P(7))
    ell(d, 158, 744, 13, 13, (196, 206, 214))
    line(d, [(96, 790), (82, 856)], (235, 246, 250), 8)
    # rolling pin + eggs + milk bottle, centre-left
    line(d, [(330, 892), (500, 862)], (222, 178, 124), 34)
    line(d, [(312, 896), (344, 890)], (176, 128, 78), 16)
    line(d, [(488, 864), (522, 858)], (176, 128, 78), 16)
    for ex, ey in [(576, 892), (612, 900), (594, 872)]:
        ell(d, ex, ey, 20, 25, (255, 248, 235), (222, 208, 188), 3)
    rrect(d, 664, 824, 712, 916, 14, (240, 246, 250))
    rrect(d, 676, 796, 700, 832, 8, (240, 246, 250))
    rrect(d, 672, 788, 704, 802, 5, (206, 72, 60))
    # open recipe book, right foreground
    poly(d, [(764, 916), (868, 896), (868, 972), (764, 988)], (252, 246, 230))
    poly(d, [(868, 896), (972, 916), (972, 988), (868, 972)], (246, 238, 218))
    line(d, [(868, 896), (868, 972)], (200, 182, 152), 5)
    text(d, 820, 928, "SECRET", 3.5, (150, 96, 60))
    for ly in (950, 966):
        line(d, [(784, ly), (848, ly - 6)], (190, 168, 138), 4)
        line(d, [(888, ly - 6), (952, ly)], (190, 168, 138), 4)
    paw(d, 920, 934, 18, 0.3, (206, 140, 92))

    # ---- the mouse customer, bottom right of the counter front ----
    mx, my = 372, 958
    line(d, [(mx + 34, my + 26), (mx + 104, my + 44), (mx + 138, my + 16)],
         (238, 170, 176), 9)
    blob(d, mx, my, 46, 40, 0.04, 61, (168, 172, 184))
    ell(d, mx - 26, my - 44, 22, 22, (168, 172, 184))
    ell(d, mx + 20, my - 50, 22, 22, (168, 172, 184))
    ell(d, mx - 26, my - 44, 12, 12, (248, 196, 200))
    ell(d, mx + 20, my - 50, 12, 12, (248, 196, 200))
    blob(d, mx - 8, my - 26, 38, 32, 0.04, 62, (184, 188, 200))
    ell(d, mx - 22, my - 32, 7, 9, (34, 34, 42))
    ell(d, mx + 8, my - 34, 7, 9, (34, 34, 42))
    ell(d, mx - 24, my - 36, 2.5, 3, (255, 255, 255))
    poly(d, [(mx - 46, my - 16), (mx - 24, my - 24), (mx - 26, my - 6)],
         (248, 196, 200))
    ell(d, mx - 46, my - 16, 6, 6, (238, 130, 140))
    # scarf + coin held up hopefully
    line(d, [(mx - 34, my + 2), (mx + 30, my - 4)], (206, 72, 60), 20)
    line(d, [(mx + 22, my), (mx + 40, my + 44)], (206, 72, 60), 16)
    line(d, [(mx - 30, my + 16), (mx - 66, my - 22)], (168, 172, 184), 15)
    ell(d, mx - 74, my - 34, 19, 19, (255, 214, 84), (214, 168, 52), 4)
    star(d, mx - 74, my - 34, 10, (214, 168, 52))

    soft(img, lambda dd: dd.rectangle(box(-90, -90, 1114, 1114),
                                      outline=(16, 12, 34, 110), width=P(90)), 60)
    out = img.convert("RGB").resize((1024, 1024), Image.LANCZOS)
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    out.save(os.path.join(output_dir, "entry.png"), optimize=True)


if __name__ == "__main__":
    main()
