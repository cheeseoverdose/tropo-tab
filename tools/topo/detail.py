#!/usr/bin/env python3
# detail.py - the topo map's detail for the tablet, out of what tools/topo/fetch.py gets: the coast, every river, stream, canal and drain with its name, lakes, ponds and wide rivers
# as areas, what grows there (bush, manuka, forestry, scrub), the roads, and the huts.
#
#   detail.py FOLDER OUT        FOLDER: what fetch.py made; OUT: app/src/main/assets/north-island.twd. Needs numpy and shapely (2.1 or later)
#
# The file, all numbers little-endian (tropotab/detail.py gives it out, web/map-worker.js draws it):
#
#   "TWD1", how long the JSON after it is (u32), and the JSON: { made, levels: [{ cell, unit, upto, land, col, row, cols, rows, at }...], places: { at, bytes } }. A level's cells
#   are cell metres a side, the first of them at (col, row) cells from the map's origin (the grid of map.js: NZTM2000 less 1,800,000 east and 5,800,000 north); unit: metres a step
#   of a coordinate is; upto: how many metres a pixel it is drawn at the most; land: it has the coast, so where nothing is land it is sea; at: where its list is: a u32 for each cell
#   and one more, row by row from the south, where that cell's bytes begin, counted from the end of the list. A cell with nothing in it has none
#   a cell    raw deflate of: how many names, each its length and its UTF-8; then groups to its end, each: what (one of those below), how many bytes, and those:
#               a group of lines     line after line: its name (0: none, else its number from 1), how many points, and those
#               a group of areas     ring after ring: how many points, and those. An outer ring goes round to the left (against the clock, north up), a hole to the right, so
#                                    what is inside is where the turns round it add up to one
#   points    steps from the one before, the first from the cell's south-west corner: east, then north, zigzag. Everything counted is a varint, seven bits a byte
#   places    raw deflate of a JSON: { huts: [[east, north, name]...], lakes: [[east, north, name, how many metres across]...] }, metres from the map's origin
#
# Lines and areas are cut where their cell ends. Two cells' parts of an area meet there without a gap, for each has the same line there the other way round.

import json
import math
import multiprocessing
import os
import re
import struct
import sys
import time
import zlib

import numpy as np

OX, OY = 1800000, 5800000
BOX = 172.55, -41.70, 178.70, -34.35    # west, south, east, north: as the radio's own map has it (cheeseoverdose/tropo, tools/gen_basemap.py)
# Lines: a stream's class (0 the great rivers, 1 the long, 2 any other with a name, 3 the rest), + 4 for a canal or a drain; a road's (0 a state highway or a motorway, 1 a long one,
# 3 any other) + 8; and + 12 the edge of a river that is wide enough to be an area, which is there for the river's name to go along and isn't drawn
CANAL, ROAD, ALONG = 4, 8, 12
# Areas
LAND, WATER, NATIVE, FORESTRY, SCRUB, MANUKA, FELLED, MANGROVE = range(16, 24)
GROWS = {"Indigenous Forest": NATIVE, "Broadleaved Indigenous Hardwoods": NATIVE, "Manuka and/or Kanuka": MANUKA, "Exotic Forest": FORESTRY, "Deciduous Hardwoods": FORESTRY,
         "Forest - Harvested": FELLED, "Mangrove": MANGROVE}              # (and SCRUB for whatever else there is)
# The levels, near to far. off: how far a shore or a river may be moved to save points, m; grows: the same for what grows, as the side of the square that has the area of a corner
# that may go; least: the smallest area drawn, m2, of water and of what grows; most: the least important class of stream or road
LEVELS = [
    {"cell": 8192, "unit": 4, "upto": 40, "off": 5.0, "grows": 15, "least": (200.0, 0.0), "most": 3},
    {"cell": 65536, "unit": 16, "upto": 260, "off": 40.0, "grows": 90, "least": (60000.0, 90000.0), "most": 2},
    {"cell": 131072, "unit": 64, "upto": 5000, "off": None, "grows": 600, "least": (0.0, 4e6), "most": -1},
]

