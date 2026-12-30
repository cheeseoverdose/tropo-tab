#!/usr/bin/env python3
# depths.py - how deep the sea is, for the topo map: areas of what is deeper than so many metres, what dries at low water, and the names of what is in the water and by it. In a file laid
# out as detail.py says, beside its own.
#
#   depths.py --fetch FOLDER           LINZ's laser surveys of the coast (nz-coastal on AWS: flown 2025 and 2026, a height every 10 m here), into FOLDER/coastal
#   depths.py FOLDER MAP OUT [C,R ...] FOLDER: with those, and names.ndjson and land.ndjson, which fetch.py makes; MAP: the 3D sea floor's map (cheeseoverdose/tropo-pi, branch map-3d,
#                                      its folder coromandel-to-tauranga); OUT: app/src/main/assets/sea-depths.twd. Needs numpy, scipy, shapely, contourpy, rasterio and pillow. With
#                                      blocks named, only those, to try it. What is worked out is kept in FOLDER/blocks, and used again: empty that when what works it out has changed
#
# Where there is more than one source: the ships' and the older lasers' surveys that are in the 3D map, else the coastal surveys, else the 3D map's estimates (NIWA's grids, GMRT), which
# are bent over 2 km to meet what was surveyed. Elsewhere nothing is said. A depth counts from chart datum, the sea at its lowest by the tides alone: the lasers' heights are raised by
# what the mean sea stands above it at the nearest port (web/tides.json). Depth lines are there twice over: those of a survey, which are drawn whole, and those of an estimate, which are
# drawn in dashes, as on a chart. An estimate says only of wide flats that they dry. The sea floor is evened out a little, but close in no top of a rock is taken down by it by more than 0.3 m.
# Not for navigation.

import concurrent.futures
import glob
import json
import math
import multiprocessing
import os
import pickle
import re
import sys
import time
import unicodedata
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detail as d  # noqa: E402

AWS = "https://nz-coastal.s3.ap-southeast-2.amazonaws.com/"
REGIONS = ("auckland", "bay-of-plenty", "gisborne", "hawkes-bay", "manawatu-whanganui", "northland", "taranaki", "waikato", "wellington")
BANDS = [2, 5, 10, 20, 30, 50, 100, 200, 500, 1000, 2000]
KNOWN, DRIES, DEEP = 32, 33, 40         # areas: where there is a depth at all; what is dry at chart datum; and + i: deeper than BANDS[i]
SURE, ABOUT, BETWEEN = 0, 4, 1          # lines, each with its depth as its name: a survey's or an estimate's; + BETWEEN: one of those in between, of a survey, for close by
# (the depths that have a line but no colour of their own; and those in between)
ALSO, FINER = [15, 25, 40, 75, 150, 300], [1, 3, 4, 6, 7, 8, 9, 12, 14, 16, 18, 22, 24, 26, 28, 35, 45, 60, 70, 80, 90]
# side of a cell, step of a coordinate, metres a pixel at the most; metres between the depths it is made from, how far a line may be moved, the smallest area, the bands it has, and
# its lines (0: none, 1: the bands', 2: ALSO's too, 3: and FINER's)
LEVELS = [{"cell": 8192, "unit": 2, "upto": 10, "every": 8, "off": 2.5, "least": 900.0, "bands": range(11), "lines": 3},
          {"cell": 8192, "unit": 4, "upto": 40, "every": 16, "off": 5.0, "least": 2500.0, "bands": range(11), "lines": 2},
          {"cell": 65536, "unit": 16, "upto": 260, "every": 64, "off": 25.0, "least": 90000.0, "bands": range(1, 11), "lines": 1},
          {"cell": 131072, "unit": 64, "upto": 5000, "every": 256, "off": 150.0, "least": 2e6, "bands": range(3, 11), "lines": 0}]
BLOCK, EVERY, ROUND = 32768, 8, 320     # what is worked out at once: a side of it, metres between depths, and how many of those more on each side
SHIP, GUESS = (1, 2, 4, 254), (5, 6, 10, 11)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# --- LINZ's coastal surveys --------------------------------------------------------------------------------------------------------------------------------------------------------------

