#!/usr/bin/env python3
# finer.py - out of a laser survey's own points (points.py), for the ground that make.py made: which of what stands on it is a building and which a tree; and squares of half a metre.
#
#   finer.py kinds GROUND MAP POINTS                         a file .is beside each .up of GROUND, the folder that make.py made
#   finer.py half OUT GROUND MAP POINTS SQUARES.json         the squares of level -1, half a metre to a cell, in the place of each square of level 0 in that list: .sq, .up and .is
#   (both: --many N   so many at once; they start where they were when they are started again)
#
# Round Hamilton the heights are LINZ's of November 2025 and the points those of November 2023, the newest there are. So the points say what each thing is, and how it looks from
# close by, and the heights what stands there now: a house that is gone is left out, one that was built since comes from the heights (it is even where a tree is rough), and so does a
# tree that came up since. The ground's own height is that of 2025, and what the points have that is finer than a metre is added to it: a kerb's edge, a drain.
#
# .is is laid out as .up is ("TROPOIS1", a byte to a cell, in rows as a PNG has them): 0 for a tree, 1 for a building, as high as .up says; and from 2 on a roof that a tree hangs over:
# how high that is, as a byte of .up says it (make.py, STANDS). So the buildings can be shown without the trees, and the other way round. What is neither, a car, a fence, a
# bridge, counts as a building.
#
# Needs numpy, numba, scipy, Pillow, deflate and what points.py does.

import argparse
import concurrent.futures as futures
import glob
import io
import json
import multiprocessing
import os
import pickle
import struct
import sys
import time
import zlib

import numpy as np
from scipy.ndimage import binary_closing, binary_dilation, binary_opening, distance_transform_edt, gaussian_filter, label, maximum_filter, median_filter, uniform_filter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make  # noqa: E402
import points  # noqa: E402

C, E, S, LIFT = make.CELLS, make.EDGE, make.S, make.LIFT
MAGIC = b"TROPOIS1"
BETWEEN = (make.STANDS[1:] + make.STANDS[:-1]) / 2
THREE = np.ones((3, 3))


class Packs:
    """The ground as it is, and what stands on it: squares side by side"""

    def __init__(self, folder, map_):
        self.m, self.had, self.at = make.Map(map_), {}, {"sq": {}, "up": {}}
        for kind, rows in self.at.items():
            for path in glob.glob(os.path.join(glob.escape(folder), "*." + kind)):
                with open(path, "rb") as f:
                    f.seek(8)
                    n, = struct.unpack("<I", f.read(4))
                    for q in make.ROW.iter_unpack(f.read(n * make.ROW.size)):
                        rows[q[:3]] = (path, q[6], q[7], q[4], q[5])

    def read(self, kind, key):
        if (kind, key) not in self.had:
            if len(self.had) > 400:
                self.had.clear()
            path, at, n, lo, hi = self.at[kind][key]
            with open(path, "rb") as f:
                f.seek(at)
                b = f.read(n)
            if kind == "up":
                got = unrow(zlib.decompress(b))
            else:
                from PIL import Image
                v, k = make.unpack(np.asarray(Image.open(io.BytesIO(b))))
                st, of = self.m.scale(key[0], lo, hi)
                got = np.where(v == 65535, np.nan, v * st - of).astype(np.float32), k
            self.had[kind, key] = got
        return self.had[kind, key]

    def mosaic(self, kind, c0, r0, n, margin):
        """n x n squares of level 0 and so many cells round them, the northernmost row first. sq: heights and kinds; up: how high what stands there is, in metres"""
        side = n * C + 2 * margin
        a = np.full((side, side), np.nan, np.float32) if kind == "sq" else np.zeros((side, side), np.uint8)
        k = np.zeros((side, side), np.uint8)
        for c in range(c0 - 1, c0 + n + 1):
            for r in range(r0 - 1, r0 + n + 1):
                if (0, c, r) not in self.at[kind]:
                    continue
                x, y = (c - c0) * C + margin, (r0 + n - 1 - r) * C + margin
                x0, x1, y0, y1 = max(x, 0), min(x + C, side), max(y, 0), min(y + C, side)
                if x0 < x1 and y0 < y1:
                    of, to = np.s_[E + y0 - y:E + y1 - y, E + x0 - x:E + x1 - x], np.s_[y0:y1, x0:x1]
                    got = self.read(kind, (0, c, r))
                    if kind == "sq":
                        a[to], k[to] = got[0][of], got[1][of]
                    else:
                        a[to] = got[of]
        return (a, k) if kind == "sq" else make.STANDS[a].astype(np.float32)


