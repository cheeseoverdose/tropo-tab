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
import zlib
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
    cell = 2.0 ** level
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


HOUSE = (BOX[0] + 400, BOX[1] + 560, BOX[0] + 440, BOX[1] + 640)       # a house on it, nine metres high
TREE = (BOX[0] + 430, BOX[1] + 560, BOX[0] + 470, BOX[1] + 640)        # and a tree beside it, twelve metres high, that hangs over ten metres of its roof
NINE, TWELVE = 144, 168                                 # (and how its files say nine metres and twelve: tools/ground/make.py, STANDS)


def standing(level, i, j, what=False):
    """What stands on a square: a byte to a cell; or what that is: 0 a tree, 1 a building, and a roof under a tree by how high it is"""
    cell = 2.0 ** level
    X, Y = np.meshgrid(X0 + i * 512 * cell + (np.arange(js.SIDE) - js.EDGE) * cell, Y0 + (j + 1) * 512 * cell - (np.arange(js.SIDE) - js.EDGE) * cell)
    house, tree = ((X >= q[0]) & (X <= q[2]) & (Y >= q[1]) & (Y <= q[3]) for q in (HOUSE, TREE))
    return (np.where(house, np.where(tree, NINE, 1), 0) if what else np.where(tree, TWELVE, np.where(house, NINE, 0))).astype(np.uint8)


def files(more="", house=False, apart=True, fine=False):
    """What the tablet fetches: {name: bytes}; with what stands on it, and what that is, or only the ground; fine: one of its squares every half metre as well"""
    packs = {"2_2.sq": [(0, i, j) for i in (5, 6) for j in (5, 6)] + [(1, i, j) for i in (2, 3) for j in (2, 3)], "top.sq": [(2, 1, 1), (3, 0, 0)]}
    if fine:
        packs["fine.sq"] = [(-1, i, j) for i in (10, 11) for j in (12, 13)]
    out = {}
    for name, keys in packs.items():
        at, index, data = 12 + 24 * len(keys), b"", b""
        for key in keys:
            h, kind = square(*key)
            d = js.pack(h, kind, max(0, key[0]))
            index += struct.pack("<hhhhffII", *key, 0, float(h.min()), float(h.max()), at + len(data), len(d))
            data += d
        out[name] = b"TROPOSQ1" + struct.pack("<I", len(keys)) + index + data
        for what, ending, magic, high in ((False, ".up", b"TROPOUP1", 12.0), (True, ".is", b"TROPOIS1", 0.0)):
            tops = [(k, zlib.compress(b"".join(b"\0" + r.tobytes() for r in standing(*k, what)), 9)) for k in keys if house and (apart or not what) and standing(*k).any()]
            if tops:
                at = 12 + 24 * len(tops)
                starts = [at + sum(len(d) for _, d in tops[:n]) for n in range(len(tops))]
                out[name.replace(".sq", ending)] = magic + struct.pack("<I", len(tops)) + b"".join(
                    struct.pack("<hhhhffII", *k, 0, 0.0, high, a, len(d)) for a, (k, d) in zip(starts, tops)) + b"".join(d for _, d in tops)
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
        self.assertLess(m["bytes"], 400e6)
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
        folder, got = self.tmp.name, files(house=True)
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
        self.assertEqual({tuple(r[:3]) for r in rows if len(r) == 7 and r[6]}, set(s.squares))
        self.assertEqual({tuple(r[:3]) for r in rows if len(r) == 7 and r[6] == 2}, set(s.tops))
        self.assertEqual(set(s.tops), {(0, 5, 6), (1, 2, 3), (2, 1, 1), (3, 0, 0)})
        high = {tuple(r[:3]): r[4] for r in rows}
        self.assertAlmostEqual(high[0, 5, 6], s.squares[0, 5, 6][4] + 12, delta=0.01)       # (as high as what stands on it may be)
        self.assertAlmostEqual(high[0, 6, 6], s.squares[0, 6, 6][4], delta=0.01)
        a = s.about({"title": "It", "places": [["Here", "", 1, 2, 3000, 0, 0], ["All of it", "", 1, 2, 430000, 0, 0]], "surveys": [[0, 0, 1, 1, "A ship"]]})
        self.assertEqual([p[0] for p in a["places"]], ["Here", "Made-up Town", "All of it"])
        self.assertEqual(a["places"][1][9], 40)
        self.assertEqual(a["surveys"][0], BOX + ["Laser from a made-up plane", 3])
        self.assertEqual(a["ground"], [{"name": "Made-up Town", "box": BOX, "colours": COLOURS, "above": True, "apart": True}])
        self.assertEqual([n[0] for n in s.names([["The Pool", "", 1, 2, "l", 0], ["A Rock", "", 1, 2, "s", 0]])], ["A Rock", "The Pool"])
        self.assertEqual(s.sources([["A ship", "says"]]), [["Made-up Town.", "Nobody measured it. Nobody's."], ["A ship", "says"]])
        self.assertEqual(g.file(s.v, "t/0_5_6.png", None), s.square((0, 5, 6)))
        self.assertTrue(s.square((0, 5, 6)).startswith(b"\x89PNG"))
        # What stands on a square is in its picture, for who knows of it; anything else that reads pictures passes it over
        for key, more in (((0, 5, 6), 1), ((0, 6, 6), 0)):
            b = s.square(key)
            parts = parts_of(b)
            self.assertIn(b"".join(struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d)) for k, d in parts), b)
            self.assertEqual(([k for k, _ in parts].count(b"abVe"), [k for k, _ in parts].count(b"whAt"), parts[-1][0]), (more, more, b"IEND"))
            self.assertEqual(Image.open(io.BytesIO(b)).size, (js.SIDE, 3 * js.SIDE))
        for name, what in ((b"abVe", False), (b"whAt", True)):
            self.assertEqual(zlib.decompress([d for k, d in parts_of(s.square((0, 5, 6))) if k == name][0]), b"".join(b"\0" + r.tobytes() for r in standing(0, 5, 6, what)))
        for v, name in ((s.v, "t/1_0_0.png"), (s.v, "spots.json"), ("00000000", "t/0_5_6.png")):
            self.assertIsNone(g.file(v, name, None))


