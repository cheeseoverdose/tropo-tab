#!/usr/bin/env python3
# test_shelf.py - the biggest maps on a memory card of the tablet's own (shelf.py): moved there, read back and only then taken off the tablet; used from there; a
# card that is taken out, too small, or doesn't keep what is written on it; one that a computer has written; and all of that on the page, as a finger does it.
#
# The page's part needs playwright, as test_page.py does.

import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python"), os.path.join(TOP, "tropo-pi", "tests"), os.path.join(TOP, "tropo-pi", "pi")]
os.environ.setdefault("TROPOTAB_FAKE", "fake_tablet")
_tmp = tempfile.TemporaryDirectory(prefix="tropo-shelf-")
os.environ.setdefault("TROPOTAB_FILES", _tmp.name)
os.environ.setdefault("TROPO_PI_DATA", os.path.join(os.environ["TROPOTAB_FILES"], "data"))

import test_ground  # noqa: E402
import test_page  # noqa: E402

WHITE = (200, 40, 160)


def fill(data, lists):
    """All four of the maps in the tablet, made up. -> the versions of the 3D map and of its ground"""
    maps = os.path.join(data, "maps")
    made = os.path.join(lists, "made")
    os.makedirs(made)
    test_page.island(made)
    m, v = test_page.its_list(made)
    os.makedirs(os.path.join(maps, "3d"))
    os.rename(made, os.path.join(maps, "3d", v))
    got = test_ground.files()
    g = test_ground.its_list(got)
    os.makedirs(os.path.join(maps, "ground"))
    for n, b in got.items():
        with open(os.path.join(maps, "ground", g["files"][n][1][:40]), "wb") as f:
            f.write(b)
    for path, j in ((os.path.join(lists, "island.json"), m), (os.path.join(maps, "3d", v, "map.json"), m), (os.path.join(lists, "ground.json"), g),
                    (os.path.join(maps, "ground", "now.json"), {"files": g["files"]})):
        with open(path, "w") as f:
            json.dump(j, f)
    card = test_page.card(os.path.join(lists, "deck"), WHITE)
    for k in ("sea", "aerial"):
        shutil.copytree(os.path.join(card, "maps", k), os.path.join(maps, k))
    return v, g


def card(path):
    os.makedirs(path, exist_ok=True)
    return {"path": path, "name": "SanDisk SD card", "usb": False, "own": os.path.join(path, "Android", "data", "tropo.tab", "files")}


