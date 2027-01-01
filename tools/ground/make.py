#!/usr/bin/env python3
# make.py - LiDAR of the bare ground for the tablet's 3D map: LINZ's heights, every metre, as squares of the same kind that the map is made of
# (cheeseoverdose/tropo-pi, branch map-3d: its README has how a square is laid out), finer than any it has there. They lie in the place of the map's own
# where both have one, so they are made for one map and say so.
#
#   make.py OUT MAP AREA.json FILES [--water WATER.ndjson]       OUT: the folder that the tablet fetches (ground/ on that branch); MAP: the map's own folder; AREA.json: what the
#                                                                laser's area is called, where it is looked at from, whose it is and the names in it (hamilton.json here);
#                                                                FILES: the GeoTIFFs of heights, or the folder they are in, at 1 m, on New Zealand's own grid
#                                                                (NZTM2000, as LINZ's open bucket nz-elevation has them) or on UTM 60 south
#   make.py OUT MAP AREA.json FILES --above FILES2               what stands on that ground as well, buildings and trees: FILES2 are the same survey's heights of what the
#                                                                laser met first (LINZ's DSM). Into OUT beside the ground; with OUT there already, only that
#   make.py OUT --list COMMIT > app/src/main/python/tropotab/ground.json          what the tablet is to fetch, once OUT is pushed
#
# What it does: the files are put on the map's grid (a height at each whole metre of UTM 60 south, by a cubic spline and not the nearest dot, so that kerbs stay
# sharp); LINZ's outlines of rivers and lakes, which are 20 m out, say where to look for water, and the heights where it is: level, and as low as the middle of it;
# each coarser size of cell is evened from the one before it, 1-2-1 both ways, as the map's own are; and beyond the edge the map's rough land is bent to meet it.
#
# A height is kept to 2 cm (the laser is good to 20, and to some 3 from one spot to the next), and lifted by the 1.1 m between the sea's mean level, which LINZ's
# heights count from here, and the chart datum that the map does: the page takes the same off again. Kind 253 is ground, 255 water.
#
# The files: ground.json, which says what is in it (areas), and packs of squares, one for each square of level 3 (4 km) with all the finer ones in it, and top.sq
# for the coarser: "TROPOSQ1", how many (u32), then for each its level, column, row, 0 (i16), lowest and highest (f32), where it starts and how long it is (u32),
# and then the squares themselves, a PNG each.
#
# What stands on it is in packs of the same squares, .up in the place of .sq, "TROPOUP1": of each its rows of 525 cells, a byte each, as they are in a PNG (its filter's
# number first, zlib), and the byte says how high it is over the ground there: STANDS. Under 40 cm it is left out: that is grass, crops and what the two sets of heights
# differ by. A tree is rough all over, and no two flights of the laser hit the same leaves, so of trees only what is good to a quarter of a metre is kept; a roof stays as
# it was measured, to 5 cm. What is smaller than 6 m² is left out, and with it the wires.
#
# Needs numpy, scipy, Pillow, rasterio and deflate.

import argparse
import glob
import hashlib
import io
import json
import os
import re
import struct
import sys
import tempfile
import zlib

import numpy as np

S, EDGE, CELLS = 525, 6, 512
GROUND, WATER, ROUGH = 253, 255, 9
LIFT = 1.1                          # Tide.MEAN in pi/sea3d/geo.js
STEP, OFFSET = 0.02, 299            # of the three finest levels, in twos of their 0.01
TOP = 8                             # the coarsest squares that show it: 256 m to a cell
PACK = 3                            # one pack to a square of this level
BEND, SOON = 400, 40                # metres beyond the edge in which the rough land comes to meet it: on the whole, and in every bump
# The colours of its heights, for when no photo lies on it (web/sea3d-ground.js), and how much of the ground is lower than each one's height, in percent: a height
# is half by that and half by how high it is, so that neither the flats nor the hills are all of one colour
COLOURS = ["#2f6f83", "#3f8f83", "#6fa36f", "#a3b96f", "#d3cd86", "#dcb274", "#c18a62", "#a9705f", "#e4d9cf"]
LOWER = (0.3, 4, 18, 38, 58, 76, 89, 96.5, 99.7)
LEAST = {0: .02, 1: .005}           # a square of these levels is made if so much of it is ground
MAGIC, MAGIC_UP = b"TROPOSQ1", b"TROPOUP1"
# What a byte of it stands for, in metres: every 5 cm to 6 m, every 12.5 cm to 16 m, and every metre to 71
STANDS = np.concatenate([np.arange(121) * 0.05, 6 + np.arange(1, 81) * 0.125, 16 + np.arange(1, 56) * 1.0])
UP_TO = 4                           # the coarsest squares that have it: 16 m to a cell
ROW = struct.Struct("<hhhhffII")


