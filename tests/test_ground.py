#!/usr/bin/env python3
# test_ground.py - the ground by laser in the 3D map (ground.py, web/sea3d-ground.js): its files fetched, one that comes damaged never kept, and only what is
# new fetched again; put into what the map says of itself, and its squares given out in the place of the map's own; and on the page, on a made-up island with a
# made-up square kilometre of it, photos whose every colour says where on Earth it was taken: each lies where it belongs, at every size of cell; and without
# them the colours by height, the water, and the plain grey.
#
# The page's part needs playwright, as test_page.py does.

import hashlib
import http.server
import io
import json
import math
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python"), os.path.join(TOP, "tropo-pi", "tests"), os.path.join(TOP, "tropo-pi", "pi")]
os.environ.setdefault("TROPOTAB_FAKE", "fake_tablet")
_tmp = tempfile.TemporaryDirectory(prefix="tropo-ground-")
os.environ.setdefault("TROPOTAB_FILES", _tmp.name)
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import test_page  # noqa: E402
import test_sea3d_js as js  # noqa: E402

X0, Y0 = 430000, 5870000                                # the made-up island's corner (test_page.island())
BOX = [X0 + 2560, Y0 + 2560, X0 + 3584, Y0 + 3584]      # the laser's part of it: four squares of 512 m
FLAT, POOL = 41.1, 31.1                                 # how high its ground is, and its water, above chart datum
COLOURS = [[10, "#204060"], [30, "#40a040"], [50, "#c08040"]]


def square(level, i, j):
    """A square of the island with the laser's ground in it: heights and kinds"""
    cell = 1 << level
    X, Y = np.meshgrid(X0 + i * 512 * cell + (np.arange(js.SIDE) - js.EDGE) * cell, Y0 + (j + 1) * 512 * cell - (np.arange(js.SIDE) - js.EDGE) * cell)
    h = test_page.ground(X - X0 - 2048, Y - Y0 - 2048)
    kind = np.where(h > 2.1, 3, 1).astype(np.uint8)
    mine = (X >= BOX[0]) & (X <= BOX[2]) & (Y >= BOX[1]) & (Y <= BOX[3])
    pool = np.hypot(X - BOX[0] - 700, Y - BOX[1] - 300) < 120
    h[mine], kind[mine] = FLAT, 253
    bank = mine & (np.abs(X - BOX[0] - 200) < 40)       # (a bank, ten metres high)
    h[bank] += 10 * np.cos((X[bank] - BOX[0] - 200) / 80 * np.pi)
    h[mine & pool], kind[mine & pool] = POOL, 255
    return h, kind


def files(more=""):
    """What the tablet fetches: {name: bytes}"""
    packs = {"2_2.sq": [(0, i, j) for i in (5, 6) for j in (5, 6)] + [(1, i, j) for i in (2, 3) for j in (2, 3)], "top.sq": [(2, 1, 1), (3, 0, 0)]}
    out = {}
    for name, keys in packs.items():
        at, index, data = 12 + 24 * len(keys), b"", b""
        for key in keys:
            h, kind = square(*key)
            d = js.pack(h, kind, key[0])
            index += struct.pack("<hhhhffII", *key, 0, float(h.min()), float(h.max()), at + len(data), len(d))
            data += d
        out[name] = b"TROPOSQ1" + struct.pack("<I", len(keys)) + index + data
    area = {"name": "Made-up Town", "second": "By laser" + more, "place": [BOX[0] + 512, BOX[1] + 512, 1500, 0.3, 0.6, 40], "says": "Laser from a made-up plane",
            "source": ["Made-up Town.", "Nobody measured it."], "credit": "Nobody's", "names": [["The Pool", "", BOX[0] + 700, BOX[1] + 300, "l", 1]], "box": BOX, "colours": COLOURS}
    out["ground.json"] = json.dumps({"areas": [area], "over": {}}).encode()
    return out


def its_list(got):
    return {"repo": "nobody/nothing", "commit": "0" * 40, "folder": "ground", "files": {n: [len(b), hashlib.sha256(b).hexdigest()] for n, b in got.items()}}


