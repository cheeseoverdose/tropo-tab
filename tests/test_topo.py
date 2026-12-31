#!/usr/bin/env python3
# test_topo.py - the topo map's detail: got from map services (tools/topo/fetch.py, here from pretend ones), made of that (tools/topo/detail.py, of an island that isn't there), given out
# by the tablet's program (tropotab/detail.py) and drawn by the page's workers (web/map-worker.js, tools/map/map.c): the coast, the bush, the streams and the roads with their names, the
# lakes, the huts, DOC's tracks (tools/topo/tracks.py); and without it the map as it was.
#
# Needs what test_page.py needs, numpy, and shapely 2.1 or later. KEEP=folder keeps the pictures.

import gzip
import http.server
import io
import json
import math
import os
import re
import struct
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(TOP, "tools", "topo"), os.path.join(TOP, "app", "src", "main", "python")]
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import detail as made  # noqa: E402  (tools/topo/detail.py)
import tracks  # noqa: E402
from test_page import Pages  # noqa: E402

AT = (-36.45, 176.75)                   # the island's middle: far out at sea, where the height map has nothing


def spot(x, y):
    """Kilometres east and north of the island's middle, on the map's grid: metres"""
    e, n = made.grid(*AT)
    return [round(float(e) + 1000 * x, 1), round(float(n) + 1000 * y, 1)]


def island(folder):
    """What fetch.py would have got: 24 km by 16 of land; bush over most of it, with a clearing, in two pieces of different kinds, manuka and pines against it; a lake, a river with a
    name and what runs into it. In metres on NZTM2000, the outer rings with the clock, as ArcGIS has them"""
    def nztm(p):
        return [[x + made.OX, y + made.OY] for x, y in (spot(*q) for q in p)]

    def area(*rings):
        return [nztm(r + r[:1])[::-1] if i == 0 else nztm(r + r[:1]) for i, r in enumerate(rings)]
    box = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]                                                     # noqa: E731
    what = {
        "land": [(area(box(-12, -8, 12, 8)), "", None)],
        "water": [(area([(3 + 1.2 * math.cos(a / 20 * math.pi), -5 + 1.2 * math.sin(a / 20 * math.pi)) for a in range(40)]), "Lake Nowhere", None),
                  (area(box(-0.4, -9, 0, -6)), "Awa Nui River", "river_poly")],
        # (the two kinds of bush have one side in common, on which only one of them has a corner; the clearing is a hole)
        "cover": [(area(box(-10, -2, -1, 7), box(-6, 1, -3, 4)), "", "Indigenous Forest"), (area([(-1, -2), (6, -2), (6, 7), (-1, 7), (-1, 3)]), "", "Broadleaved Indigenous Hardwoods"),
                  (area(box(6, -2, 11, 3)), "", "Exotic Forest"), (area(box(6, 3, 11, 7)), "", "Manuka and/or Kanuka"), (area(box(-10, -7, -4, -2)), "", "Gorse and/or Broom"),
                  (area(box(-13, -4, -11.5, -3)), "", "Mangrove")],
        "rivers": [([nztm([(9, 6), (7, 3), (5, 0)])], "Awa Nui River", "river_cl"), ([nztm([(5, 0), (4, -2), (0, -6)])], "Awa Nui River", "river_cl"),
                   ([nztm([(-2, 3), (2, 1), (5, 0)])], "Puke Stream", "river_cl"), ([nztm([(-8, -3), (-8, -5), (-7, -6.5)])], "", "river_cl"),
                   ([nztm([(-9, -6), (-5, -6)])], "", "drain_cl")],
        "roads": [([nztm([(-11, -7.5), (0, -7), (11, -7.5)])], "State Highway 99", None), ([nztm([(1, -7), (2, -3), (10, -2.5)])], "Nowhere Road", None),
                  ([nztm([(10, -2.5), (10.5, -6)])], "Short Lane", None)],
        "huts": [([nztm([(-8, 5.5)])], "Tūī Hut", None), ([nztm([(-8.05, 5.52)])], "Tūī Hut", None), ([nztm([(2, 5)])], "", None)],
        "names": [([nztm([at])], name, of) for name, of, at in (
            ("Nowhere Harbour", "Bay", (1, 9)), ("Small Bay", "Bay", (2, 9)), ("Small Bay", "Bay", (2.1, 9)), ("A Rock", "Rock", (0, 12)), ("The Island", "Island", (0, 0)), ("Some Hill", "Hill", (1, 1)),
            ("Lost Point", "Point", (12, 8)), ("Nowhere Marine Reserve", "Marine Reserve", (-4, 9)), ("No Fish High Protection Area", "Marine Feature", (-6, 9)), ("Small Boat Harbour", "Bay", (3, 9)),
            ("Nowhere Islands", "Island", (-20, 9)), ("Top Reef", "Reef", (6, 12)))],
    }
    for name, l in what.items():
        with open(os.path.join(folder, name + ".ndjson"), "w", encoding="utf-8") as f:
            for g, n, w in l:
                f.write(json.dumps({"g": g, "name": n, "what": w}) + "\n")