def get(url, tries=6):
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=180) as r:
                return r.read()
        except OSError:
            if k == tries - 1:
                raise
            time.sleep(2 + 2 * k)


def fetch(folder):
    """Each survey's heights at 10 m, and what it says of itself; one that has none at 10 m, at 1 m"""
    to = os.path.join(folder, "coastal")
    os.makedirs(to, exist_ok=True)
    want = []
    for region in REGIONS:
        for s in re.findall(r"<Prefix>([^<]*)</Prefix>", get(AWS + "?list-type=2&delimiter=/&prefix=%s/" % region).decode())[1:]:
            keys = re.findall(r"<Key>([^<]*)</Key>", get(AWS + "?list-type=2&prefix=" + s).decode())
            for size in ("dem_10m", "dem_1m"):
                k = [k for k in keys if "/%s/" % size in k and k.endswith((".tiff", "/collection.json"))]
                if k:
                    want += k
                    break

    def one(k):
        path = os.path.join(to, k.replace("/", "__"))
        if not os.path.exists(path):
            b = get(AWS + k)
            with open(path + ".part", "wb") as f:
                f.write(b)
            os.replace(path + ".part", path)
        return os.path.getsize(path)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        log("%d files, %.0f MB" % (len(want), sum(pool.map(one, want)) / 1e6))


# --- The 3D sea floor's map: squares of 512 x 512 cells on UTM 60 south, a grey PNG each, as pi/sea3d/reader.js reads them ----------------------------------------------------------------

class Map3d:
    S, EDGE = 525, 6

    def __init__(self, folder):
        self.folder = folder
        with open(os.path.join(folder, "about.json"), encoding="utf-8") as f:
            self.w = json.load(f)["world"]
        with open(os.path.join(folder, "tiles.json"), encoding="utf-8") as f:
            self.tiles = {tuple(t[:3]): t for t in json.load(f)}
        self.x, self.y = self.w["x"] + self.w["from"], self.w["y"] + self.w["from"]

    def square(self, level, c, r):
        """Heights above chart datum, not a number where there is none; and what each is. The first row is the northernmost"""
        from PIL import Image
        with Image.open(os.path.join(self.folder, "t", "%d_%d_%d.png" % (level, c, r))) as im:
            a = np.asarray(im)
        # (a height is kept as what is left when it is guessed from the three beside it)
        S = self.S
        v, kind = a[:S].astype(np.int64) << 8 | a[S:2 * S], a[2 * S:]
        v = np.cumsum(np.cumsum(np.where(v & 1, -((v + 1) >> 1), v >> 1), axis=1), axis=0) & 65535
        lo, hi = self.tiles[level, c, r][3:5]
        step, zero = self.w["step"], self.w["offset"]
        i = 5 if level < 5 and (lo < -zero[level] or hi > 65534 * step[level] - zero[level]) else level
        h = (v * step[i] - zero[i]).astype(np.float32)
        h[(v == 65535) | (kind == 251) | (kind == 252)] = np.nan
        return h, kind

    def over(self, ux, uy, levels=(7, 6, 5, 4, 3)):
        """Heights and kinds at places on UTM 60 south (two grids of them), from the finest square that has one"""
        from scipy.ndimage import map_coordinates
        h, k = np.full(ux.shape, np.nan, np.float32), np.zeros(ux.shape, np.uint8)
        x0, x1, y0, y1 = ux.min(), ux.max(), uy.min(), uy.max()
        for level in levels:
            s = 1 << level
            for (l, c, r), t in self.tiles.items():
                if l != level or len(t) > 5:
                    continue
                left, low = self.x + c * 512 * s, self.y + r * 512 * s
                if left > x1 or left + 512 * s < x0 or low > y1 or low + 512 * s < y0:
                    continue
                on = (ux >= left) & (ux <= left + 512 * s) & (uy >= low) & (uy <= low + 512 * s)
                if not on.any():
                    continue
                at = np.stack([(low + 512 * s - uy[on]) / s + self.EDGE, (ux[on] - left) / s + self.EDGE])
                sh, sk = self.square(level, c, r)
                got = map_coordinates(sh, at, order=1, mode="nearest")
                kinds = sk[tuple(np.rint(at).astype(int))]
                fine = np.isfinite(got)
                i = np.flatnonzero(on)[fine]
                h.ravel()[i], k.ravel()[i] = got[fine], kinds[fine]
        return h, k