def unrow(b):
    """A square's bytes out of its rows (make.rows_of())"""
    import numba
    global _unrow
    if "_unrow" not in globals():
        @numba.njit
        def _unrow(raw, s):
            out = np.zeros((s, s), np.uint8)
            for y in range(s):
                f = raw[y * (s + 1)]
                for x in range(s):
                    a, t, c = int(out[y, x - 1]) if x else 0, int(out[y - 1, x]) if y else 0, int(out[y - 1, x - 1]) if x and y else 0
                    q = a + t - c
                    d, e, g = abs(q - a), abs(q - t), abs(q - c)
                    p = 0 if f == 0 else a if f == 1 else t if f == 2 else (a + t) >> 1 if f == 3 else (a if d <= e and d <= g else t if e <= g else c)
                    out[y, x] = (int(raw[y * (s + 1) + 1 + x]) + p) & 255
            return out
    return _unrow(np.frombuffer(b, np.uint8), S)


# --- What stands there ---------------------------------------------------------------------------------------------------------
def spread(a, ok, s):
    """What is missing, out of what there is round it; and how much of that there is"""
    w = gaussian_filter(ok.astype(np.float32), s)
    return gaussian_filter(np.where(ok, a, 0).astype(np.float32), s) / np.maximum(w, 1e-4), w


def even(u):
    """(on metres) Where a surface is as a roof is, and not rough all over, as a tree is"""
    bent = np.abs(4 * u - np.roll(u, 1, 0) - np.roll(u, -1, 0) - np.roll(u, 1, 1) - np.roll(u, -1, 1)) > 0.45
    return uniform_filter(bent.astype(np.float32), 5) < 0.42


def larger(m, least):
    q, n = label(m)
    big = np.bincount(q.ravel(), minlength=n + 1) >= least
    big[0] = False
    return big[q]


def found(u, g, p, m):
    """What the points have, over the ground g, of what still stands there (u: how high that is now), m cells to a metre: (buildings, how high each is, trees, how high, how much of what
    is round each cell is trees)"""
    hb = p["b"] + LIFT - g
    there = np.isfinite(hb) & (hb > 0.8)
    b = binary_closing(np.pad(there, 3 * m), np.ones((3, 3) if m == 1 else (5, 5)))[3 * m:-3 * m, 3 * m:-3 * m]
    b = larger(b, 5 * m * m)
    hb = np.where(there, hb, spread(np.nan_to_num(hb), there, 1.0)[0])
    # (gone since: over more than half of it nothing like it stands there now)
    lost, (q, n) = maximum_filter(u, 2 * m + 1) < 0.5 * hb, label(larger(b, 1))
    share = np.bincount(q.ravel(), lost.ravel(), n + 1) / np.maximum(1, np.bincount(q.ravel(), minlength=n + 1))
    b &= ~(share > 0.5)[q]
    hv = p["v"] + LIFT - g
    v = np.isfinite(hv) & (hv > 0.4)
    return b, np.where(b, hb, 0).astype(np.float32), v, np.where(v, hv, 0).astype(np.float32), uniform_filter(v.astype(np.float32), 3 * m)


def newer(u, b, leaves):
    """(on metres) Buildings that weren't there when the points were taken: even, over 1.8 m high, and nothing of them in the points"""
    n = larger(binary_opening((u > 1.8) & even(u) & ~binary_dilation(b) & (leaves < 0.45), THREE), 12)
    return binary_dilation(n, THREE) & (u > 0.4) & ~b & (leaves < 0.7)


def what(u, g, p):
    """(on metres) -> what each cell is: 0 a tree or nothing, 1 a building, 2 a roof under a tree; and how high the building there is"""
    b, hb, v, hv, leaves = found(u, g, p, 1)
    n, on, e = newer(u, b, leaves), u > 0, even(u)
    over = b & (u > hb + 1.2) & (leaves > 0.3)
    beside = binary_dilation(b | n, THREE) & on & (leaves < 0.34)
    other = on & ~b & (leaves < 0.2) & (e | (np.nan_to_num(p["on"]) > 0))
    w = np.where(over, 2, np.where((b | n | beside | other) & on, 1, 0))
    share = uniform_filter((w == 1).astype(np.float32), 3) / np.maximum(uniform_filter(on.astype(np.float32), 3), 1e-3)        # (a speck of the one in the midst of the other)
    w = np.where((w == 0) & (share > 0.7) & on, 1, np.where((w == 1) & (share < 0.3), 0, w))
    return w, np.where(w == 2, hb, np.where(w == 1, u, 0))