class Giver(http.server.BaseHTTPRequestHandler):
    """GitHub, for these files"""
    def do_GET(self):
        s = self.server
        name = self.path.split("/")[-1]
        s.asked.append(name)
        b = s.files.get(name)
        if b is None:
            self.send_error(404)
            return
        if name in s.damaged:
            b = b[:-9] + b"nine bytes"[:9]
        self.send_response(200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass


class TestGround(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tropo-ground-")
        self.addCleanup(self.tmp.cleanup)

    def test_the_list_in_the_app(self):
        """It says where every file is; and the squares of the map that some of them take the place of are the ones they were made from"""
        from tropotab import ground
        g = ground.Ground(self.tmp.name)
        m = g.wanted()
        self.assertIsNotNone(m)
        self.assertLess(m["bytes"], 300e6)
        with open(os.path.join(TOP, "tropo-pi", "pi", "maps", "sea3d.json")) as f:
            theirs = json.load(f)["files"]
        self.assertGreater(len(m["over"]), 3)
        for name, sha in m["over"].items():
            self.assertEqual(theirs[name][1], sha, "%s has changed on the map: make the laser's ground over it again (tools/ground/make.py)" % name)

    def test_fetching(self):
        from tropotab import ground
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Giver)
        s.asked, s.files, s.damaged = [], files(), {"top.sq"}
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        path, folder = os.path.join(self.tmp.name, "list.json"), os.path.join(self.tmp.name, "ground")
        with open(path, "w") as f:
            json.dump(its_list(s.files), f)
        with mock.patch.multiple(ground, LIST=path, ONE="http://127.0.0.1:%d/%%s/%%s/%%s/%%s" % s.server_port):
            g = ground.Ground(folder)
            self.assertEqual((g.view()["here"], g.view()["newer"]), (None, True))
            why = g.fetch()                             # one of them damaged: the others are kept, and nothing is shown yet
            self.assertIn("top.sq came damaged", why)
            self.assertEqual((g.view()["here"], g.view()["fetch"]["error"], g.busy()), (None, why, False))
            self.assertFalse([n for n in os.listdir(folder) if n.endswith(".part")])
            s.damaged, s.asked = set(), []
            self.assertIsNone(g.fetch())
            self.assertEqual(s.asked, ["top.sq"])       # (only what wasn't here)
            v = g.view()
            self.assertEqual((v["names"], v["newer"], v["fetch"]["running"], v["fetch"]["error"]), (["Made-up Town"], False, False, None))
            first = v["here"]
            s.asked = []
            self.assertIsNone(g.fetch())
            self.assertEqual(s.asked, [])
            # A newer one: what the two have in common stays, and what only the old one had goes later
            s.files = files(", again")
            with open(path, "w") as f:
                json.dump(its_list(s.files), f)
            self.assertTrue(g.view()["newer"])
            self.assertEqual(g.here().areas[0]["second"], "By laser")
            self.assertIsNone(g.fetch())
            self.assertEqual(s.asked, ["ground.json"])
            self.assertNotEqual(g.view()["here"], first)
            self.assertEqual(len(os.listdir(folder)), 5)
            g.fetch()
            self.assertEqual(len(os.listdir(folder)), 5)
            os.utime(os.path.join(folder, "now.json"), (time.time() - 900,) * 2)
            g.fetch()
            self.assertEqual(len(os.listdir(folder)), 4)
            self.assertEqual(g.here().areas[0]["second"], "By laser, again")
            # A file that has gone from the tablet: it isn't shown by halves, and comes again
            top = hashlib.sha256(s.files["top.sq"]).hexdigest()[:40]
            os.remove(os.path.join(folder, top))
            os.utime(os.path.join(folder, "now.json"))
            self.assertIsNone(g.here())
            self.assertIsNone(g.fetch())
            self.assertEqual(s.asked[-1], "top.sq")
            self.assertIsNotNone(g.here())
        # No list, or a wrong one: nothing is asked for
        for text in ("", "{}", json.dumps(dict(its_list(files()), files={"../x.sq": [1, "0" * 64], "ground.json": [1, "0" * 64]})), json.dumps(dict(its_list(files()), repo="a/b/c"))):
            with open(path, "w") as f:
                f.write(text)
            with mock.patch.object(ground, "LIST", path):
                self.assertIsNone(ground.Ground(folder).wanted(), text[:40])

    def test_in_what_the_map_says(self):
        from tropotab import ground
        folder, got = self.tmp.name, files()
        m = its_list(got)
        for n, b in got.items():
            with open(os.path.join(folder, m["files"][n][1][:40]), "wb") as f:
                f.write(b)
        with open(os.path.join(folder, "now.json"), "w") as f:
            json.dump({"files": m["files"]}, f)
        g = ground.Ground(folder)
        s = g.here()
        rows = s.tiles([[1, 0, 0, -5, 9], [2, 1, 1, -60, 80], [3, 0, 0, -66, 120, 1]])
        self.assertEqual([r for r in rows if len(r) < 7], [[1, 0, 0, -5, 9]])
        self.assertEqual({tuple(r[:3]) for r in rows if len(r) == 7 and r[6] == 1}, set(s.squares))
        a = s.about({"title": "It", "places": [["Here", "", 1, 2, 3000, 0, 0], ["All of it", "", 1, 2, 430000, 0, 0]], "surveys": [[0, 0, 1, 1, "A ship"]]})
        self.assertEqual([p[0] for p in a["places"]], ["Here", "Made-up Town", "All of it"])
        self.assertEqual(a["places"][1][9], 40)
        self.assertEqual(a["surveys"][0], BOX + ["Laser from a made-up plane", 3])
        self.assertEqual(a["ground"], [{"name": "Made-up Town", "box": BOX, "colours": COLOURS}])
        self.assertEqual([n[0] for n in s.names([["The Pool", "", 1, 2, "l", 0], ["A Rock", "", 1, 2, "s", 0]])], ["A Rock", "The Pool"])
        self.assertEqual(s.sources([["A ship", "says"]]), [["Made-up Town.", "Nobody measured it. Nobody's."], ["A ship", "says"]])
        self.assertEqual(g.file(s.v, "t/0_5_6.png", None), s.square((0, 5, 6)))
        self.assertTrue(s.square((0, 5, 6)).startswith(b"\x89PNG"))
        for v, name in ((s.v, "t/1_0_0.png"), (s.v, "spots.json"), ("00000000", "t/0_5_6.png")):
            self.assertIsNone(g.file(v, name, None))


def seen_from(x, y):
    """The made-up photos' colour at a place on the web's map (dots of zoom 16)"""
    return np.stack([128 + 90 * np.sin(2 * np.pi * x / 300), 128 + 90 * np.sin(2 * np.pi * y / 260), np.full(np.shape(x), 90.0)], -1)


def photos(folder, box):
    """Photos of zooms 11 to 16 over a box (west, south, east, north, in degrees)"""
    for z in range(11, 17):
        n, blocks, k = 2 ** z, {}, 2 ** (16 - z)
        tx = lambda lon: int((lon + 180) / 360 * n)                                                                     # noqa: E731, B023
        ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)                           # noqa: E731, B023
        for x in range(tx(box[0]), tx(box[2]) + 1):
            for y in range(ty(box[3]), ty(box[1]) + 1):
                X, Y = np.meshgrid((x * 256 + np.arange(256) + 0.5) * k, (y * 256 + np.arange(256) + 0.5) * k)
                b = io.BytesIO()
                Image.fromarray(seen_from(X, Y).round().astype(np.uint8)).save(b, "JPEG", quality=96, subsampling=0)
                blocks.setdefault((x // 64, y // 64), {})[x, y] = b.getvalue()
        for (cx, cy), t in blocks.items():
            path = os.path.join(folder, str(z), "%d_%d.tdp" % (cx, cy))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(test_page.block(z, cx, cy, t, 1))
    with open(os.path.join(folder, "info.txt"), "w") as f:
        f.write("Made-up photos\n")


# What a painted square has at a dot, and where on Earth that is
DOTS = """([l, u, v]) => {
  const T = sea3d.view.land, gl = sea3d.view.gl, out = [], f = gl.createFramebuffer(), p = new Uint8Array(4);
  for (const t of T.tiles) {
    if (t.l !== l || !t.laser || !t.on) continue;
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.on.picture, 0);
    for (const i of u) for (const j of v) {
      gl.readPixels(i, j, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p);
      const x = t.x + (i - EDGE) * t.cell, y = t.y + t.side - (j - EDGE) * t.cell;
      out.push([x, y, ...Geo.toLL(x, y), ...p.slice(0, 3)]);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }
  gl.deleteFramebuffer(f);
  return out;
}"""
STILL = "(() => { const v = sea3d.view, T = v.land; return !v.missing && !v.moving && !T.todo.length && !T.asking && !T.asked && !T.job; })()"


class OnThePage(test_page.Pages):
    def shown(self, pg, level):
        """Its dots on squares of a level: (east, north, latitude, longitude), colours; those on level ground, well inside"""
        a = np.array(pg.evaluate(DOTS, [level, [*range(9, 520, 29)], [*range(12, 520, 31)]]), float)
        self.assertGreater(len(a), 0)
        x, y = a[:, 0] - BOX[0], a[:, 1] - BOX[1]
        m = 12 << level
        ok = (x > 240 + m) & (y > m) & (x < 1024 - m) & (y < 1024 - m) & (np.hypot(x - 700, y - 300) > 120 + m)
        return a[ok], a[np.hypot(x - 700, y - 300) < 120 - m]

    def test_photos_on_the_ground(self):
        made = os.path.join(self.tmp.name, "made")
        os.makedirs(made)
        test_page.island(made)
        m, v = test_page.its_list(made)
        folder = os.path.join(self.tmp.name, "data", "maps", "3d", v)
        os.makedirs(os.path.dirname(folder))
        os.rename(made, folder)
        got = files()
        lists = {"island.json": m, "ground.json": its_list(got)}
        for name, j in lists.items():
            with open(os.path.join(self.tmp.name, name), "w") as f:
                json.dump(j, f)
        with open(os.path.join(folder, "map.json"), "w") as f:
            json.dump(m, f)
        photos(os.path.join(self.tmp.name, "data", "maps", "aerial"), (176.18, -37.36, 176.27, -37.28))
        with mock.patch.dict(os.environ, TROPO_SEA3D=os.path.join(self.tmp.name, "island.json"), TROPOTAB_GROUND=os.path.join(self.tmp.name, "ground.json"),
                             TROPOTAB_GROUND_FROM="http://127.0.0.1:9/%s/%s/%s/%s"):
            h = self.tablet()
        look = "([x, y, dist, tilt]) => { Object.assign(sea3d.view.cam, { x: x - SCENE.cx, y: y - SCENE.cy, z: 80, dist, yaw: 0, tilt }); sea3d.dirty(); }"
        # Before it is here: the map as it was, and what is to come
        self.assertEqual(h.ask("/api/maps/3d")[1]["map"]["v"], v)
        pg, bad = self.page(h, "/3d")
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.got)")
        self.assertEqual(pg.evaluate("[document.querySelector('h1').firstChild.data, document.title]"), ["3D map", "3D map - Tropo Tab"])
        self.assertFalse(pg.locator("#s-photo").is_visible())
        pg.locator("#open").tap()
        self.assertRegex(pg.locator("#groundsay").inner_text(), r"^More ground \(\d+ MB\) comes by itself while the tablet is on Wi-Fi\.\s*Get it now$")
        pg.locator("#groundsay button").tap()           # (from nobody, here)
        self.until(pg, "/Last time: /.test(document.getElementById('groundsay').textContent)", 15)
        self.assertFalse(pg.locator("label[for=s-photo]").is_visible())
        self.assertEqual(bad, [])
        # It has come
        g = os.path.join(self.tmp.name, "data", "maps", "ground")
        os.makedirs(g, exist_ok=True)
        for n, b in got.items():
            with open(os.path.join(g, hashlib.sha256(b).hexdigest()[:40]), "wb") as f:
                f.write(b)
        with open(os.path.join(g, "now.json"), "w") as f:
            json.dump({"files": lists["ground.json"]["files"]}, f)
        self.until(pg, "/^More ground has come/.test(document.getElementById('groundsay').textContent)", 10)
        with pg.expect_navigation():
            pg.locator("#groundsay button").tap()
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.laser)")
        self.assertEqual(h.ask("/api/maps/3d")[1]["map"]["v"].split("-")[0], v)
        self.assertEqual(pg.locator("#place").inner_text(), "A made-up island and Made-up Town")
        pg.locator("#open").tap()
        self.assertFalse(pg.locator("#groundsay").is_visible())
        self.assertTrue(pg.locator("label[for=s-photo]").is_visible())
        self.assertFalse(pg.locator("#rise").is_visible())
        pg.locator("#golist .line", has_text="Made-up Town").tap()
        self.until(pg, "!sea3d.ctl.run && " + STILL)
        c = pg.evaluate("[sea3d.view.cam.x + SCENE.cx, sea3d.view.cam.y + SCENE.cy, sea3d.view.cam.z]")
        self.assertLess(max(abs(a - b) for a, b in zip(c, (BOX[0] + 512, BOX[1] + 512, 80))), 1)
        # Each colour where it belongs, at every size of cell; those of 1 m only here, and only close in
        seen = {}
        for dist, tilt, levels in ((9000, 0.1, (3, 2)), (1700, 0.1, (1,)), (520, 0.4, (0,))):
            pg.evaluate(look, [BOX[0] + 560, BOX[1] + 640, dist, tilt])
            time.sleep(0.4)
            self.until(pg, STILL)
            for level in levels:
                a, _ = self.shown(pg, level)
                self.assertGreater(len(a), 2, level)
                n = 256 * 2 ** 16
                x, y = (a[:, 3] + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(a[:, 2]))) / math.pi) / 2 * n
                off = np.abs(a[:, 4:] - 1.06 * seen_from(x, y)).max()
                seen[level] = round(float(off), 1)
        print("the photos' colours, at most so many of 255 out, by the size of cell:", seen)
        self.assertLess(max(seen[0], seen[1], seen[2]), 7, seen)           # (a dot of zoom 16 to the side is 2 of 255, and a JPEG's own noise 2 more)
        self.assertLess(seen[3], 12, seen)
        self.assertEqual(pg.evaluate("[...new Set(sea3d.view.land.tiles.filter(t => t.on && t.used >= sea3d.view.land.frame - 1 && !t.laser).map(t => t.l))].includes(0)"), False)
        self.assertEqual(pg.evaluate("sea3d.view.gl.getError()"), 0)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "ground-photo.png"))
        # A tap on it, and on its water; and it isn't where the map goes to by itself
        pg.evaluate(look, [BOX[0] + 700, BOX[1] + 400, 700, 0.2])
        self.until(pg, STILL)
        for dy, text in ((260, "40.0 m above the sea"), (-100, "30.0 m the water here, above the sea")):
            pg.evaluate("dy => { const v = sea3d.view, p = v.project(%f - SCENE.cx, %f + dy - SCENE.cy, %f * v.stretch); return sea3d.tap(p[0], p[1]); }" % (BOX[0] + 700, BOX[1] + 400, FLAT), dy)
            self.assertEqual(" ".join(pg.locator("#card .big").inner_text().split()), text)
            self.assertIn("Laser from a made-up plane", pg.locator("#card").inner_text())
        pg.locator("#shut").tap()
        # Without the photos: by how high it is, and with the land not in its real colours in grey
        pg.locator("#open").tap()
        pg.locator("label[for=s-photo]").tap()
        self.until(pg, "!document.getElementById('rise').hidden", 5)
        self.assertEqual(pg.locator("#rise span").all_inner_texts(), ["10", "20", "30", "40", "50"])
        flat = [0x40 + (0xc0 - 0x40) / 2, 0xa0 + (0x80 - 0xa0) / 2, 0x40]          # (40 m: half way from 30 to 50)
        for click, ground_, name in ((None, flat, "heights"), ("s-real", [153, 153, 148], "grey")):
            if click:
                pg.locator("label[for=%s]" % click).tap()
                self.until(pg, "document.getElementById('rise').hidden", 5)
            time.sleep(0.3)
            self.until(pg, STILL)
            a, pool = self.shown(pg, 1)
            self.assertLess(np.abs(a[:, 4:] - ground_).max(), 4, name)
            self.assertLess(np.abs(pool[:, 4:] - [33, 84, 133]).max(), 3, name)
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "ground-%s.png" % name))
        pg.locator("label[for=s-real]").tap()
        pg.locator("label[for=s-photo]").tap()
        pg.locator("#open").tap()
        # With less room than the picture needs it still comes to rest
        self.until(pg, STILL)
        pg.evaluate("sea3d.view.land.keep = 5; sea3d.view.cam.dist = 900; sea3d.dirty()")
        time.sleep(3)
        self.until(pg, STILL)
        n = pg.evaluate("sea3d.view.land.got")
        for _ in range(6):
            pg.evaluate("sea3d.dirty()")
            time.sleep(0.15)
        self.assertLessEqual(pg.evaluate("sea3d.view.land.got") - n, 1)
        self.assertEqual(bad, [])
        # No photos on the tablet: the switch says so, and the colours by height are there
        self.assertTrue(h.ask("/api/maps/aerial", method="DELETE")[1]["ok"])
        pg.reload()
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.laser && sea3d.view.land.air.known)")
        pg.evaluate(look, [BOX[0] + 560, BOX[1] + 640, 1700, 0.1])
        time.sleep(0.5)
        self.until(pg, STILL)
        self.assertLess(np.abs(self.shown(pg, 1)[0][:, 4:] - flat).max(), 4)
        pg.locator("#open").tap()
        self.assertTrue(pg.locator("#s-photo").is_disabled())
        self.assertTrue(pg.locator("#rise").is_visible())
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
