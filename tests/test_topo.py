#!/usr/bin/env python3
# test_topo.py - the topo map's detail: got from map services (tools/topo/fetch.py, here from pretend ones), made of that (tools/topo/detail.py, of an island that isn't there), given out
# by the tablet's program (tropotab/detail.py) and drawn by the page's workers (web/map-worker.js, tools/map/map.c): the coast, the bush, the streams and the roads with their names, the
# lakes, the huts; and without it the map as it was.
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
    }
    for name, l in what.items():
        with open(os.path.join(folder, name + ".ndjson"), "w", encoding="utf-8") as f:
            for g, n, w in l:
                f.write(json.dumps({"g": g, "name": n, "what": w}) + "\n")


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
                    i = zipfile.ZipInfo(detail.PACK)
                    i.compress_type, i.extra = how, struct.pack("<HH3x", 0xD935, 3)         # (what aligns it)
                    z.writestr(i, raw)
                z.writestr("resources.arsc", b"y" * 999)
            env = {k: v for k, v in os.environ.items() if k != "TROPOTAB_DETAIL"}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(droid, "apk", lambda: apk, create=True), mock.patch.object(detail, "_open", None), \
                    contextlib.redirect_stdout(io.StringIO()) as said:
                d = detail.has()
                self.assertIs(detail.has(), d)
            self.assertEqual((d is not None, bool(said.getvalue())), (want, not want), (how, said.getvalue()))
            if d:
                self.addCleanup(d.f.close)
                one = detail.Detail(self.path)
                self.addCleanup(one.f.close)
                l = d.head["levels"][0]
                self.assertEqual([d.cell(0, l["col"] + 1, l["row"]), d.several("places")], [one.cell(0, l["col"] + 1, l["row"]), one.several("places")])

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
            shape = lambda g: {"x": g[0][0][0], "y": g[0][0][1]} if kind.endswith("Point") else {"rings" if kind.endswith("Polygon") else "paths": g}       # noqa: E731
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
                Services.data[key] = ("esriGeometry" + {"rivers": "Polyline", "roads": "Polyline", "huts": "Point"}.get(name, "Polygon"), l * (5 if name == "rivers" else 1),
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
        self.assertLess(np.abs(got - want).max(), most, "%s is there, not %s" % (got, colour))

    def test_the_island(self):
        tmp = tempfile.TemporaryDirectory(prefix="tropo-topo-")
        self.addCleanup(tmp.cleanup)
        island(tmp.name)
        path = os.path.join(tmp.name, "island.twd")
        with mock.patch.object(sys, "argv", ["detail.py", tmp.name, path]):
            made.main()
        with mock.patch.dict(os.environ, TROPOTAB_DETAIL=path):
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
            for x, y in ((3, -5.6), (12.6, 0), (0, 8.7)):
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
        # The names: the river's and the stream's along them, the hut's under it, each where nothing else has its colour
        for name, x, y, colour in (("Awa Nui River", 2, -4, (142, 203, 246)), ("Puke Stream", 1.5, 1.2, (142, 203, 246)), ("Tūī Hut", -8, 5.5, (255, 180, 84)),
                                   ("SH99", -6, -7.2, (217, 212, 198)), ("Lake Nowhere", 3, -5, (142, 203, 246))):
            a, dot = self.look(pg, 12, x, y)
            n = int((np.abs(a - np.array(colour)).max(axis=2) < 24).sum())
            self.assertGreater(n, 60, name + " isn't there")
        # What its colours are, and whose it is, is behind the ⓘ: in the colours it is drawn with
        pg.locator("#g-mapbox .tm-credit").tap()
        key = pg.locator("#g-mapbox .tm-key")
        self.assertTrue(key.is_visible() and pg.get_by_text("Land Cover Database").first.is_visible())
        rgb = lambda c: "rgb(%d, %d, %d)" % tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))                                     # noqa: E731
        want = {"Bush": green["native"], "Mānuka, kānuka": green["manuka"], "Pine and other planted trees": green["forestry"], "Felled pine": green["felled"], "Scrub": green["scrub"],
                "Mangroves": green["mangrove"], "Water": col["water"]}
        got = pg.evaluate("Object.fromEntries([...document.querySelectorAll('#g-mapbox .tm-key span')].map(s => [s.textContent, getComputedStyle(s.firstChild).backgroundColor]))")
        self.assertEqual({k: got[k] for k in want}, {k: rgb(v) for k, v in want.items()})
        pg.locator("#g-mapbox .tm-x").tap()
        # Far out it is the basemap's own again, with nothing broken; and the sea floor's and the photos' maps are bare
        self.look(pg, 900)
        self.assertEqual([b for b in bad if "ERR" not in b], [])

    def test_without_it(self):
        """No such file in the app: the map as the Pi has it, and nobody complains"""
        h = self.tablet()
        self.assertEqual([h.ask(a, raw=True)[0] for a in ("/tab/detail.json", "/tab/detail?c=places")], [404, 404])
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined'")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.topo) && mapFast.state().squares > 0")
        pg.locator("#g-mapbox .tm-credit").tap()
        self.assertEqual((pg.locator("#g-mapbox .tm-about").is_visible(), pg.locator("#g-mapbox .tm-key").is_visible()), (True, False))
        self.assertEqual([b for b in bad if "404" not in b], [])


if __name__ == "__main__":
    unittest.main()
