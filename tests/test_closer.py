#!/usr/bin/env python3
# test_closer.py - a town from close by (closer.py): its photos and its laser squares of half a metre fetched from a pretend GitHub that breaks off, damages a file and can't be
# reached for a while; both maps with them in; and all of it on the page, as a finger does it: fetched, looked at from so near that only the closest photos will do, taken off.
#
# The page's part needs playwright, as test_page.py does.

import base64
import hashlib
import http.server
import io
import json
import os
import subprocess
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
_tmp = tempfile.TemporaryDirectory(prefix="tropo-closer-")
os.environ.setdefault("TROPOTAB_FILES", _tmp.name)
os.environ.setdefault("TROPO_PI_DATA", os.path.join(os.environ["TROPOTAB_FILES"], "data"))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import test_ground  # noqa: E402
from test_ground import BOX, FLAT, HOUSE, STILL  # noqa: E402

AREA = (BOX[0] + 300, BOX[1] + 600, BOX[0] + 420, BOX[1] + 720)         # where there are photos from close by: 120 m of the made-up town, on its squares of half a metre
WIDER = (BOX[0] + 230, BOX[1] + 490, BOX[0] + 530, BOX[1] + 790)        # ... and up to zoom 19


class Giver(http.server.BaseHTTPRequestHandler):
    """GitHub, for these files: it can carry on in the midst of one; and what it is told to do wrong with one it does once"""
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        s, name = self.server, self.path.split("/")[-1]
        s.asked.append((name, self.headers.get("Range")))
        b, wrong = s.files.get(name), s.wrong.pop(name, None)
        if b is None or wrong == "busy":
            self.send_error(404 if b is None else 503)
            return
        start = int(self.headers["Range"][6:-1]) if self.headers.get("Range") else 0
        if wrong == "damaged":
            b = b[:-9] + b"nine bytes"[:9]
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(b) - start))
        self.end_headers()
        b = b[start:]
        if s.slow:
            for i in range(0, len(b), 1 << 14):
                self.wfile.write(b[i:i + (1 << 14)])
                time.sleep(s.slow)
        else:
            self.wfile.write(b[:len(b) // 2] if wrong == "broken off" else b)
        if wrong == "broken off":
            self.close_connection = True

    def log_message(self, *a):
        pass


def places(box):
    """A box on the map's grid in degrees: west, south, east, north (by the page's own sums)"""
    r = subprocess.run(["node", "-e", "const { Geo } = require(process.argv[1]), b = JSON.parse(process.argv[2]); console.log(JSON.stringify([...Geo.toLL(b[0], b[1]), ...Geo.toLL(b[2], b[3])]));",
                        os.path.join(TOP, "tropo-pi", "pi", "sea3d", "geo.js"), json.dumps(box)], capture_output=True, text=True, check=True)
    s, w, n, e = json.loads(r.stdout)
    return w, s, e, n


def made(folder, zooms=(17, 18, 19, 20, 21)):
    """{"photos", "ground": {a file's name: what is in it}}"""
    for z in zooms:
        test_ground.photos(os.path.join(folder, "near"), places(AREA if z > 19 else WIDER), (z,))
    files = {"photos": {}, "ground": {}}
    for z in zooms:
        for n in os.listdir(os.path.join(folder, "near", str(z))):
            with open(os.path.join(folder, "near", str(z), n), "rb") as f:
                files["photos"]["z%d_%s" % (z, n)] = f.read()
    fine = test_ground.files(house=True, fine=True)
    files["ground"] = {n: b for n, b in fine.items() if n.startswith("fine.")}
    return files


def its_list(files, port, more=""):
    of = lambda part: {n: [len(b), hashlib.sha256(b).hexdigest()] for n, b in files[part].items()}                          # noqa: E731
    at = "http://127.0.0.1:%d/%%s" % port
    return {"name": "Made-up Town", "photos": {"at": at, "says": "Made-up photos", "credit": "Nobody's photos" + more + " (CC BY 4.0).", "files": of("photos")},
            "ground": {"at": at, "source": ["Made-up Town, every half metre.", "Nobody measured that either."], "credit": "Nobody's", "files": of("ground")}}


def giver(test, files):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Giver)
    s.asked, s.files, s.wrong, s.slow = [], {**files["photos"], **files["ground"]}, {}, 0
    threading.Thread(target=s.serve_forever, daemon=True).start()
    test.addCleanup(s.server_close)
    test.addCleanup(s.shutdown)
    return s


class TestCloser(unittest.TestCase):
    def setUp(self):
        from tropotab import closer, droid, settings
        self.tmp = tempfile.TemporaryDirectory(prefix="tropo-closer-")
        self.addCleanup(self.tmp.cleanup)
        self.files = made(self.tmp.name)
        self.s = giver(self, self.files)
        self.list = os.path.join(self.tmp.name, "closer.json")
        with open(self.list, "w") as f:
            json.dump(its_list(self.files, self.s.server_port), f)
        self.net, self.kept = {"online": True, "free": True}, {}
        for p in (mock.patch.object(closer, "LIST", self.list), mock.patch.object(closer, "AGAIN", (0.05,)), mock.patch.object(droid, "network", lambda: dict(self.net)),
                  mock.patch.object(settings, "get", lambda k: self.kept.get(k)), mock.patch.object(settings, "put", lambda **kw: self.kept.update(kw))):
            p.start()
            self.addCleanup(p.stop)
        self.c = closer.Closer(os.path.join(self.tmp.name, "closer"))
        self.all = sum(len(b) for p in self.files.values() for b in p.values())

    def until(self, what, s=20):
        end = time.monotonic() + s
        while not what():
            self.assertLess(time.monotonic(), end, self.c.now)
            time.sleep(0.02)

    def test_the_list_in_the_app(self):
        from tropotab import closer
        with open(os.path.join(TOP, "app", "src", "main", "python", "tropotab", "closer.json"), encoding="utf-8") as f:
            j = closer.checked(json.load(f))
        self.assertIsNotNone(j)
        self.assertEqual(j["photos"]["at"], "https://github.com/cheeseoverdose/tropo-tab/releases/download/hamilton-photos/%s")
        self.assertRegex(j["ground"]["at"], r"^https://raw\.githubusercontent\.com/cheeseoverdose/tropo-pi/[0-9a-f]{40}/closer/%s$")
        self.assertIn("licensed by Hamilton City Council for re-use under the Creative Commons Attribution 4.0 International licence", j["photos"]["credit"])
        for bad in ({}, {"name": "x"}, dict(j, photos=dict(j["photos"], at="ftp://x/%s")), dict(j, photos=dict(j["photos"], files={"../x.tdp": [1, "0" * 64]})),
                    dict(j, ground=dict(j["ground"], files={"a.sq": [0, "0" * 64]}))):
            self.assertIsNone(closer.checked(bad))

    def test_it_comes_whatever_happens(self):
        names = [q[3].split("/")[-1] for q in self.c.files()]
        self.assertEqual([n.split(".")[0] for n in names[:3]], ["fine"] * 3)            # (the laser's first, then the photos from further off to close by)
        self.assertEqual([int(n[1:3]) for n in names[3:]], sorted(int(n[1:3]) for n in names[3:]))
        last = names[-1]
        self.s.wrong = {names[1]: "busy", names[3]: "damaged", last: "broken off"}
        v = self.c.view()
        self.assertEqual((v["bytes"], v["here"], v["wanted"]), (self.all, 0, False))
        self.net["free"] = False
        self.c.start()
        self.until(lambda: self.c.now.get("waits"))
        self.assertEqual((self.c.now["waits"], self.s.asked, self.c.busy()), ("Waiting for Wi-Fi", [], False))
        self.c.stop()                       # (or it would look again in ten seconds)
        self.until(lambda: not self.c.now["running"])
        self.net["free"] = True
        self.c.start()
        self.until(lambda: not self.c.now["running"])
        self.assertIsNone(self.c.now["error"])
        self.assertTrue(self.c.whole())
        self.assertEqual((self.c.view()["here"], self.kept["closer"]), (self.all, False))
        for where, size, sha, url, _ in self.c.files():
            with open(os.path.join(self.c.folder, where), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), sha)
        asked = [n for n, _ in self.s.asked]
        self.assertEqual({n: asked.count(n) for n in set(asked) if asked.count(n) > 1}, {names[1]: 2, names[3]: 2, last: 2})
        self.assertEqual(self.s.asked[-1], (last, "bytes=%d-" % (len(self.s.files[last]) // 2)))     # (on from where it broke off)
        self.assertEqual([n for _, _, n in os.walk(self.c.folder) for n in n if n.endswith(".part")], [])
        # Nothing of it twice; and gone when it is taken off
        n = len(self.s.asked)
        self.c.start()
        self.until(lambda: not self.c.now["running"])
        self.assertEqual(len(self.s.asked), n)
        self.c.remove()
        self.assertEqual((self.c.view()["here"], os.path.exists(self.c.folder), self.c.photos()), (0, False, None))

    def test_no_room_and_no_card(self):
        with mock.patch("shutil.disk_usage", lambda p: mock.Mock(free=70 << 20)):
            with self.assertRaisesRegex(ValueError, r"^Not enough room: it takes 0\.0 GB more, and there is 0\.0 GB to spare\. A memory card in the slot can hold it"):
                with mock.patch.object(self.c, "files", lambda: [("21/1_1.tdp", 9 << 20, "0" * 64, "", "")]):
                    self.c.start()
        self.c.away = lambda: True
        for f in (self.c.start, self.c.remove):
            with self.assertRaisesRegex(ValueError, "memory card"):
                f()
        self.assertEqual(self.s.asked, [])

    def test_what_the_maps_are_told(self):
        import map_packs
        from tropotab import ground, tiles
        # The photos that were there before go to zoom 16, over more than the town
        base = os.path.join(self.tmp.name, "aerial")
        w, s, e, n = places(AREA)
        test_ground.photos(base, (w - 0.01, s - 0.01, e + 0.01, n + 0.01), range(12, 18))
        pack = map_packs.Pack(base, "aerial")
        was = pack._read()
        self.assertIs(self.c.over(was), was)
        self.assertIsNone(self.c.over(None))
        self.c.start()
        self.until(lambda: not self.c.now["running"])
        got = self.c.over(was)
        self.assertEqual((was["zmax"], got["zmin"], got["zmax"]), (17, 12, 21))
        self.assertNotEqual(got["v"], was["v"])
        self.assertEqual({k for k in got["have"] if k not in was["have"]}, {"%s/%s" % (k[1:3], k[4:-4]) for k in self.files["photos"] if int(k[1:3]) > 17})
        for k, b in was["have"].items():
            a = base64.b64decode(got["have"][k])
            self.assertEqual(bytes(p | q for p, q in zip(a, base64.b64decode(b))), a, k)        # (none of those before is lost)
        self.assertEqual(self.c.over(None)["zmax"], 21)
        # A tile of theirs goes out before the other's, and the other's where there is none
        z, name = 17, [k for k in self.files["photos"] if k.startswith("z17")][0]
        cx, cy = (int(v) for v in name[4:-4].split("_"))
        bits = np.unpackbits(np.frombuffer(base64.b64decode(got["have"]["17/%d_%d" % (cx, cy)]), np.uint8), bitorder="little")
        both = self.c.photos()["have"]["17/%d_%d" % (cx, cy)]
        mine, theirs = next(i for i in range(4096) if both >> i & 1), next(i for i in range(4096) if bits[i] and not both >> i & 1)
        for i, folder in ((mine, self.c.folder), (theirs, base)):
            key = [(z, cx * 64 + i % 64, cy * 64 + i // 64)]
            self.assertEqual(tiles.several([self.c.folder, base], key), tiles.several(folder, key))
            self.assertGreater(len(tiles.several([self.c.folder, base], key)), 400)
        # The laser's: its squares of half a metre in the ground's set, which is not taken for another version of that
        folder = os.path.join(self.tmp.name, "ground")
        os.makedirs(folder)
        mine = test_ground.files(house=True)
        m = ground.checked(test_ground.its_list(mine))
        for n, b in mine.items():
            with open(os.path.join(folder, m["files"][n][1][:40]), "wb") as f:
                f.write(b)
        with open(os.path.join(folder, "now.json"), "w") as f:
            json.dump({"files": m["files"]}, f)
        with open(os.path.join(self.tmp.name, "g.json"), "w") as f:
            json.dump(test_ground.its_list(mine), f)
        with mock.patch.object(ground, "LIST", os.path.join(self.tmp.name, "g.json")):
            g = ground.Ground(folder)
            plain = g.here()
            g.finer = self.c.finer
            fine = g.here()
            self.assertEqual((plain.v, fine.own, fine.v[:9], g.view()["newer"]), (m["v"], m["v"], m["v"] + ".", False))
            self.assertIs(g.here(), fine)
            self.assertEqual({k for k in fine.squares if k not in plain.squares}, {(-1, i, j) for i in (10, 11) for j in (12, 13)})
            self.assertEqual({tuple(r[:3]) for r in fine.tiles([]) if r[0] < 0}, {(-1, i, j) for i in (10, 11) for j in (12, 13)})
            self.assertTrue(g.file(fine.v, "t/-1_10_12.png", None).startswith(b"\x89PNG"))
            self.assertIn(["Made-up Town, every half metre.", "Nobody measured that either. Nobody's."], fine.sources([]))
            os.remove(os.path.join(self.c.folder, "ground", "fine.sq"))         # (never without all of them)
            self.c._set = (None, None)
            self.assertIs(g.here().squares, plain.squares)


class OnThePage(test_ground.OnThePage):
    test_it_opens_where_you_are = test_the_closest_photos = test_photos_on_the_ground = None

    def tablet(self, **more):
        return super().tablet(**dict({"online": True}, **more))

    def test_as_a_finger_does_it(self):
        files = made(os.path.join(self.tmp.name, "its"))
        s = giver(self, files)
        with open(os.path.join(self.tmp.name, "closer.json"), "w") as f:
            json.dump(its_list(files, s.server_port), f)
        got = test_ground.files(house=True)
        with mock.patch.dict(os.environ, TROPOTAB_CLOSER=os.path.join(self.tmp.name, "closer.json")):
            h, v, lists = self.its_island(got)
        self.it_comes(got, lists)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !document.getElementById('g-closercard').hidden")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.base)")
        card = pg.locator("#g-closercard")
        pg.locator("#g-closer summary").tap()
        self.assertEqual(pg.locator("#cl-name").inner_text(), "Made-up Town close up")
        self.assertRegex(pg.locator("#cl-get").inner_text(), r"^Get it \(\d+ MB\)$")
        self.assertIn("Nobody's photos (CC BY 4.0).", card.inner_text())
        s.slow = 0.02
        pg.locator("#cl-get").tap()
        self.until(pg, "!document.getElementById('cl-bar').hidden")
        self.until(pg, r"/^(The ground|Photos at).*: .* MB of .* MB\. Each part shows/.test(document.getElementById('cl-now').textContent)")
        pg.locator("#cl-stop").tap()
        self.until(pg, "document.getElementById('cl-bar').hidden && !document.getElementById('cl-get').hidden")
        self.assertRegex(pg.locator("#cl-get").inner_text(), r"^(Carry on \(\d+ MB more\)|Get it \(\d+ MB\))$")
        s.slow = 0
        pg.locator("#cl-get").tap()
        self.until(pg, "document.getElementById('cl-st').textContent === 'On the tablet'", 30)
        self.assertEqual([pg.locator(q).is_visible() for q in ("#cl-get", "#cl-stop", "#cl-off", "#cl-bar")], [False, False, True, False])
        if os.environ.get("KEEP"):
            card.scroll_into_view_if_needed()
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "closer-card.png"))
        # The flat map: right in, where only the closest will do, and they are there
        w, s_, e, n = places(AREA)
        self.until(pg, "TropoMap.lib.AERIAL.info && TropoMap.lib.AERIAL.info.zmax === 21")
        pg.evaluate("([lat, lon]) => { gmap.pickLayer('aerial'); const p = TropoMap.lib.grid(lat, lon); gmap.view = { x: p[0], y: p[1], r: 0.04 }; gmap.flush(); gmap.moved(); }",
                    [(s_ + n) / 2, (w + e) / 2])
        self.until(pg, "gmap.view.r < 0.05 && gmap.wanted().z === 21 && gmap.wanted().want.every(([x, y]) => gmap.pack.tile(21, x, y))")
        self.assertEqual(pg.evaluate("gmap.wanted().under.length"), 0)
        self.assertAlmostEqual(pg.evaluate("gmap.least()"), 0.5 / 16)
        self.assertEqual(bad, [])
        # The 3D map: squares of half a metre, and on them photos down to 6 cm to a dot, each dot where it belongs
        pg, bad = self.page(h, "/3d")
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.laser && sea3d.view.land.air.info && sea3d.view.land.air.info.zmax === 21)")
        look = "([x, y, dist, tilt]) => { Object.assign(sea3d.view.cam, { x: x - SCENE.cx, y: y - SCENE.cy, z: %f * sea3d.view.stretch, dist, yaw: 0, tilt }); sea3d.dirty(); }" % FLAT
        all_ = STILL[:-len("; })()")] + " && !T.close.some(n => n.as !== T.wants(n.t)) && !T.held.size; })()"
        mid = (AREA[0] + AREA[2]) / 2, (AREA[1] + AREA[3]) / 2

        def at(x, y, dist, tilt):
            pg.evaluate(look, [x, y, dist, tilt])
            time.sleep(0.4)
            self.until(pg, all_, 40)
            return pg.evaluate("(() => { const T = sea3d.view.land, now = T.frame - 1; return [[...new Set(T.tiles.filter(t => t.on && t.used >= now).map(t => t.l))].sort((a, b) => a - b)[0], "
                               "T.nears.filter(n => n.used >= now).map(n => n.n).sort()]; })()")
        level, parts = at(*mid, 900, 0.1)
        self.assertEqual((level, parts), (0, []))
        level, parts = at(*mid, 60, 0)
        self.assertEqual((level, max(parts)), (-1, 3))
        a = np.array(pg.evaluate("""() => { const T = sea3d.view.land, gl = sea3d.view.gl, out = [], f = gl.createFramebuffer(), p = new Uint8Array(4);
          for (const n of T.nears) {
            if (n.as !== T.wants(n.t)) continue;
            gl.bindFramebuffer(gl.FRAMEBUFFER, f);
            gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, n.picture, 0);
            for (let i = 7; i < 518; i += 37) for (let j = 8; j < 518; j += 41) {
              gl.readPixels(i, j, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, p);
              const x = n.f.x + (i - EDGE) * n.f.cell, y = n.f.y + n.f.side - (j - EDGE) * n.f.cell;
              out.push([x, y, ...Geo.toLL(x, y), ...p.slice(0, 3), n.n]);
            }
            gl.bindFramebuffer(gl.FRAMEBUFFER, null);
          }
          gl.deleteFramebuffer(f);
          return out; }"""), float)
        ok = (a[:, 0] < HOUSE[0] - 8) | (a[:, 1] > HOUSE[3] + 8)
        off = np.abs(a[ok][:, 4:7] - 1.06 * test_ground.seen_near(*test_ground.on_the_web(a[ok])))
        for n in (1, 2, 3):
            one = off[a[ok][:, 7] == n]
            print("pictures of a %s: %d dots, nearly all within %.1f of 255" % (("quarter", "16th", "64th")[n - 1], len(one), np.percentile(one, 99)))
            self.assertGreater(len(one), 100)
            self.assertLess(np.percentile(one, 99), 12)
        # ... and that is what the screen shows, all over it: no part of it lies beside its place
        im = np.asarray(Image.open(io.BytesIO(pg.screenshot())).convert("RGB")).astype(float)
        X, Y = np.meshgrid(np.arange(mid[0] - 12, mid[0] + 12, 0.9), np.arange(mid[1] - 12, mid[1] + 12, 0.9))
        dots = np.array(pg.evaluate("""p => { const v = sea3d.view, b = v.cv.getBoundingClientRect(); return p.map(([x, y]) => {
            const q = v.project(x - SCENE.cx, y - SCENE.cy, %f * v.stretch); return [q[0] + b.left, q[1] + b.top, ...Geo.toLL(x, y)]; }); }""" % FLAT, np.stack([X.ravel(), Y.ravel()], -1).tolist()))
        k = im.shape[1] / pg.evaluate("innerWidth")
        i, j = (dots[:, 0] * k).astype(int), (dots[:, 1] * k).astype(int)
        off = np.abs(im[j, i] - 1.06 * test_ground.seen_near(*test_ground.on_the_web(dots)))
        print("... on the screen: half within %.1f, nearly all %.1f" % (np.median(off), np.percentile(off, 95)))
        self.assertLess(np.percentile(off, 95), 16)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "closer-3d.png"))
        # What stands there is told from those squares, and its switches work on them
        self.assertEqual(at(HOUSE[0] + 20, HOUSE[1] + 40, 90, 0.5)[0], -1)
        stands = "sea3d.view.land.stands(%f, %f)" % (HOUSE[0] + 15, HOUSE[1] + 40)
        self.assertEqual(pg.evaluate(stands), {"m": 9, "tree": False})
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "closer-house.png"))
        pg.locator("#open").tap()
        pg.locator("label[for=s-houses]").tap()
        self.until(pg, "!%s && %s" % (stands, all_), 40)
        pg.locator("label[for=s-houses]").tap()
        pg.locator("label[for=s-lidar]").tap()
        self.until(pg, "sea3d.view.land.tiles.filter(t => t.on && t.l < 0 && t.used >= sea3d.view.land.frame - 1).every(t => t.how.plain) && %s && %s.m === 9" % (all_, stands), 40)
        self.assertLessEqual(pg.evaluate("sea3d.view.land.nears.length"), 34)
        self.assertEqual(pg.evaluate("sea3d.view.gl.getError()"), 0)
        self.assertEqual(bad, [])
        # Taken off again
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !document.getElementById('g-closercard').hidden")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.base)")
        pg.locator("#g-closer summary").tap()
        pg.locator("#cl-off").tap()
        pg.locator("#ask-ok").tap()
        self.until(pg, "!document.getElementById('cl-get').hidden && /^Get it/.test(document.getElementById('cl-get').textContent)")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "data", "maps", "closer")))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