# --- One block: its depths, and the areas made of them ----------------------------------------------------------------------------------------------------------------------------------------

def lattice(c, r, more=ROUND):
    n = BLOCK // EVERY
    return d.OX + c * BLOCK + EVERY * np.arange(-more, n + more + 1), d.OY + r * BLOCK + EVERY * np.arange(-more, n + more + 1)[::-1]


def utm(x, y):
    """A block's places on UTM 60 south: worked out for some, and run in between them (within a centimetre)"""
    from rasterio.warp import transform
    from scipy.ndimage import map_coordinates
    n = 64
    a, b = np.linspace(x[0], x[-1], n), np.linspace(y[0], y[-1], n)
    gx, gy = np.meshgrid(a, b)
    ux, uy = (np.reshape(v, gx.shape) for v in transform("EPSG:2193", "EPSG:32760", gx.ravel(), gy.ravel()))
    i, j = np.meshgrid(np.linspace(0, n - 1, len(y)), np.linspace(0, n - 1, len(x)), indexing="ij")
    return tuple(map_coordinates(v, [i, j], order=3, mode="nearest") for v in (ux, uy))


def even(h, by):
    """Evened out by that many cells, over what there is"""
    from scipy.ndimage import gaussian_filter
    there = np.isfinite(h)
    w = gaussian_filter(there.astype(np.float32), by)
    v = gaussian_filter(np.where(there, h, 0).astype(np.float32), by)
    return np.where(w > 0.3, v / np.maximum(w, 1e-3), np.nan).astype(np.float32)


def flats(guess, h, sure):
    """Where an estimate can be believed that a place dries: on wide flats, where more than half of the water within some hundred metres does. The estimates come from grids that are too
    coarse for more: round a steep island they have a shelf above the water that isn't there"""
    from scipy.ndimage import gaussian_filter
    dry = guess & (h > 0)
    if dry.any():
        some = gaussian_filter((guess | sure).astype(np.float32), 400 / EVERY)
        dry &= gaussian_filter(dry.astype(np.float32), 400 / EVERY) > 0.5 * np.maximum(some, 1e-3)
    return dry


def field(c, r, map3d, coastal, ports):
    """Heights above chart datum over a block, and some way round it, from the north; and where they are a survey's. Or None"""
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import Resampling, reproject
    from scipy.ndimage import distance_transform_edt, gaussian_filter
    x, y = lattice(c, r)
    laser = np.full((len(y), len(x)), np.nan, np.float32)
    to = Affine(EVERY, 0, x[0] - EVERY / 2, 0, -EVERY, y[0] + EVERY / 2)
    for path, (west, south, east, north) in coastal:
        if west > x[-1] or east < x[0] or south > y[0] or north < y[-1]:
            continue
        with rasterio.open(path) as f:
            one = np.full(laser.shape, np.nan, np.float32)
            reproject(rasterio.band(f, 1), one, dst_transform=to, dst_crs=f.crs, dst_nodata=np.nan, resampling=Resampling.average if f.res[0] < 5 else Resampling.bilinear)
        near = min(ports, key=lambda p: (p[0] - (max(west, x[0]) + min(east, x[-1])) / 2) ** 2 + (p[1] - (max(south, y[-1]) + min(north, y[0])) / 2) ** 2)
        one += near[2]
        one[one > 2 * near[2] + 0.4] = np.nan           # (above the highest tides: land, whose lakes and rivers aren't the sea's)
        laser = np.where(np.isfinite(laser), laser, one)
        del one
    ux, uy = utm(x, y)
    h, kind = map3d.over(ux, uy) if ux.max() > map3d.x - map3d.w["from"] else (np.full(laser.shape, np.nan, np.float32), np.zeros(laser.shape, np.uint8))
    del ux, uy
    ship, guess = np.isin(kind, SHIP) & np.isfinite(h), np.isin(kind, GUESS) & np.isfinite(h)
    if not (ship.any() or guess.any() or np.isfinite(laser).any()):
        return None
    known = np.where(ship & ~((kind == 4) & np.isfinite(laser)), h, laser)
    del ship, kind
    # The estimate bent to meet the lasers' surveys, which the 3D map hasn't got: by what it is out at the nearest of them, less and less over 2 km
    both = guess & np.isfinite(laser)
    if both.any():
        out = even(np.where(both, np.clip(laser - h, -15, 15), np.nan), 96 / EVERY)
        far, (i, j) = distance_transform_edt(~np.isfinite(out), return_indices=True)
        h += np.where(guess, gaussian_filter(out[i, j], 128 / EVERY) * np.clip(1 - far.astype(np.float32) * EVERY / 2000, 0, 1) ** 2, 0)
        del out, far, i, j
    del both, laser
    top, sure = np.minimum(known, 2.0), np.isfinite(known)
    dry = flats(guess, h, sure)
    rough = np.where(guess, np.where(dry, h, np.minimum(h, -0.3)), np.nan)
    # Evened out: the ground above the water doesn't pull at what is in it; a rock's top stays
    fine = np.fmax(even(top, 12 / EVERY), top - 0.3)
    soft = even(np.where(sure, top, np.minimum(rough, 2.0)), 48 / EVERY)
    fine = np.where(sure, fine, np.where(guess & ~dry, np.minimum(soft, -0.3), soft))
    # (nothing where neither was: evening runs a little over the edge, which closes small holes; but it isn't let run out to sea)
    near = distance_transform_edt(~(sure | guess)) <= 48 / EVERY
    return np.where(near, fine, np.nan).astype(np.float32), sure