# --- Half a metre -----------------------------------------------------------------------------------------------------------------
def twice(a):
    """Heights at every half metre from those at whole ones: n of them become 2n, the first the same one"""
    k = np.arange(-2, 4) - 0.5
    w = np.sinc(k) * np.sinc(k / 3)
    for axis in (0, 1):
        n, shape = a.shape[axis], list(a.shape)
        half = sum(np.float32(q) * np.take(a, np.clip(np.arange(n) + i, 0, n - 1), axis) for i, q in zip(range(-2, 4), w / w.sum()))
        shape[axis] *= 2
        a = np.stack([a, half], axis + 1).reshape(shape)
    return a


def ground(g, wet, p):
    """What the points have that is finer than g, put on it: where they say the same of the whole, and not on water"""
    r = p["g"] + LIFT - g
    ok = np.isfinite(r) & (np.abs(r) < 0.45) & ~wet
    low, w = spread(np.nan_to_num(r), ok, 4)
    r = np.where(ok, r, low)
    low = gaussian_filter(r, 3)
    d = gaussian_filter(r - low, 0.6)
    d = np.sign(d) * np.maximum(0, np.abs(d) - 0.022)           # (less than that is the laser's own noise)
    return g + np.where(wet, 0, d * np.clip((w - 0.15) / 0.25, 0, 1) * np.clip((0.3 - np.abs(low)) / 0.1, 0, 1)).astype(np.float32)


