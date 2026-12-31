# test_star.py - Star fix (starfix.py, web/starfix.js, web/tab-star.js) without a page: its sums on made-up nights (star_try.js, in node), what is kept, the clock
# against a clock of the tests' own, and whether a picture whose rows Android has the wrong length of is seen for what it is. The page through a whole fix,
# with somebody who turns the tablet, is in test_page.py

import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "app", "src", "main", "python")]


class Sums(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_nights(self):
        """Every level over 12 nights, places and tilt chips: as good as the page says, and hardly ever further out than it says; and pictures drawn as the
        camera's chip would give them, sharp, soft and full of faults, from their dots to the place"""
        r = json.loads(subprocess.run(["node", os.path.join(HERE, "star_try.js"), "12"], capture_output=True, text=True, check=True, timeout=600).stdout)
        for level, half, most in (("low", 3, 9), ("medium", 2.2, 7), ("high", 0.8, 2), ("super", 0.45, 1.1)):
            v = r["levels"][level]
            self.assertLess(v["half"], half, (level, v))
            self.assertLess(v["most"], most, (level, v))
            self.assertGreaterEqual(v["inside"], 0.8, (level, v))
            self.assertGreaterEqual(v["named"], 0.9, (level, v))
        for name, v in r["pictures"].items():
            self.assertTrue(all(isinstance(n, int) and n >= 15 for n in v["named"]), (name, v))
            self.assertLess(v["km"], v["says"] + 1, (name, v))
        self.assertGreater(r["faults"], 45)
        # Two readings at one spot, averaged: as sure as they say; and where one of them was somewhere else, not sure at all
        v = r["twice"]
        self.assertLess(v["two"], 0.6, v)
        self.assertLess(v["most"], 1.3, v)
        self.assertGreaterEqual(v["inside"], 0.8, v)
        self.assertGreater(v["elsewhere"], 2, v)
        # How gravity leans, against LINZ's own map at full size (metres to the north and east), and a place put right by it from where it would be without
        for p, north, east in zip(r["plumb"], (-163, -202, -543, -52), (-87, 147, 493, 88)):
            self.assertAlmostEqual(p["north"], north, delta=45, msg=p)
            self.assertAlmostEqual(p["east"], east, delta=45, msg=p)
            self.assertGreater(p["was"], 0.08, p)
            self.assertLess(p["is"], 0.005, p)
        # ... beyond New Zealand, against the slope of EGM2008's own heights (seconds of arc): Sydney, the Chathams twice, Suva, New York, Boulder, Kathmandu; and at the poles something, too
        for p, north, east in zip(r["away"], (-6.7, -4.6, -4.6, -15.8, -2.3, 0.5, -50.6), (1.8, 1.8, 1.8, 12.3, -5.8, 23.4, -19.2)):
            self.assertLess(math.hypot(p[0] - north, p[1] - east), 1.5, p)
            self.assertIs(p[2], True)
        self.assertEqual([len(p) for p in r["away"][-2:]], [3, 3])
        self.assertEqual((r["near"], r["none"]), ([False, False, True], [None, None]))
        for nz, world in r["meet"]:                                 # (New Zealand's map and the world's are of the same Earth)
            self.assertLess(math.hypot(nz[0] - world[0], nz[1] - world[1]), 3, (nz, world))

    def test_leaning(self):
        """A piece of the maps of how gravity leans, as the page is given it: the finest there is, the same as the whole of it says, over the date line and at the poles as well"""
        from tropotab import lean
        assets = os.path.join(HERE, "..", "app", "src", "main", "assets")
        with mock.patch.dict(os.environ, {"TROPOTAB_LEAN_" + n.upper().replace("-", "_"): os.path.join(assets, n + ".lean") for n in lean.MAPS}), mock.patch.dict(lean._open, clear=True):
            whole = {}
            for n in lean.MAPS:
                with open(os.path.join(assets, n + ".lean"), "rb") as f:
                    whole[n] = f.read()
                rows, cols = lean.HEAD.unpack_from(whole[n])[1:3]
                self.assertEqual(len(whole[n]), 32 + 2 * rows * cols)

            def at(b, lat, lon):
                _, rows, cols, south, west, step, unit = lean.HEAD.unpack_from(b)
                r, c = (lat * 3600 - south) / step, (lon * 3600 - west) % 1296000 / step
                i, j = min(int(r), rows - 2), min(int(c), cols - 2)
                self.assertTrue(0 <= i and r <= rows - 1 and 0 <= j and c <= cols - 1, (lat, lon, rows, cols, r, c))
                g = lambda i, j, k: struct.unpack_from("b", b, 32 + 2 * (i * cols + j) + k)[0]                                       # noqa: E731
                return [((1 - r + i) * ((1 - c + j) * g(i, j, k) + (c - j) * g(i, j + 1, k)) + (r - i) * ((1 - c + j) * g(i + 1, j, k) + (c - j) * g(i + 1, j + 1, k))) * unit / 1000 for k in (0, 1)]
            for lat, lon, name in ((-37.787, 175.283, "new-zealand"), (-43.53, 172.64, "new-zealand"), (-33.6, 179.4, "new-zealand"), (-33.87, 151.21, "world"),
                                   (-16.8, 179.99, "world"), (-16.8, -179.99, "world"), (-16.8, 180.0, "world"), (0.0, 0.0, "world"), (90.0, 12.0, "world"), (-90.0, -180.0, "world"), (27.71, 85.32, "world")):
                b = lean.piece(lat, lon)
                self.assertLess(len(b), 40000)
                self.assertEqual(lean.HEAD.unpack_from(b)[5:], lean.HEAD.unpack_from(whole[name])[5:], (lat, lon))
                for dlat, dlon in ((0, 0), (0.024, 0), (-0.024, 0.02), (0.01, -0.024)):
                    if abs(lat + dlat) <= 90:
                        for x, y in zip(at(b, lat + dlat, lon + dlon), at(whole[name], lat + dlat, lon + dlon)):
                            self.assertAlmostEqual(x, y, places=6, msg=(lat, lon, dlat, dlon))
            # A map that is damaged, or isn't in the app: the next one does
            with open(os.path.join(self.id().replace(".", "_") + ".lean"), "wb") as f:
                f.write(whole["new-zealand"][:5000])
            self.addCleanup(os.remove, f.name)
            with mock.patch.dict(os.environ, TROPOTAB_LEAN_NEW_ZEALAND=os.path.abspath(f.name)), mock.patch.dict(lean._open, clear=True):
                self.assertEqual(lean.HEAD.unpack_from(lean.piece(-37.787, 175.283))[5], 300)

    def test_catalogue(self):
        with open(os.path.join(HERE, "..", "app", "src", "main", "python", "tropotab", "web", "stars.json"), encoding="utf-8") as f:
            stars = json.load(f)
        self.assertGreater(len(stars), 2000)
        by = {s[3]: s for s in stars if len(s) > 3}
        for name in ("Sirius", "Canopus", "Achernar", "Rigel", "Acrux"):
            self.assertIn(name, by)
        self.assertLess(by["Sirius"][2], -1.4)


class Clock(threading.Thread):
    """An NTP server that is so many seconds ahead of this computer"""

    def __init__(self, ahead):
        super().__init__(daemon=True)
        self.ahead, self.s = ahead, socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.s.bind(("127.0.0.1", 0))
        self.port = self.s.getsockname()[1]
        self.start()

    def run(self):
        while True:
            try:
                _, who = self.s.recvfrom(100)
            except OSError:
                return
            t = time.time() + self.ahead + 2208988800
            stamp = struct.pack("!II", int(t), int(t % 1 * 4294967296))
            self.s.sendto(b"\x24\x02\x00\x00" + bytes(20) + bytes(8) + stamp + stamp, who)


class Kept(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        with open(os.path.join(self.dir.name, "tablet.json"), "w") as f:
            json.dump({}, f)
        self.env = mock.patch.dict(os.environ, TROPOTAB_FAKE="fake_tablet", TROPOTAB_FILES=self.dir.name)
        self.env.start()
        self.addCleanup(self.env.stop)
        from tropotab import starfix
        self.m = starfix
        for name, path in (("FOLDER", "stars"), ("FILE", os.path.join("stars", "star.json")), ("CACHE", "cache")):
            p = mock.patch.object(starfix, name, os.path.join(self.dir.name, path))
            p.start()
            self.addCleanup(p.stop)
        self.s = starfix.Star(None)

    def test_clock(self):
        c = Clock(1.7)
        self.addCleanup(c.s.close)
        with mock.patch.object(self.m, "SERVERS", ["127.0.0.1:%d" % c.port]):
            v = self.s.check()
        self.assertAlmostEqual(v["fast_ms"], -1700, delta=60)
        self.assertLess(v["within_ms"], 60)
        self.assertAlmostEqual(self.m.boot_ms() + v["base"], (time.time() + 1.7) * 1000, delta=60)
        # Set to another time by hand: the clock that never jumps goes on being right. Another start of the tablet: nothing is known any more
        k = self.s._kept()["clock"]
        self.s._keep(clock=dict(k, wall=k["wall"] + 30000))
        self.assertIsNotNone(self.s.clock()["checked"])
        self.s._keep(clock=dict(k, up=self.m.boot_ms() + 1e6))
        self.assertIsNone(self.s.clock()["checked"])
        with mock.patch.object(self.m, "SERVERS", ["127.0.0.1:9", "http://127.0.0.1:9/nobody"]), self.assertRaisesRegex(ValueError, "didn't answer"):
            self.s.check()

    def test_fixes(self):
        fix = {"id": "20261230-223015", "at": 1798623015.0, "level": "high", "side": "front", "shots": [{"n": 1}, {"n": 3}], "result": {"lat": -36.8, "lon": 175.7, "within": 1.2}}
        folder = os.path.join(self.dir.name, "stars", fix["id"])
        os.makedirs(folder)
        for n in ("1.jpg", "1-s.jpg", "2.jpg", "2-s.jpg", "3.jpg"):
            open(os.path.join(folder, n), "w").close()
        self.s.keep(fix)
        self.assertEqual(sorted(os.listdir(folder)), ["1-s.jpg", "1.jpg", "3.jpg", "fix.json"])         # (the one that was taken again is gone)
        self.assertEqual([(f["id"], f["photos"], f["level"]) for f in self.s.fixes()], [(fix["id"], 2, "high")])
        self.assertEqual(self.s.fix(fix["id"]), fix)
        for bad in ("../tab", "20261230", "", None, "20261230-223015/.."):
            for f in (self.s.fix, self.s.drop):
                with self.assertRaises(ValueError):
                    f(bad)
        for wrong in (dict(fix, level="best"), dict(fix, side="left"), dict(fix, shots=None), dict(fix, id="x")):
            with self.assertRaises(ValueError):
                self.s.keep(wrong)
        self.s.learn("front", [0.01, 0, 0, 0.002], [0.001] * 4, 270)
        self.assertEqual(self.s.view()["gain"]["front"]["by"], 270)
        self.s.drop(fix["id"])
        self.assertEqual(self.s.fixes(), [])

    def test_askew(self):
        import numpy as np
        rng = np.random.default_rng(1)
        y, x = np.mgrid[0:600, 0:1280]
        room = 90 + 50 * np.sin(x / 41) + 30 * np.cos(y / 57) + 25 * np.sin(x / 9 + y / 130) + rng.normal(0, 2, (600, 1280))
        self.assertEqual(self.m.askew(room.astype(np.float32)), 0)
        for lean in (64, -32):                              # what Android calls a row begins so many dots too early, or too late, each time
            wrong = np.stack([np.roll(r, -k * lean) for k, r in enumerate(room)])
            self.assertEqual(self.m.askew(wrong.astype(np.float32)), -lean)
        self.assertIsNone(self.m.askew(rng.normal(20, 2, (600, 1280)).astype(np.float32)))              # a dark sky says nothing of it
        # Where a ceiling meets a wall, nearly along the rows: that is no fault
        edge = np.where(y > 300 + x / 32, 170.0, 60.0) + rng.normal(0, 2, (600, 1280))
        self.assertIn(self.m.askew(edge.astype(np.float32)), (0, None))
        self.assertEqual(self.m.lengths(3264), {3264, 3328})


if __name__ == "__main__":
    unittest.main()
