#!/usr/bin/env python3
# points.py - a laser survey's own points, put on the 3D map's grid: what finer.py tells trees from buildings by, and makes squares of half a metre of. LINZ's grids stop at a height
# every metre and say nothing of what was hit; the points are 24 to a square metre round Hamilton, and each says what it lay on: ground, a roof, leaves, water, a bridge.
#
#   points.py OUT MAP SURVEY [--fine SQUARES.json]     OUT: a folder of its own, some 3 MB for each sheet of points; MAP: the map's folder (tropo-pi, branch map-3d); SURVEY: its name on
#                                                      OpenTopography, NZ23_Hamilton; SQUARES.json: {"squares": [[column, row], ...]}, the squares of level 0 in which a cell is half a
#                                                      metre wide, and not a metre
#
# The sheets (480 x 720 m, as LINZ cuts them) are fetched from OpenTopography's open bucket one after another, and none is kept: 42 GB for the 428 km² round Hamilton, and a good half
# hour. What is kept of one: of each cell the mean of its ground (classes 2 and 11), the top of its building (6, and 17, a bridge), of its trees (3, 4 and 5) and of what is neither (1),
# its water (9), and how many points each of those has. It starts where it was when it is started again.
#
# The points of 2023 are CC BY 4.0: Hamilton City Council and LINZ, by way of OpenTopography.
#
# Needs numpy, numba, laspy with lazrs, rasterio and zstandard.

import argparse
import concurrent.futures as futures
import json
import multiprocessing
import os
import re
import sys
import threading
import time
import urllib.parse
import urllib.request

import numpy as np

URL = "https://opentopography.s3.sdsc.edu/pc-bulk"
CELLS, NONE = 512, -32768
LAYERS = "gbvow"                    # ground, building, trees (vegetation), other, water: of each a height in cm and a count
SHEET = re.compile(r"_([A-Z]{2})(\d\d)_\d+_\d+_(\d\d)(\d\d)\.laz$")
# Where sheets of 1 : 1000 are, by one of them: that of row 28 and column 06 on sheet BD34 of 1 : 50,000, which is 24 x 36 km
KNOWN = ("BD", 34, 28, 6, 1806400, 5818560)


def corner(folder):
    with open(os.path.join(folder, "about.json"), encoding="utf-8") as f:
        w = json.load(f)["world"]
    return w["x"] + w["from"], w["y"] + w["from"]


def listed(survey):
    """[(name, bytes)] of its sheets"""
    out, go_on = [], None
    while True:
        q = {"list-type": "2", "prefix": survey + "/", "max-keys": "1000"}
        if go_on:
            q["continuation-token"] = go_on
        with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(q), timeout=90) as r:
            x = r.read().decode()
        out += [(k, int(n)) for k, n in re.findall(r"<Contents><Key>([^<]+\.laz)</Key>.*?<Size>(\d+)</Size>", x, re.S)]
        m = re.search(r"<NextContinuationToken>([^<]+)<", x)
        if not m:
            return out
        go_on = m.group(1)


