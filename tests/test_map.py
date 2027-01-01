#!/usr/bin/env python3
# test_map.py - the flat maps as this tablet draws them (web/map-fast.js, web/map-worker.js, tools/map/map.c): the same map as the Pi's
# own way of drawing it, in every layer, near and far, out to the whole world; under a finger; with the graphics chip taken away and given back; and the
# Pi's way where a browser can't do it. And the C by itself against what it takes the place of.
#
# Needs what test_page.py needs, and node. KEEP=folder keeps the pictures.

import hashlib
import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE]
import test_page as t  # noqa: E402
from test_page import Pages  # noqa: E402

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

PLACE = (-36.95, 175.65)                # in the Coromandel's hills, with the sea on both sides from further out
# The world under it: all of it, a country with borders, where the island's own map ends, and past 180 degrees
WORLD = ("the whole world", 0, 175, 1e9), ("Europe", 47, 10, 6000), ("Cook Strait", -41.25, 174.2, 200), ("Fiji", -17, 179.9, 2500)


def card(folder):
    """A T-Deck's card on which every tile is another, so that it shows how they are laid, and a list of the sea floor's names"""
    def number(lon, lat, z):
        return int((lon + 180) / 360 * 2 ** z), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)
    for kind in ("sea", "aerial"):
        for z in range(8, 14):
            (x0, y0), (x1, y1), blocks = number(175.3, -36.4, z), number(176.5, -37.4, z), {}
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    sea = kind == "sea"
                    im = Image.new("RGB", (256, 256), (214, 231, 247) if sea else (60 + 40 * ((x + y) % 3), 90 + 30 * (x % 3), 50 + 20 * (y % 4)))
                    d = ImageDraw.Draw(im)
                    for i in range(-256, 256, 32):
                        d.line((i, 0, i + 256, 256), fill=(58, 125, 148) if sea else (200, 200, 180), width=2)
                    d.ellipse((40, 40, 90, 70 + 40 * (x % 3)), fill=(10, 30, 90))
                    b = io.BytesIO()
                    if sea:
                        q = im.quantize(3, dither=Image.Dither.NONE)
                        p = q.getpalette()
                        cols = [p[i] >> 3 << 11 | p[i + 1] >> 2 << 5 | p[i + 2] >> 3 for i in range(0, 9, 3)]
                        b.write(struct.pack("<B3H", 3, *cols) + zlib.compress(q.tobytes()))
                    else:
                        im.save(b, "JPEG", quality=85)
                    blocks.setdefault((x // 64, y // 64), {})[(x, y)] = b.getvalue()
            for (cx, cy), tiles in blocks.items():
                path = os.path.join(folder, "maps", kind, str(z), "%d_%d.tdp" % (cx, cy))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(t.block(z, cx, cy, tiles, 0 if kind == "sea" else 1))
        with open(os.path.join(folder, "maps", kind, "info.txt"), "w") as f:
            f.write("A made-up one\n")
    with open(os.path.join(folder, "maps", "sea", "names.txt"), "w") as f:
        f.write("# names 1\n-36.93\t175.95\tp\t1\t9\t22\tA made-up rock\n-36.75\t175.80\ta\t1\t8\t22\tSome islands\n-36.80\t175.95\tw\t2\t9\t22\tA bay\n")
    with open(os.path.join(folder, "maps", "sea", "colours.txt"), "w") as f:
        f.write("# colours 1\nDark\nc\td73e\t0864\nc\t3bf2\t7ddf\nsea\td6e7f7\t04141f\nland\t202822\tc8d0c0\nname\tf0f0f0\t000000\nwater\t80c0ff\nclosed\tff6060\n")
    return folder


COLOURS = {12: (40, 170, 60), 13: (200, 50, 40), 14: (40, 70, 200), 15: (230, 210, 50)}         # (each zoom's photos)


def photos(folder, half=False):
    """A card whose photos go to zoom 13 everywhere, and to 15 for some 8 km round PLACE; half: of zoom 13 only the western half has come so far"""
    def number(lat, lon, z):
        return (lon + 180) / 360 * 2 ** z, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z
    for z in range(8, 16):
        b = io.BytesIO()
        Image.new("RGB", (256, 256), COLOURS.get(z, (90, 90, 90))).save(b, "JPEG", quality=95)
        (x0, y0), (x1, y1), blocks = (map(int, number(-36.4, 175.3, z))), (map(int, number(-37.4, 176.5, z))), {}
        if z > 13:
            n, (x, y) = 1 << z - 13, map(int, number(*PLACE, 13))
            x0, y0, x1, y1 = n * x - n // 2, n * y - n // 2, n * x + 3 * n // 2 - 1, n * y + 3 * n // 2 - 1
        elif z == 13 and half:
            x1 = 2 * int(number(-37, 175.9, 12)[0]) - 1
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                blocks.setdefault((x // 64, y // 64), {})[(x, y)] = b.getvalue()
        for (cx, cy), tiles in blocks.items():
            path = os.path.join(folder, "maps", "aerial", str(z), "%d_%d.tdp" % (cx, cy))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(t.block(z, cx, cy, tiles, 1))
    return folder


class TestTheC(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_it_is_the_same(self):
        """tools/map/map.c, as it is in web/map-wasm.js: the heights as map.js reads them, a sea-floor tile dot for dot as map_packs.py makes it"""
        import random
        import tempfile

        import map_packs as mp
        with open(os.path.join(TOP, "tools", "map", "map.c"), "rb") as f:
            made_of = hashlib.sha256(f.read()).hexdigest()
        with open(os.path.join(TOP, "app", "src", "main", "python", "tropotab", "web", "map-wasm.js")) as f:
            self.assertIn(made_of, f.read(400), "map.c has changed: run tools/map/build.sh")
        rng = np.random.default_rng(5)
        random.seed(5)

        def code(r, g, b):
            return r >> 3 << 11 | g >> 2 << 5 | b >> 3
        # The sea floor's own colours, and LINZ's: paper, contour lines, bush, shading, the sea, roads, ink and its soft edges
        own = [code(*c) for c in ((0xD7, 0xE7, 0xF7), (0x3B, 0x7D, 0x94), (10, 30, 90), (190, 16, 16), (120, 180, 220))] + [mp.DRIES, 0]
        linz = [(238, 236, 226), (214, 231, 247), (200, 200, 190), (231, 170, 90), (180, 120, 60), (150, 200, 140), (90, 140, 80), (20, 20, 20),
                (60, 60, 60), (80, 80, 80), (81, 81, 80), (120, 118, 110), (40, 90, 200), (230, 40, 30), (255, 255, 255), (165, 100, 40), (140, 100, 95),
                (41, 41, 41), (40, 40, 40)]
        other = mp.colours("# colours 1\nDark\n" + "".join("c\t%04x\t%04x\n" % (c, rng.integers(0, 65536)) for c in own) +
                           "sea\td6e7f7\t04141f\nland\t202822\tc8d0c0\nname\tf0f0f0\t000000\nwater\t80c0ff\nclosed\tff6060\n")
        with tempfile.TemporaryDirectory() as tmp:
            jobs = []
            for i in range(48):
                n = int(rng.choice([1, 2, 5, 17, 60, 200, 255, 256]))
                pal = [int(rng.integers(0, 65536)) if rng.random() < .3 else random.choice(own) if rng.random() < .4 else code(*random.choice(linz)) for _ in range(n)]
                y, x = np.mgrid[:256, :256]
                px = [lambda: rng.integers(0, n, (256, 256)), lambda: np.repeat(np.repeat(rng.integers(0, n, (32, 32)), 8, 0), 8, 1),
                      lambda: ((np.sin(y / 17) + np.cos(x / 23) + 2) / 4 * (n - 1)).astype(int),
                      lambda: np.where(rng.random((256, 256)) < .06, rng.integers(0, n, (256, 256)), rng.integers(0, n))][i % 4]().astype(np.uint8)
                if i % 10 == 9:
                    px = rng.integers(0, 256, (256, 256)).astype(np.uint8)          # (numbers past the end of the list)
                z = zlib.compressobj([0, 1, 6, 9][i // 4 % 4], zlib.DEFLATED, 15, 9, zlib.Z_FIXED if i % 11 == 3 else zlib.Z_DEFAULT_STRATEGY)
                raw = bytes([n & 255]) + struct.pack("<%dH" % n, *pal) + z.compress(px.tobytes()) + z.flush()
                for how in ("plain", "own", "dark"):
                    im = Image.open(io.BytesIO(mp.png(raw, None if how == "plain" else other, how == "dark"))).convert("RGB")
                    name = "%02d_%s" % (i, how)
                    for ext, data in ((".raw", raw), (".rgb", im.tobytes())):
                        with open(os.path.join(tmp, name + ext), "wb") as f:
                            f.write(data)
                    jobs.append([name, how])
            with open(os.path.join(tmp, "jobs.json"), "w") as f:
                json.dump({"jobs": jobs, "colours": {"map": [[c, list(v)] for c, v in other["map"].items()], "sea": [v for q in other["sea"] for v in q],
                                                     "land": [v for q in other["land"] for v in q]}}, f)
            r = subprocess.run(["node", os.path.join(HERE, "map_same.js"), tmp], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        j = json.loads(r.stdout)
        print("%d tiles of heights: %.0f ms in C, %.0f in JavaScript" % (j["heights"], j["c_ms"], j["js_ms"]))
        self.assertGreater(j["heights"], 12000)
        self.assertEqual((j["heights_off"], j["tiles"], j["tiles_off"], j["damaged"]), (0, len(jobs), [], 0))


class TestMaps(Pages):
    def picture(self, pg, name, box="#g-mapbox"):
        b = pg.locator(box).screenshot()
        if os.environ.get("KEEP"):
            with open(os.path.join(os.environ["KEEP"], "map-%s.png" % name), "wb") as f:
                f.write(b)
        return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(int)

    def there(self, pg, m="gmap"):
        """Until the map has all it wants for what is in sight"""
        self.until(pg, "(() => { const q = mapFast.state(), k = %s.pack, w = k && %s.wanted(); return (q.on ? !%s.missing && !q.need && !q.asked && !q.come && !q.naming "
                       ": q.on === false && !%s.queue.length && !TropoMap.lib.WORLD.coming.size) && !%s.dirty && (!k || w.want.every(([x, y]) => k.tile(w.z, x, y)) && w.under.every(([x, y, d]) => k.tile(w.z - d, x >> d, y >> d))); })()"
                       % ((m,) * 5), 60)
        time.sleep(0.3)

    def go(self, pg, r, lat=PLACE[0], lon=PLACE[1], m="gmap"):
        pg.evaluate("([lat, lon, r]) => { const [x, y] = TropoMap.lib.grid(lat, lon); %s.view = { x, y, r }; %s.flush(); %s.moved(); }" % ((m,) * 3), [lat, lon, r])
        time.sleep(0.1)
        self.there(pg, m)

    def test_as_the_pi_draws_it(self):
        """Every layer near and far, with a track, waypoints, places and stations on it, against map.js's own drawing"""
        h = self.tablet(cards=[card(os.path.join(self.tmp.name, "card"))])
        over = """([m]) => { const E = 1e7, at = (a, o) => [a * E, o * E, false];
          m.setOverlay({ fix: { lat: -36.96, lon: 175.66 }, tracks: [Array.from({ length: 60 }, (_, i) => at(-36.9 - i * .002, 175.6 + Math.sin(i / 6) * .03))],
            waypoints: [{ lat: -36.93 * E, lon: 175.63 * E, name: "Camp" }], stations: [{ id: "a", name: "ZL0TST", lat: -36.98, lon: 175.7, icon: null, code: "/>", color: "#5cd65c", course: 40, trail: [[-36.99, 175.68]] }] });
          m.setPlaces([{ id: 1, lat: -36.97 * E, lon: 175.61 * E, name: "A good spot", kind: "fish" }], null); }"""
        seen = {}
        for how in ("tablet", "pi"):
            pg, bad = self.page(h, "/", (lambda p: p.route("**/map-worker.js", lambda r: r.abort())) if how == "pi" else None)
            self.until(pg, "typeof tropoTab !== 'undefined'")
            pg.evaluate("go('s-gps')")
            self.until(pg, "!!(gmap && gmap.topo)")
            self.assertEqual(pg.evaluate("mapFast.state().on"), how == "tablet", pg.evaluate("mapFast.state()"))
            pg.evaluate("window.gfix = null")
            for r in (1, 6, 16, 45, 128, 256, 700, 3000):
                self.go(pg, r)
                seen[how, "topo", r] = self.picture(pg, "topo-%d-%s" % (r, how))
            for name, lat, lon, r in WORLD:
                self.go(pg, r, lat, lon)
                seen[how, name, r] = self.picture(pg, "%s-%s" % (name.replace(" ", "-"), how))
            pg.evaluate("([o]) => eval(o)([gmap])", [over])
            self.go(pg, 40)
            seen[how, "topo with all on it", 40] = self.picture(pg, "over-%s" % how)
            for k in ("sea", "aerial"):
                if how == "tablet":
                    pg.evaluate("k => { document.getElementById('g-' + k).open = true; document.getElementById('tab-load-' + k).click(); }", k)
                else:
                    pg.evaluate("k => gmap.pickLayer(k)", k)
                self.until(pg, "gmap.layerId === '%s'" % k)
                for r in (14, 40, 160, 420):
                    self.go(pg, r, -36.9, 175.9)
                    seen[how, k, r] = self.picture(pg, "%s-%d-%s" % (k, r, how))
            pg.evaluate("gmap.pickLayer('dark')")
            self.go(pg, 40, -36.9, 175.9)
            seen[how, "dark", 40] = self.picture(pg, "dark-%s" % how)
            self.assertEqual([b for b in bad if "ERR_FAILED" not in b], [])
        for (how, layer, r), a in sorted(seen.items(), key=str):
            if how == "tablet":
                off = np.abs(a - seen["pi", layer, r]).max(axis=2)
                print("%-20s %4d m a dot: %.1f of 255 from the Pi's on the whole, %.2f %% of it far off" % (layer, min(r, 9999), off.mean(), (off > 70).mean() * 100))
                self.assertGreater(a.std(), 3, "there is nothing on it: %s, %d" % (layer, r))
                self.assertLess(off.mean(), 7, (layer, r))
                self.assertLess((off > 70).mean(), 0.012, (layer, r))

    def test_the_world_comes_later(self):
        """Its map can't be had at first: the island's own is there all the same, and the world once it can"""
        h = self.tablet()
        out = [True]
        pg, bad = self.page(h, "/", lambda p: p.route("**/maps/world.map", lambda r: r.fulfill(status=503) if out[0] else r.continue_()))
        self.until(pg, "typeof tropoTab !== 'undefined'")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.topo)")
        self.go(pg, 700)
        a = self.picture(pg, "no-world")
        self.go(pg, 3000, -27, 145)
        none = self.picture(pg, "no-australia")
        self.assertLess((np.abs(none - none[200, 100]).max(axis=2) > 8).mean(), 0.1)       # (the map's buttons)
        out[0] = False
        end = time.monotonic() + 40
        while (np.abs(self.picture(pg, "australia") - none).max(axis=2) > 30).mean() < 0.3:
            self.assertLess(time.monotonic(), end)
            time.sleep(1)
        self.go(pg, 700)
        b = self.picture(pg, "the-world")
        green = [(q[..., 1] > q[..., 2] + 6).mean() for q in (a, b)]
        self.assertGreater(green[1], green[0] + 0.1, green)            # (the land in its colours)
        self.assertEqual([x for x in bad if "503" not in x and "world" not in x], [])

    def test_photos_closer_in_one_part(self):
        """Photos that go closer in one part than in the rest: they are there everywhere, however close one looks, and the map doesn't run off to that part"""
        for half in (False, True):
            h = self.tablet(cards=[photos(os.path.join(self.tmp.name, "card-%d" % half), half)])
            a = h.ask("/api/maps")[1]["aerial"]
            self.assertEqual((a["zmin"], a["zmax"], a["whole"], a["gaps"]), (8, 15, 13, half))
            self.assertEqual(a["lines"][-1], "Sharp to about 15 m to a dot. Closer in some places: down to about 4 m.")
            self.assertLess(a["box"][0], 175.31)
            self.assertGreater(a["box"][2], 175.86 if half else 176.49)
            pg, bad = self.page(h, "/")
            self.until(pg, "typeof tropoTab !== 'undefined'")
            pg.evaluate("go('s-gps')")
            self.until(pg, "!!(gmap && gmap.topo) && mapFast.state().on && !!TropoMap.lib.AERIAL.info")
            self.go(pg, 300, -36.7, 175.6)
            pg.evaluate("gmap.pickLayer('aerial')")
            self.there(pg)
            r, lat, lon = pg.evaluate("[gmap.view.r, ...TropoMap.lib.ungrid(gmap.view.x, gmap.view.y)]")
            self.assertEqual((r, round(lat, 3), round(lon, 3)), (300, -36.7, 175.6))
            # (how close: meters a dot; where; and which zooms' photos are to be seen in the middle of the map, by how much of it)
            for r, lat, lon, zooms in ((3, *PLACE, {15: 1}), (1, -36.6, 175.6, {13: 1}), (3, -36.6, 175.6, {13: 1}), (6, -36.6, 175.6, {13: 1}), (20, -36.6, 175.6, {13: 1}), (12, *PLACE, {14: 1}),
                                       (3, -36.6, 176.2, {12 if half else 13: 1}), (12, -36.6, 176.2, {12 if half else 13: 1}), (3, PLACE[0], 175.716, {15: .1, 13: .1})):
                self.go(pg, r, lat, lon)
                p = self.picture(pg, "part-%d-%g-%g-%g" % (half, r, lat, lon))
                p = p[p.shape[0] // 4:p.shape[0] * 3 // 4, p.shape[1] // 4:p.shape[1] * 3 // 4]
                of = {z: float((np.abs(p - np.array(c)).max(axis=2) < 14).mean()) for z, c in COLOURS.items()}
                self.assertGreater(sum(of[z] for z in zooms), 0.97, (half, r, lat, lon, of))
                self.assertTrue(all(of[z] >= min(n, .97) for z, n in zooms.items()), (half, r, lat, lon, of))
            # From somewhere without any it goes to them, all of them
            pg.evaluate("gmap.pickLayer('topo')")
            self.go(pg, 40, -39.0, 175.6)
            pg.evaluate("gmap.pickLayer('aerial')")
            self.there(pg)
            lat, lon = pg.evaluate("TropoMap.lib.ungrid(gmap.view.x, gmap.view.y)")
            self.assertAlmostEqual(lat, -36.9, delta=0.1)
            self.assertAlmostEqual(lon, 175.6 if half else 175.9, delta=0.1)
            self.assertEqual(bad, [])

    def test_closer_on_the_photos(self):
        """On the photos two steps closer than on the topo map, by the button and by two fingers, which don't push the map aside once it goes no closer; kept over a start of the page, and
        back to the topo map's own closest with that"""
        h = self.tablet(cards=[photos(os.path.join(self.tmp.name, "card"), False)])
        pg, bad = self.page(h, "/")

        def opened():
            self.until(pg, "typeof tropoTab !== 'undefined'")
            pg.evaluate("go('s-gps')")
            self.until(pg, "!!(gmap && gmap.topo) && mapFast.state().on && !!TropoMap.lib.AERIAL.info")
        opened()
        at = lambda: pg.evaluate("[gmap.view.r, ...TropoMap.lib.ungrid(gmap.view.x, gmap.view.y)]")                              # noqa: E731
        self.go(pg, 4)
        for _ in range(5):
            pg.locator("#g-mapbox [data-a=in]").tap()
        self.assertEqual(at()[0], 0.5)
        pg.evaluate("gmap.pickLayer('aerial')")
        for r in (0.25, 0.125, 0.125):
            pg.locator("#g-mapbox [data-a=in]").tap()
            self.assertEqual(at()[0], r)
        self.there(pg)
        p = self.picture(pg, "photos-closest")
        p = p[p.shape[0] // 4:p.shape[0] * 3 // 4, p.shape[1] // 4:p.shape[1] * 3 // 4]
        self.assertGreater(float((np.abs(p - np.array(COLOURS[15])).max(axis=2) < 14).mean()), 0.97)
        b, s = pg.locator("#g-mapbox").bounding_box(), pg.context.new_cdp_session(pg)
        x, y, was = b["x"] + 330, b["y"] + 300, at()
        for kind, n in (("touchStart", 0), *(("touchMove", i) for i in range(1, 11)), ("touchEnd", None)):
            s.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if n is None else [{"x": x - 40 - 6 * n, "y": y, "id": 0}, {"x": x + 40 + 6 * n, "y": y, "id": 1}]})
        now = at()
        self.assertEqual(now[0], 0.125)
        self.assertLess(max(abs(now[1] - was[1]), abs(now[2] - was[2])), 2e-6, (was, now))                                       # (a fifth of a metre)
        time.sleep(0.8)
        pg.reload()
        opened()
        self.until(pg, "gmap.layerId === 'aerial'")
        self.assertEqual(at()[0], 0.125)
        pg.evaluate("gmap.pickLayer('topo')")
        self.assertEqual(at()[0], 0.5)
        self.assertEqual(bad, [])

    def test_under_a_finger(self):
        """Dragged, stepped in and out, the APRS page's after the GPS page's, the chip taken away: the map goes with the finger and is whole again"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined'")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.topo)")
        self.go(pg, 40)
        first = self.picture(pg, "first")
        b, s = pg.locator("#g-mapbox").bounding_box(), pg.context.new_cdp_session(pg)
        x, y = b["x"] + 330, b["y"] + 300

        def touch(kind, *at):
            s.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": a, "y": c, "id": i} for i, (a, c) in enumerate(at)]})
        v = pg.evaluate("gmap.view")
        touch("touchStart", (x, y))
        for i in range(1, 11):
            touch("touchMove", (x - 12 * i, y + 9 * i))
            time.sleep(0.016)
        time.sleep(0.05)
        w = pg.evaluate("gmap.view")
        self.assertAlmostEqual((w["x"] - v["x"]) / 40, 120, delta=1)
        self.assertAlmostEqual((w["y"] - v["y"]) / 40, 90, delta=1)
        # ... and at once so on the glass: what was there is there still, so many dots over (the buttons aside)
        now, d = self.picture(pg, "dragged"), 1.33
        i, j = round(120 * d), round(90 * d)
        a, c = first[110:560, 220:640], now[110 + j:560 + j, 220 - i:640 - i]
        self.assertLess(np.abs(a - c).max(axis=2).mean(), 12, "it isn't where the finger took it")
        touch("touchEnd")
        self.there(pg)
        # A step in by the button, and out again: as it was
        was, r = self.picture(pg, "before"), pg.evaluate("gmap.view.r")
        pg.locator("#g-mapbox [data-a=in]").tap()
        self.assertAlmostEqual(pg.evaluate("gmap.view.r"), r / 2, places=6)
        self.there(pg)
        self.assertGreater(np.abs(self.picture(pg, "in") - was).mean(), 1)
        pg.locator("#g-mapbox [data-a=out]").tap()
        self.there(pg)
        self.assertLess(np.abs(self.picture(pg, "out") - was).mean(), 1)
        # Two fingers
        touch("touchStart", (x - 40, y), (x + 40, y))
        for i in range(1, 11):
            touch("touchMove", (x - 40 - 4 * i, y), (x + 40 + 4 * i, y))
            time.sleep(0.016)
        touch("touchEnd")
        self.assertAlmostEqual(pg.evaluate("gmap.view.r"), r / 2, delta=1)
        # The other page's map has the glass while it shows, and this one again after it
        pg.evaluate("go('s-aprs')")
        self.until(pg, "!!(amap && amap.topo)")
        self.go(pg, 40, m="amap")
        self.assertGreater(self.picture(pg, "aprs", "#ap-mapbox").std(), 8)
        pg.evaluate("go('s-gps')")
        self.go(pg, 40)
        self.assertLess(np.abs(self.picture(pg, "again") - first).mean(), 1)
        # Android takes the chip away, and gives it back
        pg.evaluate("window.taken = document.querySelector('#g-mapbox canvas').getContext('webgl2').getExtension('WEBGL_lose_context'); taken.loseContext()")
        time.sleep(1)
        self.assertEqual(pg.evaluate("mapFast.state().squares"), 0)
        pg.evaluate("taken.restoreContext()")
        self.until(pg, "mapFast.state().squares > 0")
        self.there(pg)
        self.assertLess(np.abs(self.picture(pg, "given back") - first).mean(), 1)
        self.assertEqual(bad, [])
        # ... or keeps it: then as the Pi draws it
        pg.evaluate("document.querySelector('#g-mapbox canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
        self.until(pg, "mapFast.state().on === false && !!gmap.topo", 30)
        self.go(pg, 40)
        self.assertLess(np.abs(self.picture(pg, "without") - first).max(axis=2).mean(), 7)


if __name__ == "__main__":
    unittest.main()
