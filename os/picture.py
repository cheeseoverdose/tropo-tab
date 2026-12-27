#!/usr/bin/env python3
# picture.py - Tropo OS's start-up picture (Android's bootanimation.zip): the app's icon as it comes about, then what goes
# between its two stations by the troposphere, over and over until Android is up. What it makes is kept in the repository.
#
#   python3 os/picture.py os/bootanimation.zip [sheet.png]        (needs cairocffi and the Inter font)

import io
import math
import sys
import zipfile

import cairocffi as cairo

W, H, FPS = 800, 520, 30
RISE, ROUND = 36, 75                    # frames: once, and each time round
BACK, EARTH, MAST, GREEN, TEXT = ((16, 20, 24), (154, 165, 160), (230, 238, 233), (102, 187, 106), (230, 238, 233))
S = 5.0                                 # the icon's 108 units on this picture
AT = (W / 2 - 54 * S, 190 - 48 * S)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def curve(p, q, r, t):
    """The point at t of a quadratic curve"""
    return tuple((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c for a, b, c in zip(p, q, r))


def line(c, points, width, colour, alpha=1.0):
    if len(points) < 2:
        return
    c.set_source_rgba(*(v / 255 for v in colour), alpha)
    c.set_line_width(width * S)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.move_to(*points[0])
    for p in points[1:]:
        c.line_to(*p)
    c.stroke()


def part(p, q, r, a, b, n=48):
    """A piece of a curve, from a to b, on the picture"""
    a, b = max(0.0, a), min(1.0, b)
    if b - a < 1e-4:
        return []
    return [(AT[0] + S * x, AT[1] + S * y) for x, y in (curve(p, q, r, a + (b - a) * i / n) for i in range(n + 1))]


OUTER, INNER, GROUND = ((37, 54), (54, 20), (71, 54)), ((44, 56), (54, 38), (64, 56)), ((27, 77), (54, 66), (81, 77))


def frame(rise, pulse):
    """rise: 0 to 1, how much of it is there; pulse: 0 to 1, how far along what goes between them is, or None"""
    f = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(f)
    c.set_source_rgb(*(v / 255 for v in BACK))
    c.paint()
    g = ease(rise / 0.45)
    line(c, part(*GROUND, 0.5 - g / 2, 0.5 + g / 2), 4, EARTH)
    m = ease((rise - 0.3) / 0.35)
    if m > 0:
        for x in (37, 71):
            line(c, [(AT[0] + S * x, AT[1] + S * 72.5), (AT[0] + S * x, AT[1] + S * (72.5 - 15.5 * m))], 4, MAST)
    dim = mix(BACK, GREEN, 0.30)
    a = ease((rise - 0.55) / 0.45)
    if a > 0:
        line(c, part(*OUTER, 0, a), 5, dim)
        line(c, part(*INNER, 0, a), 5, mix(BACK, GREEN, 0.18))
    if pulse is not None:
        # There over the first half of its round, and back over the second: the head bright, what it leaves fading
        for (path, late, full) in ((OUTER, 0.0, 1.0), (INNER, 0.10, 0.55)):
            t = (pulse - late * 0.5) % 1.0
            way, u = (0, t * 2) if t < 0.5 else (1, t * 2 - 1)
            head, tail = u * 1.55, 0.55
            for i in range(22):
                lo, hi = head - tail * (i + 1) / 22, head - tail * i / 22
                if hi <= 0 or lo >= 1:
                    continue
                k = (1 - i / 22) ** 1.6 * full
                pts = part(*path, lo, hi, 6) if way == 0 else part(*path, 1 - hi, 1 - lo, 6)
                line(c, pts, 5, mix(dim, GREEN, k), 1.0)
    w = ease((rise - 0.5) / 0.5)
    if w > 0:
        c.select_font_face("Inter", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        c.set_font_size(58)
        s = "Tropo OS"
        x, y, tw, th, dx, dy = c.text_extents(s)
        c.set_source_rgb(*(v / 255 for v in mix(BACK, TEXT, w)))
        c.move_to(W / 2 - tw / 2 - x, H - 62)
        c.show_text(s)
    return f


def png(f):
    from PIL import Image
    im = Image.frombuffer("RGB", (W, H), bytes(f.get_data()), "raw", "BGRX", f.get_stride(), 1)
    b = io.BytesIO()
    im.save(b, "PNG", compress_level=9)
    return b.getvalue(), im


def main(out, sheet=None):
    parts = [[frame((i + 1) / RISE, None) for i in range(RISE)], [frame(1.0, i / ROUND) for i in range(ROUND)]]
    ims = []
    # (Stored, not packed: Android reads the pictures where they lie in the file)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        def put(name, data):
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data)
        tone = "#%02x%02x%02x" % BACK             # (round the picture too)
        put("desc.txt", "%d %d %d\nc 1 0 part0 %s\nc 0 0 part1 %s\n" % (W, H, FPS, tone, tone))
        for p, fs in enumerate(parts):
            for i, f in enumerate(fs):
                data, im = png(f)
                put("part%d/%03d.png" % (p, i), data)
                ims.append(im)
    if sheet:
        from PIL import Image
        pick = ims[5:RISE:8] + ims[RISE::9]
        s = Image.new("RGB", (4 * W // 2, math.ceil(len(pick) / 4) * H // 2))
        for i, im in enumerate(pick):
            s.paste(im.resize((W // 2, H // 2)), (i % 4 * W // 2, i // 4 * H // 2))
        s.save(sheet)


if __name__ == "__main__":
    main(*sys.argv[1:])