def tops(u1, g, p):
    """What stands on that ground, every half metre: how high, what it is (as in what()), and how high the building there is. u1: how high it is on metres"""
    two, big = np.ones((2, 2)), np.ones((3, 3))
    u, smooth = np.kron(u1, two).astype(np.float32), twice(u1)
    b, hb, v, hv, leaves = found(u, g, p, 2)
    most = maximum_filter(u, 5)
    # Trees: as the points have them, where one still stands and no higher than that by much; and what has come up since
    full = binary_closing(np.pad(v & (hv > 1.5), 3), big)[3:-3, 3:-3] & ~v
    hv, v = np.where(full, uniform_filter(maximum_filter(hv, 3), 3), hv), v | full
    t = np.where(v & (most >= 0.4), np.minimum(hv, most + 1), 0)
    of = lambda a, how: how(a.reshape(a.shape[0] // 2, 2, -1, 2), (1, 3))                                                     # noqa: E731
    n, e = np.kron(newer(u1, of(b, np.max), of(leaves, np.mean)), two) > 0, np.kron(even(u1), two) > 0
    # Buildings: as the points have them; and as the heights do where one was built, or is another now
    other = larger(binary_opening(b & e & (np.abs(u - hb) > 1.2) & (u > 1.8) & (leaves < 0.4), np.ones((5, 5))), 48)
    hb = np.where(n, np.maximum(smooth, 0.4), np.where(other, smooth, hb))
    b |= n
    t = np.where(~b & ~e & (u > t + 1.5) & (u > 1), smooth, t)
    small = np.where(~b & (t < 0.4) & (u >= 0.4) & ~binary_dilation(b, iterations=2), u, 0)
    # (the noise of leaves goes, as much of it as isn't to be seen; and single cells that stick out of a roof)
    tm, hm = median_filter(t, 3), median_filter(hb, 3)
    t = np.round(np.where(t > 0, np.where(np.abs(t - tm) > 1, tm, (t + tm) / 2), 0) * 4) / 4
    t[t < 0.4] = 0
    hb = np.where(b, np.maximum(np.where(np.abs(hb - hm) > 0.6, hm, hb), 0.4), 0)
    over = b & (t > hb + 1)
    up = np.where(over, t, np.where(b, hb, np.where(t > 0, t, small)))
    w = np.where(over, 2, np.where(b | ((small > 0) & (t == 0) & (leaves < 0.5)), 1, 0))
    up[up < 0.4] = 0
    q, n = label(up > 0)
    big = np.bincount(q.ravel(), minlength=n + 1) >= 20
    big[0] = True
    up[~big[q]] = 0
    w[up == 0] = 0
    return up.astype(np.float32), w, hb


# --- The two kinds of files --------------------------------------------------------------------------------------------------------------
def opened(o):
    global P, K
    if "P" not in globals():
        P, K = points.Points(o.points), Packs(o.ground, o.map)
    return P, K


def four_km(job):
    """What is what on a square of level 3, metre by metre: kept in the work folder"""
    o, c, r = job
    path, near = os.path.join(o.work, "%d_%d.npz" % (c, r)), 32
    if os.path.exists(path):
        return None
    pts, packs = opened(o)
    w, roof = np.zeros((2, 8 * C, 8 * C), np.uint8)
    for a in range(0, 8, 2):                                    # (a kilometre at a time)
        for b in range(0, 8, 2):
            c0, r0 = 8 * c + a, 8 * r + b
            if not any((0, c0 + i, r0 + j) in packs.at["up"] for i in (0, 1) for j in (0, 1)):
                continue
            g, u = np.nan_to_num(packs.mosaic("sq", c0, r0, 2, near)[0]), packs.mosaic("up", c0, r0, 2, near)
            p = pts.metres(c0 * C - near, r0 * C - near + 1, len(g), len(g))
            if p is None:
                continue
            q, high = what(u, g, p)
            code = np.searchsorted(BETWEEN, high).astype(np.uint8)
            here, to = np.s_[near:near + 2 * C, near:near + 2 * C], np.s_[(6 - b) * C:(8 - b) * C, a * C:(a + 2) * C]
            w[to], roof[to] = np.where(q == 2, np.maximum(code, 2), q)[here], code[here]
    np.savez_compressed(path[:-4] + ".part.npz", what=w, roof=roof)
    os.replace(path[:-4] + ".part.npz", path)
    return "%d_%d: %.2f km2 built" % (c, r, np.count_nonzero(w) / 1e6)


class Metres:
    """Heights that are kept as their numbers, as what coarser() reads so many rows of at a time: a whole area in metres doesn't fit in the memory"""

    def __init__(self, numbers):
        self.of, self.shape = numbers, numbers.shape

    def __getitem__(self, rows):
        return make.STANDS.astype(np.float32)[self.of[rows]]


def kinds(o):
    packs = Packs(o.ground, o.map)
    todo = sorted({(c >> 3, r >> 3) for level, c, r in packs.at["up"] if level == 0})
    os.makedirs(o.work, exist_ok=True)
    with futures.ProcessPoolExecutor(o.many, mp_context=multiprocessing.get_context("spawn")) as pool:
        for n, says in enumerate(pool.map(four_km, [(o, *q) for q in todo])):
            if says:
                print("%d of %d, %s" % (n + 1, len(todo), says), file=sys.stderr, flush=True)
    c0, r0, c1, r1, side = min(q[0] for q in todo), min(q[1] for q in todo), max(q[0] for q in todo) + 1, max(q[1] for q in todo) + 1, 8 * C
    w, roof = (np.memmap(os.path.join(o.work, n), np.uint8, "w+", shape=((r1 - r0) * side, (c1 - c0) * side)) for n in ("what", "roof"))
    for c, r in todo:
        z, to = np.load(os.path.join(o.work, "%d_%d.npz" % (c, r))), np.s_[(r1 - 1 - r) * side:(r1 - r) * side, (c - c0) * side:(c - c0 + 1) * side]
        w[to], roof[to] = z["what"], z["roof"]
    out, high, all_ = {}, None, 0
    for level in range(make.UP_TO + 1):
        # (a coarser cell is what the most of it is, by height)
        if level:
            high = make.coarser(Metres(roof) if high is None else high, np.zeros((1, 1), np.uint8))[0]
        a = high if level else w
        for _, c, r in sorted(q for q in packs.at["up"] if q[0] == level):
            j, i = c * C - c0 * (side >> level) - E, r1 * (side >> level) - (r + 1) * C - E
            here = np.zeros((S, S), a.dtype)
            a0, a1, b0, b1 = max(i, 0), min(i + S, a.shape[0]), max(j, 0), min(j + S, a.shape[1])
            if a0 < a1 and b0 < b1:
                here[a0 - i:a1 - i, b0 - j:b1 - j] = a[a0:a1, b0:b1]
            up = packs.read("up", (level, c, r))
            if level:
                here = here > 0.5 * make.STANDS[up]
            here = np.where(up > 0, here, 0).astype(np.uint8)
            if here.any():
                data = make.rows_of(here)
                name = "top" if level > make.PACK else "%d_%d" % (c >> (make.PACK - level), r >> (make.PACK - level))
                out.setdefault(name, []).append((level, c, r, 0.0, float(here.max()), data))
                all_ += len(data)
    for name, squares in out.items():
        make.stored(os.path.join(o.ground, name + ".is"), MAGIC, squares)
    print("%d files .is, %.1f MB" % (len(out), all_ / 1e6), file=sys.stderr)


def one_half(job):
    """The four squares of half a metre in the place of one of a metre"""
    o, c, r = job
    path, near = os.path.join(o.work, "%d_%d.pickle" % (c, r)), 24
    if os.path.exists(path):
        return 0
    pts, packs = opened(o)
    (g, k), u1 = packs.mosaic("sq", c, r, 1, near), packs.mosaic("up", c, r, 1, near)
    if not np.isfinite(g).all():
        g = g[tuple(distance_transform_edt(~np.isfinite(g), return_distances=False, return_indices=True))]
    g, n, two = twice(g), len(g), np.ones((2, 2), np.uint8)
    k = np.kron(k, two)
    wet = k == make.WATER
    p = pts.window(0.5, 2 * (c * C - near), 2 * (r * C - near) + 1, 2 * n, 2 * n)
    g = ground(g, wet, p)
    up, w, roof = tops(u1, g, p)
    up[wet & (up < 1.5)] = 0
    out = []
    for dj in (0, 1):
        for di in (0, 1):
            at = np.s_[2 * (near - E // 2) + (1 - dj) * C:, 2 * (near - E // 2) + di * C:]
            h, kind, code = g[at][:S, :S], k[at][:S, :S], np.searchsorted(BETWEEN, up[at][:S, :S]).astype(np.uint8)
            under = np.maximum(2, np.searchsorted(BETWEEN, roof[at][:S, :S]))
            q = np.where(code == 0, 0, np.where(w[at][:S, :S] == 2, under, w[at][:S, :S])).astype(np.uint8)
            v = np.rint((h + make.OFFSET) / make.STEP).astype(np.int64) * 2
            out.append(((-1, 2 * c + di, 2 * r + dj), float(h.min()), float(h.max()), make.packed(v, kind), float(make.STANDS[code.max()]), make.rows_of(code) if code.any() else None,
                        make.rows_of(q) if q.any() else None))
    with open(path + ".part", "wb") as f:
        pickle.dump(out, f)
    os.replace(path + ".part", path)
    return 1


def half(o):
    with open(o.squares, encoding="utf-8") as f:
        todo = sorted(tuple(q) for q in json.load(f)["squares"])
    os.makedirs(o.work, exist_ok=True)
    start = time.time()
    with futures.ProcessPoolExecutor(o.many, mp_context=multiprocessing.get_context("spawn")) as pool:
        for n, _ in enumerate(pool.map(one_half, [(o, *q) for q in todo])):
            if n % 20 == 19 or n + 1 == len(todo):
                print("%d of %d, %.0f s" % (n + 1, len(todo), time.time() - start), file=sys.stderr, flush=True)
    packs = {}
    for c, r in todo:
        with open(os.path.join(o.work, "%d_%d.pickle" % (c, r)), "rb") as f:
            for key, lo, hi, sq, top, up, is_ in pickle.load(f):
                name = "%d_%d" % (c >> make.PACK, r >> make.PACK)
                for ending, low, high, data in (("sq", lo, hi, sq), ("up", 0.0, top, up), ("is", 0.0, 1.0, is_)):
                    if data:
                        packs.setdefault((name, ending), []).append((*key, low, high, data))
    os.makedirs(o.out, exist_ok=True)
    for (name, ending), squares in packs.items():
        make.stored(os.path.join(o.out, name + "." + ending), {"sq": make.MAGIC, "up": make.MAGIC_UP, "is": MAGIC}[ending], squares)
    print("%d files, %.1f MB" % (len(packs), sum(len(q[5]) for s in packs.values() for q in s) / 1e6), file=sys.stderr)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="do", required=True)
    for name in ("kinds", "half"):
        q = s.add_parser(name)
        if name == "half":
            q.add_argument("out")
        for a in ("ground", "map", "points") + (("squares",) if name == "half" else ()):
            q.add_argument(a)
        q.add_argument("--many", type=int, default=os.cpu_count())
        q.add_argument("--work", help="where what is done already is kept; beside the points otherwise")
    o = p.parse_args()
    o.work = o.work or os.path.normpath(o.points) + "-" + o.do
    (kinds if o.do == "kinds" else half)(o)