def sea(path):
    """The sea round it as depths.py would have it: 3 m deeper with every kilometre from the shore on three of its sides, nothing known on the fourth (the west, but for the shore); a
    bank off the north side dries, a hole off the east one is 60 m deep. North of the shore it was surveyed, elsewhere that is an estimate. And what is in it by name"""
    import depths
    levels = []
    for level in depths.LEVELS:
        cell, every, got = level["cell"], level["every"], {}
        for r in range(math.floor(spot(0, -40)[1] / cell), math.floor(spot(0, 40)[1] / cell) + 1):
            for c in range(math.floor(spot(-40, 0)[0] / cell), math.floor(spot(40, 0)[0] / cell) + 1):
                x, y = c * cell + every * np.arange(cell // every + 1.0), r * cell + every * np.arange(cell // every + 1.0)
                e, n = (v / 1000 for v in np.meshgrid(x - spot(0, 0)[0], y - spot(0, 0)[1]))
                far = np.maximum(np.abs(e) - 12, np.abs(n) - 8)
                z = 0.5 - 3 * far
                z[np.hypot(e - 2, n - 11) < 1] = 0.7
                z[np.hypot(e - 18, n) < 1] = -60
                z[((e < -12.5) & (np.abs(n) < 9)) | (far < -0.3)] = np.nan
                z[far > 24] = np.nan
                a = depths.made(z, n > 8, x[0], y[0], level)
                if a:
                    got[c, r] = a
        levels.append(dict(level, land=False, cells=got))
    made.write(path, levels, {"names": [spot(0, 15) + ["Nowhere Bay", 0, 130], spot(4, 10) + ["Made-up Reef", 1, 40], spot(9, 14) + ["12 m", 4, 40],
                                  spot(-3, -12) + ["Nowhere Marine Reserve", 5, 40]]}, {"bands": depths.BANDS})


def unpacked(b):
    """A cell as it was: its names, its groups {what: [(name, points)...] or [points...]}, in steps from its corner"""
    b = zlib.decompress(b, -15)
    p = 0

    def count():
        nonlocal p
        v = s = 0
        while True:
            a = b[p]
            p += 1
            v |= (a & 127) << s
            s += 7
            if a < 128:
                return v

    def points():
        out, x, y = [], 0, 0
        for _ in range(count()):
            a, c = count(), count()
            x += a >> 1 ^ -(a & 1)
            y += c >> 1 ^ -(c & 1)
            out.append((x, y))
        return np.array(out, float)
    names, groups = [], {}
    for _ in range(count()):
        n = count()
        names.append(b[p:p + n].decode())
        p += n
    while p < len(b):
        what = b[p]
        p += 1
        end = count()
        end += p
        while p < end:
            n = count() if what < made.LAND else None
            q = points()
            groups.setdefault(what, []).append(q if n is None else (names[n - 1] if n else "", q))
    return names, groups


def doc(folder):
    """What tracks.py --fetch would have got: DOC's list that is kept up to date, whose lines leave out the small bends; its older one with all of them; and its huts"""
    def nztm(*p):
        return [[x + made.OX, y + made.OY] for x, y in (spot(*q) for q in p)]

    def track(at, name, sub, how, *paths):
        return {"attributes": {"FlocID": at, "TechObjectName": name, "SubObjectType": sub, "CharValue2": how}, "geometry": {"paths": [nztm(*p) for p in paths]}}
    bends = lambda x0, x1, y: [(x0 + (x1 - x0) * i / 100, y + 0.008 * math.sin(i)) for i in range(101)]                                 # noqa: E731
    gone = [[made.OX + 1600000 - made.OX, 5450000], [1601000, 5450000]]                                                          # (the top of the South Island)
    got = {
        "tracks": [track("A", "T3 - Tūī Hut To Awa Nui Stm Jctn Tk", "Tramping Track", "OPEN", [(-9, 4), (-6, 4)]), track("B", "Nowhere Falls Walk", "Short Walk", "CLSD", [(2, 4.2), (5, 4.2)]),
                   track("C", "Middle Ridge Tk", "Route", "OPEN", [(7, -4.2), (9.7, -4.2)]), track("D", "New Tk", "Walking Track", "OPEN", [(-9, -5), (-6, -5)], [(-6, -5), (-5, -4)]),
                   {"attributes": {"FlocID": "S", "TechObjectName": "South Tk", "SubObjectType": "Route", "CharValue2": "OPEN"}, "geometry": {"paths": [gone]}},
                   {"attributes": {"FlocID": "N", "TechObjectName": "No Line Tk", "SubObjectType": "Route", "CharValue2": "OPEN"}, "geometry": None}],
        "tracks-full": [track("A", "Tūī Hut To Awa Nui Stm Jctn Tk", "Tramping Track", "CLSD", bends(-9, -6, 4)), track("B", "Nowhere Falls Walk", "Short Walk", "OPEN", bends(2, 5, 4.2)),
                        track("C", "Middle Ridge Tk", "Route", "OPEN", bends(7, 9.7, -3.8)), track("E", "Gone Tk", "Route", "OPEN", [(0, 0), (1, 1)])],
        "huts": [{"attributes": {"TechObjectName": n, "CharValue2": how}, "geometry": dict(zip("xy", nztm(at)[0]))} for n, how, at in (
            ("T3: Tui Hut (H)", "OPEN", (-8, 5.5)), ("Awa Biv", "CLSD", (4, 3)), ("Awa Hut 2024", "OPEN", (4.02, 3.02)), ("Nowhere Lodge", "OPEN", (0, 3)))],
        "huts-names": [{"attributes": {"name": n}, "geometry": dict(zip("xy", nztm(at)[0]))} for n, at in (("Tūī Hut ", (-8.02, 5.5)), ("History Of Nowhere Lodge", (0, 3)), (None, (4, 3)))]}
    for name, l in got.items():
        with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
            json.dump({"from": "x", "asof": "2026-12-23", "features": l}, f)


class Tracks(unittest.TestCase):
    def test_docs_lists_put_together(self):
        """Which there are, and whether they are open, from the list that is kept up to date; how each goes from the full one, but where that is another way by now"""
        with tempfile.TemporaryDirectory(prefix="tropo-topo-") as tmp:
            doc(tmp)
            l, day = tracks.lines(tmp)
            at = lambda *q: [v for v in spot(*q)]                                                                             # noqa: E731
            self.assertEqual(day, "2026-12-23")
            self.assertEqual([(k, n, len(p)) for k, n, p in l], [(tracks.TRAMP, "Tūī Hut to Awa Nui Stream Junction Track", 101), (tracks.WALK + tracks.CLOSED, "Nowhere Falls Walk", 101),
                                                                 (tracks.ROUTE, "Middle Ridge Track", 2), (tracks.WALK, "New Track", 2), (tracks.WALK, "New Track", 2)])
            np.testing.assert_allclose(l[2][2], [at(7, -4.2), at(9.7, -4.2)], atol=0.2)                    # (it goes 400 m from there now)
            self.assertEqual(tracks.huts(tmp), [[round(v) for v in at(-8, 5.5)] + ["Tūī"], [round(v) for v in at(4, 3)] + ["Awa Bivvy", 1], [round(v) for v in at(0, 3)] + ["Nowhere Lodge"]])
            # The file: near to, within a metre of what DOC has
            path = os.path.join(tmp, "tracks.twd")
            with mock.patch.object(sys, "argv", ["tracks.py", tmp, path]):
                tracks.main()
            from tropotab import detail
            f = detail.Detail(path)
            self.assertEqual((f.head["asof"], [v["upto"] for v in f.head["levels"]]), ("2026-12-23", [8, 40, 260]))
            L, got = f.head["levels"][0], []
            for r in range(L["row"], L["row"] + L["rows"]):
                for c in range(L["col"], L["col"] + L["cols"]):
                    b = f.cell(0, c, r)
                    for what, lines in (unpacked(b)[1] if b else {}).items():
                        got += [(what, n, q * L["unit"] + (c * L["cell"], r * L["cell"])) for n, q in lines]
            self.assertEqual({(w, n) for w, n, _ in got}, {(k, n) for k, n, _ in l})
            from scipy.spatial import cKDTree
            for k, n, p in l[:2]:
                there = np.concatenate([tracks.dense(q, 0.5) for w, m, q in got if m == n])
                self.assertLess(cKDTree(there).query(p)[0].max(), 1.6, n)

    def test_where_they_are(self):
        """tracks.py --near: every one of them, in degrees, for the heights round it"""
        with tempfile.TemporaryDirectory(prefix="tropo-topo-") as tmp:
            doc(tmp)
            out = os.path.join(tmp, "near.csv")
            with mock.patch.object(sys, "argv", ["tracks.py", "--near", tmp, out]):
                tracks.main()
            with open(out, encoding="utf-8") as f:
                p = np.array([[float(v) for v in l.split(",")] for l in f if l[0] != "#"])
            x, y = made.grid(p[:, 0], p[:, 1])
            l, h = tracks.lines(tmp)[0], tracks.huts(tmp)
            self.assertAlmostEqual(len(p), sum(np.hypot(*np.diff(q, axis=0).T).sum() for _, _, q in l) / 100 + len(h), delta=2 * len(l))
            for q in [s for _, _, s in l] + [np.array([v[:2]], float) for v in h]:
                self.assertLess(np.hypot(x - q[0, 0], y - q[0, 1]).min(), 0.6)

    def test_the_names(self):
        words = tracks.words_of(["Rocks Ahead Hut Track", "Pakihi Hut to Pakihi Roadend", "Something else"])
        for a, b in (("T3: Nth-Sth Track (Tuahu to Thompsons)", "North-South Track (Tuahu to Thompsons)"), ("Ngaawapurua/Otutu Tk Junctn To Rocks Ahe", "Ngaawapurua/Otutu Track Junction to Rocks…"),
                     ("Pakihi Tk - Pakihi Hut to Pakihi Roadend", "Pakihi Track – Pakihi Hut to Pakihi Road End"), ("Waihohonu Track (TNC)", "Waihohonu Track (Tongariro Northern Circuit)"),
                     ("W/Way To Hut Pk 1396", "Walkway to Hut Point 1396"), ("  Kanohirua Hut  to  Waiawa Hut ", "Kanohirua Hut to Waiawa Hut"), ("Nikau Loop Track 2016", "Nikau Loop Track"), (None, "")):
            self.assertEqual(tracks.named(a, words), b)

    def test_got(self):
        """tracks.py --fetch, of a pretend DOC: everything on each of its lists that lies in the box, with the day of the list"""
        class Lists(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                q = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
                if q.get("returnIdsOnly"):
                    j = {"objectIds": list(range(450, 0, -1))}
                elif "objectIds" in q:
                    j = {"features": [{"attributes": {"OBJECTID": int(i), "of": self.path.split("/")[1]}} for i in q["objectIds"].split(",")]}
                else:
                    j = {"editingInfo": {"dataLastEditDate": 1798000000000}}
                b = json.dumps(j).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lists)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with tempfile.TemporaryDirectory(prefix="tropo-topo-") as tmp, mock.patch.object(tracks, "DOC", "http://127.0.0.1:%d" % s.server_port):
            tracks.fetch(tmp)
            for name, layer in tracks.LISTS.items():
                with open(os.path.join(tmp, name + ".json")) as f:
                    j = json.load(f)
                self.assertEqual((j["asof"], len(j["features"]), {a["attributes"]["of"] for a in j["features"]}), ("2026-12-23", 450, {layer.split("/")[0]}))


class TheHeights(unittest.TestCase):
    """What the contour lines are drawn from (assets/heights.topo): in the radio's own kind of file, whose reader is held against the C in test_map.py"""
    ASSETS = os.path.join(TOP, "app", "src", "main", "assets")

    def test_fine_round_every_track(self):
        """A height every 32 m wherever a track of DOC's or a hut is on the map, and 4 km round it (as much as is on the screen beside a track when it is looked at from close by)"""
        from tropotab import detail
        with open(os.path.join(self.ASSETS, "heights.topo"), "rb") as f:
            b = f.read()
        g = lambda o, n: int.from_bytes(b[o:o + n], "little")                                                                # noqa: E731
        self.assertEqual((b[:5], g(24, 4), g(6, 2), b[18], b[19], b[22]), (b"TNTP\1", len(b), 160, 15, 3, 25))
        self.assertLess(len(b), 1 << 24)                        # (where a block starts is written in three bytes)
        west, north, sx, sy, across, down, has = g(8, 4), g(12, 4), b[16], b[17], b[20], b[21], {}

        def fine(x, y):
            """Whether the 800 m square with that spot has the fine heights; None: all of it is sea"""
            i, j = int((x - west) // 800), int((north - y) // 800)
            by, bx = j // 3, i // 3
            if (bx, by) not in has:
                t = g(64 + 4 * ((by // sy) * across + bx // sx), 4) if 0 <= bx < across * sx and 0 <= by < down * sy else 0
                k = t + 3 * ((by % sy) * sx + bx % sx)
                at, end = (g(k, 3), g(k + 3, 3)) if t else (0, 0)
                has[(bx, by)] = g(at, 2) if end > at else None
            m = has[(bx, by)]
            return None if m is None else bool(m >> 3 * (j % 3) + i % 3 & 1)
        f = detail.Detail(os.path.join(self.ASSETS, "tracks.twd"))
        L, n, bare, off = f.head["levels"][0], 0, [], [0, 0]
        for r in range(L["row"], L["row"] + L["rows"]):
            for c in range(L["col"], L["col"] + L["cols"]):
                cell = f.cell(0, c, r)
                for what, lines in (unpacked(cell)[1] if cell else {}).items():
                    for name, q in lines:
                        for x, y in (q * L["unit"] + (c * L["cell"], r * L["cell"]))[::12]:
                            x, y, n = x + made.OX, y + made.OY, n + 1
                            bare += [(name, round(x), round(y))] * (fine(x, y) is False)
                            for dx, dy in ((3900, 0), (-3900, 0), (0, 3900), (0, -3900)):
                                v = fine(x + dx, y + dy)
                                off[1] += v is not None
                                off[0] += v is False
        huts = json.loads(zlib.decompress(f.several("places")[4:], -15))["huts"]
        bare += [h for h in huts if fine(h[0] + made.OX, h[1] + made.OY) is False]
        self.assertGreater(n, 20000)
        self.assertGreater(len(huts), 240)
        # (a square that is all sea has none: where a track ends at the water, or runs by it)
        self.assertLess(len(bare), n / 500, bare[:20])
        self.assertLess(off[0], off[1] / 25)


class TheFile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="tropo-topo-")
        island(cls.tmp.name)
        cls.path = os.path.join(cls.tmp.name, "island.twd")
        with mock.patch.object(sys, "argv", ["detail.py", cls.tmp.name, cls.path]):
            made.main()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_grid_is_the_maps_own(self):
        """tools/topo/detail.py's grid against tropo-pi's nztm.py or map.js: the same metres"""
        import subprocess
        at = [(-41.2, 174.8), (-34.4, 173.0), (-37.05, 175.944), AT, (-38.6, 178.6)]
        js = "const M = require(process.argv[1]); console.log(JSON.stringify(JSON.parse(process.argv[2]).map(p => M.lib.grid(...p))))"
        r = subprocess.run(["node", "-e", js, os.path.join(TOP, "tropo-pi", "pi", "map.js"), json.dumps(at)], capture_output=True, text=True, check=True)
        for (la, lo), (x, y) in zip(at, json.loads(r.stdout)):
            a, b = made.grid(la, lo)
            self.assertLess(math.hypot(a - x, b - y), 0.01, (la, lo))

    def test_all_of_it_is_in_the_cells(self):
        from tropotab import detail
        d = detail.Detail(self.path)
        self.addCleanup(d.f.close)
        self.assertEqual([l["land"] for l in d.head["levels"]], [True, True, False])
        want = {made.LAND: 24 * 16, made.NATIVE: 16 * 9 - 9, made.FORESTRY: 25, made.MANUKA: 20, made.SCRUB: 30, made.MANGROVE: 1.5, made.WATER: math.pi * 1.44 + 1.2}
        for i, l in enumerate(d.head["levels"]):
            km2, long, names, where = {}, {}, set(), 0
            for r in range(l["row"], l["row"] + l["rows"]):
                for c in range(l["col"], l["col"] + l["cols"]):
                    b = d.cell(i, c, r)
                    if not b:
                        continue
                    where += 1
                    n, groups = unpacked(b)
                    names |= set(n)
                    for what, g in groups.items():
                        for q in g:
                            p = q if what >= made.LAND else q[1]
                            self.assertTrue((p >= 0).all() and (p * l["unit"] <= l["cell"]).all(), (what, p))
                            if what >= made.LAND:
                                km2[what] = km2.get(what, 0) + made.area(p * l["unit"]) / 1e6
                            else:
                                k = (what, q[0])
                                long[k] = long.get(k, 0) + np.hypot(*np.diff(p * l["unit"], axis=0).T).sum() / 1000
            print("cells of %d m: %d with something in them; km2 %s; km %s" % (l["cell"], where, {k: round(v, 2) for k, v in km2.items()}, {k: round(v, 1) for k, v in long.items()}))
            for what, a in want.items():
                if i == 2 and what < made.NATIVE:
                    self.assertNotIn(what, km2)
                elif i < 2 or a > 4:                    # (a smaller one is there if it lies on a cell's side, for there it could be a part of a large one)
                    self.assertAlmostEqual(km2[what] / a, 1, delta=[0.004, 0.03, 0.05][i], msg=what)
            wet = {"Awa Nui River", "Puke Stream"}
            self.assertEqual(names, [wet | {"SH99", "Nowhere Road", "Short Lane"}, wet | {"SH99", "Nowhere Road"}, set()][i])
            if i == 0:
                self.assertEqual({k: round(v) for k, v in long.items()}, {
                    (1, "Awa Nui River"): 15, (2, "Puke Stream"): 8, (3, ""): 4, (3 + made.CANAL, ""): 4, (made.ALONG + 1, "Awa Nui River"): 7,
                    (made.ROAD, "SH99"): 22, (made.ROAD + 1, "Nowhere Road"): 12, (made.ROAD + 3, "Short Lane"): 4})
        self.assertEqual(d.cell(0, d.head["levels"][0]["col"] - 1, d.head["levels"][0]["row"]), b"")
        h = json.loads(zlib.decompress(d.several("places")[4:], -15))
        self.assertEqual([(n, abs(x - spot(*at)[0]) < 1, abs(y - spot(*at)[1]) < 1) for (x, y, n), at in zip(h["huts"], ((-8, 5.5), (2, 5)))], [("Tūī Hut", True, True), ("", True, True)])
        self.assertEqual([(n, round(w / 100)) for _, _, n, w in h["lakes"]], [("Lake Nowhere", 21)])
        n = struct.unpack("<II", d.several("0/9999/9999,2/9999/9999"))
        self.assertEqual(n, (0, 0))
        for bad in ("", "0/1", "9/0/0", "x", ",".join(["0/0/0"] * 97)):
            with self.assertRaises(ValueError):
                d.several(bad)

    def test_where_it_lies_in_the_app(self):
        """In the app's own file, not packed, wherever in it: read there. Packed, or not in it: the map is without it"""
        import contextlib
        import zipfile

        from tropotab import detail, droid
        with open(self.path, "rb") as f:
            raw = f.read()
        for how, want in ((zipfile.ZIP_STORED, True), (zipfile.ZIP_DEFLATED, False), (None, False)):
            apk = os.path.join(self.tmp.name, "a.apk")
            with zipfile.ZipFile(apk, "w") as z:
                z.writestr("classes.dex", b"x" * 12345)
                if how is not None:
                    i = zipfile.ZipInfo(detail.PACKS["land"])
                    i.compress_type, i.extra = how, struct.pack("<HH3x", 0xD935, 3)         # (what aligns it)
                    z.writestr(i, raw)
                z.writestr("resources.arsc", b"y" * 999)
            env = {k: v for k, v in os.environ.items() if not k.startswith("TROPOTAB_DETAIL")}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(droid, "apk", lambda: apk, create=True), mock.patch.dict(detail._open, clear=True), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                d = detail.has("land")
                self.assertIs(detail.has("land"), d)
            self.assertEqual((d is not None, bool(said.getvalue())), (want, not want), (how, said.getvalue()))
            if d:
                self.addCleanup(d.f.close)
                one = detail.Detail(self.path)
                self.addCleanup(one.f.close)
                l = d.head["levels"][0]
                self.assertEqual([d.cell(0, l["col"] + 1, l["row"]), d.several("places")], [one.cell(0, l["col"] + 1, l["row"]), one.several("places")])

    def test_the_sea(self):
        """depths.py: areas of what is deeper than so much, whole across the cells; a square of the 3D sea floor's map read as its own page reads it; what a name is shown as"""
        import depths
        from tropotab import detail
        path = os.path.join(self.tmp.name, "sea.twd")
        sea(path)
        d = detail.Detail(path)
        self.addCleanup(d.f.close)
        self.assertEqual((d.head["bands"], [l["land"] for l in d.head["levels"]]), (depths.BANDS, [False] * 4))
        l_bands = [l["bands"] for l in depths.LEVELS]
        for i, l in enumerate(d.head["levels"]):
            km2, km, says = {}, {}, {}
            for r in range(l["row"], l["row"] + l["rows"]):
                for c in range(l["col"], l["col"] + l["cols"]):
                    b = d.cell(i, c, r)
                    for what, g in (unpacked(b)[1] if b else {}).items():
                        if what >= made.LAND:
                            km2[what] = km2.get(what, 0) + sum(made.area(p * l["unit"]) for p in g) / 1e6
                        for deep, p in g if what < made.LAND else ():
                            says.setdefault(what, set()).add(int(deep))
                            km[what, deep] = km.get((what, deep), 0) + made.length(p * l["unit"]) / 1000
            # (all to 24 km out, but for the west's; deeper than 10 m from 3.5 km out; the hole, the bank)
            ring = lambda far: (24 + 2 * far) * (16 + 2 * far)                                                                # noqa: E731
            want = {depths.KNOWN: ring(24) - 18 * 23.5 - ring(-0.3), depths.DEEP + 2: ring(24) - ring(3.5) - 18 * 20.5, depths.DEEP + 5: ring(24) - ring(16.833) - 18 * 7.167 + math.pi}
            for what, a in want.items():
                if i < 3 or what == depths.DEEP + 5:
                    self.assertAlmostEqual(km2[what] / a, 1, delta=[0.003, 0.004, 0.01, 0.03][i], msg=(i, what))
            # Its lines: a survey's to the north, with more of them close in; an estimate's round the rest; none far out
            if i == 3:
                self.assertEqual(km, {})
                continue
            plain = {b for b in depths.BANDS if b < 72 and depths.BANDS.index(b) in l_bands[i]}
            self.assertEqual(says, {depths.SURE: plain | ({15, 25, 40} if i < 2 else set()), depths.ABOUT: plain, **({depths.SURE + depths.BETWEEN: {b for b in depths.FINER if b < 72}} if i == 0 else {})})
            # (at 10 m: 3.5 km out, round three sides but for the west's; round the bank to the north of it)
            self.assertAlmostEqual(km[depths.SURE, "10"] / 37.36, 1, delta=[0.01, 0.01, 0.03][i])
            self.assertAlmostEqual(km[depths.ABOUT, "10"] / 53, 1, delta=[0.01, 0.01, 0.03][i])
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "t"))
            S = depths.Map3d.S
            y, x = np.mgrid[:S, :S]
            h = np.where((x > 300) & (y < 100), 65535, 20000 + 3 * x - 5 * y + ((x * y) % 7))
            q = (np.diff(np.diff(h, axis=0, prepend=0), axis=1, prepend=0) + 32768) % 65536 - 32768
            z = np.where(q < 0, -2 * q - 1, 2 * q)
            kind = np.where(x < 20, 251, np.where(y > 400, 6, 1)).astype(np.uint8)
            Image.fromarray(np.vstack([(z >> 8 & 255).astype(np.uint8), (z & 255).astype(np.uint8), kind])).save(os.path.join(tmp, "t", "4_1_2.png"))
            with open(os.path.join(tmp, "about.json"), "w") as f:
                json.dump({"world": {"x": 0, "y": 0, "from": 0, "step": [0.01] * 3 + [0.02] * 2 + [0.1] * 7, "offset": [299] * 3 + [600] * 2 + [4000.05] * 7}}, f)
            with open(os.path.join(tmp, "tiles.json"), "w") as f:
                json.dump([[4, 1, 2, -300.0, -150.0]], f)
            m = depths.Map3d(tmp)
            got, k = m.square(4, 1, 2)
            on = (h != 65535) & (kind != 251)
            self.assertTrue((np.isfinite(got) == on).all() and np.allclose(got[on], h[on] * 0.02 - 600, atol=1e-3))
            # A place on it: cell (100, 200) counted from its corner, the north at the top
            e, n = np.array([[8192 + 16 * 100.5]]), np.array([[3 * 8192 - 16 * 200.0]])
            v, w = m.over(e, n, (4,))
            self.assertAlmostEqual(float(v[0, 0]), float(got[206, 106:108].mean()), delta=0.01)
            self.assertEqual(int(w[0, 0]), 1)
            self.assertTrue(np.isnan(m.over(e + 1e5, n, (4,))[0]).all())
            island(tmp)
            want = [("The Island", 2, 260), ("Nowhere Harbour", 0, 130), ("Nowhere Islands", 2, 130), ("No Fish High Protection Area", 5, 40), ("Nowhere Marine Reserve", 5, 40), ("Small Bay", 0, 30),
                    ("Small Boat Harbour", 0, 30), ("A Rock", 1, 24), ("Lost Point", 2, 14)]
            self.assertEqual([tuple(n[2:]) for n in depths.names(tmp, tmp)], sorted(want + [("Top Reef", 1, 40)], key=lambda n: (-n[2], n[0])))
            # With what the 3D map has of its own: a pinnacle takes its reef's place on the list; a depth is cut off, not rounded; what is there already isn't there twice
            from rasterio.warp import transform
            def there(*at):
                e, n = spot(*at)
                return [v[0] for v in transform("EPSG:2193", "EPSG:32760", [e + made.OX], [n + made.OY])]
            with open(os.path.join(tmp, "pinnacles.json"), "w") as f:
                json.dump([["Tōp Reef", 1, *there(6, 12.5), 9.99, 20, 0], ["Top Reef 2", 1, *there(6, 12.7), 36.9, 7, 2], ["", 0, *there(8, 12), 61.5, 7, 0]], f)
            with open(os.path.join(tmp, "names.json"), "w") as f:
                json.dump([["A Rock", "", *there(0, 12.1), "r", 2], ["Made-up Pin", "dive map: 12 m", *there(9, 12), "r", 2], ["", "", *there(9, 13), "+", 3], ["5 m", "", *there(9, 13), "s", 3]], f)
            got = depths.names(tmp, tmp)
            self.assertEqual([tuple(n[2:]) for n in got], sorted(want + [("Tōp Reef 9.9 m", 4, 40), ("36 m", 4, 10), ("61 m", 4, 4), ("Made-up Pin (dive map: 12 m)", 1, 24), ("", 1, 12)], key=lambda n: (-n[2], n[1] == 4, n[0])))
            self.assertLess(math.dist([n[:2] for n in got if n[2] == "61 m"][0], spot(8, 12)), 1)

    def test_lines_that_go_on(self):
        """LINZ's lines end at every fork: those of one name are one line again, whichever way each was drawn; where three meet they stay apart; a ring is no trouble"""
        P = lambda *p: np.array(p, float)                                                                                    # noqa: E731
        got = made.joined([(1, "A", P((0, 0), (1, 0))), (1, "A", P((2, 0), (1, 0))), (1, "A", P((2, 0), (3, 0), (4, 1))), (1, "B", P((4, 1), (5, 1))),
                           (3, "", P((0, 9), (1, 9))), (3, "", P((1, 9), (2, 9))), (3, "", P((1, 9), (1, 8))),
                           (2, "C", P((0, 5), (1, 5))), (2, "C", P((1, 5), (1, 6))), (2, "C", P((1, 6), (0, 5)))])
        by = {}
        for w, n, p in got:
            by.setdefault(n, []).append(p.tolist())
        a = by["A"][0] if by["A"][0][0] == [0, 0] else by["A"][0][::-1]
        self.assertEqual((len(by["A"]), a), (1, [[0, 0], [1, 0], [2, 0], [3, 0], [4, 1]]))
        self.assertEqual((len(by["B"]), len(by[""]), sum(len(p) for p in by["C"])), (1, 3, 4))


class Services(http.server.BaseHTTPRequestHandler):
    """The map services, as far as fetch.py asks them: the island's features, three to an answer, and each time once no answer"""
    data, asked, tripped = {}, [], set()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        self.asked.append(u.path)
        kind, l, name, what = self.data[u.path.split("/")[2]]
        if not u.path.endswith("/query"):
            out = {"objectIdField": "FID", "maxRecordCount": 2000, "geometryType": kind, "fields": [{"name": "FID", "type": "esriFieldTypeOID"}] + [{"name": n, "type": "s"} for n in (name, what) if n]}
        elif "returnIdsOnly" in q:
            out = {"objectIds": [7 * i for i in range(len(l))][::-1]}
        elif self.path not in self.tripped:
            self.tripped.add(self.path)
            out = {"error": {"code": 500, "message": "busy"}}
        else:
            a, b = [int(v) for v in re.findall(r"FID [<>]= (\d+)", q["where"])]
            shape = lambda g: ({"x": g[0][0][0], "y": g[0][0][1]} if kind.endswith("Point") else {"points": g[0]} if kind.endswith("point") else  # noqa: E731
                               {"rings" if kind.endswith("Polygon") else "paths": g})
            out = {"features": [{"geometry": shape(j["g"]), "attributes": {name or "x": j["name"], what or "y": j["what"]}} for i, j in enumerate(l) if a <= 7 * i <= b][:3]}
        b = gzip.compress(json.dumps(out).encode())
        self.send_response(200)
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


class Fetched(unittest.TestCase):
    def test_all_of_it_comes(self):
        """fetch.py: every feature page by page, an answer that is cut short asked for in halves, one that fails asked for again; and what it has got is not asked for twice"""
        import fetch
        with tempfile.TemporaryDirectory(prefix="tropo-topo-") as tmp:
            src, out = os.path.join(tmp, "src"), os.path.join(tmp, "out")
            os.makedirs(src)
            island(src)

            def read(folder, n):
                with open(os.path.join(folder, n + ".ndjson"), encoding="utf-8") as f:
                    return [json.loads(l) for l in f]
            want, names = [], {}
            for name, _, which, where, what in fetch.WANT:
                key, l = which.split("/")[0], read(src, name)
                if name == "water":
                    l = [j for j in l if bool(j["what"]) == bool(what)]
                Services.data[key] = ("esriGeometry" + {"rivers": "Polyline", "roads": "Polyline", "huts": "Point", "names": "Multipoint"}.get(name, "Polygon"), l * (5 if name == "rivers" else 1),
                                      "full_road_name" if name == "roads" else "name", what)
                names.setdefault(name, []).extend(l * (5 if name == "rivers" else 1))
            s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Services)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
            at = "http://127.0.0.1:%d/s" % s.server_port
            want = [(name, at, which, where, what) for name, _, which, where, what in fetch.WANT]
            with mock.patch.object(fetch, "WANT", want), mock.patch.object(fetch.time, "sleep"), mock.patch.object(sys, "argv", ["fetch.py", out]):
                fetch.main()
                for n, l in names.items():
                    self.assertEqual(read(out, n), l, n)
                n = len([a for a in Services.asked if a.endswith("/query")])
                fetch.main()
                self.assertEqual(len([a for a in Services.asked if a.endswith("/query")]) - n, len(want))               # (only which there are)
                with mock.patch.object(sys, "argv", ["fetch.py", os.path.join(tmp, "some"), "huts", "land"]):
                    fetch.main()
            self.assertEqual(sorted(os.listdir(os.path.join(tmp, "some"))), ["huts.ndjson", "land.ndjson", "pages", "sources.txt"])
            with open(os.path.join(out, "sources.txt"), encoding="utf-8") as f:
                self.assertIn("rivers.ndjson: 25 of http", f.read())


class OnTheMap(Pages):
    def there(self, pg):
        self.until(pg, "(() => { const q = mapFast.state(); return q.on && !gmap.missing && !q.need && !q.asked && !q.come && !q.naming && !gmap.dirty; })()", 60)
        time.sleep(0.3)

    def look(self, pg, r, x=0, y=0):
        """The map with a place in kilometres from the island's middle at its own; (its picture, a function: kilometres to a dot of it)"""
        pg.evaluate("([x, y, r]) => { gmap.view = { x, y, r }; gmap.flush(); gmap.moved(); }", spot(x, y) + [r])
        time.sleep(0.1)
        self.there(pg)
        b = pg.locator("#g-mapbox").screenshot()
        if os.environ.get("KEEP"):
            with open(os.path.join(os.environ["KEEP"], "topo-%g-%g-%g.png" % (r, x, y)), "wb") as f:
                f.write(b)
        a = np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(int)
        k = a.shape[1] / pg.locator("#g-mapbox").bounding_box()["width"]

        def dot(x, y):
            px = pg.evaluate("([x, y]) => [gmap.sx(x), gmap.sy(y)]", spot(x, y))
            return int(round(px[0] * k)), int(round(px[1] * k))
        return a, dot

    def is_(self, a, at, colour, most=9):
        x, y = at
        want = [int(colour[i:i + 2], 16) for i in (1, 3, 5)]
        got = np.median(a[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3), axis=0)
        self.assertLess(np.abs(got - want).max(), most, "%s is at dot %s, not %s" % (got, at, colour))

    def test_the_island(self):
        tmp = tempfile.TemporaryDirectory(prefix="tropo-topo-")
        self.addCleanup(tmp.cleanup)
        island(tmp.name)
        path = os.path.join(tmp.name, "island.twd")
        with mock.patch.object(sys, "argv", ["detail.py", tmp.name, path]):
            made.main()
        wet = os.path.join(tmp.name, "sea.twd")
        sea(wet)
        doc(tmp.name)
        ways = os.path.join(tmp.name, "tracks.twd")
        with mock.patch.object(sys, "argv", ["tracks.py", tmp.name, ways]):
            tracks.main()
        with mock.patch.dict(os.environ, TROPOTAB_DETAIL_LAND=path, TROPOTAB_DETAIL_SEA=wet, TROPOTAB_DETAIL_TRACKS=ways):
            h = self.tablet()
        pg, bad = self.page(h, "/", None, (800, 1128))
        self.until(pg, "typeof tropoTab !== 'undefined'")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.topo)")
        pg.evaluate("document.querySelector('#g-mapbox [data-a=full]').click()")
        time.sleep(0.4)
        worker = pg.evaluate("fetch('/map-worker.js').then(r => r.text())")
        green = {k.lower(): c for k, c in re.findall(r'\[(SCRUB|FELLED|FORESTRY|MANUKA|NATIVE), "(#\w{6})"', worker)}
        green["mangrove"] = re.search(r'MARSH = "(#\w{6})"', worker).group(1)
        col = {k: pg.evaluate("gmap.c." + k) for k in ("land", "water", "river", "shore")}
        # Near and further out, by both of the levels that have the coast
        for r in (33, 60):
            a, dot = self.look(pg, r)
            for what, x, y in (("native", -9, 0), ("native", 0, 4.5), ("forestry", 9.5, 0), ("manuka", 10, 5), ("scrub", -9, -3), ("mangrove", -12.4, -3.5)):
                self.is_(a, dot(x, y), green[what])
            for x, y in ((-4.5, 2.5), (10, -5), (-11, 6)):
                self.is_(a, dot(x, y), col["land"])
            for x, y in ((3, -5.6), (-12.8, 6)):                    # (a lake; the sea where nothing is known of it)
                self.is_(a, dot(x, y), col["water"])
            # No line where a cell ends: over the bush along a line that crosses three of them, all is one colour (the names keep off it)
            ends = [dot(-9.6, 0.2), dot(-6.4, 0.35)], [dot(-2.6, 6.6), dot(5.6, 6.6)]
            row = np.concatenate([a[np.linspace(y0, y1, 300).round().astype(int), np.linspace(x0, x1, 300).round().astype(int)] for (x0, y0), (x1, y1) in ends])
            self.assertEqual(int(np.abs(row - np.median(row, axis=0)).max()), 0, "at %g m a dot there is a line across the bush" % r)
            # The river, the stream and the bush's edge are there
            for (xa, ya), (xb, yb), c in (((4.45, -1.1), (4.75, -0.5), "river"), ((-12.3, 0), (-11.7, 0), "shore")):
                (p, q), (s, t) = dot(xa, ya), dot(xb, yb)
                part = a[min(q, t) - 6:max(q, t) + 7, min(p, s) - 6:max(p, s) + 7].reshape(-1, 3)
                want = np.array([int(col[c][i:i + 2], 16) for i in (1, 3, 5)])
                self.assertLess(np.abs(part - want).max(axis=1).min(), 40, (r, c))
        # How deep it is: only in the water, whatever the shore is like; nothing where nothing is known; what dries; and no line where two cells meet
        deep = re.search(r'DEEPER = \[([^\]]*)\]', worker).group(1).replace('"', "").split(", ")
        shallow, dries = re.search(r'SHALLOW = "(#\w+)", DRY = "(#\w+)"', worker).groups()
        for r in (33, 60):
            a, dot = self.look(pg, r, 6, 4)
            for x, y, c in ((0, 8.4, shallow if r < 40 else deep[0]), (0, 9.2, deep[0]), (-5, 10.7, deep[1]), (5, 13, deep[2]), (18, 0, deep[5]), (2, 11, dries), (0, 7.6, col["land"]), (4, 6, green["native"])):
                self.is_(a, dot(x, y), c)
            (x0, y0), (x1, y1) = dot(6, 13), dot(17, 13)
            row = a[np.linspace(y0, y1, 300).round().astype(int), np.linspace(x0, x1, 300).round().astype(int)]
            self.assertEqual(int(np.abs(row - np.median(row, axis=0)).max()), 0, "at %g m a dot there is a line across the sea" % r)
            # At 10 m a line: a whole one where it was surveyed, dashes where it is an estimate
            for n, least, most in ((11.5, 0.97, 1), (-11.5, 0.35, 0.8)):
                (x0, y0), (x1, _) = dot(4.5, n), dot(11, n)
                part = a[y0 - 4:y0 + 5, x0:x1].astype(int).sum(axis=2)
                lit = part[2:7].max(axis=0) > np.maximum(np.median(part[0]), np.median(part[8])) + 12
                self.assertTrue(least <= lit.mean() <= most, (r, n, lit.mean()))
        # The names: the river's and the stream's along them, the hut's under it, each where nothing else has its colour
        for name, x, y, colour in (("Awa Nui River", 2, -4, (142, 203, 246)), ("Puke Stream", 1.5, 1.2, (142, 203, 246)), ("Tūī", -8, 5.5, (255, 180, 84)),
                                   ("SH99", -6, -7.2, (217, 212, 198)), ("Lake Nowhere", 3, -5, (142, 203, 246)), ("Nowhere Bay", 0, 15, (142, 203, 246)),
                                   ("Made-up Reef", 4, 10, (243, 192, 138)), ("a depth", 8, 12, (181, 220, 238)),
                                   ("12 m", 9, 14, (243, 192, 138)), ("Nowhere Marine Reserve", -3, -12, (244, 167, 160))):
            a, dot = self.look(pg, 12, x, y)
            n = int((np.abs(a - np.array(colour)).max(axis=2) < 24).sum())
            self.assertGreater(n, 60, name + " isn't there")
        # DOC's tracks: by its own full lines, bends and all, in dashes; a closed one in red, and it says so; each with its name; from further out as well, but for the short walks
        way, shut = (np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)]) for c in (pg.evaluate("gmap.c.track"), re.search(r'SHUT = "(#\w{6})"', worker).group(1)))
        for r, x, y, of, c, there in ((1.5, -7.5, 4, -9, way, True), (1.5, 3.5, 4.2, 2, shut, True), (30, -7.5, 4, -9, way, True), (30, 3.5, 4.2, 2, shut, True), (100, -7.5, 4, -9, way, True), (100, 3.5, 4.2, 2, shut, False),
                                      (6, 8.4, -4.2, None, way, True)):
            a, dot = self.look(pg, r, x, y)
            on = 0
            for i in range(-40, 41):
                u = x + i * min(0.0035 * r, 0.032)                                      # (they are 3 km long)
                px, py = dot(u, y + (0.008 * math.sin((u - of) / 0.03) if of is not None else 0))
                on += bool((np.abs(a[py - 4:py + 5, px - 4:px + 5] - c).max(axis=2) < 40).any())
            self.assertTrue(on > (70 if r < 100 else 30) if there else on == 0, (r, x, y, on))
        for x, y, c in ((-7.5, 4, way), (3.5, 4.2, shut)):
            a, dot = self.look(pg, 4, x, y)
            py, n = dot(x, y)[1], np.abs(a - c).max(axis=2) < 24
            self.assertGreater(int(n[py - 26:py - 6].sum() + n[py + 6:py + 26].sum()), 60, "a track is without its name at %s, %s" % (x, y))
        self.assertIn("23 December 2026", pg.evaluate("document.querySelector('#g-mapbox .tm-about').textContent"))
        # What its colours are, and whose it is, is behind the ⓘ: in the colours it is drawn with
        pg.locator("#g-mapbox .tm-credit").tap()
        key = pg.locator("#g-mapbox .tm-detail .tm-key")
        self.assertTrue(key.is_visible() and pg.get_by_text("Land Cover Database").first.is_visible())
        rgb = lambda c: "rgb(%d, %d, %d)" % tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))                                     # noqa: E731
        want = {"Bush": green["native"], "Mānuka, kānuka": green["manuka"], "Pine and other planted trees": green["forestry"], "Felled pine": green["felled"], "Scrub": green["scrub"],
                "Mangroves": green["mangrove"], "Water": col["water"], "dries": dries, "0–2": shallow, "2–5": deep[0], "5–10": deep[1], "10–20": deep[2], "20–30": deep[3], "30–50": deep[4],
                "50–100": deep[5], "100–200": deep[6], "deeper": deep[7]}
        got = pg.evaluate("Object.fromEntries([...document.querySelectorAll('#g-mapbox .tm-key span:has(i)')].map(s => [s.textContent, getComputedStyle(s.firstChild).backgroundColor]))")
        self.assertEqual({k: got[k] for k in want}, {k: rgb(v) for k, v in want.items()})
        pg.locator("#g-mapbox .tm-x").tap()
        # Far out it is the basemap's own again, with nothing broken; and the sea floor's and the photos' maps are bare
        self.look(pg, 900)
        self.assertEqual([b for b in bad if "ERR" not in b], [])

    def test_the_heights(self):
        """The page draws its contour lines from the tablet's own heights; asked for again, it is only told that they are still the same; an app without them has the Pi's"""
        path = os.path.join(TheHeights.ASSETS, "heights.topo")
        with open(path, "rb") as f, open(os.path.join(TOP, "tropo-pi", "pi", "maps", "north-island.topo"), "rb") as g:
            own, pis = f.read(), g.read()
        with mock.patch.dict(os.environ, TROPOTAB_HEIGHTS=path):
            h = self.tablet()
        self.assertEqual(h.ask("/maps/north-island.topo", raw=True), (200, own))
        self.assertEqual(h.ask("/maps/north-island.topo", raw=True, headers={"If-None-Match": '"%08x"' % struct.unpack_from("<I", own, 28)}), (304, b""))
        h.close()
        h = self.tablet()
        self.assertEqual(h.ask("/maps/north-island.topo", raw=True), (200, pis))

    def test_without_it(self):
        """No such file in the app: the map as the Pi has it, and nobody complains"""
        h = self.tablet()
        self.assertEqual([h.ask(a, raw=True)[0] for a in ("/tab/detail/land.json", "/tab/detail/land?c=places", "/tab/detail/sea.json", "/tab/detail/tracks.json", "/tab/detail/mars.json")], [404] * 5)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined'")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.topo) && mapFast.state().squares > 0")
        pg.locator("#g-mapbox .tm-credit").tap()
        self.assertEqual((pg.locator("#g-mapbox .tm-about").is_visible(), pg.locator("#g-mapbox .tm-detail .tm-key").is_visible()), (True, False))
        self.assertEqual([b for b in bad if "404" not in b], [])


if __name__ == "__main__":
    unittest.main()