# --- NZTM2000, as map.js's grid() has it -------------------------------------------------------------------------------------------------------------------------
GA, GF = 6378137.0, 1 / 298.257222101
E2 = 2 * GF - GF * GF
E4, E6 = E2 * E2, E2 ** 3
M0, M2, M4, M6 = 1 - E2 / 4 - 3 * E4 / 64 - 5 * E6 / 256, 3 / 8 * (E2 + E4 / 4 + 15 * E6 / 128), 15 / 256 * (E4 + 3 * E6 / 4), 35 * E6 / 3072


def grid(lat, lon):
    """Degrees (numbers, or arrays of them) to metres east and north of the map's origin"""
    phi, w = np.radians(lat), np.radians(np.asarray(lon) - 173.0)
    s, c = np.sin(phi), np.cos(phi)
    t2, den = (s / c) ** 2, 1 - E2 * s * s
    nu, psi = GA / np.sqrt(den), den / (1 - E2)
    m = GA * (M0 * phi - M2 * np.sin(2 * phi) + M4 * np.sin(4 * phi) - M6 * np.sin(6 * phi))
    w2, c2 = w * w, c * c
    e = nu * w * c * (1 + w2 * c2 / 6 * (psi - t2) + w2 * w2 * c2 * c2 / 120 * (4 * psi ** 3 * (1 - 6 * t2) + psi ** 2 * (1 + 8 * t2) - 2 * psi * t2 + t2 * t2))
    n = m + nu * s * c * w2 / 2 * (1 + w2 * c2 / 12 * (4 * psi ** 2 + psi - t2) + w2 * w2 * c2 * c2 / 360 * (
        8 * psi ** 4 * (11 - 24 * t2) - 28 * psi ** 3 * (1 - 6 * t2) + psi ** 2 * (1 - 32 * t2) - 2 * psi * t2 + t2 * t2))
    return 1600000 + 0.9996 * e - OX, 10000000 + 0.9996 * n - OY


# (with the clock: gen_basemap.py's SOUTH_CORNER)
SOUTH = [tuple(float(v) for v in grid(lat, lon)) for lon, lat in ((172.0, -40.25), (174.47, -40.60), (174.47, -42.0), (172.0, -42.0))]


# --- Shapes: arrays of points, n x 2, in metres ----------------------------------------------------------------------------------------------------------------------