def near(name, x0, y0, fine):
    """Whether a sheet lies on one of the squares of half a metre, or right beside one"""
    from rasterio.warp import transform_bounds
    a, b, r, c = SHEET.search(name).groups()
    x = KNOWN[4] + (int(c) - KNOWN[3]) * 480 + (int(b) - KNOWN[1]) * 24000
    y = KNOWN[5] - (int(r) - KNOWN[2]) * 720 - (ord(a[1]) - ord(KNOWN[0][1])) * 36000
    u = transform_bounds(2193, 32760, x, y - 720, x + 480, y, densify_pts=5)
    i, j, k, l = (int(v // CELLS) for v in (u[0] - x0 - 6, u[1] - y0 - 6, u[2] - x0 + 6, u[3] - y0 + 6))                        # noqa: E741
    return any((c, r) in fine for c in range(i, k + 1) for r in range(j, l + 1))


def _made():
    """The sums, as machine code: made once in each process"""
    import numba

    @numba.njit
    def tops(i, j, z, w, h):        # the mean of those points of a cell that are within half a metre of its highest
        high, s, n, m = np.full((h, w), -1e9, np.float32), np.zeros((h, w), np.float32), np.zeros((h, w), np.uint16), np.zeros((h, w), np.uint16)
        for k in range(len(z)):
            m[j[k], i[k]] += 1
            if z[k] > high[j[k], i[k]]:
                high[j[k], i[k]] = z[k]
        for k in range(len(z)):
            if z[k] > high[j[k], i[k]] - 0.5:
                s[j[k], i[k]] += z[k]
                n[j[k], i[k]] += 1
        return s, n, m

    @numba.njit
    def most(i, j, z, w, h):
        s, m = np.full((h, w), -1e9, np.float32), np.zeros((h, w), np.uint16)
        for k in range(len(z)):
            m[j[k], i[k]] += 1
            if z[k] > s[j[k], i[k]]:
                s[j[k], i[k]] = z[k]
        return s, np.minimum(m, 1), m

    @numba.njit
    def mean(i, j, z, w, h):
        s, m = np.zeros((h, w), np.float64), np.zeros((h, w), np.uint16)
        for k in range(len(z)):
            s[j[k], i[k]] += z[k]
            m[j[k], i[k]] += 1
        return s, m, m
    return tops, most, mean


def put(path, out, x0, y0, res):
    """A sheet's points on the grid, whose cells are res wide and lie round each whole res from x0, y0"""
    import laspy
    import zstandard
    from laspy import DecompressionSelection as D
    from rasterio.warp import transform
    global SUMS
    if "SUMS" not in globals():
        SUMS = _made()
    tops, most, mean = SUMS
    with laspy.open(path, laz_backend=laspy.LazBackend.Lazrs, decompression_selection=D.XY_RETURNS_CHANNEL | D.Z | D.CLASSIFICATION) as f:
        las = f.read()
    os.remove(path)
    kind, first = np.asarray(las.classification), np.asarray(las.return_number) <= 1
    x, y, z = (np.asarray(v, np.float64) for v in (las.x, las.y, las.z))
    # New Zealand's own grid to UTM 60 south: a curve of the third order through points that are worked out exactly, good to under a millimetre over a sheet
    cx, cy, g = (x.min() + x.max()) / 2, (y.min() + y.max()) / 2, np.linspace(-1, 1, 7)
    gx, gy = (v.ravel() for v in np.meshgrid(g, g))
    terms = lambda a, b: [np.ones_like(a), a, b, a * a, a * b, b * b, a ** 3, a * a * b, a * b * b, b ** 3]                     # noqa: E731
    exact, flat = transform("EPSG:2193", "EPSG:32760", list(cx + 400 * gx), list(cy + 400 * gy)), np.stack(terms(gx, gy), 1)
    at, all_ = [], terms((x - cx) / 400, (y - cy) / 400)
    for v, from_ in zip(exact, (x0, y0)):
        v = np.array(v)
        q = np.linalg.lstsq(flat, v - v.mean(), rcond=None)[0]
        if np.abs(flat @ q + v.mean() - v).max() > 0.001:
            raise SystemExit("%s: its place doesn't come out right" % path)
        at.append(np.floor((sum(a * b for a, b in zip(q, all_)) + v.mean() - from_) / res + 0.5).astype(np.int32))
    i, j = at
    i0, j0 = int(i.min()), int(j.min())
    i -= i0
    j -= j0
    w, h, z = int(i.max()) + 1, int(j.max()) + 1, z.astype(np.float32)
    raw = []
    for on, how in (((kind == 2) | (kind == 11), mean), (((kind == 6) | (kind == 17)) & first, tops), ((kind >= 3) & (kind <= 5) & first, most), ((kind == 1) & first, most), (kind == 9, mean)):
        s, n, many = how(i[on], j[on], z[on], w, h)
        raw += [np.where(n > 0, np.round(s / np.maximum(n, 1) * 100), NONE).astype(np.int16), np.minimum(many, 255).astype(np.uint8)]
    head = json.dumps({"i0": i0, "j0": j0, "w": w, "h": h, "res": res}).encode().ljust(512)
    with open(out + ".part", "wb") as f:
        f.write(head + zstandard.ZstdCompressor(level=4).compress(b"".join(a.tobytes() for a in raw)))
    os.replace(out + ".part", out)
    return len(kind)


class Points:
    """What is kept of them, read back by windows: rows run from the north, as in the map's squares"""

    def __init__(self, folder):
        self.sheets, self.had = [], {}
        for n in sorted(os.listdir(folder)):
            if "." not in n:
                with open(os.path.join(folder, n), "rb") as f:
                    self.sheets.append((os.path.join(folder, n), json.loads(f.read(512))))

    def sheet(self, path, q):
        import zstandard
        if path not in self.had:
            if len(self.had) > 30:
                self.had.pop(next(iter(self.had)))
            with open(path, "rb") as f:
                f.seek(512)
                b = zstandard.ZstdDecompressor().decompress(f.read())
            n, at, out = q["w"] * q["h"], 0, {}
            for k in LAYERS:
                out[k] = np.frombuffer(b, np.int16, n, at).reshape(q["h"], q["w"])
                out[k + "n"] = np.frombuffer(b, np.uint8, n, at + 2 * n).reshape(q["h"], q["w"])
                at += 3 * n
            self.had[path] = out
        return self.had[path]

    def window(self, res, i0, j0, w, h):
        """Of the sheets with that cell: {g, b, v, o: heights in metres (nan: none), gn, bn, vn, on, wn: how many points}; i0, j0: its south-west corner, in cells. None: there is nothing"""
        s, n, some = {}, {k: np.zeros((h, w), np.float32) for k in LAYERS}, False
        for k in "gb":
            s[k] = np.zeros((h, w), np.float32)
        for k in "vo":
            s[k] = np.full((h, w), -1e9, np.float32)
        for path, q in self.sheets:
            a0, a1, b0, b1 = max(i0, q["i0"]), min(i0 + w, q["i0"] + q["w"]), max(j0, q["j0"]), min(j0 + h, q["j0"] + q["h"])
            if q["res"] != res or a0 >= a1 or b0 >= b1:
                continue
            some, t = True, self.sheet(path, q)
            here, to = np.s_[b0 - q["j0"]:b1 - q["j0"], a0 - q["i0"]:a1 - q["i0"]], np.s_[b0 - j0:b1 - j0, a0 - i0:a1 - i0]
            for k in LAYERS:
                m = t[k + "n"][here].astype(np.float32)
                if k in "gb":           # (along its edges two sheets have points of the same cell)
                    s[k][to] += np.where(m > 0, t[k][here] / 100.0 * m, 0)
                elif k in "vo":
                    s[k][to] = np.where(m > 0, np.maximum(s[k][to], t[k][here] / 100.0), s[k][to])
                n[k][to] += m
        if not some:
            return None
        out = {k + "n": n[k][::-1] for k in LAYERS}
        with np.errstate(all="ignore"):
            for k in "gb":
                out[k] = np.where(n[k] > 0, s[k] / n[k], np.nan)[::-1]
            for k in "vo":
                out[k] = np.where(n[k] > 0, s[k], np.nan)[::-1]
        return out

    def metres(self, i0, j0, w, h):
        """The same for every whole metre, out of both kinds: a metre's cell is the half metre on it and half of those on either side"""
        import warnings
        a, b = self.window(1.0, i0, j0, w, h), self.window(0.5, 2 * i0 - 1, 2 * j0 - 1, 2 * w + 2, 2 * h + 2)
        if b is None:
            return a
        r = {}
        nine = lambda q: np.stack([q[y:y + 2 * h:2, x:x + 2 * w:2] for y in (0, 1, 2) for x in (0, 1, 2)])                     # noqa: E731
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for k in "gb":
                n, v = nine(b[k + "n"]).sum(0), nine(np.nan_to_num(b[k]) * b[k + "n"]).sum(0)
                r[k], r[k + "n"] = np.where(n > 0, v / np.maximum(n, 1), np.nan), n
            for k in "vo":
                r[k], r[k + "n"] = np.nanmax(nine(b[k]), 0), nine(b[k + "n"]).sum(0)
        r["wn"] = nine(b["wn"]).sum(0)
        if a is not None:
            for k in "gbvo":
                more = a[k + "n"] >= r[k + "n"]
                r[k], r[k + "n"] = np.where(more, a[k], r[k]), np.maximum(a[k + "n"], r[k + "n"])
        return r


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out")
    p.add_argument("map")
    p.add_argument("survey")
    p.add_argument("--fine")
    o = p.parse_args()
    os.makedirs(o.out, exist_ok=True)
    x0, y0 = corner(o.map)
    fine = set()
    if o.fine:
        with open(o.fine, encoding="utf-8") as f:
            fine = {tuple(q) for q in json.load(f)["squares"]}
    every = listed(o.survey)
    todo = [(k, n, 0.5 if near(k, x0, y0, fine) else 1.0) for k, n in every if not os.path.exists(os.path.join(o.out, os.path.basename(k)[:-4]))]
    print("%d of %d sheets to fetch, %.1f GB" % (len(todo), len(every), sum(q[1] for q in todo) / 1e9), file=sys.stderr, flush=True)
    room, start, done = threading.Semaphore(20), time.time(), 0

    def fetch(q):
        room.acquire()
        path = os.path.join(o.out, os.path.basename(q[0]))
        for k in range(6):
            try:
                with urllib.request.urlopen(URL + "/" + q[0], timeout=120) as r, open(path, "wb") as f:
                    while b := r.read(1 << 20):
                        f.write(b)
                if os.path.getsize(path) == q[1]:
                    return path, q[2]
            except OSError as e:
                print(q[0], repr(e)[:120], file=sys.stderr, flush=True)
            time.sleep(3 + 5 * k)
        raise SystemExit("it doesn't come: " + q[0])
    with futures.ThreadPoolExecutor(14) as net, futures.ProcessPoolExecutor(mp_context=multiprocessing.get_context("spawn")) as cpu:
        jobs = []
        for f in futures.as_completed([net.submit(fetch, q) for q in todo]):
            path, res = f.result()
            jobs.append(cpu.submit(put, path, path[:-4], x0, y0, res))
            jobs[-1].add_done_callback(lambda _: room.release())
        for j in futures.as_completed(jobs):
            done += j.result()
    print("%.0f million points, %.0f s" % (done / 1e6, time.time() - start), file=sys.stderr)


if __name__ == "__main__":
    main()