def rings(z, x, y, lo, hi):
    """The areas of a grid between two heights: rings, the outer ones to the left, the holes to the right"""
    from contourpy import FillType, contour_generator
    g = contour_generator(x, y, np.ma.masked_invalid(z), fill_type=FillType.OuterOffset, corner_mask=True)
    points, starts = g.filled(lo, hi)
    out = []
    for p, o in zip(points, starts):
        for i, (a, b) in enumerate(zip(o[:-1], o[1:])):
            q = np.asarray(p[a:b - 1], float)
            if len(q) > 2:
                out.append(q if (d.area(q) > 0) == (i == 0) else q[::-1])
    return out


def fewer(ring, off, x0, y0, x1, y1):
    """A ring with fewer points; those on the cell's sides stay, for the next cell has them too"""
    side = (ring[:, 0] <= x0) | (ring[:, 0] >= x1) | (ring[:, 1] <= y0) | (ring[:, 1] >= y1)
    at = np.flatnonzero(side)
    if len(at) == 0:
        return d.simpler(np.vstack([ring, ring[:1]]), off)[:-1]
    ring = np.roll(ring, -at[0], axis=0)
    at = np.append(at - at[0], len(ring))
    ring = np.vstack([ring, ring[:1]])
    return np.vstack([d.simpler(ring[a:b + 1], off)[:-1] for a, b in zip(at[:-1], at[1:])])


def areas(z, x, y, level):
    """{what: [("", ring)]} of a cell, from its heights (the first row the south)"""
    out, box = {}, (x[0], y[0], x[-1], y[-1])
    want = [(KNOWN, -1e6, 1e6), (DRIES, 0, 1e6)] + [(DEEP + i, -1e6, -BANDS[i]) for i in level["bands"]]
    for what, lo, hi in want:
        if what != KNOWN and not ((z < hi) & (z >= lo)).any():
            continue
        got = []
        for q in rings(z, x, y, lo, hi):
            on = ((q[:, 0] <= x[0]) | (q[:, 0] >= x[-1]) | (q[:, 1] <= y[0]) | (q[:, 1] >= y[-1])).any()
            if on or abs(d.area(q)) >= level["least"]:
                q = fewer(q, level["off"], *box)
                if len(q) > 2:
                    got.append(("", q))
        if got:
            out[what] = got
    return out