# --- The map that it lies in --------------------------------------------------------------------------------------------
class Map:
    def __init__(self, folder):
        self.folder = folder
        with open(os.path.join(folder, "about.json"), encoding="utf-8") as f:
            self.w = json.load(f)["world"]
        with open(os.path.join(folder, "tiles.json"), encoding="utf-8") as f:
            self.rows = {tuple(t[:3]): t for t in json.load(f)}
        self.x, self.y = self.w["x"] + self.w["from"], self.w["y"] + self.w["from"]
        self.had = {}

    def corner(self, level, c, r):
        return self.x + c * (CELLS << level), self.y + r * (CELLS << level)

    def scale(self, level, lo, hi):
        st, of = self.w["step"][level], self.w["offset"][level]
        return (st, of) if lo >= -of and hi <= 65534 * st - of else (self.w["step"][5], self.w["offset"][5])

    def path(self, level, c, r):
        return os.path.join(self.folder, "t", "%d_%d_%d.png" % (level, c, r))

    def square(self, level, c, r):
        """Its heights and kinds, the first row the northernmost"""
        from PIL import Image
        key = (level, c, r)
        if key not in self.had:
            if len(self.had) > 12:
                self.had.pop(next(iter(self.had)))
            v, k = unpack(np.asarray(Image.open(self.path(*key))))
            st, of = self.scale(level, *self.rows[key][3:5])
            self.had[key] = np.where(v == 65535, np.nan, v * st - of).astype(np.float32), k
        return self.had[key]

    def at(self, ux, uy, level=5):
        """Heights and kinds at places, from the finest square of a level or coarser that has them"""
        from scipy.ndimage import map_coordinates
        h, k, left = np.full(ux.shape, np.nan, np.float32), np.zeros(ux.shape, np.uint8), np.ones(ux.shape, bool)
        for l in range(level, 11):
            side = CELLS << l
            for c in range(int((ux.min() - self.x) // side), int((ux.max() - self.x) // side) + 1):
                for r in range(int((uy.min() - self.y) // side), int((uy.max() - self.y) // side) + 1):
                    if (l, c, r) not in self.rows:
                        continue
                    x, y = self.corner(l, c, r)
                    on = left & (ux >= x) & (ux <= x + side) & (uy >= y) & (uy <= y + side)
                    if not on.any():
                        continue
                    at = np.stack([(y + side - uy[on]) / (1 << l) + EDGE, (ux[on] - x) / (1 << l) + EDGE])
                    sh, sk = self.square(l, c, r)
                    h[on], k[on] = map_coordinates(sh, at, order=1, mode="nearest"), sk[tuple(np.rint(at).astype(int))]
                    left[on] = False
            if not left.any():
                break
        return h, k


def unpack(a):
    v = a[:S].astype(np.int64) << 8 | a[S:2 * S]
    return np.cumsum(np.cumsum(np.where(v & 1, -((v + 1) >> 1), v >> 1), axis=1), axis=0) & 65535, a[2 * S:]


def packed(v, k):
    """A square's file: what is left of each height when it is guessed from the three beside it, its high bytes, its low bytes, and the kinds"""
    import deflate
    p = np.zeros((S + 1, S + 1), np.int64)
    p[1:, 1:] = v
    e = (p[1:, 1:] - p[1:, :-1] - p[:-1, 1:] + p[:-1, :-1] + 32768) % 65536 - 32768
    e = np.where(e < 0, -2 * e - 1, 2 * e)
    a = np.concatenate([(e >> 8).astype(np.uint8), (e & 255).astype(np.uint8), k.astype(np.uint8)])
    d = bytes(deflate.zlib_compress(np.concatenate([np.zeros((len(a), 1), np.uint8), a], 1).tobytes(), 12))

    def part(n, b):
        return struct.pack(">I", len(b)) + n + b + struct.pack(">I", zlib.crc32(n + b))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", S, 3 * S, 8, 0, 0, 0, 0)) + part(b"IDAT", d) + part(b"IEND", b"")


# --- The laser's heights, on the map's grid ----------------------------------------------------------------------------------
def shifted(a, f, axis):
    """a at places a fraction f after each of its own"""
    if f < 1e-6:
        return a
    k = np.arange(-2, 4) - f
    w = np.where(np.abs(k) < 3, np.sinc(k) * np.sinc(k / 3), 0)
    n, out = a.shape[axis], np.zeros_like(a)
    for i, q in zip(range(-2, 4), w / w.sum()):
        if abs(q) > 1e-9:
            out += np.float32(q) * np.take(a, np.clip(np.arange(n) + i, 0, n - 1), axis)
    return out


def heights(files, work, corner=(0, 0), name="z0"):
    """-> the heights every metre (nan: none), and where their north-west corner is: east, north. That is one of the coarsest cells', counted from corner, so that
    every other row and column is the next size's"""
    import rasterio
    from rasterio.warp import transform_bounds
    from scipy.ndimage import distance_transform_edt
    spans, kinds = [], set()
    for f in files:
        with rasterio.open(f) as d:
            kinds.add(d.crs.to_epsg())
            if d.crs.to_epsg() not in (2193, 32760) or abs(d.transform.a - 1) > 1e-9 or abs(d.transform.e + 1) > 1e-9:
                raise SystemExit("%s: it has to be on NZTM2000 or UTM 60 south, a height every metre" % f)
            spans.append(transform_bounds(d.crs, 32760, *d.bounds, densify_pts=50))
    if len(kinds) > 1:
        raise SystemExit("some of them are on one grid and some on the other")
    big = 1 << TOP
    west, north = int(min(s[0] for s in spans)) - 8, int(max(s[3] for s in spans)) + 8
    west, north = west - (west - corner[0]) % big, north + (corner[1] - north) % big
    wide, high = int(max(s[2] for s in spans)) + 8 - west + 1, north - int(min(s[1] for s in spans)) + 8 + 1
    if kinds == {2193}:
        return turned(files, work, west, north, name)
    out = np.memmap(os.path.join(work, name), np.float32, "w+", shape=(high, wide))
    out[:] = np.nan
    for f in files:
        with rasterio.open(f) as d:
            a, left, top = d.read(1).astype(np.float32), d.transform.c, d.transform.f
        ok = a > -9000
        if not ok.all():
            a = a[tuple(distance_transform_edt(~ok, return_distances=False, return_indices=True))]
        x0, y0 = int(np.ceil(left + .5 - 1e-6)), int(np.floor(top - .5 + 1e-6))
        fx, fy = x0 - left - .5, top - .5 - y0
        b = shifted(shifted(a, fx, 1), fy, 0)
        near = [np.clip(np.rint(np.arange(n) + q).astype(int), 0, n - 1) for n, q in zip(a.shape, (fy, fx))]
        b[~ok[near[0]][:, near[1]]] = np.nan
        t = out[north - y0:north - y0 + b.shape[0], x0 - west:x0 - west + b.shape[1]]
        new = np.isfinite(b) & ~np.isfinite(t)
        t[new] = b[new]
    closed(out)
    return out, west, north


def turned(files, work, west, north, name):
    """The same of files on NZTM2000, which lies some two degrees round from UTM 60 south here: side by side they are one sheet, and each metre of the other grid is
    read off it, by a cubic spline"""
    import rasterio
    from rasterio.warp import transform as moved
    from scipy.ndimage import distance_transform_edt, map_coordinates, spline_filter
    B, M = 1024, 16                                             # (so many metres at a time, and so many more round them)
    held = {}
    for f in files:                                             # what of each has heights in it
        with rasterio.open(f) as d:
            ok = d.read(1) > -9000
            rows, cols = np.flatnonzero(ok.any(1)), np.flatnonzero(ok.any(0))
            if len(rows):
                held[f] = int(round(d.transform.c)), int(round(d.transform.f)), rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    left, top = min(x + c0 for x, _, _, _, c0, _ in held.values()) - M, max(y - r0 for _, y, r0, _, _, _ in held.values()) + M
    wide, high = max(x + c1 for x, _, _, _, _, c1 in held.values()) + M - left, top - min(y - r1 for _, y, _, r1, _, _ in held.values()) + M
    sheet = np.memmap(os.path.join(work, "sheet"), np.float32, "w+", shape=(high, wide))
    sheet[:] = np.nan
    for f, (x, y, r0, r1, c0, c1) in held.items():
        with rasterio.open(f) as d:
            a = d.read(1, window=((r0, r1), (c0, c1))).astype(np.float32)
        t = sheet[top - y + r0:top - y + r1, x + c0 - left:x + c1 - left]
        new = (a > -9000) & ~np.isfinite(t)
        t[new] = a[new]
    corners = moved("EPSG:2193", "EPSG:32760", [left, left + wide, left, left + wide], [top, top, top - high, top - high])
    big = 1 << TOP
    dx, dy = (int(min(corners[0])) - 8 - west) // big * big, (north - int(max(corners[1])) - 8) // big * big        # (only where there is something)
    west, north = west + dx, north - dy
    out = np.memmap(os.path.join(work, name), np.float32, "w+", shape=(north - int(min(corners[1])) + 8, int(max(corners[0])) + 8 - west))
    out[:] = np.nan
    G = 64
    for i in range(0, out.shape[0], B):
        for j in range(0, out.shape[1], B):
            n, m = min(B, out.shape[0] - i), min(B, out.shape[1] - j)
            # where each of them is on the sheet: worked out every 64 m, and in between in a straight line, which is right to a tenth of a millimetre
            gi, gj = np.arange(0, B // G + 2) * G, np.arange(0, B // G + 2) * G
            e, o = np.meshgrid(west + j + gj.astype(float), north - i - gi.astype(float))
            X, Y = (np.array(v).reshape(e.shape) for v in moved("EPSG:32760", "EPSG:2193", e.ravel(), o.ravel()))
            at = np.meshgrid(np.arange(n) / G, np.arange(m) / G, indexing="ij")
            col = map_coordinates(X - left - .5, at, order=1)
            row = map_coordinates(top - .5 - Y, at, order=1)
            r0, r1, c0, c1 = (int(v) for v in (row.min() - M, row.max() + M, col.min() - M, col.max() + M))
            r0, c0, r1, c1 = max(r0, 0), max(c0, 0), min(r1, high), min(c1, wide)
            if r0 >= r1 or c0 >= c1:
                continue
            a = np.array(sheet[r0:r1, c0:c1])
            ok = np.isfinite(a)
            if not ok.any():
                continue
            if not ok.all():
                a = a[tuple(distance_transform_edt(~ok, return_distances=False, return_indices=True))]
            b = map_coordinates(spline_filter(a.astype(np.float64), 3), [row - r0, col - c0], order=3, mode="nearest", prefilter=False).astype(np.float32)
            ri, ci = np.rint(row).astype(int) - r0, np.rint(col).astype(int) - c0
            on = (ri >= 0) & (ri < a.shape[0]) & (ci >= 0) & (ci < a.shape[1])
            on[on] = ok[ri[on], ci[on]]
            out[i:i + n, j:j + m] = np.where(on, b, np.nan)
    os.remove(os.path.join(work, "sheet"))
    closed(out)
    return out, west, north


def closed(z):
    """The gaps in it that are no wider than 6 m are filled from beside them"""
    from scipy.ndimage import binary_closing, distance_transform_edt
    B, M, fill = 2048, 16, []
    for i in range(0, z.shape[0], B):
        for j in range(0, z.shape[1], B):
            i0, j0 = max(i - M, 0), max(j - M, 0)
            a = np.array(z[i0:i + B + M, j0:j + B + M])
            ok = np.isfinite(a)
            if ok.all() or not ok.any():
                continue
            gap = binary_closing(np.pad(ok, 3), np.ones((7, 7)))[3:-3, 3:-3] & ~ok
            gap[:i - i0], gap[:, :j - j0], gap[i - i0 + B:], gap[:, j - j0 + B:] = False, False, False, False
            if gap.any():
                a[gap] = a[tuple(distance_transform_edt(~ok, return_distances=False, return_indices=True))][gap]
                fill.append((i0, j0, np.argwhere(gap), a[gap]))
    for i0, j0, at, v in fill:                                  # (only now, so that none is made from another)
        z[at[:, 0] + i0, at[:, 1] + j0] = v


def waters(z, west, north, path):
    """Where the ground is water: 255 there and 0 elsewhere. Inside LINZ's outline, or up to 40 m beside it, and level with the middle of it"""
    from rasterio.warp import transform as moved
    out, n = np.zeros(z.shape, np.uint8), 0
    B, M = 3072, 768                                            # (a long river is done in pieces, each with so much of it round it)
    for line in open(path, encoding="utf-8"):
        rings = []
        for ring in json.loads(line)["g"]:
            r = np.array(ring, float)
            if len(r) > 3:
                x, y = (np.array(v) for v in moved("EPSG:2193", "EPSG:32760", r[:, 0], r[:, 1]))
                rings.append((x - west, north - y))
        if not rings:
            continue
        x, y = rings[0]
        c0, c1, r0, r1 = (int(v) // 4 * 4 for v in (max(0, x.min() - 60), min(z.shape[1], x.max() + 60), max(0, y.min() - 60), min(z.shape[0], y.max() + 60)))
        if c0 >= c1 or r0 >= r1:
            continue
        some = False
        if (r1 - r0) * (c1 - c0) <= (B + 2 * M) ** 2:
            some = wet_part(z, out, rings, (r0, r1, c0, c1), (r0, r1, c0, c1))
        else:
            for i in range(r0, r1, B):
                for j in range(c0, c1, B):
                    own = i, min(i + B, r1), j, min(j + B, c1)
                    some = wet_part(z, out, rings, (max(r0, i - M), min(r1, i + B + M), max(c0, j - M), min(c1, j + B + M)), own) or some
        n += some
    print("water: %.2f km2 of it, %d outlines" % (sum(np.count_nonzero(out[i:i + 4096]) for i in range(0, len(out), 4096)) / 1e6, n), file=sys.stderr)
    return out


def wet_part(z, out, rings, window, own):
    """... in a window of it (rows and columns, from and to), put down only in what of that is its own"""
    from PIL import Image, ImageDraw
    from scipy.ndimage import binary_opening, distance_transform_edt, gaussian_filter, label
    G, (r0, r1, c0, c1) = 4, window                             # (how high the water is, all along, is worked out every 4 m)
    h = np.asarray(z[r0:r1:G, c0:c1:G])
    ok = np.isfinite(h)
    im = Image.new("L", (h.shape[1], h.shape[0]))
    for i, (x, y) in enumerate(rings):
        ImageDraw.Draw(im).polygon(list(zip((x - c0) / G, (y - r0) / G)), fill=0 if i else 1)
    inside = (np.asarray(im) > 0) & ok
    if inside.sum() < 12:
        return False
    deep = distance_transform_edt(np.pad(inside, 1), sampling=G)[1:-1, 1:-1].astype(np.float32)
    core = inside & (deep > min(12, 0.5 * deep.max()))
    flat, level = core, None
    for _ in range(4):                  # (what stands out of it, a bank or an island, doesn't count; and a river falls as it goes)
        w = gaussian_filter(flat.astype(np.float32), 40 / G)
        level = gaussian_filter(np.where(flat, h, 0).astype(np.float32), 40 / G) / np.maximum(w, 1e-6)
        flat = core & (h < level + 0.12) & (h > level - 0.6)
        if not flat.any():
            return False
    level = level[tuple(distance_transform_edt(w < 1e-3, return_distances=False, return_indices=True))]
    level[distance_transform_edt(~np.pad(inside, 1), sampling=G)[1:-1, 1:-1] > 40] = -1e6
    wet = np.zeros((r1 - r0, c1 - c0), bool)
    for i in range(0, wet.shape[0], 512):
        q = np.asarray(z[r0 + i:min(r1, r0 + i + 512), c0:c1])
        wet[i:i + 512] = q < level[i // G:(i + 512) // G].repeat(G, 0).repeat(G, 1)[:q.shape[0], :q.shape[1]] + 0.22
    wet = binary_opening(wet, np.ones((3, 3)))
    parts = label(wet)[0]
    keep = np.unique(parts[::G, ::G][flat])
    a, b, c, d = own
    yes = np.isin(parts[a - r0:b - r0, c - c0:d - c0], keep[keep > 0])
    out[a:b, c:d][yes] = WATER
    return bool(yes.any())


# --- What is round it --------------------------------------------------------------------------------------------------------
class Round:
    """The map's rough land beyond the edge, bent to meet the laser's: how much is added to it, on a grid of 8 m"""
    G = 8

    def __init__(self, z, west, north, m):
        from scipy.ndimage import distance_transform_edt, gaussian_filter
        G, more = self.G, 1000
        self.west, self.north = (west - more) // G * G, (north + more) // G * G + G
        gx = self.west + G * np.arange((z.shape[1] + 2 * more) // G + 3)
        gy = self.north - G * np.arange((z.shape[0] + 2 * more) // G + 3)
        c, r = gx - west, north - gy
        inx, iny = (c >= 0) & (c < z.shape[1]), (r >= 0) & (r < z.shape[0])
        h = np.full((len(gy), len(gx)), np.nan, np.float32)
        h[np.ix_(iny, inx)] = z[np.ix_(r[iny], c[inx])]
        base = m.at(*np.meshgrid(gx.astype(float), gy.astype(float)))[0]
        ok = np.isfinite(h)
        off = np.where(ok, h + LIFT - np.nan_to_num(base), 0)
        w = gaussian_filter(ok.astype(np.float32), 8)
        even = gaussian_filter(off, 8) / np.maximum(w, 1e-6)
        far, i = distance_transform_edt(~ok, sampling=G, return_indices=True)
        i = tuple(i)
        soon, on = np.clip(far / SOON, 0, 1), np.clip(far / BEND, 0, 1)
        self.add = ((off[i] * (1 - soon) + gaussian_filter(even[i], 4) * soon) * (1 - on * on * (3 - 2 * on))).astype(np.float32)

    def bend(self, ux, uy):
        from scipy.ndimage import map_coordinates
        return map_coordinates(self.add, np.stack([(self.north - uy) / self.G, (ux - self.west) / self.G]), order=1, mode="constant", cval=0)


def coarser(z, k):
    """The next size of cell: 1-2-1 both ways of what there is; and what each is"""
    def even(a, axis, at):
        n = a.shape[axis]
        return (np.take(a, np.maximum(at - 1, 0), axis) + 2 * np.take(a, at, axis) + np.take(a, np.minimum(at + 1, n - 1), axis)) / 4
    out, B = np.empty(((z.shape[0] + 1) // 2, (z.shape[1] + 1) // 2), np.float32), 256
    cols = np.arange(0, z.shape[1], 2)
    for i in range(0, len(out), B):                             # (so many rows at a time: a large area doesn't fit in the memory many times over)
        first, last = max(2 * i - 1, 0), min(2 * (i + B), z.shape[0])
        a = np.asarray(z[first:last])
        ok, rows = np.isfinite(a), np.arange(2 * i, min(2 * (i + B), z.shape[0]), 2) - first
        w = even(even(ok.astype(np.float32), 0, rows), 1, cols)
        v = even(even(np.where(ok, a, 0).astype(np.float32), 0, rows), 1, cols) / np.maximum(w, 1e-6)
        v[~ok[rows][:, cols]] = np.nan
        out[i:i + B] = v
    return out, k[::2, ::2]


# --- What stands on it ----------------------------------------------------------------------------------------------------------
def standing(z, west, north, files, work):
    """How high what stands on the ground is over it, every metre (0: nothing does)"""
    from scipy.ndimage import label, median_filter, uniform_filter
    top, w, n = heights(files, work, (west % (1 << TOP), north % (1 << TOP)), "above")
    if (w - west) % (1 << TOP) or (n - north) % (1 << TOP):
        raise SystemExit("the two sets of heights don't lie on the same grid")
    out = np.memmap(os.path.join(work, "up"), np.float32, "w+", shape=z.shape)
    B, M, dy, dx = 2048, 24, n - north, west - w                # (the other's row and column of our first)
    for i in range(0, z.shape[0], B):
        for j in range(0, z.shape[1], B):
            i0, j0, i1, j1 = max(i - M, 0), max(j - M, 0), min(i + B + M, z.shape[0]), min(j + B + M, z.shape[1])
            g = np.array(z[i0:i1, j0:j1])
            t = np.full(g.shape, np.nan, np.float32)
            r0, r1, c0, c1 = max(i0 + dy, 0), min(i1 + dy, top.shape[0]), max(j0 + dx, 0), min(j1 + dx, top.shape[1])
            if r0 < r1 and c0 < c1:
                t[r0 - i0 - dy:r1 - i0 - dy, c0 - j0 - dx:c1 - j0 - dx] = top[r0:r1, c0:c1]
            a = t - g
            a[~np.isfinite(a)] = 0
            if (a >= 0.4).any():
                even = median_filter(a, 3)
                bent = np.abs(4 * a - np.roll(a, 1, 0) - np.roll(a, -1, 0) - np.roll(a, 1, 1) - np.roll(a, -1, 1))
                rough = uniform_filter((bent > 0.45).astype(np.float32), 5) > 0.55        # (a tree is so all over, a roof only at its edges)
                a = np.where(rough, np.round(even * 4) / 4, np.where(np.abs(a - even) > 1.5, even, a))
                a[a < 0.4] = 0
                parts, many = label(a > 0)
                large = np.bincount(parts.ravel(), minlength=many + 1) >= 6
                large[0] = True
                a[~large[parts]] = 0
            else:
                a[:] = 0
            out[i:i + B, j:j + B] = a[i - i0:, j - j0:][:B, :B]
    return out


def rows_of(a):
    """Bytes in rows, each as a PNG would have it: by the one of its five filters that leaves the least, or all by one where that comes out smaller"""
    import deflate
    c = a.astype(np.int16)
    up = np.vstack([np.zeros((1, c.shape[1]), np.int16), c[:-1]])
    left, corner = (np.hstack([np.zeros((c.shape[0], 1), np.int16), q[:, :-1]]) for q in (c, up))
    p = left + up - corner
    d, e, f = np.abs(p - left), np.abs(p - up), np.abs(p - corner)
    guess = [np.zeros_like(c), left, up, (left + up) >> 1, np.where((d <= e) & (d <= f), left, np.where(e <= f, up, corner))]
    ways = [((c - q) & 255).astype(np.uint8) for q in guess]
    least = np.stack([np.abs(q.astype(np.int8).astype(np.int32)).sum(1) for q in ways]).argmin(0)
    tries = [np.where((least == k)[:, None], q, 0) for k, q in enumerate(ways)]
    tries = [(least, sum(tries))] + [(np.full(len(c), k), ways[k]) for k in (0, 1, 4)]
    return min((bytes(deflate.zlib_compress(np.hstack([k[:, None].astype(np.uint8), q]).tobytes(), 12)) for k, q in tries), key=len)


def above(o, z, west, north, m, work):
    """The packs of it"""
    files = [f for q in o.above for f in (sorted(glob.glob(os.path.join(glob.escape(q), "*.tif*"))) if os.path.isdir(q) else [q])]
    a, packs, wrote = standing(z, west, north, files, work), {}, {}
    print("what stands on it: %.1f km2, to %.0f m" % (sum(np.count_nonzero(a[i:i + 2048]) for i in range(0, len(a), 2048)) / 1e6, max(float(a[i:i + 2048].max()) for i in range(0, len(a), 2048))),
          file=sys.stderr, flush=True)
    half = (STANDS[1:] + STANDS[:-1]) / 2
    have = set()
    for p in glob.glob(os.path.join(o.out, "*.sq")):
        with open(p, "rb") as f:
            b = f.read(12)
            have |= {q[:3] for q in ROW.iter_unpack(f.read(struct.unpack_from("<I", b, 8)[0] * ROW.size))}
    for level in range(UP_TO + 1):
        s, side = 1 << level, CELLS << level
        for _, c, r in sorted(q for q in have if q[0] == level):
            x, y = m.corner(level, c, r)
            j, i = (x - west) // s - EDGE, (north - y - side) // s - EDGE
            here = np.zeros((S, S), np.float32)
            a0, a1, b0, b1 = max(i, 0), min(i + S, a.shape[0]), max(j, 0), min(j + S, a.shape[1])
            if a0 < a1 and b0 < b1:
                here[a0 - i:a1 - i, b0 - j:b1 - j] = a[a0:a1, b0:b1]
            here[here < 0.2] = 0    # (what a coarser size of cell has of a house it only has a corner of)
            code = np.searchsorted(half, here).astype(np.uint8)
            if not code.any():
                continue
            data = rows_of(code)
            packs.setdefault("top" if level > PACK else "%d_%d" % (c >> (PACK - level), r >> (PACK - level)), []).append((level, c, r, 0.0, float(STANDS[code.max()]), data))
            wrote.setdefault(level, []).append(len(data))
        if level in wrote:
            print("level %d: %d squares with something on them, %.1f MB" % (level, len(wrote[level]), sum(wrote[level]) / 1e6), file=sys.stderr, flush=True)
        if level < UP_TO:
            a = coarser(a, np.zeros((1, 1), np.uint8))[0]
    for name, squares in packs.items():
        stored(os.path.join(o.out, name + ".up"), MAGIC_UP, squares)
    print("%d squares in %d packs, %.1f MB" % (sum(map(len, wrote.values())), len(packs), sum(map(sum, wrote.values())) / 1e6), file=sys.stderr)


def stored(path, magic, squares):
    """A pack: which squares are in it and where, and then they themselves"""
    at, index = len(magic) + 4 + ROW.size * len(squares), []
    for level, c, r, lo, hi, data in squares:
        index.append(ROW.pack(level, c, r, 0, lo, hi, at, len(data)))
        at += len(data)
    with open(path, "wb") as f:
        f.write(magic + struct.pack("<I", len(squares)) + b"".join(index) + b"".join(q[5] for q in squares))


def make(o):
    with open(o.area, encoding="utf-8") as f:
        area = json.load(f)
    files = [f for q in o.files for f in (sorted(glob.glob(os.path.join(glob.escape(q), "*.tif*"))) if os.path.isdir(q) else [q])]
    m = Map(o.map)
    there = os.path.exists(os.path.join(o.out, "ground.json"))
    if there and not o.above:
        raise SystemExit("that folder has an area already: adding to one isn't written yet")
    kept = tempfile.TemporaryDirectory(prefix="ground-", dir=o.work)        # (goes with the program)
    work = kept.name
    z, west, north = heights(files, work, (m.x, m.y))
    if there:
        above(o, z, west, north, m, work)
        return
    rows, cols, n, lo, hi = np.zeros(z.shape[0], bool), np.zeros(z.shape[1], bool), 0, np.inf, -np.inf
    for i in range(0, z.shape[0], 2048):
        a = np.asarray(z[i:i + 2048])
        ok = np.isfinite(a)
        rows[i:i + 2048], n = ok.any(1), n + int(ok.sum())
        cols |= ok.any(0)
        if ok.any():
            lo, hi = min(lo, float(np.nanmin(a))), max(hi, float(np.nanmax(a)))
    rows, cols = np.flatnonzero(rows), np.flatnonzero(cols)
    box = [west + int(cols[0]), north - int(rows[-1]), west + int(cols[-1]), north - int(rows[0])]
    print("ground: %.1f km2, %.1f to %.1f m, in %s" % (n / 1e6, lo, hi, box), file=sys.stderr, flush=True)
    k = np.full(z.shape, GROUND, np.uint8)
    if o.water:
        k[waters(z, west, north, o.water) > 0] = WATER
    beyond = Round(z, west, north, m)
    v = np.asarray(z[::8, ::8])
    v = v[np.isfinite(v)]
    by, ends = np.percentile(v, LOWER), np.percentile(v, (LOWER[0], LOWER[-1]))
    rises = [round(float(q), 1) for q in (by + np.linspace(*ends, len(LOWER))) / 2]
    packs, over, wrote, first = {}, {}, {}, z
    for level in range(TOP + 1):
        s, side = 1 << level, CELLS << level
        for c in range((box[0] - m.x) // side, (box[2] - m.x) // side + 1):
            for r in range((box[1] - m.y) // side, (box[3] - m.y) // side + 1):
                x, y = m.corner(level, c, r)
                j, i = (x - west) // s - EDGE, (north - y - side) // s - EDGE          # the square's first column and row, on ours
                here = np.full((S, S), np.nan, np.float32)
                kinds = np.zeros((S, S), np.uint8)
                a0, a1, b0, b1 = max(i, 0), min(i + S, z.shape[0]), max(j, 0), min(j + S, z.shape[1])
                if a0 < a1 and b0 < b1:
                    here[a0 - i:a1 - i, b0 - j:b1 - j] = z[a0:a1, b0:b1]
                    kinds[a0 - i:a1 - i, b0 - j:b1 - j] = k[a0:a1, b0:b1]
                got = np.isfinite(here)
                share = got[EDGE:EDGE + CELLS, EDGE:EDGE + CELLS].mean()
                if share <= LEAST.get(level, 0) or not share:
                    continue
                ux, uy = np.meshgrid(x + s * (np.arange(S) - float(EDGE)), y + side - s * (np.arange(S) - float(EDGE)))
                if (level, c, r) in m.rows:
                    h, kind = (v.copy() for v in m.square(level, c, r))
                    with open(m.path(level, c, r), "rb") as f:
                        over["t/%d_%d_%d.png" % (level, c, r)] = hashlib.sha256(f.read()).hexdigest()
                else:
                    h, kind = m.at(ux, uy, max(level + 1, 5))
                h = np.where(got, here + LIFT, h + np.where(got, 0, beyond.bend(ux, uy)))
                kind = np.where(got, kinds, kind)
                if not np.isfinite(h).all():
                    raise SystemExit("no height somewhere in %d_%d_%d" % (level, c, r))
                lo, hi = float(h.min()), float(h.max())
                st, of = m.scale(level, lo, hi)
                fine = level < 3 and st < STEP
                v = np.rint((h + of) / (STEP if fine else st)).astype(np.int64) * (round(STEP / st) if fine else 1)
                data = packed(v, kind)
                name = "top" if level > PACK else "%d_%d" % (c >> (PACK - level), r >> (PACK - level))
                packs.setdefault(name, []).append((level, c, r, lo, hi, data))
                wrote.setdefault(level, []).append(len(data))
        print("level %d: %d squares, %.1f MB" % (level, len(wrote[level]), sum(wrote[level]) / 1e6), file=sys.stderr, flush=True)
        if level < TOP:
            z, k = coarser(z, k)
    os.makedirs(o.out, exist_ok=True)
    for name, squares in packs.items():
        stored(os.path.join(o.out, name + ".sq"), MAGIC, squares)
    one = dict(area, box=box, colours=[[h, c] for h, c in zip(rises, COLOURS)])
    with open(os.path.join(o.out, "ground.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps({"areas": [one], "over": over}, ensure_ascii=False, indent=1) + "\n")
    print("%d squares in %d packs, %.1f MB" % (sum(map(len, wrote.values())), len(packs), sum(map(sum, wrote.values())) / 1e6), file=sys.stderr)
    if o.above:
        above(o, first, west, north, m, work)


def listed(out, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit("the whole number of the commit that has it")
    files = {}
    for p in sorted(p for of in ("sq", "up", "is") for p in glob.glob(os.path.join(out, "*." + of))) + [os.path.join(out, "ground.json")]:
        with open(p, "rb") as f:
            b = f.read()
        files[os.path.basename(p)] = [len(b), hashlib.sha256(b).hexdigest()]
    rows = ",\n  ".join("%s: %s" % (json.dumps(n), json.dumps(v)) for n, v in files.items())
    with open(os.path.join(out, "ground.json"), encoding="utf-8") as f:
        over = ",\n  ".join("%s: %s" % (json.dumps(n), json.dumps(v)) for n, v in sorted(json.load(f)["over"].items()))      # (tests/test_ground.py: the map still has those)
    print('{\n "repo": "cheeseoverdose/tropo-pi",\n "commit": "%s",\n "folder": "%s",\n "files": {\n  %s\n },\n "over": {\n  %s\n }\n}' %
          (commit, os.path.basename(os.path.normpath(out)), rows, over))


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("out")
    a.add_argument("map", nargs="?")
    a.add_argument("area", nargs="?")
    a.add_argument("files", nargs="*")
    a.add_argument("--water", help="LINZ's outlines of rivers and lakes, as tools/topo/fetch.py leaves them")
    a.add_argument("--above", nargs="+", default=[], help="the same survey's heights of what stands on the ground")
    a.add_argument("--list", metavar="COMMIT")
    a.add_argument("--work", help="where the heights are kept meanwhile: some 10 bytes for each square metre")
    o = a.parse_args()
    if o.list:
        listed(o.out, o.list)
    elif o.files:
        make(o)
    else:
        a.error("the map's folder, the area, and the files of heights")