class TestShelf(unittest.TestCase):
    def setUp(self):
        import map_packs
        import sea3d_store
        from tropotab import ground, paths, settings, shelf
        self.settings, self.shelf = settings, shelf
        self.tmp = tempfile.TemporaryDirectory(prefix="tropo-shelf-")
        self.addCleanup(self.tmp.cleanup)
        self.data = os.path.join(self.tmp.name, "data")
        self.v, g = fill(self.data, self.tmp.name)
        self.in_ = []                               # the cards that are in
        for what, how in ((paths, {"DATA": self.data}), (settings, {"FILE": os.path.join(self.data, "tab.json")}), (shelf.droid, {"cards": lambda: list(self.in_)}),
                          (sea3d_store, {"ROOT": os.path.join(self.data, "maps", "3d"), "MANIFEST": os.path.join(self.tmp.name, "island.json")}),
                          (ground, {"LIST": os.path.join(self.tmp.name, "ground.json")}), (shelf, {"OFTEN": 0})):
            p = mock.patch.multiple(what, **how)
            p.start()
            self.addCleanup(p.stop)
        self.sea3d, self.ground = sea3d_store, ground.Ground()
        self.tp = types.SimpleNamespace(**{n: map_packs.Pack(os.path.join(self.data, "maps", n.lower()), n.lower()) for n in ("SEA", "AERIAL")})
        self.had = self.state()
        self.assertTrue(all(self.had.values()), self.had)
        self.s = shelf.Shelf(self.tp, self.ground)

    def state(self):
        """Which version of each map there is, as whoever shows them sees it"""
        m, g = self.sea3d.current(), self.ground.here()
        return {"3d": m and m["v"], "ground": g and g.v, "sea": self.tp.SEA.version() if self.tp.SEA._read() else None, "aerial": self.tp.AERIAL.version() if self.tp.AERIAL._read() else None}

    def done(self, s=30):
        end = time.monotonic() + s
        while self.s.job["running"] and time.monotonic() < end:
            time.sleep(0.02)
        self.assertFalse(self.s.job["running"])
        return self.s.job["error"]

    def inside(self):
        return sorted(k for k in os.listdir(os.path.join(self.data, "maps")) if self.shelf.files(os.path.join(self.data, "maps", k)))

    def where(self):
        return {m["kind"]: m["where"] for m in self.s.view()["maps"]}

    def test_moved_used_and_out(self):
        s, c = self.s, card(os.path.join(self.tmp.name, "card"))
        self.assertEqual((s.view()["card"], s.view()["set"], set(self.where().values())), (None, None, {"tablet"}))
        with self.assertRaisesRegex(ValueError, "Put a memory card in"):
            s.use()
        self.in_ = [dict(c, usb=True)]              # (a stick or a reader on the cable isn't one that stays)
        with self.assertRaisesRegex(ValueError, "Put a memory card in"):
            s.use()
        self.in_ = [c]
        v = s.view()
        self.assertEqual((v["card"]["name"], v["card"]["deck"], v["set"], v["here"]), ("SanDisk SD card", False, None, False))
        self.assertGreater(v["card"]["free"], 1e6)
        s.use()
        self.assertIsNone(self.done())
        self.assertEqual(self.state(), self.had)    # the very same maps ...
        self.assertEqual(self.inside(), [])         # ... and none of them in the tablet
        self.assertEqual(set(self.where().values()), {"card"})
        self.assertEqual(s.job["done"], s.job["total"])
        self.assertEqual(self.settings.get("card")["kinds"], list(self.shelf.KINDS))
        self.assertIsNotNone(self.ground.file(self.had["ground"], "t/0_5_6.png", None))
        # Out: they are gone, and it is said which card they are on. Nothing is loaded in their place
        self.in_ = []
        s.look()
        self.assertEqual(self.state(), {k: None for k in self.had})
        self.assertEqual((s.away("3d"), s.view()["here"], s.view()["set"]["name"], set(self.where().values())), ("SanDisk SD card", False, "SanDisk SD card", {"away"}))
        with self.assertRaisesRegex(ValueError, "isn't in its slot"):
            s.hold("aerial")
        with self.assertRaisesRegex(ValueError, "isn't in its slot"):
            s.remove("aerial", self.fail)
        # Another card isn't taken for it
        self.in_ = [card(os.path.join(self.tmp.name, "other"))]
        with self.assertRaisesRegex(ValueError, "on another card"):
            s.use()
        self.assertEqual(self.state()["3d"], None)
        # Back in: all there again; and after the app has started afresh, and a tablet that was wiped takes it up again
        self.in_ = [c]
        s.look()
        self.assertEqual(self.state(), self.had)
        self.s = self.shelf.Shelf(self.tp, self.ground)
        self.assertEqual(self.state(), self.had)
        self.settings.put(card={})
        self.s.look()
        self.assertEqual((self.state(), self.settings.get("card")["kinds"]), (self.had, list(self.shelf.KINDS)))
        # What is loaded now goes on the card
        self.s.hold("sea")
        self.assertTrue(self.tp.SEA.folder.startswith(c["own"]))
        self.s.release("sea")
        # Done without it: the card keeps them, the tablet doesn't have them; and taken up once more it finds them there
        self.s.stop()
        self.assertEqual(self.state(), {k: None for k in self.had})
        self.assertEqual((self.settings.get("card"), set(self.where().values())), ({}, {"tablet"}))
        self.s.look()
        self.assertEqual(self.settings.get("card"), {})
        self.s.use()
        self.assertIsNone(self.done())
        self.assertEqual(self.state(), self.had)

    def test_a_card_that_forgets(self):
        """What is read back isn't what was written: nothing leaves the tablet"""
        self.in_ = [card(os.path.join(self.tmp.name, "card"))]
        with mock.patch.object(self.shelf.Shelf, "_read", lambda s, path, size: "0" * 64):
            self.s.use()
            self.assertIn("can't be trusted", self.done())
        self.assertEqual((self.state(), len(self.inside())), (self.had, 4))
        self.assertEqual(self.settings.get("card")["kinds"], [])
        self.s.look()
        time.sleep(0.1)
        self.assertFalse(self.s.job["running"])     # (and isn't tried again by itself)

    def test_a_card_that_is_too_small(self):
        self.in_ = [card(os.path.join(self.tmp.name, "card"))]
        with mock.patch.object(self.shelf.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=self.shelf.LEAVE + 100000, total=1 << 30)):
            self.s.use()
            self.assertRegex(self.done(), r"^Not enough room on the card: the maps take \d+ MB, and there is 0 MB to spare$")
        self.assertEqual((self.state(), len(self.inside())), (self.had, 4))

    def test_cut_short(self):
        """The card comes out half way: it says so, every map is still there, and with the card in again the rest follows"""
        c, copy, n = card(os.path.join(self.tmp.name, "card")), self.shelf.Shelf._copy, [0]
        self.in_ = [c]

        def out(s, src, dst, size):
            n[0] += 1
            if n[0] == 40:
                os.rename(c["path"], c["path"] + "-out")
                self.in_ = []
            return copy(s, src, dst, size)
        real = os.makedirs

        def makes(path, *a, **kw):
            if str(path).startswith(c["path"]) and n[0] >= 40:
                raise OSError(13, "Permission denied")          # (there is no slot to write in)
            return real(path, *a, **kw)
        with mock.patch.object(self.shelf.Shelf, "_copy", out), mock.patch.object(self.shelf.os, "makedirs", makes):
            self.s.use()
            self.assertIn("taken out", self.done())
        self.s.look()
        now = self.state()
        self.assertTrue(all(now[k] == self.had[k] for k in now if k not in self.settings.get("card")["kinds"]), now)
        os.rename(c["path"] + "-out", c["path"])
        self.in_ = [c]
        self.s.look()
        self.assertTrue(self.s.job["running"] or self.settings.get("card")["kinds"] == list(self.shelf.KINDS))
        self.assertIsNone(self.done())
        self.assertEqual((self.state(), self.inside()), (self.had, []))

    def test_a_card_from_a_computer(self):
        """Photos that the map builder has put at the top of a card: used as they are while it is in, where they are more than the tablet's"""
        import map_packs
        c = card(os.path.join(self.tmp.name, "pc"))
        there = os.path.join(c["path"], "maps", "aerial")
        shutil.copytree(self.tp.AERIAL.folder, there)
        self.in_ = [c]
        self.s.look()
        self.assertEqual(self.where()["aerial"], "tablet")      # (the same ones: the tablet's own do)
        test_ground.photos(there, (175.4, -37.0, 175.9, -36.7))
        self.s.look()
        self.assertEqual((self.where()["aerial"], self.where()["sea"]), ("computer", "tablet"))
        self.assertEqual((self.tp.AERIAL.folder, self.tp.AERIAL.info()["zmax"]), (there, 16))
        with self.assertRaisesRegex(ValueError, "as a computer wrote it"):
            self.s.remove("aerial", self.fail)
        # Its files are looked at once, however often the map asks; and again when the card has been in the computer: with one more, with another in one's place
        asked, pack, scandir = [], self.tp.AERIAL, os.scandir
        every = lambda: pack._read()["v"]                                               # noqa: E731
        v, one = every(), os.path.join(there, "16", sorted(os.listdir(os.path.join(there, "16")))[0])
        with mock.patch.object(os, "scandir", side_effect=lambda p: asked.append(p) or scandir(p)):
            self.assertEqual([every() for _ in range(5)], [v] * 5)
        self.assertEqual(asked, [there] * 5)
        x, y = (int(n) for n in os.path.basename(one)[:-4].split("_"))
        with open(one, "rb") as f:
            first = f.read()
        with open(os.path.join(there, "16", "9_9.tdp"), "wb") as f:
            f.write(test_page.block(16, 9, 9, {(9 * 64, 9 * 64): b"\xff\xd8 one"}, 1))
        w, n = every(), self.where()["aerial"]
        self.assertEqual((w != v, n), (True, "computer"))
        with open(one, "wb") as f:                                                      # (as many files as before, and in the same folders)
            f.write(test_page.block(16, x, y, {(x * 64, y * 64): b"\xff\xd8 another"}, 1))
        for n in ("16", ""):                                                            # (Windows leaves the folders' own times as they were)
            os.utime(os.path.join(there, n), (1.7e9, 1.7e9))
        with open(os.path.join(there, "info.txt"), "w") as f:
            f.write("North Island 2027-01-02\n")
        self.assertNotIn(every(), (v, w))
        with open(one, "wb") as f:
            f.write(first)
        os.remove(os.path.join(there, "16", "9_9.tdp"))
        with open(os.path.join(there, "info.txt"), "w") as f:
            f.write("North Island 2027-01-03, again\n")
        # Loading some from elsewhere goes into the tablet all the same
        self.s.hold("aerial")
        self.assertEqual(self.tp.AERIAL.folder, os.path.join(self.data, "maps", "aerial"))
        self.s.release("aerial")
        self.assertEqual(self.tp.AERIAL.folder, there)
        # That card made the tablet's own: its photos stay where they are, and the tablet's fewer ones go
        self.s.use()
        self.assertIsNone(self.done())
        self.assertEqual((self.where()["aerial"], self.where()["3d"], self.inside()), ("computer", "card", []))
        self.assertEqual(self.tp.AERIAL.info()["zmax"], 16)
        self.assertEqual({k: v for k, v in self.state().items() if k != "aerial"}, {k: v for k, v in self.had.items() if k != "aerial"})
        self.in_ = []
        self.s.look()
        self.assertEqual(self.state(), {k: None for k in self.had})
        self.assertIsNotNone(map_packs)