def lines(z, sure, x, y, level):
    """{kind: [(depth, line)]} of a cell: where its depth lines run, cut where a survey ends and an estimate begins"""
    from contourpy import LineType, contour_generator
    out, every, n = {}, level["every"], level["lines"]
    if not n:
        return out
    g = contour_generator(x, y, np.ma.masked_invalid(z), line_type=LineType.Separate, corner_mask=True)
    lo, hi = -np.nanmax(z), -np.nanmin(z)
    for deep in sorted(BANDS + (ALSO if n > 1 else []) + (FINER if n > 2 else [])):
        if not lo < deep < hi or (deep in BANDS and BANDS.index(deep) not in level["bands"]):
            continue
        plain = deep in BANDS
        for q in g.lines(-deep):
            # (a small one that goes round is left out, as its area is)
            if len(q) < 2 or (q[0] == q[-1]).all() and abs(d.area(q[:-1])) < level["least"]:
                continue
            is_ = sure[np.rint((q[:, 1] - y[0]) / every).astype(int), np.rint((q[:, 0] - x[0]) / every).astype(int)]
            # (stretches shorter than some 100 m go with what is before them)
            at = [0] + [i for i in np.flatnonzero(np.diff(is_)) + 1] + [len(q) - 1]
            runs = []
            for a, b in zip(at[:-1], at[1:]):
                if runs and (b - a < 100 / every or runs[-1][2] == is_[a]):
                    runs[-1][1] = b
                elif b > a:
                    runs.append([a, b, is_[a]])
            for a, b, known in runs:
                if known or plain:
                    kind = (SURE if known else ABOUT) + (BETWEEN if deep in FINER else 0)
                    out.setdefault(kind, []).append((str(deep), d.simpler(q[a:b + 1], level["off"])))
    return out


def made(z, sure, x0, y0, level):
    """A cell's areas and lines, from its heights and where they are a survey's (the first row the south) and its south-west corner"""
    if not np.isfinite(z).any():
        return {}
    x, y = (at + level["every"] * np.arange(n, dtype=float) for at, n in ((x0, z.shape[1]), (y0, z.shape[0])))
    return {**lines(z, sure, x, y, level), **areas(z, x, y, level)}


def block(job):
    """(for each of several processes) a block's cells of the first two levels, and its heights as the other two have them"""
    path = os.path.join(job[4], "%d_%d.pickle" % job[0])
    if not os.path.exists(path):
        got = worked_out(*job[:4])
        with open(path + ".part", "wb") as f:
            pickle.dump(got, f)
        os.replace(path + ".part", path)
    with open(path, "rb") as f:
        return job[0], pickle.load(f)