def simpler(p, off):
    """As few of the points as keep every one within off of the line (Douglas and Peucker); the first and the last stay"""
    n = len(p)
    if n < 3:
        return p
    keep = np.zeros(n, bool)
    keep[0] = keep[-1] = True
    todo = [(0, n - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        q, d = p[a + 1:b] - p[a], p[b] - p[a]
        l2 = float(d @ d)
        if l2 > 0:
            t = np.clip((q @ d) / l2, 0, 1)
            q = q - t[:, None] * d
        far = np.einsum("ij,ij->i", q, q)
        i = int(far.argmax())
        if far[i] > off * off:
            i += a + 1
            keep[i] = True
            todo += [(a, i), (i, b)]
    return p[keep]


def joined(lines):
    """Lines of the same kind and name that go on in one another as one: LINZ's end at every fork, and a name wants a line that is longer than it is"""
    groups = {}
    for what, name, p in lines:
        groups.setdefault((what, name), []).append(p)
    out = []
    for (what, name), ps in groups.items():
        ends = {}
        for i, p in enumerate(ps):
            for e in (0, -1):
                ends.setdefault((round(p[e][0], 1), round(p[e][1], 1)), []).append((i, e))
        used = [False] * len(ps)
        # Where two of them meet they go on: from every line in both directions
        for i, p in enumerate(ps):
            if used[i]:
                continue
            used[i] = True
            chain = [p]
            for e in (-1, 0):
                at = (i, e)
                while True:
                    q = ps[at[0]][at[1]]
                    here = ends[(round(q[0], 1), round(q[1], 1))]
                    if len(here) != 2:
                        break
                    j, f = here[1] if here[0] == at else here[0]
                    if used[j]:
                        break
                    used[j] = True
                    n = ps[j] if (f == 0) == (e == -1) else ps[j][::-1]
                    chain = chain + [n[1:]] if e == -1 else [n[:-1]] + chain
                    at = (j, -1 if f == 0 else 0)
            out.append((what, name, np.vstack(chain) if len(chain) > 1 else p))
    return out


def area(r):
    """m2, more than nothing when it goes round to the left"""
    x, y = r[:, 0] - r[0, 0], r[:, 1] - r[0, 1]
    return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def cut(r, axis, at, up):
    """What of a ring lies on one side of a line across the map (Sutherland and Hodgman); None when nothing does"""
    v = r[:, axis] - at
    v = v if up else -v
    on = v >= 0
    if on.all():
        return r
    if not on.any():
        return None
    w, q = np.roll(v, 1), np.roll(r, 1, axis=0)                 # the point before each
    was, crosses = np.roll(on, 1), on != np.roll(on, 1)
    k = np.where(crosses, w / np.where(crosses, w - v, 1), 0)
    mid = q + (r - q) * k[:, None]
    mid[:, axis] = at
    # (before each point the crossing, where there is one; then the point itself, where it is on this side)
    out = np.stack([mid, r], 1).reshape(-1, 2)[np.stack([crosses, on], 1).reshape(-1)]
    return out if len(out) > 2 and was is not None else None


def squares(r, cell):
    """A ring cut into cells: (column, row, what of it lies there)"""
    todo = [r]
    while todo:
        r = todo.pop()
        lo, hi = r.min(0) / cell, r.max(0) / cell
        a, b = np.floor(lo).astype(int), np.maximum(np.ceil(hi).astype(int) - 1, np.floor(lo).astype(int))
        if a[0] == b[0] and a[1] == b[1]:
            yield int(a[0]), int(a[1]), r
            continue
        axis = 0 if b[0] - a[0] >= b[1] - a[1] else 1
        at = float((a[axis] + b[axis] + 1) // 2 * cell)
        for up in (False, True):
            q = cut(r, axis, at, up)
            if q is not None:
                todo.append(q)


def pieces(p, cell):
    """A line cut into cells: (column, row, what of it lies there)"""
    if len(p) < 2:
        return
    c = np.floor(p / cell).astype(int)
    if (c == c[0]).all():
        yield int(c[0, 0]), int(c[0, 1]), p
        return
    out = [p[0]]
    for i in range(1, len(p)):
        a, b = p[i - 1], p[i]
        if (c[i] != c[i - 1]).any():
            ts = []
            for k in (0, 1):
                lo, hi = sorted((a[k], b[k]))
                for g in range(math.floor(lo / cell) + 1, math.floor(hi / cell) + 1):
                    if a[k] != b[k]:
                        ts.append((g * cell - a[k]) / (b[k] - a[k]))
            for t in sorted(t for t in ts if 0 < t < 1):
                q = a + t * (b - a)
                out.append(q)
                m = (out[-2] + q) / 2
                yield int(m[0] // cell), int(m[1] // cell), np.array(out)
                out = [q]
        out.append(b)
    m = (out[-2] + out[-1]) / 2
    yield int(m[0] // cell), int(m[1] // cell), np.array(out)


# --- Bytes ---------------------------------------------------------------------------------------------------------------------------------------------------------

def varint(n, o):
    while n > 127:
        o.append(n & 127 | 128)
        n >>= 7
    o.append(n)


def points(p, corner, unit, o, ring=False):
    """In steps, without those that come twice; False (and nothing) when too little is left"""
    q = np.rint((p - corner) / unit).astype(np.int64)
    keep = np.ones(len(q), bool)
    keep[1:] = (q[1:] != q[:-1]).any(1)
    q = q[keep]
    if ring and len(q) > 1 and (q[0] == q[-1]).all():
        q = q[:-1]
    if len(q) < (3 if ring else 2):
        return False
    varint(len(q), o)
    d = np.diff(q, axis=0, prepend=np.zeros((1, 2), np.int64)).ravel()
    for v in ((d << 1) ^ (d >> 63)).tolist():
        varint(v, o)
    return True


def cell_bytes(groups, corner, unit):
    """A cell as it is written. groups: {what: [(name, points)...]}"""
    names, got, o = {}, {}, bytearray()
    for what, items in sorted(groups.items()):
        g = bytearray()
        for name, p in items:
            one = bytearray()
            if what < LAND:
                varint(names.setdefault(name, len(names) + 1) if name else 0, one)
            if points(p, corner, unit, one, what >= LAND):
                g += one
        if g:
            got[what] = g
    if not got:
        return b""
    varint(len(names), o)
    for n in names:
        b = n.encode()
        varint(len(b), o)
        o += b
    for what, g in got.items():
        o.append(what)
        varint(len(g), o)
        o += g
    return deflated(bytes(o))


def deflated(b):
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    return z.compress(b) + z.flush()


def cut_up(lines, areas, level, box=None):
    """What of the lines and of the land and the water this level has, by cell; box: (x0, y0, x1, y1), sides of cells, beyond which there is nothing"""
    cell, cells, off = level["cell"], {}, level["off"]
    put = lambda c, r, what, name, p: cells.setdefault((c, r), {}).setdefault(what, []).append((name, p))                  # noqa: E731
    for what, name, p in lines:
        if what & 3 <= level["most"]:
            for c, r, q in pieces(simpler(p, off), cell):
                put(c, r, what, name, q)
    for what, ring in areas if off else ():
        if abs(area(ring)) < level["least"][0]:
            continue
        s = simpler(np.vstack([ring, ring[:1]]), off)[:-1]
        for k, (axis, up) in enumerate(((0, True), (1, True), (0, False), (1, False)) if box else ()):
            s = cut(s, axis, box[k], up) if s is not None and len(s) > 2 else s
        if s is not None and len(s) > 2:
            for c, r, q in squares(s, cell):
                put(c, r, what, "", q)
    return cells


def _square(job):
    """(for each of several processes) what grows in one cell of the nearest level. job: its column and row, [(what, its area in WKB)], its side, [(points saved, the smallest
    drawn)] of each level: {what: [ring...]} for each. All that is in it at once, so that where the bush meets the manuka there is one line and no gap; and what an area has at the
    cell's side stays where it is, so that it meets its other part there"""
    import shapely
    (c, r), these, cell, levels = job
    box, kinds = shapely.box(c * cell, r * cell, (c + 1) * cell, (r + 1) * cell), {}
    g = shapely.from_wkb([w for _, w in these])
    bad = ~shapely.is_valid(g)              # (one that crosses itself, by its 0.1 m)
    g[bad] = shapely.make_valid(g[bad], method="structure", keep_collapsed=False)
    for (what, _), q in zip(these, shapely.intersection(g, box, grid_size=0.1)):
        q = [p for p in shapely.get_parts(q) if p.geom_type == "Polygon"]
        if q:
            kinds.setdefault(what, []).extend(q)
    if not kinds:
        return (c, r), [{} for _ in levels]
    whats = sorted(kinds)
    whole = [shapely.union_all(kinds[w], grid_size=0.1) for w in whats]
    # Every piece of an edge once: what lies between them is a face, and each is one of the kinds or nothing
    edges = shapely.union_all([shapely.boundary(g) for g in whole] + [shapely.boundary(box)], grid_size=0.1)
    faces = shapely.get_parts(shapely.polygonize(shapely.get_parts(edges)))
    at, which = shapely.point_on_surface(faces), np.full(len(faces), len(whats))
    for i, g in enumerate(whole):
        shapely.prepare(g)
        which[shapely.contains(g, at)] = i
    parts = [shapely.coverage_union_all(faces[which == i]) if (which == i).any() else shapely.Polygon() for i in range(len(whats) + 1)]
    out, side = [], shapely.boundary(box)
    for off, least in levels:
        got = {}
        for w, g in zip(whats, shapely.coverage_simplify(parts, off, simplify_boundary=False)):
            rings = []
            for p in shapely.get_parts(shapely.orient_polygons(g, exterior_cw=False)):
                # (a small part of a large one, which goes on beyond the side, isn't a small one)
                if p.geom_type == "Polygon" and not p.is_empty and (p.area >= least or shapely.intersects(p, side)):
                    rings += [np.asarray(q.coords)[:-1] for q in [p.exterior] + [h for h in p.interiors if abs(area(np.asarray(h.coords)[:-1])) >= least]]
            if rings:
                got[w] = rings
        out.append(got)
    return (c, r), out


def growth(grown, levels, log=lambda s: None):
    """grown: [(what, a polygon)] of what grows, on the map's grid. For each level: {(column, row): {what: [ring...]}}"""
    import shapely
    cell, jobs, out = levels[0]["cell"], {}, [{} for _ in levels]
    for (what, g), (x0, y0, x1, y1) in zip(grown, np.floor(shapely.bounds([g for _, g in grown]) / cell).astype(int).tolist()):
        w = shapely.to_wkb(g)
        for c in range(x0, x1 + 1):
            for r in range(y0, y1 + 1):
                jobs.setdefault((c, r), []).append((what, w))
    with multiprocessing.get_context("fork").Pool() as pool:
        for (c, r), got in pool.imap_unordered(_square, [(k, v, cell, [(l["grows"], l["least"][1]) for l in levels]) for k, v in sorted(jobs.items())], 8):
            for level, kinds, to in zip(levels, got, out):
                k = level["cell"] // cell
                for what, rings in kinds.items():
                    to.setdefault((c // k, r // k), {}).setdefault(what, []).extend(rings)
    log("what grows: %d cells of %d m; %s points" % (len(jobs), cell, ", ".join(str(sum(len(r) for got in l.values() for q in got.values() for r in q)) for l in out)))
    return out


def write(out, levels, places, more=None, log=lambda s: None):
    """The file. levels: [{ cell, unit, upto, land, cells: {(column, row): {what: [(name, points)]}}, box: (column, row, end, end) or none }]; more: what else its head says"""
    head, body = [], []
    for level in levels:
        cell, cells = level["cell"], {k: g for k, g in level["cells"].items() if g}
        if level.get("box"):
            col, row, end, top = level["box"]
            cells = {k: v for k, v in cells.items() if col <= k[0] < end and row <= k[1] < top}
        else:
            cs, rs = [k[0] for k in cells] or [0], [k[1] for k in cells] or [0]
            col, row, end, top = min(cs), min(rs), max(cs) + 1, max(rs) + 1
        data, starts = [], [0]
        for r in range(row, top):
            for c in range(col, end):
                b = cell_bytes(cells[c, r], np.array([c * cell, r * cell], float), level["unit"]) if (c, r) in cells else b""
                data.append(b)
                starts.append(starts[-1] + len(b))
        head.append({"cell": cell, "unit": level["unit"], "upto": level["upto"], "land": bool(level["land"]), "col": col, "row": row, "cols": end - col, "rows": top - row})
        body.append(struct.pack("<%dI" % len(starts), *starts) + b"".join(data))
        log("cells of %d m: %d, %.1f MB, the largest %d KB" % (cell, len(cells), len(body[-1]) / 1e6, max(map(len, data)) // 1024))
    h = deflated(json.dumps(places, ensure_ascii=False, separators=(",", ":")).encode())
    # (where things are depends on how long the JSON is: so it has its numbers at a width of their own)
    top = dict({"made": time.strftime("%Y-%m-%d"), "levels": head, "places": {"bytes": len(h), "at": 10 ** 9}}, **(more or {}))
    for l in head:
        l["at"] = 10 ** 9
    size = len(json.dumps(top, ensure_ascii=False).encode())
    p = 8 + size
    for l, b in zip(head, body):
        l["at"], p = p, p + len(b)
    top["places"]["at"] = p
    j = json.dumps(top, ensure_ascii=False).encode()
    with open(out, "wb") as f:
        f.write(b"TWD1" + struct.pack("<I", size) + j + b" " * (size - len(j)) + b"".join(body) + h)
    log("%s: %.1f MB; %s" % (out, os.path.getsize(out) / 1e6, ", ".join("%d %s" % (len(v), k) for k, v in places.items())))
    return top


def pack(lines, areas, grown, places, out, levels=LEVELS, box=None, log=lambda s: None):
    """lines: [(what, name, n x 2 metres)]; areas: [(what, ring)], land and water, holes the other way round; grown: [(what, polygon)]; places: as above; box: (x0, y0, x1, y1) metres,
    what the map is of: there it is the whole truth about what is land. Without one it is as large as what is in it"""
    lines, made = joined(lines), []
    for level, more in zip(levels, growth(grown, levels, log)):
        cell = level["cell"]
        at = [math.floor(box[0] / cell), math.floor(box[1] / cell), math.ceil(box[2] / cell), math.ceil(box[3] / cell)] if box else None
        cells = cut_up(lines, areas, level, [cell * v for v in at] if at else None)
        for k, got in more.items():
            for what, rings in got.items():
                cells.setdefault(k, {})[what] = [("", r) for r in rings]
        made.append({"cell": cell, "unit": level["unit"], "upto": level["upto"], "land": level["off"], "cells": cells, "box": at})
    log("%d lines, %d rings of land and water, %d areas of what grows" % (len(lines), len(areas), len(grown)))
    return write(out, made, places, log=log)


# --- What fetch.py made: a feature a line, in metres on NZTM2000 ---------------------------------------------------------------------------------------------------------------------

def south(p):
    """The top of the South Island is in the box that was asked for, but not on the map: the corner that the radio's own map leaves out too"""
    x, y = (float(v) for v in p)
    return all((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) < 0 for a, b in zip(SOUTH, SOUTH[1:] + SOUTH[:1]))


def features(folder, name, all_=False):
    """(its lines or rings, on the map's grid; its name; what it is)"""
    path = os.path.join(folder, name + ".ndjson")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                j = json.loads(line)
                g = [np.asarray(p, float) - (OX, OY) for p in j["g"]]
                if all_ or not south(g[0][0]):
                    yield g, j["name"], j["what"]


def length(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def waterways(folder, near=4000):
    """Every line with its class: 0 the great rivers, 1 those of some 15 km and more, 2 any other with a name, 3 the rest. Two streams of one name are two, unless they come within
    some kilometres of each other. And the edges of what is wide enough to be an area, for the name that is on it"""
    raw = [(name, CANAL if "canal" in (what or "") or "drain" in (what or "") else 0, p) for ps, name, what in features(folder, "rivers") for p in ps if len(p) > 1]
    raw += [(name, ALONG, p) for ps, name, what in features(folder, "water") if name and what for p in ps[:1] if len(p) > 3]
    by = {}
    for i, (name, _, p) in enumerate(raw):
        if name:
            by.setdefault(name, []).append(i)
    cls = {}
    for name, these in by.items():
        up = list(range(len(these)))

        def top(i, up=up):
            while up[i] != i:
                up[i] = up[up[i]]
                i = up[i]
            return i
        at = {}
        for k, i in enumerate(these):
            p = raw[i][2]
            for c, r in {(int(x // near), int(y // near)) for x, y in (p[::20] if raw[i][1] == ALONG else p[[0, -1]])}:
                for a in (-1, 0, 1):
                    for b in (-1, 0, 1):
                        if (c + a, r + b) in at:
                            up[top(k)] = top(at[c + a, r + b])
                at[c, r] = k
        long = {}
        for k, i in enumerate(these):
            long[top(k)] = long.get(top(k), 0) + length(raw[i][2]) / (2 if raw[i][1] == ALONG else 1)
        for k, i in enumerate(these):
            l = long[top(k)]
            cls[i] = 0 if l > 50000 and re.search(r"river|awa", name, re.I) else 1 if l > 15000 else 2
    return [(cls.get(i, 3) + kind, name, p) for i, (name, kind, p) in enumerate(raw)]


def roads(folder):
    """A state highway by its number alone: that is what is on the signs"""
    out, long = [], {}
    for ps, name, _ in features(folder, "roads"):
        long[name] = long.get(name, 0) + sum(length(p) for p in ps)
        out.append((name, ps))
    all_ = []
    for name, ps in out:
        m = re.match(r"State Highway (\d+\w?)\b", name)
        fast = m or re.search(r"\b(Motorway|Expressway)$", name)
        all_ += [(ROAD + (0 if fast else 1 if long[name] > 8000 else 3), "SH" + m.group(1) if m else name, p) for p in ps if len(p) > 1]
    return all_


def lakes(folder):
    """Those with a name: where it goes, and how large they are"""
    import shapely
    out = []
    for ps, name, what in features(folder, "water"):
        if name and not what:
            g = shapely.Polygon(max(ps, key=lambda p: abs(area(p[:-1]))))
            p = shapely.centroid(g)
            p = p if shapely.contains(g, p) else shapely.point_on_surface(g)
            out.append([round(p.x), round(p.y), name, round(math.sqrt(g.area))])
    return sorted(out, key=lambda l: -l[3])


def grounds(folder):
    """The land's rings and the water's: outer ones against the clock (ArcGIS has them the other way round)"""
    return [(what, p[:-1][::-1]) for name, what in (("land", LAND), ("water", WATER)) for ps, _, _ in features(folder, name, what == LAND) for p in ps if len(p) > 3]


def grows(folder):
    import shapely
    out = []
    for ps, _, what in features(folder, "cover"):
        # (each outer ring with the holes that are in it)
        outer, holes = [], []
        for p in ps:
            if len(p) > 3:
                (outer if area(p[:-1]) < 0 else holes).append(p)
        if len(outer) == 1:
            out.append((GROWS.get(what, SCRUB), shapely.Polygon(outer[0], holes)))
        elif outer:
            g = shapely.polygons([shapely.LinearRing(o) for o in outer])
            out.append((GROWS.get(what, SCRUB), shapely.difference(shapely.union_all(g), shapely.union_all([shapely.Polygon(h) for h in holes])) if holes else shapely.union_all(g)))
    return out


def huts(folder):
    """(DOC's list has some twice)"""
    out = []
    for ps, name, _ in features(folder, "huts"):
        x, y = (round(float(v)) for v in ps[0][0])
        if not any(n == name and abs(x - a) < 300 and abs(y - b) < 300 for a, b, n in out):
            out.append([x, y, name])
    return out


def main():
    folder, out = sys.argv[1:3]
    say = lambda s: print(time.strftime("%H:%M:%S ") + s, flush=True)                                                         # noqa: E731
    w, t, a, g, places = waterways(folder), roads(folder), grounds(folder), grows(folder), {"huts": huts(folder), "lakes": lakes(folder)}
    say("read: %d waterways (%s of each class), %d roads (%s), %d rings of land and water, %d areas of what grows, %d huts, %d lakes with a name" % (
        len(w), ", ".join(str(sum(1 for l in w if l[0] & 3 == k)) for k in range(4)), len(t), ", ".join(str(sum(1 for l in t if l[0] & 3 == k)) for k in (0, 1, 3)), len(a), len(g),
        len(places["huts"]), len(places["lakes"])))
    # What fetch.py asked for: a box in degrees, whose sides bend on the grid
    lon, lat = np.meshgrid(np.linspace(BOX[0], BOX[2], 40), np.linspace(BOX[1], BOX[3], 40))
    x, y = grid(lat, lon)
    pack(w + t, a, g, places, out, box=(x.min(), y.min(), x.max(), y.max()), log=say)


if __name__ == "__main__":
    main()