class OnThePage(test_page.Pages):
    def test_as_a_finger_does_it(self):
        v, _ = fill(os.path.join(self.tmp.name, "data"), self.tmp.name)
        path = os.path.join(self.tmp.name, "card")
        os.makedirs(path)
        with mock.patch.dict(os.environ, TROPO_SEA3D=os.path.join(self.tmp.name, "island.json"), TROPOTAB_GROUND=os.path.join(self.tmp.name, "ground.json"),
                             TROPOTAB_GROUND_FROM="http://127.0.0.1:9/%s/%s/%s/%s"):
            h = self.tablet()
        was = h.ask("/api/maps")[1]
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && document.getElementById('sh-st').textContent === 'None in the slot'")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.base)")
        pg.locator("#g-shelf summary").tap()
        self.assertIn("Put one in the slot", pg.locator("#sh-what").inner_text())
        self.assertFalse(pg.locator("#sh-use").is_visible() or pg.locator("#sh-stop").is_visible())
        h.given(cards=[path], may={"files": False})
        self.until(pg, "/ free$/.test(document.getElementById('sh-st').textContent) && !tropoTab.may('files')", 15)
        self.assertEqual(pg.locator("#sh-use").inner_text(), "Keep the big maps on it")
        if os.environ.get("KEEP"):
            pg.locator("#g-shelfcard").scroll_into_view_if_needed()
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "shelf-1.png"))
        pg.locator("#sh-use").tap()                 # (it asks for leave to read the card first, and goes on by itself once it has that)
        self.assertEqual(pg.evaluate("asked").count("allow"), 1)
        self.assertEqual(h.ask("/api/tab/card")[1]["card"]["set"], None)
        h.given(cards=[path], may={"files": True})
        pg.evaluate("tropoTab.allowed('files', true, false)")
        self.until(pg, "document.getElementById('sh-st').textContent === 'In use'", 40)
        self.assertEqual([t for t in pg.locator("#sh-maps").inner_text().split("\n") if t[-2:] not in ("MB", "GB")], ["3D map", "Sea floor map", "Aerial photos", "Free on the card"])
        self.assertFalse(pg.locator("#sh-use").is_visible() or pg.locator("#sh-bar").is_visible())
        if os.environ.get("KEEP"):
            pg.locator("#g-shelfcard").scroll_into_view_if_needed()
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "shelf-2.png"))
        now = h.ask("/api/maps")[1]
        self.assertEqual([(was[k]["v"], was[k]["tiles"]) for k in ("sea", "aerial")], [(now[k]["v"], now[k]["tiles"]) for k in ("sea", "aerial")])
        z = now["aerial"]["zmax"]
        self.assertEqual(h.ask("/tab/tiles/aerial?t=%d/%d/%d" % (z, 16190 >> (14 - z), 10010 >> (14 - z)), raw=True)[0], 200)
        self.assertFalse([n for k in ("3d", "ground", "sea", "aerial") for n in os.listdir(os.path.join(self.tmp.name, "data", "maps")) if n == k])
        # The 3D map is drawn from it; and with the card out it says where the map is, till it is back
        p3, bad3 = self.page(h, "/3d")
        self.until(p3, "!!(window.sea3d && sea3d.view && sea3d.view.land.got)")
        os.rename(path, path + "-out")
        self.until(pg, "document.getElementById('sh-st').textContent === 'Not in the tablet'", 15)
        self.assertIn("Put it back in", pg.locator("#sh-what").inner_text())
        self.until(pg, "TropoMap.lib.AERIAL.info === null", 15)
        self.assertEqual(h.ask("/api/maps/3d")[1]["map"], None)
        p3.reload()
        self.until(p3, "!document.getElementById('none').hidden && document.querySelector('#none h2').textContent === 'The 3D map is on the memory card'", 15)
        self.assertIn("Put it back in its slot", p3.locator("#nonesay").inner_text())
        self.assertFalse(p3.locator("#get").is_visible())
        code, j = h.ask("/api/tab/load", {"kind": "sea"})
        self.assertEqual(code, 400)
        os.rename(path + "-out", path)
        self.until(p3, "!!(window.sea3d && sea3d.view && sea3d.view.land.got)", 30)
        self.until(pg, "document.getElementById('sh-st').textContent === 'In use' && !!TropoMap.lib.AERIAL.info", 15)
        # Another device can look, and not set it
        self.assertEqual(h.ask("/api/tab/card")[1]["card"]["set"], {"name": "SD card"})
        # Done without it
        pg.locator("#sh-stop").tap()
        pg.locator("#ask-ok").tap()
        self.until(pg, "/ free$/.test(document.getElementById('sh-st').textContent)", 15)
        self.assertEqual(h.ask("/api/maps")[1]["aerial"], None)
        self.assertEqual([b for b in bad + bad3 if "404" not in b and "ERR_" not in b], [])


if __name__ == "__main__":
    unittest.main()