def parts_of(b):
    """A PNG's chunks: [(kind, what is in it)]"""
    at, out = 8, []
    while at < len(b):
        n, = struct.unpack_from(">I", b, at)
        out.append((b[at + 4:at + 8], b[at + 8:at + 8 + n]))
        at += 12 + n
    return out


def seen_from(x, y):
    """The made-up photos' colour at a place on the web's map (dots of zoom 16)"""
    return np.stack([128 + 90 * np.sin(2 * np.pi * x / 300), 128 + 90 * np.sin(2 * np.pi * y / 260), np.full(np.shape(x), 90.0)], -1)


def photos(folder, box, zooms=range(11, 17)):
    """Photos of zooms 11 to 16 over a box (west, south, east, north, in degrees)"""
    for z in zooms:
        n, blocks, k = 2 ** z, {}, 2.0 ** (16 - z)
        tx = lambda lon: int((lon + 180) / 360 * n)                                                                     # noqa: E731, B023
        ty = lambda lat: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)                           # noqa: E731, B023
        for x in range(tx(box[0]), tx(box[2]) + 1):
            for y in range(ty(box[3]), ty(box[1]) + 1):
                X, Y = np.meshgrid((x * 256 + np.arange(256) + 0.5) * k, (y * 256 + np.arange(256) + 0.5) * k)
                b = io.BytesIO()
                Image.fromarray((seen_from(X, Y) if z < 18 else seen_near(X, Y)).round().astype(np.uint8)).save(b, "JPEG", quality=96, subsampling=0)
                blocks.setdefault((x // 64, y // 64), {})[x, y] = b.getvalue()
        for (cx, cy), t in blocks.items():
            path = os.path.join(folder, str(z), "%d_%d.tdp" % (cx, cy))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(test_page.block(z, cx, cy, t, 1))
    with open(os.path.join(folder, "info.txt"), "w") as f:
        f.write("Made-up photos\n")


def seen_near(x, y):
    """... and of the closest photos, zoom 18: bluer, with bars four metres apart, which photos of a metre to a dot could only just have"""
    c = seen_from(x, y)
    c[..., 2] = 150 + 60 * np.sin(2 * np.pi * (x + y) * 4 / 11.3)
    return c


def on_the_web(a):
    """Where dots are (latitude, longitude in columns 2 and 3) on the web's map, in dots of zoom 16"""
    n = 256 * 2 ** 16
    return (a[:, 3] + 180) / 360 * n, (1 - np.arcsinh(np.tan(np.radians(a[:, 2]))) / math.pi) / 2 * n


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
# ... and the same of the quarters that are painted twice as fine, for the closest photos
NEARER = """([u, v]) => {
  const T = sea3d.view.land, gl = sea3d.view.gl, out = [], f = gl.createFramebuffer(), p = new Uint8Array(4);
  for (const n of T.nears) {
    if (n.as !== T.wants(n.t)) continue;
    gl.bindFramebuffer(gl.FRAMEBUFFER, f);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, n.picture, 0);
    for (const i of u) for (const j of v) {
      gl.readPixels(i, j, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p);
      const x = n.f.x + (i - EDGE) * n.f.cell, y = n.f.y + n.f.side - (j - EDGE) * n.f.cell;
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
        """Its dots on squares of a level: (east, north, latitude, longitude), colours; those on level ground, well inside, and off the house"""
        a = np.array(pg.evaluate(DOTS, [level, [*range(9, 520, 29)], [*range(12, 520, 31)]]), float)
        self.assertGreater(len(a), 0)
        x, y = a[:, 0] - BOX[0], a[:, 1] - BOX[1]
        m = 12 << level
        ok = (x > 240 + m) & (y > m) & (x < 1024 - m) & (y < 1024 - m) & (np.hypot(x - 700, y - 300) > 120 + m)
        ok &= (x < 400 - m) | (x > 470 + m) | (y < 560 - m) | (y > 640 + m)
        return a[ok], a[np.hypot(x - 700, y - 300) < 120 - m]

    def its_island(self, got):
        """The made-up island in the tablet's folder, and a tablet that knows of ground to come for it: the tablet, the map's version, the list of that ground"""
        made = os.path.join(self.tmp.name, "made")
        os.makedirs(made)
        test_page.island(made)
        m, v = test_page.its_list(made)
        folder = os.path.join(self.tmp.name, "data", "maps", "3d", v)
        os.makedirs(os.path.dirname(folder))
        os.rename(made, folder)
        its = its_list(got)
        for name, j in (("island.json", m), ("ground.json", its)):
            with open(os.path.join(self.tmp.name, name), "w") as f:
                json.dump(j, f)
        with open(os.path.join(folder, "map.json"), "w") as f:
            json.dump(m, f)
        photos(os.path.join(self.tmp.name, "data", "maps", "aerial"), (176.18, -37.36, 176.27, -37.28))
        with mock.patch.dict(os.environ, TROPO_SEA3D=os.path.join(self.tmp.name, "island.json"), TROPOTAB_GROUND=os.path.join(self.tmp.name, "ground.json"),
                             TROPOTAB_GROUND_FROM="http://127.0.0.1:9/%s/%s/%s/%s"):
            return self.tablet(), v, its

    def it_comes(self, got, its):
        """That ground, as when it has been fetched"""
        g = os.path.join(self.tmp.name, "data", "maps", "ground")
        os.makedirs(g, exist_ok=True)
        for n, b in got.items():
            with open(os.path.join(g, hashlib.sha256(b).hexdigest()[:40]), "wb") as f:
                f.write(b)
        with open(os.path.join(g, "now.json"), "w") as f:
            json.dump({"files": its["files"]}, f)

    def test_it_opens_where_you_are(self):
        got = files()
        h, _, its = self.its_island(got)
        self.it_comes(got, its)

        def says(f):
            """What the tablet has of where it is"""
            return json.dumps({"state": "connected" if f else "off", "live": bool(f), "age": 0.2,
                               "fix": dict({"speed_kmh": 0.0, "course": None, "sats": 11, "hdop": 0.9, "alt_m": 40}, **f) if f else None})

        def opened(f=None):
            pg, bad = self.page(h, "/3d", lambda p: p.add_init_script("""{ const ask = window.fetch; window.says = %s;
                window.fetch = (u, o) => /gps.now/.test(u) ? Promise.resolve(new Response(says, { headers: { "Content-Type": "application/json" } })) : ask(u, o); }"""
                                                                      % json.dumps(says(f))))
            self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.got && sea3d.view.land.laser)")
            return pg, bad

        def moves(pg, f):
            pg.evaluate("s => { window.says = s; }", says(f))

        def there(pg, x, y, most=3):
            """The view's middle is there, on the map's own grid, and the dot is on it"""
            self.until(pg, "!sea3d.ctl.run && Math.hypot(sea3d.view.cam.x + SCENE.cx - %f, sea3d.view.cam.y + SCENE.cy - %f) < %f" % (x, y, most), 12)

        follows = "document.getElementById('gps').getAttribute('aria-pressed') === 'true'"
        here, off = (BOX[0] + 500, BOX[1] + 700), (BOX[0] + 640, BOX[1] + 760)
        # Not known: where the map opens anyway, and from there to you once it is, if nobody has touched it by then
        pg, bad = opened()
        first = pg.evaluate("[sea3d.view.cam.x + SCENE.cx, sea3d.view.cam.y + SCENE.cy, sea3d.view.cam.dist]")
        self.assertGreater(abs(first[0] - here[0]) + abs(first[1] - here[1]), 300)
        ll = {p: dict(zip(("lat", "lon"), pg.evaluate("([x, y]) => Geo.toLL(x, y)", list(p)))) for p in (here, off)}
        time.sleep(2)
        self.assertEqual(pg.evaluate("[sea3d.view.cam.x + SCENE.cx, sea3d.view.cam.y + SCENE.cy, sea3d.view.cam.dist]"), first)
        # (it asks once it has a picture; of what this made-up map opens at there is none)
        pg.evaluate("([x, y]) => { Object.assign(sea3d.view.cam, { x: x - SCENE.cx, y: y - SCENE.cy, z: 80, dist: 4000, yaw: 0.5, tilt: 0.6 }); sea3d.dirty(); }", [off[0] - 900, off[1] - 900])
        self.until(pg, "sea3d.radio.state === 'off'")
        moves(pg, ll[here])
        there(pg, *here)
        self.assertEqual(bad, [])
        # Known: there from its first picture, near enough to see houses, north up; and it goes with you
        pg, bad = opened(ll[here])
        there(pg, *here)
        c = pg.evaluate("[sea3d.view.cam.dist, sea3d.view.cam.yaw]")
        self.assertEqual(c, [1500, 0])
        self.until(pg, follows, 6)
        moves(pg, ll[off])
        there(pg, *off, most=6)
        # Moved away by hand it stays where it was put
        b = pg.locator("#gl").bounding_box()
        pg.mouse.move(b["x"] + 300, b["y"] + 500)
        pg.mouse.down()
        pg.mouse.move(b["x"] + 420, b["y"] + 640, steps=6)
        pg.mouse.up()
        c, end = None, time.monotonic() + 20
        while time.monotonic() < end:                           # (it glides on a while, longer on a slow computer)
            was, c = c, pg.evaluate("[sea3d.view.cam.x, sea3d.view.cam.y]")
            if was and max(abs(p - q) for p, q in zip(was, c)) < 0.01:
                break
            time.sleep(0.7)
        moves(pg, ll[here])
        time.sleep(3)
        self.assertLess(max(abs(p - q) for p, q in zip(pg.evaluate("[sea3d.view.cam.x, sea3d.view.cam.y]"), c)), 1)
        self.assertFalse(pg.evaluate(follows))
        self.assertEqual(bad, [])
        # Somewhere the map doesn't go to: as when it isn't known
        pg, bad = opened({"lat": -41.3, "lon": 174.8})
        time.sleep(3)
        self.assertEqual(pg.evaluate("[sea3d.view.cam.x + SCENE.cx, sea3d.view.cam.y + SCENE.cy, sea3d.view.cam.dist]"), first)
        self.assertEqual(bad, [])

    def test_the_closest_photos(self):
        """Photos of half a metre to a dot on the west of that ground, as a memory card has them in Hamilton: close up each quarter of its squares gets a picture twice
        as fine, with every dot where it belongs; the east, and all of it from further off, is as it was"""
        got = files(house=True)
        h, v, lists = self.its_island(got)
        self.it_comes(got, lists)
        pg, bad = self.page(h, "/3d")
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.laser)")
        (s_, w), (n, e) = (pg.evaluate("([x, y]) => Geo.toLL(x, y)", [BOX[0] + dx, BOX[1] + dy]) for dx, dy in ((-60, -60), (560, 1090)))
        photos(os.path.join(self.tmp.name, "data", "maps", "aerial"), (w, s_, e, n), (17, 18))
        pg.reload()
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.laser && sea3d.view.land.air.info && sea3d.view.land.air.info.zmax === 18)")
        look = "([x, y, dist, tilt]) => { Object.assign(sea3d.view.cam, { x: x - SCENE.cx, y: y - SCENE.cy, z: %f * sea3d.view.stretch, dist, yaw: 0, tilt }); sea3d.dirty(); }" % FLAT
        all_ = STILL[:-len("; })()")] + " && !T.close.some(n => n.as !== T.wants(n.t)) && !T.held.size; })()"      # (what was held for them goes with the next picture)
        sums = "(() => { const T = sea3d.view.land; return [T.asks, T.nears.filter(n => n.used >= T.frame - 1).length, T.held.size]; })()"

        def at(x, y, dist, tilt):
            pg.evaluate(look, [BOX[0] + x, BOX[1] + y, dist, tilt])
            time.sleep(0.4)
            self.until(pg, all_)
            return pg.evaluate(sums)
        # From further off none is needed
        self.assertEqual(at(300, 700, 2600, 0.1), [0, 0, 0])
        asks, there, held = at(300, 700, 420, 0.1)
        self.assertTrue(2 <= asks == there, (asks, there))
        self.assertEqual(held, 0)
        a = np.array(pg.evaluate(NEARER, [[*range(7, 518, 23)], [*range(8, 518, 29)]]), float)
        x, y = a[:, 0] - BOX[0], a[:, 1] - BOX[1]
        self.assertLess(x.max(), 513)           # (only where there are some)
        ok = (x > 250) & (y > 6) & (x < 506) & (y < 1018) & ((x < 392) | (x > 478) | (y < 552) | (y > 648))
        self.assertGreater(ok.sum(), 200)
        off = np.abs(a[ok][:, 4:] - 1.06 * seen_near(*on_the_web(a[ok])))
        print("the closest photos' colours, at most so many of 255 out: %.1f, nearly all %.1f" % (off.max(), np.percentile(off, 99)))
        self.assertLess(off.max(), 16)          # (an eighth of a metre to the side is 16 of 255 on the bars)
        # ... and that is what the picture shows, there and not beside it
        at(470, 760, 170, 0)
        im = np.asarray(Image.open(io.BytesIO(pg.screenshot())).convert("RGB")).astype(float)
        X, Y = np.meshgrid(np.arange(BOX[0] + 452, BOX[0] + 488, 1.7), np.arange(BOX[1] + 740, BOX[1] + 780, 2.3))
        dots = np.array(pg.evaluate("""p => { const v = sea3d.view, b = v.cv.getBoundingClientRect(); return p.map(([x, y]) => {
            const q = v.project(x - SCENE.cx, y - SCENE.cy, %f * v.stretch); return [q[0] + b.left, q[1] + b.top, ...Geo.toLL(x, y)]; }); }""" % FLAT, np.stack([X.ravel(), Y.ravel()], -1).tolist()))
        k = im.shape[1] / pg.evaluate("innerWidth")
        i, j = (dots[:, 0] * k).astype(int), (dots[:, 1] * k).astype(int)
        off = np.abs(im[j, i] - 1.06 * seen_near(*on_the_web(dots)))
        print("... on the screen: half within %.1f, nearly all %.1f" % (np.median(off), np.percentile(off, 95)))
        self.assertLess(np.percentile(off, 95), 30)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "ground-near.png"))
        # Its buildings off and on, the photos off and on: painted afresh, and none of it left over
        pg.locator("#open").tap()
        for what, asks in (("s-houses", 1), ("s-trees", 1), ("s-houses", 1), ("s-trees", 1), ("s-lidar", 1), ("s-lidar", 1), ("s-photo", 0), ("s-photo", 1)):
            pg.locator("label[for=%s]" % what).tap()
            time.sleep(0.5)
            self.until(pg, all_)
            n = pg.evaluate(sums)
            self.assertEqual((min(n[0], 1), n[0] == n[1], n[2]), (asks, True, 0), (what, n))
        pg.locator("#open").tap()
        # Never more of them than there is room for, wherever one goes
        pg.evaluate("sea3d.view.land.keep = 12")
        for k in range(8):
            at(120 + 60 * k, 200 + 100 * k, 300 + 40 * k, 0.2 + 0.1 * k)
            self.assertLessEqual(pg.evaluate("sea3d.view.land.nears.length"), 20)
        self.assertEqual(at(300, 700, 2600, 0.1), [0, 0, 0])
        self.assertEqual(pg.evaluate("sea3d.view.gl.getError()"), 0)
        self.assertEqual(bad, [])

    def test_photos_on_the_ground(self):
        got = files(house=True)
        h, v, lists = self.its_island(got)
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
        self.it_comes(got, lists)
        self.until(pg, "/^More ground has come/.test(document.getElementById('groundsay').textContent)", 10)
        with pg.expect_navigation():
            pg.locator("#groundsay button").tap()
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.laser)")
        self.assertEqual(h.ask("/api/maps/3d")[1]["map"]["v"].split("-")[0], v)
        self.assertEqual(pg.locator("#place").inner_text(), "A made-up island and Made-up Town")
        pg.locator("#open").tap()
        self.assertFalse(pg.locator("#groundsay").is_visible())
        self.assertEqual([pg.locator("label[for=s-%s]" % k).is_visible() for k in ("photo", "lidar", "houses", "trees")], [True] * 4)
        self.assertFalse(pg.locator("#rise").is_visible())
        # The places are under a button of their own, and that shuts the other
        self.assertFalse(pg.locator("#golist").is_visible())
        pg.locator("#goon").tap()
        self.assertEqual([pg.locator(q).is_visible() for q in ("#golist", "#panel")], [True, False])
        pg.locator("#golist .line", has_text="Made-up Town").tap()
        self.assertFalse(pg.locator("#golist").is_visible())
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
                off = np.abs(a[:, 4:] - 1.06 * seen_from(*on_the_web(a))).max()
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
        # The house on it and the tree beside that: as high as they are, however much the ground is stretched, and gone and back again, each by a switch of its own
        spots = {"roof": (HOUSE[0] + 15, HOUSE[1] + 40), "over": (HOUSE[2] - 5, HOUSE[1] + 40), "tree": (TREE[2] - 15, HOUSE[1] + 40)}
        its = """() => { const T = sea3d.view.land, t = T.tile(0, ...[%d, %d].map((v, i) => Math.floor((v - [SCENE.x, SCENE.y][i]) / 512)));
          return [t.up ? 1 : 0, t.times, t.high[3] * t.step - t.zero - %f, %s.map(q => T.stands(...q)).map(q => q && [q.m, q.tree]), T.at(%f, %f).h]; }""" % (    # (its fourth quarter: the bank is in another)
            *spots["roof"], FLAT, json.dumps(list(spots.values())), *spots["roof"])
        pg.evaluate(look, [HOUSE[0] + 20, HOUSE[1] + 40, 500, 0.4])
        time.sleep(0.4)
        self.until(pg, STILL)
        up, times, high, what, at = pg.evaluate(its)
        self.assertEqual((up, times, what), (1, 0.5, [[9, False], [12, True], [12, True]]))
        self.assertAlmostEqual(high, 6, delta=0.05)         # (half as high, in a picture that is stretched to twice that)
        self.assertAlmostEqual(at, FLAT, delta=0.05)        # (the ground's own height is still what is told)
        tap = "([x, y]) => { const v = sea3d.view, p = v.project(x - SCENE.cx, y - SCENE.cy, %f * v.stretch); return sea3d.tap(p[0], p[1]); }" % FLAT
        for where, text in (("roof", "The building is 9.0 m tall."), ("tree", "The tree is 12.0 m tall.")):
            pg.evaluate(tap, list(spots[where]))
            self.assertIn(text, pg.locator("#card").inner_text())
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "ground-house.png"))
        pg.evaluate("(() => { const s = document.getElementById('stretch'); s.value = 4; s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); })()")
        self.until(pg, "sea3d.view.land.tiles.filter(t => t.up && t.on && t.used >= sea3d.view.land.frame - 1).every(t => t.times === 0.25) && " + STILL, 20)
        self.assertAlmostEqual(pg.evaluate(its)[2], 3, delta=0.05)
        pg.evaluate("(() => { const s = document.getElementById('stretch'); s.value = 2; s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); })()")
        pg.locator("#shut").tap()
        pg.locator("#open").tap()
        shown = "sea3d.view.land.tiles.filter(t => t.on && t.laser && t.used >= sea3d.view.land.frame - 1).every(t => t.how.show === (t.tops ? %d : 0)) && " + STILL
        for what, show, want, high in (("s-trees", 2, [[9, False], [9, False], None], 4.5), ("s-houses", 0, [None, None, None], 0), ("s-trees", 1, [None, [12, True], [12, True]], 6),
                                       ("s-houses", 3, [[9, False], [12, True], [12, True]], 6)):
            pg.locator("label[for=%s]" % what).tap()
            self.until(pg, shown % show, 20)
            got_ = pg.evaluate(its)
            self.assertEqual((got_[3], round(got_[2], 1)), (want, high), what)
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "ground-shows-%d.png" % show))
        # Without the laser's ground: as smooth as the coarsest squares have it (every 8 m on this small map, and every 32 m on the real one), with the house and the tree on it still
        bank = "(() => { const T = sea3d.view.land; return [T.at(%f, %f).h, T.at(%f, %f).ground, T.stands(%f, %f).m]; })()" % (BOX[0] + 200, BOX[1] + 800, BOX[0] + 200, BOX[1] + 800, *spots["roof"])
        a = pg.evaluate(bank)
        self.assertEqual((round(a[0] - FLAT), a[1:]), (10, ["laser", 9]))
        pg.locator("label[for=s-lidar]").tap()
        self.until(pg, "sea3d.view.land.tiles.filter(t => t.on && t.laser && t.l < 3 && t.used >= sea3d.view.land.frame - 1).every(t => t.how.plain) && " + STILL, 20)
        a = pg.evaluate(bank)
        self.assertEqual(a[1:], ["rough", 9])
        both = pg.evaluate("p => { const T = sea3d.view.land; return p.map(q => [0, 1, 2].map(l => T.at(...q, l)).filter(r => r && r.cell < 8).map(r => r.h).concat(T.at(...q, 3).h)); }",
                           [[BOX[0] + x, BOX[1] + y] for x in (170, 185, 200, 230, 300, 560) for y in (700, 723, 800)])
        self.assertTrue(all(len(q) > 1 for q in both))
        self.assertLess(max(abs(v - q[-1]) for q in both for v in q), 0.9, both)
        pg.locator("#open").tap()
        pg.evaluate(tap, [BOX[0] + 560, BOX[1] + 600])
        self.assertRegex(" ".join(pg.locator("#card").inner_text().split()), r"^about (39|40|41) m ?above the sea ?Switch LiDAR on, in Layers, for the height as the laser measured it")
        pg.locator("#shut").tap()
        pg.locator("#open").tap()
        pg.locator("label[for=s-lidar]").tap()
        self.until(pg, "sea3d.view.land.tiles.filter(t => t.on && t.laser && t.used >= sea3d.view.land.frame - 1).every(t => !t.how.plain) && " + STILL, 20)
        self.assertEqual(round(pg.evaluate(bank)[0] - FLAT), 10)
        pg.locator("#open").tap()
        pg.evaluate(look, [BOX[0] + 700, BOX[1] + 400, 700, 0.2])
        time.sleep(0.4)
        self.until(pg, STILL)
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