def worked_out(at, folder, coastal, ports):
    c, r = at
    got = field(c, r, Map3d(folder), coastal, ports)
    if got is None:
        return None
    h, sure = (v[::-1] for v in got)                    # (from the south)
    x0, y0, n, cells, wide = c * BLOCK, r * BLOCK, BLOCK // EVERY, [{}, {}], []
    for i, level in enumerate(LEVELS):
        s, k = level["every"] // EVERY, level["cell"] // level["every"]
        z = (even(h, s / 2) if s > 1 else h)[ROUND:ROUND + n + 1:s, ROUND:ROUND + n + 1:s]
        is_ = sure[ROUND:ROUND + n + 1:s, ROUND:ROUND + n + 1:s]
        if i > 1:
            wide.append((z.copy(), is_.copy()))
            continue
        for b in range(n // s // k):
            for a in range(n // s // k):
                part = slice(b * k, (b + 1) * k + 1), slice(a * k, (a + 1) * k + 1)
                g = made(z[part], is_[part], x0 + a * level["cell"], y0 + b * level["cell"], level)
                if g:
                    cells[i][x0 // level["cell"] + a, y0 // level["cell"] + b] = g
    return cells, wide


# --- The names ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------

# What a place is: how it is written (0 water, 1 a rock or a reef, with a cross, 2 land by the sea, 3 a waterfall; 4, a cross and a depth, the top of something that stands on the sea
# floor; 5 a marine reserve or a protection area), and from how many metres a pixel on
KINDS = {"Sea": (0, 1100), "Bay": (0, 30), "Channel": (0, 50), "Estuary": (0, 30), "Roadstead": (0, 30), "Pool": (0, 7), "Rapid": (0, 12), "Spring": (0, 7), "Lagoon": (0, 20),
         "Basin": (0, 130), "Canyon": (0, 260), "Trough": (0, 260), "Sea Valley": (0, 260), "Seachannel": (0, 260), "Rock": (1, 24), "Reef": (1, 40), "Shoal": (1, 40), "Bank": (1, 40),
         "Pinnacle": (1, 24), "Knoll": (1, 130), "Seamount": (1, 260), "Rise": (1, 260), "Ledge": (1, 24), "Marine Feature": (1, 24), "Island": (2, 14), "Point": (2, 14), "Cape": (2, 60),
         "Beach": (2, 14), "Spit": (2, 20), "Peninsula": (2, 40), "Coast Feature": (2, 14), "Waterfall": (3, 24), "Marine Reserve": (5, 40)}
GREAT = {"South Pacific Ocean": 5000, "Bay of Plenty": 2000, "Hawke Bay": 2000, "Hauraki Gulf / Tīkapa Moana": 900, "North Taranaki Bight": 2000, "South Taranaki Bight": 2000, "Cook Strait": 2000, "Firth of Thames": 400,
         "Bay of Islands": 400}


def its_own(map3d, which):
    """A list of the 3D map's, with its places on the map's grid: [(what is said of it, x, y)]; none, where there is no such list"""
    from rasterio.warp import transform
    path = os.path.join(map3d, which + ".json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        got = json.load(f)
    return [(t, x - d.OX, y - d.OY) for t, x, y in zip(got, *transform("EPSG:32760", "EPSG:2193", [t[2] for t in got], [t[3] for t in got]))]


def tops(map3d):
    """What stands on the sea floor in the surveyed places: the 3D map's pinnacles, each [name, , x, y, depth, by how much it stands out, its rank]. Those that stand out most come first"""
    out = []
    for (name, _, _, _, deep, _, rank), x, y in sorted(its_own(map3d, "pinnacles"), key=lambda t: -t[0][5]):
        says = "%.1f m" % (math.floor(deep * 10) / 10) if deep < 10 else "%d m" % deep          # (cut off, not rounded: it is never less deep than it says)
        if name and not re.search(r" \d+$", name):       # (a pinnacle's second and third top have its name and a number: only the depth, then)
            says = name + " " + says
        # (one deeper than 60 m only close in)
        out.append([round(x), round(y), says, 4, 4 if deep > 60 else (40, 24, 10)[min(rank, 2)]])
    return out


def reefs(map3d):
    """The 3D map's reefs, dive spots and wrecks, with what it says of each ("dive map: 12 m"), and its rocks without a name"""
    return [[round(x), round(y), t[0] + (" (%s)" % t[1] if t[1] else "") if t[4] == "r" else "", 1, (40, 40, 24)[min(t[5], 2)] if t[4] == "r" else 12]
            for t, x, y in its_own(map3d, "names") if t[4] in "r+"]


def names(folder, map3d):
    out, had, isles = [], {}, []
    for ps, name, what in d.features(folder, "names"):
        how, upto = KINDS.get(what, (None, 0))
        if how is None:
            continue
        x, y = (float(v) for v in ps[0][0])
        if name.endswith("Protection Area"):
            how, upto = 5, 40
        elif how == 0:
            upto = GREAT.get(name, 130 if re.search(r"(?<!Boat )Harbour\b", name) else upto)
        elif what == "Island" and re.search(r"\b(Islands|Group)\b", name):
            upto = 130
        k = (name, round(x / 2000), round(y / 2000))
        if k not in had:
            had[k] = 1
            out.append([round(x), round(y), name, how, upto])
            if what == "Island" and upto == 14:
                isles.append(out[-1])
    # An island's name shows from further out the larger the island is: on each, the name nearest to its middle
    at = np.array([n[:2] for n in isles], float).reshape(-1, 2)
    for ps, _, _ in d.features(folder, "land"):
        p = ps[0][:-1]
        size = abs(d.area(p)) if len(p) > 2 else 0
        if not 1e5 < size < 1e10:
            continue
        lo, hi, mid = p.min(axis=0), p.max(axis=0), p.mean(axis=0)
        i = [i for i in np.flatnonzero(((at >= lo) & (at <= hi)).all(axis=1)) if inside(p, *at[i])]
        if i:
            isles[min(i, key=lambda i: ((at[i] - mid) ** 2).sum())][4] = round(max(14, min(260, math.sqrt(size) / 14)))
    # (a reef that has a top of its own is named there; and one that has its name already isn't given it again)
    # (whether with its macrons or without)
    plain = lambda t: "".join(c for c in unicodedata.normalize("NFD", re.sub(r" \(.*", "", t)) if not unicodedata.combining(c)) + " "                                                  # noqa: E731
    near = lambda n, some: any(plain(t[2]).startswith(plain(n[2])) and math.hypot(t[0] - n[0], t[1] - n[1]) < 2000 for t in some)                                                      # noqa: E731
    top = tops(map3d)
    out = [n for n in out if n[3] != 1 or not near(n, top)]
    more = [n for n in reefs(map3d) if not n[2] or not near(n, top + out)]
    return sorted(sorted(out + more, key=lambda n: n[2]) + top, key=lambda n: -n[4])


def inside(p, x, y):
    a, b = p, np.roll(p, -1, axis=0)
    c = (a[:, 1] > y) != (b[:, 1] > y)
    return bool((x < (b[c, 0] - a[c, 0]) * (y - a[c, 1]) / (b[c, 1] - a[c, 1]) + a[c, 0]).sum() & 1)


def main():
    if sys.argv[1] == "--fetch":
        fetch(sys.argv[2])
        return
    folder, map3d, out = sys.argv[1:4]
    import rasterio
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app", "src", "main", "python", "tropotab", "web", "tides.json"), encoding="utf-8") as f:
        ports = [(float(x) + d.OX, float(y) + d.OY, p[6]) for p in json.load(f)["place"] for x, y in [d.grid(p[1], p[2])]]
    coastal = []
    for path in sorted(glob.glob(os.path.join(folder, "coastal", "*.tiff"))):
        with rasterio.open(path) as f:
            coastal.append((path, tuple(f.bounds)))
    lon, lat = np.meshgrid(np.linspace(d.BOX[0], d.BOX[2], 40), np.linspace(d.BOX[1], d.BOX[3], 40))
    x, y = d.grid(lat, lon)
    cols, rows = range(math.floor(x.min() / BLOCK), math.ceil(x.max() / BLOCK)), range(math.floor(y.min() / BLOCK), math.ceil(y.max() / BLOCK))
    todo = [tuple(map(int, a.split(","))) for a in sys.argv[4:]] or [(c, r) for r in rows for c in cols]
    kept = os.path.join(folder, "blocks")
    os.makedirs(kept, exist_ok=True)
    cells, wide = [{} for _ in LEVELS], {}
    with multiprocessing.get_context("spawn").Pool(2) as pool:
        for (c, r), got in pool.imap_unordered(block, [(at, map3d, coastal, ports, kept) for at in todo], 1):
            if got:
                for a, b in zip(cells, got[0]):
                    a.update(b)
                wide[c, r] = got[1]
                log("block %d, %d: %d cells" % (c, r, len(got[0][0])))
    # Further out several blocks make a cell
    for i, level in list(enumerate(LEVELS))[2:]:
        k, n = level["cell"] // BLOCK, BLOCK // level["every"]
        for c, r in sorted({(c // k, r // k) for c, r in wide}):
            z, sure = np.full((k * n + 1, k * n + 1), np.nan, np.float32), np.zeros((k * n + 1, k * n + 1), bool)
            for (a, b), got in wide.items():
                if (a // k, b // k) == (c, r):
                    part = slice((b - r * k) * n, (b - r * k + 1) * n + 1), slice((a - c * k) * n, (a - c * k + 1) * n + 1)
                    is_ = np.isfinite(got[i - 2][0])
                    z[part], sure[part] = np.where(is_, got[i - 2][0], z[part]), np.where(is_, got[i - 2][1], sure[part])
            g = made(z, sure, c * level["cell"], r * level["cell"], level)
            if g:
                cells[i][c, r] = g
    named = names(folder, map3d)
    log("%d names" % len(named))
    d.write(out, [dict(l, land=False, cells=c) for l, c in zip(LEVELS, cells)], {"names": named}, {"bands": BANDS}, log)


if __name__ == "__main__":
    if (len(sys.argv) != 3) if sys.argv[1:2] == ["--fetch"] else (len(sys.argv) < 4):
        sys.exit("depths.py --fetch FOLDER | FOLDER MAP OUT [C,R ...]")
    main()
