#!/usr/bin/env python3
# test_page.py - the tablet's page in a browser, as a finger uses it, at the tablet's size. The T-Deck's card loaded with the
# Load buttons, and both of its maps then drawn on the map. The 3D map in the tablet's own way of drawing it
# (web/sea3d-light.js) on a small made-up island: the same picture as the Pi's page draws of it, in each of its colours;
# every square painted once; painted afresh when the colours change; and nothing the page complains of.
#
# Needs playwright (pip install playwright), and Chrome or playwright's own browser. Skipped without them, but in CI. KEEP=folder
# keeps the pictures.

import hashlib
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(TOP, "tropo-pi", "tests"), os.path.join(TOP, "tropo-pi", "pi")]
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import pretend_weather  # noqa: E402
import run_here  # noqa: E402
import test_sea3d_js as js  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None
# (the app around the page, as far as the page asks anything of it: what it asked for, in asked)
APP = "window.asked = []; window.TropoTab = Object.fromEntries('allow askCable settings keepOn save install quit close browser browse'" \
      ".split(' ').map(n => [n, () => { asked.push(n); return true; }]));"
OWN = ['<script src="/sea3d-reader.js"></script>', '<script src="/sea3d-light.js"></script>']


def block(z, cx, cy, tiles, fmt):
    """A file of the T-Deck's card, with these tiles in it: {(x, y): data}"""
    index, body = bytearray(4096 * 8), b""
    for (x, y), d in tiles.items():
        struct.pack_into("<II", index, ((y % 64) * 64 + x % 64) * 8, 32 + len(index) + len(body), len(d))
        body += d
    rest = bytes(index) + body
    return b"TDPK" + struct.pack("<HBBII", 1, z, fmt, cx, cy) + b"builder." + struct.pack("<II", zlib.crc32(rest), len(tiles)) + rest


def card(folder, colour):
    """A card with a sea floor and aerial photos round Whitianga, zooms 8 to 14: each photo all of one colour"""
    tx = lambda lon, z: int((lon + 180) / 360 * 2 ** z)                                                             # noqa: E731
    ty = lambda lat, z: int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z)                   # noqa: E731
    sea = struct.pack("<B2H", 2, 0xD73E, 0x3BF2) + zlib.compress(bytes(1 if (x + y) % 32 < 3 else 0 for y in range(256) for x in range(256)))
    b = io.BytesIO()
    im = Image.new("RGB", (256, 256), colour)
    ImageDraw.Draw(im).line((0, 0, 255, 255), fill=(255, 255, 255))
    im.save(b, "JPEG", quality=95)
    for kind, data, fmt in (("sea", sea, 0), ("aerial", b.getvalue(), 1)):
        for z in range(8, 15):
            blocks = {}
            for x in range(tx(175.5, z), tx(176.2, z) + 1):
                for y in range(ty(-36.5, z), ty(-37.2, z) + 1):
                    blocks.setdefault((x // 64, y // 64), {})[(x, y)] = data
            for (cx, cy), t in blocks.items():
                path = os.path.join(folder, "maps", kind, str(z), "%d_%d.tdp" % (cx, cy))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(block(z, cx, cy, t, fmt))
        with open(os.path.join(folder, "maps", kind, "info.txt"), "w") as f:
            f.write("A made-up one\n")
    return folder


def ground(x, y):
    """How high the made-up island is, so many metres east and north of its middle"""
    r = np.hypot(x, y)
    h = 120 * np.exp(-(r / 420) ** 2) - 66 * (1 - np.exp(-(r / 900) ** 2)) + 3 * np.sin(x / 90) * np.cos(y / 70)
    return h + 30 * np.exp(-(np.hypot(x - 1100, y - 500) / 130) ** 2)


def deep(depth, way):
    """Where it is that deep, going that way (radians from east) from its middle"""
    a, b = 500.0, 2000.0
    for _ in range(40):
        r = (a + b) / 2
        a, b = (r, b) if ground(r * math.cos(way), r * math.sin(way)) > -depth else (a, r)
    return a * math.cos(way), a * math.sin(way)


def island(folder):
    """A 3D map of a made-up island, 4 km of it: squares of cells of 8, 4, 2 and 1 m, a reef, a hole nobody has sounded, an estimate
    in one corner, and an area closed to fishing"""
    x0, y0, side, levels = 430000, 5870000, 4096, 4
    tiles = []
    os.makedirs(os.path.join(folder, "t"))
    for level in range(levels):
        cell, n = 1 << level, side // (512 << level)
        if not level:
            continue                                    # (the finest isn't fetched: a tablet does with 2 m)
        for i in range(n):
            for j in range(n):
                xs = x0 + i * 512 * cell + (np.arange(js.SIDE) - js.EDGE) * cell - (x0 + 2048)
                ys = y0 + (j + 1) * 512 * cell - (np.arange(js.SIDE) - js.EDGE) * cell - (y0 + 2048)
                X, Y = np.meshgrid(xs, ys)
                h = ground(X, Y)
                h[np.hypot(X + 1300, Y + 1300) < 160] = np.nan
                kind = np.where(np.nan_to_num(h) > 2.1, 3, np.where((X > 900) & (Y < -900), 6, 1)).astype(np.uint8)
                kind[np.nan_to_num(h) > 20] = 16 + 30
                with open(os.path.join(folder, "t", "%d_%d_%d.png" % (level, i, j)), "wb") as f:
                    f.write(js.pack(h, kind, level))
                step, zero = js.STEP[level], js.OFFSET[level]
                n_ = np.round((h[np.isfinite(h)] + zero) / step)
                tiles.append([level, i, j, float(n_.min() * step - zero), float(n_.max() * step - zero)])
    ring = 2 * math.pi * np.arange(60) / 60
    spot = lambda d, way: [x0 + 2048 + deep(d, way)[0], y0 + 2048 + deep(d, way)[1]]                                # noqa: E731
    files = {
        "tiles": tiles, "tides": [], "tracks": [],
        "spots": [spot(31.5, -0.9) + [31.5, 0], spot(50.9, -0.5) + [50.9, 0], spot(51.2, -1.2) + [51.2, 0]],
        "pinnacles": [["Low Top", 0] + spot(60.9, -0.2) + [60.9, 20, 0], ["Deep Top", 0] + spot(61.1, -1.5) + [61.1, 20, 0]],
        "names": [["Made-up Island", "", x0 + 2048, y0 + 2048, "i", 0]],
        "shore": [[[x0 + 2048 + 800 * math.sin(a), y0 + 2048 + 800 * math.cos(a)] for a in ring]],
        "reserve": [["", x0 + 2048 + dx, y0 + 2048 + dy] for dx, dy in ((-1500, 600), (-600, 1500), (-300, 1500), (0, 1500), (0, 1200), (0, 900), (-900, 600))],
        "sources": [["Nobody", "It is made up"]],
        "about": {"title": "A made-up island", "place": "Nowhere", "surveys": [], "places": [["Made-up Island", "", x0 + 2048, y0 + 2048, 4200, 0.4, 0.85]],
                  "world": {"x": x0, "y": y0, "side": side, "levels": levels, "cx": x0 + 2048, "cy": y0 + 2048, "step": js.STEP[:levels], "offset": js.OFFSET[:levels],
                            "top": 140, "ring": [x0 + 2048, y0 + 2048, 2000, 1, 2000], "far": 16500, "from": 0}},
    }
    for name, j in files.items():
        with open(os.path.join(folder, name + ".json"), "w") as f:
            json.dump(j, f)


def its_list(folder):
    """The list of a map's files that the page goes by (sea3d_store.py), and the version they make"""
    import sea3d_store
    files = {}
    for at, _, names in os.walk(folder):
        for n in names:
            with open(os.path.join(at, n), "rb") as f:
                d = f.read()
            files[os.path.relpath(os.path.join(at, n), folder).replace(os.sep, "/")] = [len(d), hashlib.sha256(d).hexdigest()]
    return dict(title="A made-up island", place="Nowhere", repo="nobody/nothing", commit="0" * 40, folder="island", files=files), sea3d_store.version(files)


@unittest.skipUnless(sync_playwright or os.environ.get("CI"), "needs playwright")
class Pages(unittest.TestCase):
    """The page in a browser, for this file's tests and test_map.py's"""
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        args = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
        try:
            cls.browser = cls.pw.chromium.launch(args=args)
        except Exception:               # (none of playwright's own here)
            cls.browser = cls.pw.chromium.launch(args=args, channel="chrome")
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tropo-page-")
        self.addCleanup(self.tmp.cleanup)

    def tablet(self, **more):
        h = run_here.Here(self.tmp.name, None, more=dict({"online": False}, **more))
        self.addCleanup(h.close)
        return h

    def page(self, h, at, before=None, size=(601, 893), app=True):
        """The page in a browser of the tablet's size, as the app's window has it. (it, what it complained of)"""
        c = self.browser.new_context(viewport={"width": size[0], "height": size[1]}, screen={"width": size[0], "height": size[1]},
                                     device_scale_factor=1.33, is_mobile=True, has_touch=True)
        self.addCleanup(c.close)
        if app:
            c.add_init_script(APP)
        c.add_cookies([{"name": "tab", "value": h.key, "url": h.address, "httpOnly": True, "sameSite": "Strict"}])
        pg, bad = c.new_page(), []
        pg.on("pageerror", lambda e: bad.append(str(e)))
        pg.on("console", lambda m: bad.append(m.text) if m.type == "error" and "favicon" not in m.text else None)
        if before:
            before(pg)
        pg.goto(h.address + at)
        return pg, bad

    def until(self, pg, what, s=60):
        end = time.monotonic() + s
        while time.monotonic() < end:
            v = pg.evaluate(what)
            if v:
                return v
            time.sleep(0.2)
        self.fail("never came: %s; it is %r" % (what, pg.evaluate(what)))


class TestPage(Pages):
    def test_the_bar(self):
        """The weather, the fishing and the web browser are on the bar with the pages, upright and sideways; in another device's browser the web isn't"""
        h = self.tablet()
        for name, size, app in (("upright", (601, 893), True), ("sideways", (962, 532), True), ("elsewhere", (601, 893), False)):
            pg, bad = self.page(h, "/", size=size, app=app)
            self.until(pg, "typeof tropoTab !== 'undefined'")
            b = pg.evaluate("[...document.querySelectorAll('nav > button')].map(b => { const r = b.getBoundingClientRect(); "
                            "return [b.lastChild.nodeType === 3 ? b.lastChild.data : b.childNodes[1].data, Math.round(r.x), Math.round(r.y), Math.round(r.width), b.scrollWidth <= b.clientWidth]; })")
            self.assertEqual([x[0] for x in b], ["Summary", "Messages", "Pictures", "GPS", "Weather", "Fishing"] + ["Web"] * app + ["More"], name)
            self.assertTrue(all(x[4] for x in b), (name, b))
            self.assertEqual(len({x[1 if name == "sideways" else 2] for x in b}), 1, (name, b))     # one column of them, or one row
            self.assertLessEqual(max(x[3] for x in b) - min(x[3] for x in b), 1, (name, b))
            if app:
                pg.locator("#tab-web").tap()
                self.assertEqual(pg.evaluate("asked.filter(n => n === 'browse').length"), 1)
                self.assertEqual(pg.evaluate("document.querySelector('nav button.on').textContent.trim()"), "Summary")   # (it is another app's)
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "bar-%s.png" % name))
            self.assertEqual(bad, [])

    def test_the_camera(self):
        """What the camera sees is on its page by itself, without a button for it: the back camera's, or the front one's as soon
        as that is picked; a photo is taken with the camera as it is open; and it is closed once the page is left"""
        h = self.tablet()
        pg, bad = self.page(h, "/")

        def did():
            with open(os.path.join(self.tmp.name, "camera_did")) as f:
                return f.read().split("\n")[:-1]
        sees = "(() => { const c = document.getElementById('cam-live-c'), r = c.getBoundingClientRect(); if (!c.width || r.width < 200 || " \
               "document.getElementById('cam-live-t').textContent) return ''; const d = c.getContext('2d').getImageData(c.width - 9, c.height - 9, 1, 1).data; " \
               "return d[2] > 125 ? 'back' : d[0] > 105 ? 'front' : ''; })()"
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S")
        pg.evaluate("go('s-cam')")
        self.until(pg, sees + " === 'back'", 15)
        self.assertEqual(pg.evaluate("document.getElementById('cam-name').textContent"), "the back camera")
        self.assertFalse(pg.locator("#cam-live-b").is_visible())
        self.assertTrue(pg.locator("#cam-take").is_visible())
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "camera.png"))
        pg.get_by_role("button", name="Front camera").tap()
        self.until(pg, sees + " === 'front'", 15)
        self.until(pg, "document.getElementById('cam-name').textContent === 'the front camera'", 5)
        pg.locator("#cam-take").tap()
        self.until(pg, "CM.photos.length === 1 && !document.getElementById('cam-take').disabled", 15)
        pg.evaluate("scrollTo(0, 0)")
        n = pg.evaluate("lv ? 1 : 0")
        self.until(pg, sees + " === 'front'", 15)
        self.assertEqual((n, did()), (1, ["open 0", "close 0", "open 1", "photo 1"]))
        pg.evaluate("go('s-sum')")
        end = time.monotonic() + 12
        while did()[-1] != "close 1" and time.monotonic() < end:
            time.sleep(0.2)
        self.assertEqual(did()[-1], "close 1")
        # One that doesn't start is tried again: what was wrong stands there till then
        h.given(camera_allowed=False)
        pg.evaluate("go('s-cam')")
        self.until(pg, "!document.getElementById('cam-live-err').hidden && /isn't allowed/.test(document.getElementById('cam-live-err').textContent)", 15)
        h.given(camera_allowed=True)
        self.until(pg, sees + " === 'front' && document.getElementById('cam-live-err').hidden", 15)
        self.assertEqual([b for b in bad if "400" not in b], [])

    def test_tropo_chat(self):
        """The board that every Tropo device on the Wi-Fi has, under Messages: there with no radio on the cable, says what it is, and
        what is written on the page is on the others, and what they write on the page, its badge and the Summary"""
        import threading
        import chat
        port, both = 20000 + os.getpid() % 9000, ["127.0.9.1", "127.0.9.2"]
        with mock.patch.dict(os.environ, TROPO_CHAT_PORT=str(port), TROPO_CHAT_AT=both[0]):
            h = self.tablet(everybody=both)
        p4 = chat.Chat(os.path.join(self.tmp.name, "p4"), chat.P4, lambda: "", ways=lambda: both, port=port, at=both[1])
        self.addCleanup(p4.close)
        threading.Thread(target=p4.run, daemon=True).start()
        p4.post("Kia ora from the boat.\nBack at 4", who="Sam")
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S && S.unread.chat === 1", 30)
        self.until(pg, "[...document.querySelectorAll('#u-new a')].some(a => a.innerText.includes('Tropo Chat · Kia ora'))", 15)
        self.assertEqual(pg.evaluate("document.getElementById('n-msg').textContent"), "1")
        self.assertEqual(pg.evaluate("document.querySelector('#tab-unit [aria-checked=true] b').textContent"), "Auto")     # (and nothing on the cable)
        pg.locator("nav button[data-s=s-msg]").tap()                                      # (all there is there, with no radio)
        self.until(pg, "document.querySelectorAll('#ct-list .bub').length === 1")
        said = pg.locator("#m-chat .card").first.inner_text()
        self.assertIn("A message board for every Tropo device on the same Wi-Fi", said)
        self.until(pg, "document.getElementById('ct-here').textContent === 'On this Wi-Fi now: T-Display P4 and this tablet.'", 10)
        self.assertEqual(pg.evaluate("document.querySelector('#ct-list b').textContent"), "Sam")
        self.assertIn("on T-Display P4", pg.evaluate("document.querySelector('#ct-list small').textContent"))
        self.until(pg, "S.unread.chat === 0 && document.getElementById('n-msg').hidden", 15)
        pg.locator("#ct-name").fill("Kim")
        pg.locator("#ct-text").fill("Bring bait <b>please</b> \U0001f41f")
        pg.locator("#ct-send").tap()
        self.until(pg, "document.querySelectorAll('#ct-list .bub.out').length === 1")
        end = time.monotonic() + 5
        while len(p4.state()["posts"]) < 2 and time.monotonic() < end:
            time.sleep(0.05)
        p = p4.state()["posts"][-1]
        self.assertEqual((p["who"], p["what"], p["text"]), ("Kim", "tablet", "Bring bait <b>please</b> \U0001f41f"))
        self.assertEqual(pg.evaluate("[document.getElementById('ct-text').value, document.querySelector('#ct-list .out span').textContent]"), ["", p["text"]])
        # Photos: one that is on the phone or the tablet, one from the P4, and one of the camera's
        def photo(colour, size=(1600, 1200)):
            b = io.BytesIO()
            Image.new("RGB", size, colour).save(b, "JPEG", quality=90)
            return b.getvalue()
        pg.locator("#ct-file").set_input_files({"name": "kahawai.jpg", "mimeType": "image/jpeg", "buffer": photo((30, 60, 200))})
        self.until(pg, "!document.getElementById('ct-pic').hidden && document.getElementById('ct-picim').naturalWidth > 0")
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "chat-photo-to-go.png"))
        pg.locator("#ct-send").tap()
        self.until(pg, "document.getElementById('ct-pic').hidden && document.querySelectorAll('#ct-list .out img').length === 1", 15)
        end = time.monotonic() + 8
        while not (p4.state()["posts"][-1]["photo"] or {}).get("here") and time.monotonic() < end:
            time.sleep(0.05)
        p = p4.state()["posts"][-1]
        self.assertEqual((p["text"], p["who"], p["photo"]), ("", "Kim", {"w": 1280, "h": 960, "here": True}))
        self.assertGreater(Image.open(io.BytesIO(p4.photo(p["id"]))).getpixel((600, 400))[2], 180)
        p4.post("What is this?", who="Sam", photo=photo((190, 90, 20), (900, 1600)))
        self.until(pg, "(i => i && i.naturalWidth === 360 && i.naturalHeight === 640)(document.querySelector('#ct-list .bub:not(.out) img'))", 15)
        pg.evaluate("go('s-cam')")
        self.until(pg, "CM && !!lv", 15)
        pg.locator("#cam-take").tap()
        self.until(pg, "CM.photos.length === 1 && !document.getElementById('cam-take').disabled", 15)
        pg.locator("#cam-chat").tap()
        self.until(pg, "cur === 's-msg' && msgSeg === 'chat' && document.getElementById('ct-picim').naturalWidth > 0", 10)
        pg.locator("#ct-text").fill("From the camera")
        pg.locator("#ct-send").tap()
        self.until(pg, "document.querySelectorAll('#ct-list .out img').length === 2", 15)
        time.sleep(1)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "chat-photos.png"), full_page=True)
        pg.locator("#ct-text").fill("not sent yet")
        for k in range(34):                             # the newest is at the top, and the older ones are asked for
            p4.post("Line %d of what the P4 has to say, which goes over more than one line on a small screen" % k, who="Sam" if k % 3 else "")
        self.until(pg, "document.querySelector('#ct-list .bub span').textContent.startsWith('Line 33 ')", 10)
        self.assertEqual(pg.evaluate("[document.querySelectorAll('#ct-list .bub').length, document.getElementById('ct-more').textContent, document.getElementById('ct-text').value]"),
                         [30, "Show 9 older", "not sent yet"])
        self.assertTrue(pg.evaluate("document.getElementById('ct-send').getBoundingClientRect().bottom < innerHeight - 100"))    # (without scrolling)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "chat-upright.png"))
            for name, size in (("sideways", (962, 532)), ("phone", (360, 720)), ("pc", (1400, 850))):
                q, _ = self.page(h, "/#msg", size=size, app=name == "sideways")
                self.until(q, "typeof tropoTab !== 'undefined' && !!S")
                q.evaluate("mSeg('chat')")
                self.until(q, "document.querySelectorAll('#ct-list .bub').length === 30", 10)
                q.screenshot(path=os.path.join(os.environ["KEEP"], "chat-%s.png" % name))
        pg.locator("#ct-more").tap()
        self.assertEqual(pg.evaluate("document.querySelectorAll('#ct-list .bub').length"), 39)
        # Its own, taken down again: gone from the others too
        for left in (2, 1, 0):
            pg.locator("#ct-list .out a.del").first.tap()
            pg.locator("#ask-ok").tap()
            self.until(pg, "document.querySelectorAll('#ct-list .bub.out').length === %d" % left, 10)
        self.assertNotIn("Kim", [p["who"] for p in p4.state()["posts"]])
        self.assertEqual(bad, [])

    @staticmethod
    def hot(c):
        """Yellow or red: heavy rain, and nothing else on that map"""
        return c[0] > 200 and c[2] < 120

    @staticmethod
    def shower(minutes, aside=0.05, up=0.0):
        """Where the pretend rain's own shower is then, a little to the west of its middle (up: and north, where that is under a name)"""
        (la, lo), (n, e) = pretend_weather.WHERE, pretend_weather.GOES
        return la + n * minutes / 60 + up, lo + e * minutes / 60 - aside

    @staticmethod
    def weather(pg, part):
        """One of the Weather tab's parts, as a finger gets there; or the fishing, beside it on the bar"""
        if part == "fish":
            pg.locator("#tab-fs").tap()
            return
        if pg.evaluate("cur") != "s-wx":
            pg.locator("#tab-wx").tap()
        group = {"rad": "rain", "sat": "rain"}.get(part)
        pg.locator("#wx-seg [data-p=%s]" % (group or part)).tap()
        if group:
            pg.locator("#wx-sub [data-p=%s]" % part).tap()

    def rain(self, sky, size=(601, 893), before=None):
        """The radar's page over that sky, as it is once everything is there: (the tablet, the page, what it complained of, where it rains hard)"""
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/", before, size)
        self.until(pg, "typeof tropoRain !== 'undefined' && !!S")
        self.weather(pg, "rad")
        self.until(pg, "!!tropoRain.state().done || tropoRain.state().plain", 40)

        def heavy(lat, lon, box=(174.4, -38.65, 178.8, -35.95), least=self.hot):
            """Whether it rains hard (or as much as least wants) there on the map, or within a few dots (the coast and the names lie over it)"""
            im = Image.open(io.BytesIO(pg.locator("#wx-rad .sky-map").screenshot())).convert("RGB")
            y = lambda d: math.asinh(math.tan(math.radians(d)))                                                         # noqa: E731
            x0, y0 = int((lon - box[0]) / (box[2] - box[0]) * im.width), int((y(box[3]) - y(lat)) / (y(box[3]) - y(box[1])) * im.height)
            return any(least(im.getpixel((x, y))) for x in range(max(0, x0 - 5), min(im.width, x0 + 6)) for y in range(max(0, y0 - 5), min(im.height, y0 + 6)))
        return h, pg, bad, heavy

    def test_the_rain_radar(self):
        """A picture an hour from the radars: they are the ones that are called real; between them and on from them the shower is where it was
        and will be; it is played, and stopped by a tap; and a prediction of four hours with a key, that nobody is told"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, heavy = self.rain(sky)

        def to(minutes):
            pg.evaluate("m => tropoRain.to(Date.now() / 1000 + m * 60)", minutes)
            return pg.locator("#wx-rad .rn-when").inner_text().split("\n")

        def keep(name):
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "rain-%s.png" % name), full_page=True)
        s = pg.evaluate("tropoRain.state()")
        now = time.time() // 600 * 600
        # (the newest came twenty minutes ago, and was a quarter of an hour old by then)
        self.assertEqual([round((p["t"] - now) / 60) for p in s["list"]], [-155, -95, -35], s)
        self.assertEqual(len([a for a in sky.asked if "hPa" in a]), 1)
        self.assertEqual((s["every"], s["pics"], s["moves"], s["playing"]), (3600, 3, 2, True))
        self.assertEqual(len([a for a in sky.asked if a.startswith("/v2/radar/")]), 13 + 3 * 6)         # (small ones, and a view's for each new one)
        self.assertTrue(all(a.endswith("/2/0_0.png") for a in sky.asked if a.startswith("/v2/radar/")))
        # It plays by itself, and a tap stops it
        a = pg.evaluate("tropoRain.state().at")
        time.sleep(0.5)
        self.assertNotEqual(pg.evaluate("tropoRain.state().at"), a)
        pg.locator("#wx-rad .sky-map").tap()
        a = pg.evaluate("tropoRain.state().at")
        time.sleep(0.5)
        self.assertEqual(pg.evaluate("tropoRain.state().at"), a)
        # Where it was, is and will be, and what that is called. (now is up to ten minutes later than the newest of RainViewer's times)
        late = (time.time() - now) / 60
        wet = lambda c: self.hot(c) or c[2] > 150 and c[2] - c[0] > 60                                                     # noqa: E731
        for m, called in ((-35 - late, "radar picture"), (-50, "filled in"), (-65, "filled in"), (0, "filled in"), (30, "prediction"), (55, "prediction")):
            clock, kind = to(m)
            self.assertEqual(kind, called, (m, clock))
            self.assertTrue(heavy(*self.shower(m + late, up=0.07 if m > 0 else 0), least=self.hot if m <= 0 else wet), m)       # (the further ahead the softer)
            self.assertFalse(heavy(*self.shower(m + late + 45), least=wet), m)
            self.assertEqual(pg.locator("#wx-rad .rn-tag").is_visible(), m > 0)
        self.assertEqual(to(0)[0], "Now")
        keep("own")
        # The slider: any moment, but close to a real one it goes to that when it is let go
        t = s["list"][1]["t"]
        pg.locator("#wx-rad input[type=range]").evaluate("(e, t) => { e.value = t + 130; e.dispatchEvent(new Event('input')); }", t)
        self.assertEqual((pg.evaluate("tropoRain.state().at") - t, pg.locator("#wx-rad .rn-when small").inner_text()), (130, "filled in"))
        pg.locator("#wx-rad input[type=range]").evaluate("e => e.dispatchEvent(new Event('change'))")
        self.assertEqual((pg.evaluate("tropoRain.state().at") - t, pg.locator("#wx-rad .rn-when small").inner_text()), (0, "radar picture"))
        self.assertEqual(pg.evaluate("document.querySelectorAll('#wx-rad .rn-marks i').length"), 3)
        self.assertIn("about an hour apart", pg.locator("#wx-rad > .note").first.inner_text())
        # As sharp as the screen: from dry to the shower's middle there are edges, and between them one colour each
        pg.evaluate("t => tropoRain.to(t)", s["list"][2]["t"])
        im = Image.open(io.BytesIO(pg.locator("#wx-rad .sky-map").screenshot())).convert("RGB")
        y = lambda d: math.asinh(math.tan(math.radians(d)))                                                             # noqa: E731
        la, lo = self.shower(-35, 0)
        row = [im.getpixel((x, int((y(-35.95) - y(la)) / (y(-35.95) - y(-38.65)) * im.height))) for x in range(int((lo - 0.24 - 174.4) / 4.4 * im.width), int((lo - 174.4) / 4.4 * im.width))]
        self.assertGreater(sum(1 for a, b in zip(row, row[1:]) if max(abs(a[i] - b[i]) for i in range(3)) < 4) / len(row), 0.3, row)
        self.assertGreater(len(set(row)), 5)
        # The other views, their tiles and no more of the small ones
        n = len(sky.asked)
        pg.locator("#wx-rad [data-v=i]").tap()
        self.until(pg, "tropoRain.state().done && tropoRain.state().pics === 3", 40)
        self.assertEqual(len([a for a in sky.asked[n:] if a.startswith("/v2/radar/")]), 18)
        to(-50)
        self.assertTrue(heavy(*self.shower(-50 + late), (171.9, -41.85, 179.1, -34.25)))
        pg.locator("#wx-rad [data-v=n]").tap()
        # The key: a wrong one is said to be; the right one gets four hours; the page isn't told it, and no other device can set it
        pg.locator("#rn-in").fill("another-key-12345")
        pg.locator("#rn-form button").tap()
        self.until(pg, "/didn't accept that key/.test(document.getElementById('rn-say').textContent)", 10)
        pg.locator("#rn-in").fill(sky.key)
        pg.locator("#rn-form button").tap()
        self.until(pg, "tropoRain.state().done && tropoRain.state().list.some(p => !p.real) && tropoRain.state().pics === tropoRain.state().list.length", 40)
        self.assertEqual(sky.used, 6 * 6 * 2)
        self.until(pg, "/^Used 72 of 10,000 free calls this month/.test(document.getElementById('rn-note').textContent)", 10)
        self.assertNotIn(sky.key, pg.content() + json.dumps(h.ask("/api/tab/weather/radar")[1]) + json.dumps(h.ask("/api/tab/weather/rainbow")[1]) + json.dumps(h.ask("/api/tab")[1]))
        for m in (30, 100, 200):
            self.assertEqual(to(m)[1], "prediction")
            self.assertTrue(heavy(*self.shower(m + late, up=0.03)), m)
        self.assertIn("Rainbow Weather's prediction, up to four hours", pg.locator("#wx-rad .fold").last.text_content())
        keep("rainbow")
        self.assertEqual(h.ask("/api/tab/set", {"others": True})[0], 200)
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", 8080)
        c.request("POST", "/tab/door", "code=" + h.ask("/api/tab")[1]["others"]["code"], {"Content-Type": "application/x-www-form-urlencoded"})
        guest = c.getresponse().getheader("Set-Cookie").split("tab=")[1].split(";")[0]
        self.assertEqual(h.ask("/api/tab/weather/rainbow", {"key": ""}, cookie=guest)[0], 403)
        self.assertEqual(h.ask("/api/tab/weather/rainbow", cookie=guest)[1]["rainbow"]["can"], False)
        pg.locator("#rn-out").tap()
        self.until(pg, "!document.getElementById('rn-form').hidden && tropoRain.state().done && tropoRain.state().list.every(p => p.real)", 40)
        self.assertEqual([b for b in bad if "400" not in b], [])                        # (the wrong key's answer)

    def test_the_rain_is_there_at_once(self):
        """On a slow line: the newest picture comes before the others are looked through; the next time, after a restart too, all of it is there straight away, and only
        what is new is fetched. While Tropo is in front on a Wi-Fi that costs nothing it is fetched without the page being open, and no prediction, which costs calls"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        sky.late = 0.45
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/", None, (601, 893))
        self.until(pg, "typeof tropoRain !== 'undefined' && !!S && tabWeather.online()")
        t = time.monotonic()
        self.weather(pg, "rad")
        self.until(pg, "tropoRain.state().pics > 0", 30)
        first = time.monotonic() - t
        self.until(pg, "!!tropoRain.state().done", 40)
        done, fine = time.monotonic() - t, lambda l: [a for a in l if re.match(r"/v2/radar/\w+/512/7/", a)]                       # noqa: E731
        self.assertEqual(len(fine(sky.asked)), 18, sky.asked)
        time.sleep(1)                           # (it is written down)
        n = len(sky.asked)
        pg.reload()
        self.until(pg, "typeof tropoRain !== 'undefined' && !!S && tabWeather.online()")
        self.weather(pg, "tide")
        t = time.monotonic()
        self.weather(pg, "rad")
        self.until(pg, "tropoRain.state().pics === 3 && tropoRain.state().moves === 2 && tropoRain.state().done", 10)
        again = time.monotonic() - t
        print("The rain, each answer %.2f s late: the first picture after %.1f s, all after %.1f; the next time all after %.2f" % (sky.late, first, done, again))
        # (nothing is asked for before it is there, which the line below says; how long a busy computer takes to lay it out is its own business)
        self.assertLess(again, max(1.2, done / 2))
        self.assertLess(first, max(6, 0.9 * done))
        self.until(pg, "!tropoRain.state().old", 20)
        self.assertEqual(fine(sky.asked[n:]), [])
        # Kept up to date without being looked at
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=True)
        n = len(sky.asked)
        pg, bad = self.page(h, "/", None, (601, 893))
        self.until(pg, "typeof tropoRain !== 'undefined' && !!S && tabWeather.free()", 20)
        self.assertEqual(pg.evaluate("[cur, tropoRain.state().pics]"), ["s-sum", 0])
        self.until(pg, "tropoRain.state().pics === 3 && tropoRain.state().done", 60)
        self.assertEqual((pg.evaluate("cur"), len(fine(sky.asked[n:])), sky.used), ("s-sum", 18, 0))
        self.weather(pg, "tide")
        t = time.monotonic()
        self.weather(pg, "rad")
        self.until(pg, "(c => !!c && c.width > 100)(document.querySelector('#wx-rad canvas.rn-rain')) && tropoRain.state().pics === 3", 5)
        # (a computer without a graphics chip draws the first pictures of it at a few a second: that, not the network, is the time it takes here)
        self.assertLess(time.monotonic() - t, max(4, done))
        self.assertEqual([b for b in bad if "400" not in b], [])

    def test_the_rain_radar_when_it_is_hard(self):
        """Tiles that a page from elsewhere may not look into come through the tablet; times without New Zealand aren't dry ones; no rain at all
        is said; and a browser part without what it takes shows RainViewer's own pictures"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        sky.foreign, sky.gone, sky.every, sky.new, sky.free = False, (0, 3, 4), 1200, 600, 30
        h, pg, bad, heavy = self.rain(sky)
        now, late = time.time() // 600 * 600, (time.time() % 600) / 60
        self.assertEqual([round((p["t"] - now) / 60) for p in pg.evaluate("tropoRain.state().list")][-3:], [-50, -20, -10], pg.evaluate("tropoRain.state()"))
        pg.evaluate("tropoRain.to(Date.now() / 1000 - 1200)")
        self.assertTrue(heavy(*self.shower(-20 + late)))
        # Rainbow Weather's calls run out in the middle of it: that is said, and what lies ahead is worked out here, as without
        pg.locator("#rn-in").fill(sky.key)
        pg.locator("#rn-form button").tap()
        self.until(pg, "/^This month's free calls are used up/.test(document.getElementById('rn-say').textContent) && tropoRain.state().done && tropoRain.state().list.every(p => p.real)", 40)
        s = pg.evaluate("tropoRain.state()")
        self.assertTrue(all(p["real"] for p in s["list"]) and s["span"]["b"] >= now + 3600, s)
        n = len([a for a in sky.asked if a.startswith("/bow/")])
        pg.locator("#wx-rad [data-v=z]").tap()
        self.until(pg, "tropoRain.state().done && tropoRain.state().pics > 3", 90)
        self.assertEqual(len([a for a in sky.asked if a.startswith("/bow/")]), n)                # (and it isn't asked again for a while)
        h.close()
        sky.foreign, sky.gone = True, ()
        with mock.patch.object(pretend_weather, "showers", lambda *a: []):
            h, pg, bad, heavy = self.rain(sky)
            self.until(pg, "/^No rain on the radar at /.test(document.querySelector('#wx-rad .sky-say').textContent)", 10)
            self.assertEqual(bad, [])
        h.close()
        h, pg, bad, heavy = self.rain(sky, before=lambda p: p.add_init_script("const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...a) { return k === 'webgl2' ? null : g.call(this, k, ...a); };"))
        self.assertTrue(pg.evaluate("tropoRain.state().plain"))
        self.until(pg, "document.querySelector('#wx-rad input').max === '12' && document.querySelector('#wx-rad .sky-say').hidden", 40)
        pg.locator("#wx-rad .sky-play").tap()
        self.assertIn("newest", pg.locator("#wx-rad .sky-bar b").inner_text())
        self.assertTrue(any(a.endswith("/2/1_1.png") for a in sky.asked))
        self.assertEqual(bad, [])

    BOXES = {"n": (174.4, -38.65, 178.8, -35.95), "i": (171.9, -41.85, 179.1, -34.25), "z": (160.2, -47.9, 179.9, -30.5)}

    @staticmethod
    def on(box, lat, lon, merc=True):
        """Where that is on one of the weather's maps: across and down, 0 to 1"""
        y = (lambda d: math.asinh(math.tan(math.radians(d)))) if merc else (lambda d: d)
        return (lon - box[0]) / (box[2] - box[0]), (y(box[3]) - y(lat)) / (y(box[3]) - y(box[1]))

    @staticmethod
    def at(box, x, y):
        """... and the other way: (latitude, longitude)"""
        a, b = (math.asinh(math.tan(math.radians(d))) for d in (box[3], box[1]))
        return math.degrees(math.atan(math.sinh(a + (b - a) * y))), box[0] + (box[2] - box[0]) * x

    def test_the_wind_map(self):
        """The colour is the one that the legend has for the wind there, and the arrows point where it blows to: now, at any hour of the slider's,
        and while it is played; it is read off where you are, and where the map is tapped; gusts; and each of the three maps"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        you = (-37.45, 176.9)
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False, gps={"has": True, "seen": 9, "used": 8, "fix": {"lat": you[0], "lon": you[1]}})
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoWind !== 'undefined' && !!gfix")
        pg.locator("#tab-wx").tap()
        pg.locator("#wx-seg [data-p=wind]").tap()
        self.until(pg, "!!tropoWind.state().span", 20)
        t0 = pg.evaluate("fetch('/tab/map/wind-n.json').then(r => r.json()).then(j => j.at)")
        self.assertLess(abs(t0 - time.time()), 30)
        steps = [(v, tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))) for v, c in pg.evaluate("tropoField.STEPS.map(([v, c]) => [120 * v, c])")]
        ramp = [(v / 2, tuple(a[i] + (b[i] - a[i]) * (v / 2 - p) / (q - p) for i in range(3))) for (p, a), (q, b) in zip(steps, steps[1:]) for v in range(math.ceil(2 * p), math.ceil(2 * q))]
        blows = lambda t, la, lo: pretend_weather.wind((t - t0) / 3600, la, lo)                                               # noqa: E731

        def shot():
            pg.evaluate("void scrollTo(0, 0)")                  # (out from under the page's head)
            return Image.open(io.BytesIO(pg.locator("#wx-wind .sky-map").screenshot())).convert("RGB")

        def strong(im, x, y):
            """How strong the wind is by the colour there: of the dots round about that are of the legend's colours, the middle one"""
            got = []
            for dx in range(-16, 17, 2):
                for dy in range(-16, 17, 2):
                    c = im.getpixel((min(im.width - 1, max(0, int(x * im.width) + dx)), min(im.height - 1, max(0, int(y * im.height) + dy))))
                    far, v = min((sum(abs(a - b) for a, b in zip(c, r)), v) for v, r in ramp)
                    if far < 12:
                        got.append(v)
            self.assertGreater(len(got), 60)
            return sorted(got)[len(got) // 2]

        def arrow(im, x, y):
            """Which way the arrow there points, in degrees; None when it isn't all on the map, or under your own name"""
            a = np.asarray(im).astype(int)
            # (of the picture's own dots: the shot of it may be a dot wider, where it begins between two of the glass)
            n, (w, h) = 20, pg.evaluate("[tabWeather.MAPS.wind.W, tabWeather.MAPS.wind.H]")
            cx, cy = int(x * w), int(y * h)
            if not (n < cx < im.width - n and n < cy < im.height - n):
                return None
            ys, xs = np.nonzero(a[cy - n:cy + n, cx - n:cx + n].min(axis=2) > 225)
            if not 30 < len(xs) < 330 or np.hypot(xs - n, ys - n).max() > 19.5 or np.hypot(xs.mean() - n, ys.mean() - n) > 5:
                return None
            xs, ys = xs - xs.mean(), ys - ys.mean()
            w, v = np.linalg.eigh(np.cov(xs, ys))
            along = xs * v[0, 1] + ys * v[1, 1]                 # (the head is the heavy end)
            sign = -1 if (along.max() + along.min()) / 2 > 0 else 1
            return math.degrees(math.atan2(sign * v[0, 1], -sign * v[1, 1])) % 360

        def holds(view, t, gust=False):
            """The colours and the arrows of the picture that is there are the pretend wind's at that time"""
            im, box, seen = shot(), self.BOXES[view], 0
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "wind-%s-%d%s.png" % (view, round((t - t0) / 3600), "-gusts" if gust else "")), full_page=True)
            for x, y in ((0.08, 0.12), (0.5, 0.08), (0.93, 0.2), (0.6, 0.45), (0.95, 0.9), (0.1, 0.9)):
                s, _, g = blows(t, *self.at(box, x, y))
                self.assertAlmostEqual(strong(im, x, y), min(119, g if gust else s), delta=5, msg=(view, round((t - t0) / 3600), x, y))
            clear = "for (const k of ['over', 'me', 'say']) tabWeather.MAPS.wind[k].style.visibility = '%s'"
            pg.evaluate(clear % "hidden")                       # (the coast is as white as they are)
            im = shot()
            pg.evaluate(clear % "")
            for x, y in pg.evaluate("tropoWind.state().arrows"):
                way, (s, d, _) = arrow(im, x, y), blows(t, *self.at(box, x, y))
                if way is not None and s > 5:
                    seen += 1
                    self.assertLess(abs((way - d - 180 + 180) % 360 - 180), 16, (view, round((t - t0) / 3600), x, y, way, d))
            self.assertGreater(seen, 0.7 * pg.evaluate("tropoWind.state().arrows.length"))
        said = lambda: pg.locator("#wx-wind .wn-at p").inner_text().replace("\u00a0", " ").split("\n")                         # noqa: E731
        clock = lambda: pg.locator("#wx-wind .rn-when").inner_text().strip().split("\n")                                       # noqa: E731
        points = ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west")

        def reads(t, where, name):
            """What is read off that place at that time"""
            s, d, g = blows(t, *where)
            a, b, c = said()
            self.assertRegex(a, "^" + name + "$")
            m = re.fullmatch(r"([\d.]+) knots from the ([a-z-]+)", b), re.fullmatch(r"(\d+) km/h, gusts (\d+) knots \((\d+) km/h\)", c)
            self.assertTrue(all(m), (b, c))
            self.assertLess(abs((points.index(m[0][2]) * 45 - d + 180) % 360 - 180), 25)
            for got, want in ((m[0][1], s / 1.852), (m[1][1], s), (m[1][2], g / 1.852), (m[1][3], g)):
                self.assertAlmostEqual(float(got), want, delta=2.5)
        self.assertEqual((pg.evaluate("tropoWind.state().at"), clock()[0]), (None, "Now"))
        holds("n", time.time())
        reads(time.time(), you, "Where you are")
        # Any hour: it goes to the full one when the slider is let go; and back to now
        slide, hour = pg.locator("#wx-wind input[type=range]"), lambda n: int(t0 // 3600 + n) * 3600
        for n in (14, 26, 119):
            slide.evaluate("(e, t) => { e.value = t; e.dispatchEvent(new Event('input')); }", hour(n) + 1100)
            self.assertEqual(pg.evaluate("tropoWind.state().at"), hour(n) + 1100)
            slide.evaluate("e => e.dispatchEvent(new Event('change'))")
            self.assertEqual(pg.evaluate("tropoWind.state().at"), hour(n))
            nz = pg.evaluate("t => [new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', hour: 'numeric', hour12: true }).format(t * 1000), new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', weekday: 'short' }).format(t * 1000)]", hour(n))
            self.assertEqual(clock()[0], nz[0])
            self.assertTrue(clock()[1].startswith(nz[1]) or clock()[1] in ("Today", "Tomorrow"), clock())
            holds("n", hour(n))
            reads(hour(n), you, "Where you are")
        for late in (0, 300, 2700, 3900):                       # (let go at its left end, that is now at any minute of the hour)
            if late:
                pg.evaluate("s => { const d = Date.now; Date.now = () => d() + 1000 * s; tropoWind.paint(); Date.now = d; }", late)
            slide.evaluate("(e, s) => { const d = Date.now; Date.now = () => d() + 1000 * s; e.value = 0; for (const n of ['input', 'change']) e.dispatchEvent(new Event(n)); window.got = [tropoWind.state().at, document.querySelector('#wx-wind .rn-when b').textContent]; Date.now = d; }", late)
            self.assertEqual(pg.evaluate("got"), [None, "Now"], late)
        pg.evaluate("tropoWind.paint()")
        # Played, four hours a second, and stopped at a full hour
        play = pg.locator("#wx-wind .sky-play")
        play.tap()
        time.sleep(1.5)
        a = pg.evaluate("tropoWind.state()")
        self.assertTrue(a["playing"] and time.time() + 2 * 3600 < a["at"] < time.time() + 9 * 3600, a)
        play.tap()
        a = pg.evaluate("tropoWind.state()")
        self.assertEqual((a["playing"], a["at"] % 3600), (False, 0))
        # A finger on the map: the wind there, by the nearest town's name, with a ring; the cross takes it off, and so does one on yourself
        pg.evaluate("t => tropoWind.to(t)", hour(8))
        there = (-36.25, 177.6)
        at_ = lambda: pg.locator("#wx-wind .sky-map").bounding_box()          # (as it is now: the page moves under a finger)       # noqa: E731
        tap = lambda la, lo: (lambda b, x, y: pg.touchscreen.tap(b["x"] + x * b["width"], b["y"] + y * b["height"]))(at_(), *self.on(self.BOXES["n"], la, lo))        # noqa: E731
        tap(*there)
        self.until(pg, "!document.querySelector('#wx-wind .wn-pin').hidden", 5)
        reads(hour(8), there, "14[4-6] km north of Whakaari / White Island")
        tap(-37.78, 175.30)
        self.assertEqual(said()[0], "Near Hamilton")
        pg.locator("#wx-wind .wn-at > button").tap()
        self.assertTrue(pg.evaluate("document.querySelector('#wx-wind .wn-pin').hidden && document.querySelector('#wx-wind .wn-at > button').hidden"))
        reads(hour(8), you, "Where you are")
        tap(*there)
        tap(*you)
        self.assertEqual((said()[0], pg.evaluate("tropoWind.state().picked")), ("Where you are", {"you": True}))
        # The place that is picked for the whole tab is what it reads off then
        pg.locator("#wx-wind .wn-at > button").tap()
        pg.evaluate("tabWeather.Place.pick('Whitianga'); tropoWind.paint()")
        self.assertEqual(said()[0], "Whitianga")
        pg.evaluate("tabWeather.Place.pick(null); tropoWind.paint()")
        # Gusts, which are kept to on the other maps
        pg.locator("#wx-wind [data-w=gust]").tap()
        holds("n", hour(8), gust=True)
        reads(hour(8), you, "Where you are")
        self.assertEqual(sky.places, 308 + 2)                   # (the two are the place's of Today, which the tab opens with)
        pg.locator("#wx-wind [data-v=i]").tap()
        self.until(pg, "tropoWind.state().maps.includes('wind-i')", 20)
        holds("i", hour(8), gust=True)
        pg.locator("#wx-wind [data-w=wind]").tap()
        holds("i", hour(8))
        pg.locator("#wx-wind [data-v=z]").tap()
        self.until(pg, "tropoWind.state().maps.includes('wind-z')", 20)
        holds("z", hour(8))
        reads(hour(8), you, "Where you are")                    # (of the finest forecast there is of that place: the near map's)
        self.assertEqual(sky.places, 308 + 374 + 360 + 2)
        self.assertIn("Weather data by Open-Meteo.com (CC BY 4.0)", pg.locator("#wx-wind > .note").last.inner_text())
        self.assertIn("It is from the European weather centre's worldwide model", pg.locator("#wx-wind .fold").text_content())
        self.assertEqual(bad, [])
        # Away from the internet: what is here stands, and says how old it is; and once it has run out, that
        h.close()
        folder = os.path.join(self.tmp.name, "data", "weather")

        def older(s):
            for path in [os.path.join(folder, "fields.json")] + [os.path.join(folder, "maps", "wind-%s.json" % k) for k in "niz"]:
                with open(path) as f:
                    j = json.load(f)
                j.update({k: v - s for k, v in j.items() if k in ("at", "from") or k.startswith("wind-")})
                with open(path, "w") as f:
                    json.dump(j, f)
        for late, words in ((3 * 3600, "You are offline. This forecast is from 3 h ago."),
                            (6 * 86400, "You are offline. The saved forecast is out of date.")):
            older(late)
            with mock.patch.dict(os.environ, sky.env):
                h = self.tablet(online=False, gps={"has": False})
            pg, bad = self.page(h, "/")
            self.until(pg, "typeof tropoWind !== 'undefined' && !!S")
            pg.evaluate("localStorage.setItem('wx.part', 'wind')")
            pg.reload()
            self.until(pg, "typeof tropoWind !== 'undefined' && !!S && S.pi")
            pg.locator("#tab-wx").tap()
            self.until(pg, "document.querySelector('#wx-wind .sky-say').textContent === %s" % json.dumps(words), 25)
            if late < 86400:
                t0 -= late
                holds("n", time.time())
                self.assertEqual("".join(said()), "Tap the map to see it there")
            self.assertEqual(bad, [])
            h.close()
        # Nothing yet, and nothing to be had
        shutil.rmtree(folder)
        sky.enough = "Daily"
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoWind !== 'undefined' && !!S")
        pg.locator("#tab-wx").tap()
        pg.locator("#wx-seg [data-p=wind]").tap()
        self.until(pg, "document.querySelector('#wx-wind .sky-say').textContent === 'Open-Meteo has given as much as it does in a day. Trying again soon.'", 20)
        self.assertTrue(pg.evaluate("document.querySelector('#wx-wind .sky-play').disabled"))
        self.assertEqual(bad, [])

    def sea_and_sky(self, sky, size=(601, 893), gps=None, **more):
        """The Weather tab over that sky: (the tablet, the page, what it complained of, a function that keeps a picture)"""
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False, gps={"has": True, "seen": 9, "used": 8, "fix": {"lat": gps[0], "lon": gps[1]}} if gps else {"has": False}, **more)
        pg, bad = self.page(h, "/", size=size)
        self.until(pg, "typeof tropoToday !== 'undefined' && !!S" + (" && !!gfix" if gps else ""))

        def keep(name):
            if os.environ.get("KEEP"):
                pg.evaluate("void scrollTo(0, 0)")
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "%s.png" % name), full_page=True)
        return h, pg, bad, keep

    def test_the_sea_map(self):
        """Swell, chop, the current, the water's temperature and the algae: the colour is the legend's for what is there, and nothing of it lies over the
        land; the arrows point where the waves roll, and where the current flows to; and all of it is said of the place"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-37.75, 175.24))
        self.weather(pg, "sea")
        self.until(pg, "!!tropoSea.state().span && tropoSea.state().maps.includes('algae-n')", 30)
        t0 = pg.evaluate("fetch('/tab/map/sea-n.json').then(r => r.json()).then(j => j.at)")
        said = lambda: pg.locator("#wx-sea .wn-at p").inner_text().replace("\u00a0", " ").split("\n")                          # noqa: E731
        # In Hamilton there is no sea: it is read off at the tides' place that is nearest, until another is picked
        self.assertEqual(said()[0], "Off Raglan")
        pg.evaluate("tabWeather.Place.pick('Whitianga'); tropoSea.paint()")
        self.assertEqual(said()[0], "Off Whitianga")
        box, there = self.BOXES["n"], (-37.0, 177.6)

        def seen(la, lo):
            pg.evaluate("void scrollTo(0, 0)")
            im = Image.open(io.BytesIO(pg.locator("#wx-sea .sky-map").screenshot())).convert("RGB")
            x, y = self.on(box, la, lo)
            return im.getpixel((int(x * im.width), int(y * im.height)))
        colour = lambda steps, v: pg.evaluate("([s, v]) => tropoField.colourAt(tropoField[s], v).match(/\\d+/g).map(Number)", [steps, max(0, min(1, v))])      # noqa: E731
        hour = pg.evaluate("(Math.floor(Date.now() / 3600000) + 13) * 3600")
        for w, name, steps, far, words in (
                ("swell", "swell_wave_height", "STEPS", lambda v: v / 6, r"^Swell [\d.]+ m from the north-east, every 1\d s$"), ("chop", "wind_wave_height", "STEPS", lambda v: v / 3, r"^Chop [\d.]+ m from the [a-z-]+, every \d s$"),
                ("current", "ocean_current_velocity", "STEPS", lambda v: v / 5.556, r"^Current [\d.]+ knots? to the (north-west|south-east)$"), ("warm", "sea_surface_temperature", "WARM", lambda v: (v - 8) / 18, r"^Water [\d.]+ °C$")):
            pg.locator("#wx-sea [data-w=%s]" % w).tap()
            pg.evaluate("t => tropoSea.to(t)", hour)
            pg.evaluate("for (const k of ['mid', 'me']) tabWeather.MAPS.sea[k].style.visibility = 'hidden'")          # (without its arrows)
            want = pretend_weather.sea((hour - t0) / 3600, *there)
            got, right = seen(*there), colour(steps, far(want[name]))
            self.assertLess(max(abs(a - b) for a, b in zip(got, right)), 26, (w, want[name], got, right))
            self.assertEqual(seen(-38.3, 175.9), (0x2b, 0x34, 0x3c), w)                       # land
            pg.evaluate("for (const k of ['mid', 'me']) tabWeather.MAPS.sea[k].style.visibility = ''")
            self.assertRegex(said()[1], words)
            keep("sea-" + w)
        # Which way they point: the swell from where it comes, the current to where it goes
        for w, name, turn in (("swell", "swell_wave_direction", 180), ("current", "ocean_current_direction", 0)):
            got = pg.evaluate("([w, t]) => { tropoSea.choose(w, t); tropoSea.paint(); return document.querySelector('#wx-sea .wn-at svg path').getAttribute('transform'); }", [w, hour])
            want = pretend_weather.sea((hour - t0) / 3600, -36.833, 175.7)[name] + turn
            self.assertLess(abs((float(got[7:-1]) - want + 180) % 360 - 180), 8, (w, got, want))
        # The algae: one picture, of a day; how clear the water is follows from it; and MPI's warnings are to be had there, and only there
        pg.locator("#wx-sea [data-w=algae]").tap()
        got, right = seen(-36.7, 176.4), colour("GREEN", (math.log10(pretend_weather.green(-36.7, 176.4)) - math.log10(0.05)) / math.log10(20 / 0.05))
        self.assertLess(max(abs(a - b) for a, b in zip(got, right)), 30, (got, right))
        day = pg.evaluate("t => new Intl.DateTimeFormat('en-NZ', { timeZone: 'Pacific/Auckland', day: 'numeric' }).format(t * 1000)", time.time() // 86400 * 86400 - 2 * 86400 + 5400)
        self.assertTrue(re.search(r"\b%s\b|^Yesterday" % day, pg.locator("#wx-sea .rn-when").inner_text()), pg.locator("#wx-sea .rn-when").inner_text())
        self.assertRegex(" | ".join(said()), r"^Off Whitianga \| Algae: .+ \| Clear to about \d+ m\. Water [\d.]+ °C$")
        self.assertTrue(pg.locator("text=MPI's shellfish warnings").is_visible() and not pg.locator("#wx-sea .sky-play").is_visible())
        keep("sea-algae")
        # A finger on the sea, and on the land
        b = pg.locator("#wx-sea .sky-map").bounding_box()
        tap = lambda la, lo: (lambda b, x, y: pg.touchscreen.tap(b["x"] + x * b["width"], b["y"] + y * b["height"]))(pg.locator("#wx-sea .sky-map").bounding_box(), *self.on(box, la, lo))        # noqa: E731
        pg.locator("#wx-sea [data-w=swell]").tap()
        self.assertFalse(pg.locator("text=MPI's shellfish warnings").is_visible())
        pg.evaluate("void scrollTo(0, 0)")
        tap(-36.4, 177.2)
        self.assertRegex(" | ".join(said()), r"^\d+ km [a-z-]+ of .+ \| Swell .+ \| Chop .+\. Current .+$")
        tap(-38.3, 175.9)
        self.assertEqual(said()[1], "That is land")
        for v in "iz":
            pg.locator("#wx-sea [data-v=%s]" % v).tap()
            self.until(pg, "tropoSea.state().maps.includes('sea-%s') && !!tropoSea.state().span" % v, 40)
            keep("sea-" + v)
        self.assertEqual(bad, [])
        # Where the sea isn't to be had, that is said, and the algae are there all the same
        h.close()
        shutil.rmtree(os.path.join(self.tmp.name, "data", "weather"))
        sky.down = {"sea"}
        h, pg, bad, keep = self.sea_and_sky(sky)
        self.weather(pg, "sea")
        self.until(pg, "document.querySelector('#wx-sea .sky-say').textContent.startsWith(\"Open-Meteo isn't working right now (HTTP 503)\")", 20)
        pg.locator("#wx-sea [data-w=algae]").tap()
        self.until(pg, "!!tropoSea.state().span && document.querySelector('#wx-sea .sky-say').hidden", 20)
        self.assertEqual(bad, [])

    def test_today(self):
        """All of it at a glance, for where you are and for a place that is picked; each a way to the part that has more; the week by three hours; the
        pressure; and away from the internet"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-37.75, 175.24))
        pg.locator("#tab-wx").tap()
        self.assertEqual(pg.evaluate("tropoWx.part()"), "today")
        self.until(pg, "tropoToday.state().D.air && tropoToday.state().D.sea && tropoToday.state().green && !tropoToday.state().busy", 30)
        tile = lambda k: pg.locator(".ty-top .ty[data-t=%s]" % k).inner_text().replace("\u00a0", " ").split("\n")                        # noqa: E731
        near = lambda a, b, off: self.assertAlmostEqual(float(re.search(r"[\d.]+", a)[0]), b, delta=off, msg=a)              # noqa: E731
        self.assertEqual((pg.locator("#ty-name").inner_text(), pg.locator("#ty-where").inner_text()), ("Where you are", "Tides and sea from Raglan, 32 km away."))

        def right(air, sea_):
            """What stands there is what is pretended for those two places"""
            a, s = pretend_weather.air(0, *air), pretend_weather.sea(0, *sea_)
            near(tile("wind")[1], a["wind_speed_10m"] / 1.852, 1.5)
            near(tile("swell")[1], s["swell_wave_height"], 0.12)
            self.assertRegex(tile("swell")[2], r"^every 1\d s, from the north-east$")
            near(tile("swell")[3], s["wind_wave_height"], 0.12)
            near(tile("current")[1], s["ocean_current_velocity"] / 1.852, 0.3)
            near(tile("water")[1], s["sea_surface_temperature"], 0.3)
            near(tile("press")[1], a["pressure_msl"], 1.1)
            near(tile("rain")[2], a["cloud_cover"], 6)
        right((-37.75, 175.24), (-37.8, 174.87))
        self.assertRegex(tile("tide")[1] + " " + tile("tide")[2], r"^(Rising High|Falling Low) \d+:\d\d [ap]m, \d\.\d m$")
        self.assertRegex(pg.locator(".ty-top .ty[data-t=sun] svg[role=img]").get_attribute("aria-label"), r"^The sun (today|tomorrow): dawn \d:\d\d am, sunrise \d:\d\d am, sunset \d:\d\d pm, dusk \d+:\d\d pm$")
        self.assertRegex(tile("moon")[2], r"^\d+ % lit$")
        self.assertRegex(tile("water")[2], r"^Clear to about \d+ m$")
        self.assertEqual([t[0] for t in map(tile, ("wind", "swell", "current", "tide", "water", "rain", "press", "sun", "moon"))], ["Wind", "Swell", "Current", "Tide", "Water", "Rain and cloud", "Air pressure", "Sun", "Moon"])
        keep("today")
        # Another place, for all of it: its own air then too
        pg.locator("#ty-other").tap()
        pg.locator("#wx-today .td-places input").fill("whitianga")
        pg.locator("#wx-today .td-places .list button").first.tap()
        self.until(pg, "tropoToday.state().at.mine && tropoToday.state().D.air && tropoToday.state().D.sea && !tropoToday.state().busy", 20)
        self.assertEqual((pg.locator("#ty-name").inner_text(), pg.locator("#ty-where").is_visible()), ("Whitianga", False))
        right((-36.833, 175.7), (-36.833, 175.7))
        # The week: a row for each, as many numbers in each as there are hours over them; the wind's in knots, the rain's of three hours
        rows = pg.evaluate("[...document.querySelectorAll('.ty-rows > .ty-line')].map(r => [r.className.replace('ty-line ty-', ''), [...r.children].map(c => c.textContent)])")
        names = [r[0] for r in rows]
        self.assertEqual(names, ["d", "h", "wind", "gust", "swell", "every", "chop", "current", "rain", "cloud", "press", "temp", "warm", "tide"])
        rows = dict(rows)
        n = len(rows["h"])
        self.assertTrue(54 <= n <= 57 and all(len(rows[k]) == n for k in names if k not in ("d", "tide")), n)
        t = pg.evaluate("(() => { let t = Math.floor(Date.now() / 3600000) * 3600; const h = t => Number(new Intl.DateTimeFormat('en-GB', { timeZone: 'Pacific/Auckland', hour: '2-digit', hourCycle: 'h23' }).format(t * 1000)); while (h(t) % 3) t -= 3600; return t; })()")
        for i in (3, 20, 50):
            when = (t + i * 10800 - time.time()) / 3600
            a, s = pretend_weather.air(when, -36.833, 175.7), pretend_weather.sea(when, -36.833, 175.7)
            for k, want, off in (("wind", a["wind_speed_10m"] / 1.852, 1), ("gust", a["wind_gusts_10m"] / 1.852, 1.1), ("swell", s["swell_wave_height"], 0.1), ("every", s["swell_wave_period"], 0.7), ("chop", s["wind_wave_height"], 0.1),
                                 ("current", s["ocean_current_velocity"] / 1.852, 0.15), ("press", a["pressure_msl"], 1), ("temp", a["temperature_2m"], 1)):
                self.assertAlmostEqual(float(rows[k][i]), want, delta=off, msg=(k, i))
            wet = sum(pretend_weather.air(when + q, -36.833, 175.7)["precipitation"] for q in (1, 2, 3))
            self.assertAlmostEqual(float(rows["rain"][i] or 0), wet, delta=0.4)
        self.assertEqual(pg.evaluate("document.querySelectorAll('.ty-tide text').length") > 24, True)
        # The pressure
        a, b = (pretend_weather.air(k, -36.833, 175.7)["pressure_msl"] for k in (-3, 0))
        m = re.match(r"^(\d+) hPa\. (Rising|Falling)( slowly| quickly)?: ([\d.]+) in the last 3 hours\. (\d+) by this time tomorrow\.$", pg.locator("#ty-trend").inner_text())
        self.assertTrue(m, pg.locator("#ty-trend").inner_text())
        self.assertEqual(m[2], "Rising" if b > a else "Falling")
        self.assertAlmostEqual(float(m[4]), abs(b - a), delta=0.25)
        self.assertIn("The Kestrel reads 1013 hPa", pg.locator("#ty-press .note").inner_text())
        keep("today-whitianga")
        # Each is a way to where there is more of it
        for k, part in (("wind", "wind"), ("swell", "sea"), ("current", "sea"), ("tide", "tide"), ("water", "sea"), ("rain", "rad"), ("moon", "tide")):
            pg.locator(".ty-top .ty[data-t=%s]" % k).tap()
            self.assertEqual(pg.evaluate("tropoWx.part()"), part, k)
            if part == "sea":
                self.assertEqual(pg.evaluate("tropoSea.state().layer"), {"swell": "swell", "current": "current", "water": "algae"}[k])
            pg.locator("#wx-seg [data-p=today]").tap()
        self.assertEqual(bad, [])
        # Away from the internet it is the last one, and says from when; the tides, the sun and the moon need none
        h.close()
        folder = os.path.join(self.tmp.name, "data", "weather", "places")
        for f in os.listdir(folder):
            with open(os.path.join(folder, f)) as g:
                j = json.load(g)
            j["at"] -= 3 * 3600
            with open(os.path.join(folder, f), "w") as g:
                json.dump(j, g)
        for there, words in ((True, "You are offline. The forecast is from 3 h ago."), (False, "You are offline. The forecast needs the internet.")):
            if not there:
                shutil.rmtree(folder)
            with mock.patch.dict(os.environ, sky.env):
                h = self.tablet(online=False, gps={"has": False})
            pg, bad = self.page(h, "/")
            self.until(pg, "typeof tropoToday !== 'undefined' && !!S && S.pi")
            pg.evaluate("tabWeather.Place.pick('Whitianga')")
            pg.locator("#tab-wx").tap()
            self.until(pg, "document.getElementById('ty-bad').textContent === %s" % json.dumps(words), 25)
            self.assertRegex(tile("tide")[1], r"^(Rising|Falling)$")
            self.assertEqual(tile("wind")[1] == "–", not there)
            self.assertEqual("".join(tile("wind")[2:]) == "", not there)                        # (why there is none stands once, at the top)
            self.assertEqual(pg.evaluate("document.querySelector('.ty-days').hidden"), not there)
            self.assertEqual(bad, [])
            h.close()

    def test_fishing(self):
        """The almanac: a day's times by the light, the moon and the tide, each with the wind and the swell that are forecast for it; a month to pick a day from; what is
        caught there then, what of it one may keep and how heavy it is; where nobody may fish. And without a forecast all but the wind and the swell"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-36.80, 175.80))
        self.weather(pg, "fish")
        self.until(pg, "!!tropoFish.state().F.air && !!tropoFish.state().F.sea && document.querySelectorAll('.fs-days button[data-r]').length > 27", 30)
        keep("fishing")
        text = lambda k: pg.locator("#fs-" + k).inner_text().replace("\u00a0", " ")                                            # noqa: E731
        self.assertEqual((text("name"), text("where")), ("Where you are", "Tides for Whitianga, 10 km away."))
        self.assertTrue(text("date").startswith("Today, "), text("date"))
        self.assertEqual(pg.evaluate("(e => e.scrollWidth - e.clientWidth)(document.documentElement)"), 0)
        # Tomorrow: as many times as there are, in their order; the wind and the swell are what is pretended for the middle of each
        pg.locator("#fs-on").tap()
        self.assertTrue(text("date").startswith("Tomorrow, "), text("date"))
        day = pg.evaluate("(d => ({ from: d.from, to: d.to, rate: d.rate, times: d.times.map(b => ({ from: b.from, to: b.to, grade: b.grade })) }))(tropoFish.state().day)")
        rows = pg.evaluate("[...document.querySelectorAll('#fs-times .fs-t')].map(e => ({ cls: e.className, text: e.innerText.replace(/\\u00a0/g, ' ').split('\\n'), rough: e.lastChild.classList.contains('warn'), wide: e.lastChild.offsetWidth / e.clientWidth }))")
        self.assertEqual(len(rows), len(day["times"]))
        self.assertGreater(len(rows), 0)
        for b, r in zip(day["times"], rows):
            self.assertIn("g%d" % b["grade"], r["cls"].split())
            self.assertRegex(r["text"][0], r"^\d+:\d\d( [ap]m)? to \d+:\d\d [ap]m$")
            when = ((b["from"] + b["to"]) / 2 - time.time()) / 3600
            wind, swell = pretend_weather.air(when, -36.80, 175.80)["wind_speed_10m"] / 1.852, pretend_weather.sea(when, -36.80, 175.80)["swell_wave_height"]
            m = re.match(r"^(?:Calm|Wind ([\d.]+) knots? from the [a-z-]+(?:, gusts (\d+) knots)?), swell ([\d.]+) m$", r["text"][-1])
            self.assertTrue(m, r)
            self.assertAlmostEqual(float(m[1] or 0), wind, delta=1.6)
            self.assertAlmostEqual(float(m[3]), swell, delta=0.15)
            self.assertGreater(r["wide"], 0.8)                                                      # (all of the row, not a third of it)
            if abs(wind - 20) > 2 and abs(swell - 2) > 0.2 and not m[2]:
                self.assertEqual(r["rough"], wind > 20 or swell > 2, r)
        # Another place for it, on Weather's map: and when that is shut the fishing is there again, for that place
        pg.locator("#fs-other").tap()
        pg.locator("#wx-fish .td-places .hd button").tap()
        self.assertEqual(pg.evaluate("[cur, tropoWx.part(), document.querySelector('.ty-map').hidden, document.getElementById('ty-shut').textContent]"), ["s-wx", "today", False, "Done"])
        pg.evaluate("tabWeather.Place.pick('Tauranga')")
        pg.locator("#ty-shut").tap()
        self.assertEqual((pg.evaluate("[cur, tabWeather.live()]"), text("name")), (["s-fish", "fish"], "Tauranga"))
        pg.evaluate("tabWeather.Place.pick(null)")
        self.assertEqual(text("name"), "Where you are")
        self.weather(pg, "today")
        pg.locator("#ty-pick").tap()
        self.assertEqual(pg.locator("#ty-shut").inner_text(), "Close the map")
        pg.locator("#ty-shut").tap()
        self.assertEqual(pg.evaluate("cur"), "s-wx")
        self.weather(pg, "fish")
        # The month: a day of it is tapped; the one after it
        k = pg.evaluate("tabWeather.keyPlus(tropoFish.state().key.slice(0, 7) + '-28', 7).slice(0, 7)")
        pg.evaluate("void document.getElementById('fs-mn').click()")
        if pg.evaluate("tropoFish.state().month") < k:
            pg.evaluate("void document.getElementById('fs-mn').click()")
        self.until(pg, "document.querySelectorAll('.fs-days button').length === document.querySelectorAll('.fs-days button[data-r]').length && tropoFish.state().month === %s" % json.dumps(k), 20)
        pg.locator(".fs-days button").nth(14).tap()
        self.assertEqual(pg.evaluate("[tropoFish.state().key, document.querySelector('.fs-days .sel b').textContent, +document.querySelector('.fs-days .sel').dataset.r === tropoFish.state().day.rate]"), [k + "-15", "15", True])
        self.assertRegex(text("rate"), r"^(Slow|Fair|Good|Very good|Excellent) day$")
        self.assertRegex(text("moon"), r"^\s*[A-Z][a-z]+ [a-z]+\. .+\.\nMaramataka: .+, .+\.$")
        # What is about: there and in that month; another stretch has its own
        months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
        n = int(k[5:]) - 1
        self.assertEqual(pg.locator(".fs-what h2").inner_text(), "What's about in " + months[n])
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.fs-what .fs-m')].every(m => [...m.children].findIndex(c => c.classList.contains('on')) === %d)" % n), True)
        fish = lambda: pg.evaluate("[...document.querySelectorAll('.fs-what .fs-list')][0].innerText")                       # noqa: E731
        first = (fish(), pg.locator("#fs-area").evaluate("e => e.selectedOptions[0].textContent"))
        self.assertIn("Whitianga", first[1])
        self.assertTrue(pg.locator(".fs-shut li").count() >= 1 and pg.locator(".fs-lims a", has_text="Fishing rules (MPI)").is_visible() and pg.locator(".fs-shut a", has_text="Closed areas (MPI)").is_visible())
        # A fish of it: its photograph, its most common name, its limits, and at a tap a larger one with whose it is, and how heavy it is; it stays open as the page is drawn anew, and for another month
        plain = lambda e: [q for q in e.inner_text().replace("\u00a0", " ").split("\n") if q]                                # noqa: E731
        one = pg.locator(".fs-f", has=pg.locator("b", has_text=re.compile("^Snapper$")))
        self.assertEqual([plain(one)[0], plain(one)[-2:]], ["Snapper", ["30 cm or longer", "7 a day"]])
        one.scroll_into_view_if_needed()
        whole = "e => new Promise(done => { const is = () => done([e.naturalWidth, e.naturalHeight, Math.round(e.clientWidth / e.clientHeight * 100) / 100]); if (e.complete) is(); else { e.onload = is; e.onerror = () => done(null); } })"
        self.assertEqual(one.locator(".fs-pic").evaluate(whole), [720, 360, 2])
        one.locator("summary").tap()
        self.assertEqual((one.locator(".fs-photo img").evaluate(whole), one.locator(".fs-pic").is_visible(), one.locator("figcaption").inner_text()), ([720, 360, 2], False, "Photo: Brian Gratwicke, CC BY 2.0, cropped"))
        self.assertEqual(one.locator("figcaption a").evaluate_all("l => l.map(a => a.href)"), ["https://commons.wikimedia.org/wiki/File:Pagrus_auratus.jpg", "https://creativecommons.org/licenses/by/2.0/"])
        self.assertEqual(pg.evaluate("fetch('/fish/nothing.webp').then(r => r.status)"), 404)
        bad[:] = [b for b in bad if "404" not in b]
        said = " ".join(plain(one))
        self.assertIn("30 cm 600 g 40 cm 1.3 kg 50 cm 2.5 kg 60 cm 4.1 kg 70 cm 6.4 kg Usually about 1.2 kg. The biggest at Mercury Bay Game Fishing Club: 14.1 kg, in 2001.", said)
        self.assertEqual(plain(pg.locator(".fs-f", has=pg.locator("b", has_text=re.compile("^Kahawai$"))))[-1], "No limit of its own, counts in the 20 a day")
        # How many come in along the coast: what a hundred people had at each ramp, and for the fish that aren't counted at them what the clubs of each place weigh in a season; the stretch's own is lit
        self.assertIn("Brought home by every 100 people, at the ramps: Whitianga 117 Whangamatā 109 Bowentown 138 Tauranga 140 Whakatāne 257 Ōhope 186 ", said)
        self.assertEqual(one.locator(".fs-at .on small").all_inner_texts(), ["Whitianga"])
        king = pg.locator(".fs-f", has=pg.locator("b", has_text=re.compile("^Kingfish$")))
        king.evaluate("e => { e.open = true }")
        self.assertIn("Weighed or tagged in an average season, by the clubs at: Whitianga 41 Tairua 13 Whangamatā 11 Tauranga 46 Whakatāne 22 Waihau Bay 9 ", " ".join(plain(king)))
        king.evaluate("e => { e.open = false }")
        pg.evaluate("document.getElementById('fs-club').open = true")
        club = lambda: " ".join(plain(pg.locator("#fs-club")))                                                                     # noqa: E731
        self.assertTrue(all(t in club() for t in ("Mercury Bay Game Fishing Club, in Whitianga, weighed or tagged in an average season", "best of five between 2020 and 2026", "Striped marlin 106 31 to 180 ", "Swordfish 33 20 to 61 ")), club())
        pg.evaluate("tropoFish.pick(tropoFish.state().key.slice(0, 8) + '16')")
        self.assertTrue(pg.evaluate("[...document.querySelectorAll('.fs-f')].filter(e => e.open).length === 1"))
        pg.evaluate("tropoFish.pick(tabWeather.keyPlus(tropoFish.state().key, 31))")
        self.assertEqual((pg.locator(".fs-what h2").inner_text() == "What's about in " + months[n], pg.evaluate("[...document.querySelectorAll('.fs-f')].filter(e => e.open).map(e => e.querySelector('b').textContent)")), (False, ["Snapper"]))
        # All the limits, whole on the screen; on the stretch that goes on past Cape Runaway, what is another there
        table = pg.evaluate("[...document.querySelectorAll('.fs-two tbody tr')].map(r => [...r.children].map(c => c.textContent.replace(/\\u00a0/g, ' ')))")
        self.assertEqual((len(table), table[8], table[7], table[12]), (17, ["Kingfish", "75 cm", "3"], ["Hāpuku and bass", "–", "2"], ["Snapper", "30 cm", "7"]))
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.fs-two table, .fs-two td')].filter(e => e.scrollWidth > e.clientWidth + 1).length"), 0)
        self.assertNotIn("Runaway", pg.locator("#fs-more").inner_text())
        pg.locator("#fs-area").select_option(index=pg.evaluate("document.getElementById('fs-area').options.length - 1"))
        self.assertNotEqual(fish(), first[0])
        self.assertIn("Past Cape Runaway: snapper 27 cm and 10 a day, blue cod 33 cm.", " ".join(plain(pg.locator("#fs-more"))))
        self.assertIn("past Cape Runaway 27 cm, 10 a day", " ".join(plain(one)))
        self.assertTrue(all(t in club() for t in ("the clubs at Waihau Bay and Te Kaha", "Southern bluefin tuna 113 56 to 231 ", "Tauranga's club wrote down as from here, in four seasons: 108 southern bluefin tuna, 24 striped marlin")), club())
        pg.locator("#fs-area").select_option("mayor")
        self.assertTrue(all(t in club() for t in ("Tauranga Sport Fishing Club writes down where each fish came from", "Yellowfin tuna 86 of 201 ", "Swordfish 16 of 24 ")) and "wrote down as from here" not in club(), club())
        pg.locator("#fs-area").select_option("eastcape")
        self.assertEqual(pg.evaluate("(e => e.scrollWidth - e.clientWidth)(document.documentElement)"), 0)
        self.assertEqual(bad, [])
        # Away from the internet, with no forecast here: the times, without the wind
        h.close()
        shutil.rmtree(os.path.join(self.tmp.name, "data", "weather"))
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=False, gps={"has": False})
        pg, bad = self.page(h, "/", size=(1080, 622))
        self.until(pg, "typeof tropoFish !== 'undefined' && !!S && S.pi")
        self.weather(pg, "fish")
        self.until(pg, "document.querySelectorAll('#fs-times .fs-t').length === (tropoFish.state().day || { times: [] }).times.length && !!document.querySelector('#fs-curve svg')", 20)
        self.assertEqual((pg.locator("#fs-where").inner_text(), pg.locator("#fs-times .fs-wx").count()), ("No GPS position yet, so this is for Whitianga.", 0))
        pg.evaluate("document.querySelectorAll('.fs-what details').forEach(e => { e.open = true; })")                                                          # (sideways, with all of it open)
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.fs-two table, .fs-two td, .fs-by, .fs-by > div, .fs-at, .fs-at > div, .fs-bars > div, .fs-f > summary > div')].filter(e => e.scrollWidth > e.clientWidth + 1).length"), 0)
        self.assertEqual(pg.evaluate("(e => e.scrollWidth - e.clientWidth)(document.documentElement)"), 0)
        self.assertEqual(bad, [])

    def test_the_front_page(self):
        """The Summary begins with what one wants to know before going out: the wind, the swell and the rain now, as is pretended there; the tide, the
        fishing and the sun. Each is a way to its page. It goes with the place that Weather is set to; and without internet it has what the tablet works out"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-37.75, 175.24))
        self.until(pg, "!!tropoFront.state().D.air && !!tropoFront.state().D.sea && tropoFront.state().at.you", 30)
        self.assertEqual(pg.evaluate("cur"), "s-sum")
        tile = lambda k: pg.locator("#fp .ty[data-t=%s]" % k).inner_text().replace("\u00a0", " ").split("\n")                    # noqa: E731
        near = lambda a, b, off: self.assertAlmostEqual(float(re.search(r"[\d.]+", a)[0]), b, delta=off, msg=a)              # noqa: E731

        def right(name, air, sea_):
            self.until(pg, "document.querySelector('#fp h2').textContent === %s && !!tropoFront.state().D.air && !!tropoFront.state().D.sea" % json.dumps(name), 20)
            time.sleep(0.3)
            a, s = pretend_weather.air(0, *air), pretend_weather.sea(0, *sea_)
            near(tile("wind")[1], a["wind_speed_10m"] / 1.852, 1.5)
            near(tile("swell")[1], s["swell_wave_height"], 0.12)
            near(tile("rain")[2], a["cloud_cover"], 6)
        right("Where you are", (-37.75, 175.24), (-37.8, 174.87))
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#fp .ty')].map(e => e.dataset.t)"), ["wind", "swell", "rain", "tide", "fish", "sun"])
        self.assertRegex(" ".join(tile("tide")), r"^Tide (Rising High|Falling Low) \d+:\d\d [ap]m, -?\d\.\d m (High|Low) \d+:\d\d [ap]m, -?\d\.\d m$")
        self.assertRegex(" ".join(tile("sun")), r"^Sun (Sets|Rises) \d+:\d\d [ap]m (dark by|first light) \d+:\d\d [ap]m (in (\d+ h )?\d+ min|tomorrow|dark by .*)$")
        self.assertRegex(" ".join(tile("fish")), r"^Fishing (Slow|Fair|Good|Very good|Excellent) day (best (now, until )?\d+:\d\d.*[ap]m|no more good times today)$")
        self.assertEqual(pg.locator("#fp .fs-n .on").count(), pg.evaluate("tropoFish.of(tropoFront.state().at, tabWeather.keyOf(Date.now() / 1000)).rate"))
        # What one taps is where one gets
        for k, part in (("wind", "wind"), ("swell", "sea"), ("rain", ("rad", "sat")), ("tide", "tide"), ("fish", None), ("sun", "tide")):
            pg.locator("#fp .ty[data-t=%s]" % k).tap()
            self.assertEqual(pg.evaluate("[cur, tabWeather.live()]"), ["s-fish", "fish"] if part is None else ["s-wx", mock.ANY], k)
            self.assertTrue(part is None or pg.evaluate("tropoWx.part()") in ([part] if isinstance(part, str) else part), k)
            pg.locator("nav [data-s=s-sum]").tap()
        pg.locator("#fp-all").tap()
        self.assertEqual(pg.evaluate("[cur, tropoWx.part()]"), ["s-wx", "today"])
        # Another place for Weather is another place here
        pg.evaluate("tabWeather.Place.pick('Whitianga')")
        pg.locator("nav [data-s=s-sum]").tap()
        right("Whitianga", (-36.8333, 175.7), (-36.8333, 175.7))
        keep("front")
        self.assertEqual(pg.evaluate("(e => e.scrollWidth - e.clientWidth)(document.documentElement)"), 0)
        self.assertEqual(bad, [])
        # Without internet, and with no forecast kept: the three that need none, and why the others aren't there
        h.close()
        shutil.rmtree(os.path.join(self.tmp.name, "data", "weather"))
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=False, gps={"has": False})
        pg, bad = self.page(h, "/", size=(962, 532))
        self.until(pg, "typeof tropoFront !== 'undefined' && !document.querySelector('#fp .note').hidden", 20)
        self.assertEqual((pg.locator("#fp h2").inner_text(), pg.locator("#fp .note").inner_text()), ("Whitianga", "Wind, swell and rain show here once the tablet has had internet."))
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#fp .ty')].filter(e => e.offsetParent).map(e => e.dataset.t)"), ["tide", "fish", "sun"])
        self.assertEqual(bad, [])

    def test_tomorrow(self):
        """Tomorrow's own page: from dawn to dusk what is pretended for those hours, all of its tides, its sun and its moon; under that all its hours, from an hour
        before dawn on; each a way to its part of the tab, at tomorrow's noon. Left at it overnight, it is today"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-36.80, 175.80))
        self.weather(pg, "next")
        come = "tropoToday.state().day === 1 && tropoToday.state().D.air && tropoToday.state().D.sea && tropoToday.state().green && !tropoToday.state().busy"
        self.until(pg, come, 30)
        names = lambda: pg.evaluate("[...document.querySelectorAll('#wx-seg button')].filter(b => b.offsetParent).map(b => [...b.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join())")      # noqa: E731
        self.assertEqual(names(), ["Today", "Tomorrow", "Wind", "Rain", "Kestrel", "Tides", "Sea"])
        self.assertTrue(pg.evaluate("(s => s.scrollWidth <= s.clientWidth && [...s.children].every(b => b.scrollWidth <= b.clientWidth))(document.getElementById('wx-seg'))"))
        tile = lambda k: pg.locator(".ty-top .ty[data-t=%s]" % k).inner_text().replace("\u00a0", " ").replace("\u2060", "").split("\n")                 # noqa: E731
        q = pg.evaluate("(Q => ({ key: Q.key, noon: Q.noon, hs: Q.hs, dawn: Q.s.dawn, dusk: Q.s.dusk }))(tropoToday.state().Q)")
        day = pg.evaluate("k => new Date(k + 'T12:00:00Z').toLocaleDateString('en-NZ', { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long' }).replace(',', '')", q["key"])
        self.assertEqual(q["key"], pg.evaluate("tabWeather.keyPlus(tabWeather.keyOf(Date.now() / 1000), 1)"))
        self.assertEqual(pg.locator("#ty-where").inner_text(), day + ", dawn to dusk. Tides from Whitianga, 10 km away.")
        self.assertTrue(abs(q["hs"][0] - q["dawn"]) <= 1800 and abs(q["hs"][-1] - q["dusk"]) <= 1800 and 43200 < q["hs"][-1] - q["hs"][0] < 64800)
        now, there = time.time(), (-36.80, 175.80)
        a = [pretend_weather.air((t - now) / 3600, *there) for t in q["hs"]]
        s = [pretend_weather.sea((t - now) / 3600, *there) for t in q["hs"]]
        num = lambda t: [float(v) for v in re.findall(r"\d+(?:\.\d+)?", t)]                                                  # noqa: E731

        def ranges(text, values, off):
            got = num(text)
            self.assertAlmostEqual(got[0], min(values), delta=off, msg=text)
            self.assertAlmostEqual(got[-1], max(values), delta=off, msg=text)
        wind = [v["wind_speed_10m"] / 1.852 for v in a]
        ranges(tile("wind")[1], wind, 1.2)
        self.assertRegex(tile("wind")[1], r"^\d+(–\d+)? knots$")
        self.assertRegex(tile("wind")[2], r"^from the [a-z-]+(, after noon from the [a-z-]+)?$")
        gusts = next(x for x in tile("wind") if x.startswith("gusts to"))
        self.assertAlmostEqual(num(gusts)[0], max(v["wind_gusts_10m"] for v in a) / 1.852, delta=1.2)
        ranges(tile("swell")[1], [v["swell_wave_height"] for v in s], 0.11)
        self.assertRegex(tile("swell")[2], r"^every \d+ s, from the north-east$")
        self.assertAlmostEqual(num(tile("swell")[3])[0], max(v["wind_wave_height"] for v in s), delta=0.11)
        self.assertAlmostEqual(num(tile("current")[1])[0], max(v["ocean_current_velocity"] for v in s) / 1.852, delta=0.12)
        self.assertRegex(tile("current")[2], r"^strongest about (\d+ [ap]m|noon), to the (south-east|north-west)$")
        self.assertAlmostEqual(num(tile("water")[1])[0], s[0]["sea_surface_temperature"], delta=0.2)
        self.assertRegex(tile("water")[2], r"^Clear to about \d+ m, as seen \w{3} \d+ \w{3}$")
        wet = [sum(pretend_weather.air((t - now) / 3600, *there)["precipitation"] for t in [t]) for t in q["hs"][1:]]
        if sum(wet) > 0.3:
            self.assertAlmostEqual(num(tile("rain")[1])[0], sum(wet), delta=0.8)
        ranges(next(x for x in tile("rain") if x.startswith("air ")), [v["temperature_2m"] for v in a], 0.8)
        ranges(next(x for x in tile("rain") if x.startswith("cloud ")), [v["cloud_cover"] for v in a], 7)
        self.assertAlmostEqual(num(tile("press")[1])[0], pretend_weather.air((q["noon"] - now) / 3600, *there)["pressure_msl"], delta=1)
        # All its tides, as the Tides page has them for that day; its sun, with no mark at now; its moon
        turns = pg.evaluate("([k, i]) => Tides.turns(i, tabWeather.dayFrom(k), tabWeather.dayFrom(tabWeather.keyPlus(k, 1))).map(x => [x.high ? '▲' : '▼', tabWeather.clockAt(x.t), x.m.toFixed(1) + ' m'])", [q["key"], pg.evaluate("Tides.find('Whitianga')")])
        self.assertTrue(3 <= len(turns) <= 4)
        self.assertEqual([x.strip() for x in tile("tide")[1:-1] if x.strip()], [x for t in turns for x in t])
        self.assertRegex(pg.locator(".ty-top .ty[data-t=sun] svg[role=img]").get_attribute("aria-label"), r"^The sun tomorrow: dawn \d:\d\d am, ")
        self.assertEqual((pg.locator(".ty-sun .now").count(), pg.locator(".ty-sun .d").text_content()), (0, "Tomorrow"))
        self.assertEqual(tile("moon")[1:3], [pg.evaluate("k => tabWeather.moonOn(k).name", q["key"]), pg.evaluate("k => Math.round(100 * tabWeather.moonOn(k).lit) + ' % lit'", q["key"])])
        keep("tomorrow")
        # Its hours, all of them
        self.assertEqual((pg.locator(".ty-days h2").text_content(), pg.locator("#ty-press").is_visible()), ("Hour by hour", False))
        rows = dict(pg.evaluate("[...document.querySelectorAll('.ty-rows > .ty-line')].map(r => [r.className.replace('ty-line ty-', ''), [...r.children].map(c => c.textContent)])"))
        self.assertEqual(list(rows), ["h", "wind", "gust", "swell", "every", "chop", "current", "rain", "cloud", "press", "temp", "warm", "tide"])
        t0 = pg.evaluate("k => tabWeather.dayFrom(k)", q["key"])
        n = len(rows["h"])
        self.assertTrue(23 <= n <= 25 and all(len(v) == n for k, v in rows.items() if k != "tide"), n)
        self.assertEqual([re.sub(r"\W", "", v) for v in rows["h"]][:2] + [re.sub(r"\W", "", rows["h"][-1])], ["12am", "1am", "11pm"])
        for i in (0, 7, 15, 22):
            when = (t0 + i * 3600 - now) / 3600
            x, y = pretend_weather.air(when, *there), pretend_weather.sea(when, *there)
            for k, want, off in (("wind", x["wind_speed_10m"] / 1.852, 1.1), ("swell", y["swell_wave_height"], 0.1), ("current", y["ocean_current_velocity"] / 1.852, 0.15), ("press", x["pressure_msl"], 1), ("temp", x["temperature_2m"], 1),
                                 ("rain", pretend_weather.air(when + 1, *there)["precipitation"], 0.15)):
                self.assertAlmostEqual(float(rows[k][i] or 0), want, delta=off, msg=(k, i))
        first = pg.evaluate("document.querySelector('.ty-roll').scrollLeft / 38")
        self.assertTrue(0.5 < (q["dawn"] - t0) / 3600 - first < 2.2, first)
        # Each a way to where there is more of it: the maps at tomorrow's noon, the tides at the days
        for k, part, state in (("wind", "wind", "tropoWind"), ("swell", "sea", "tropoSea"), ("water", "sea", "tropoSea"), ("tide", "tide", ""), ("press", "today", "")):
            pg.locator(".ty-top .ty[data-t=%s]" % k).tap()
            self.assertEqual(pg.evaluate("tropoWx.part()"), part, k)
            if state:
                self.assertEqual(pg.evaluate(state + ".state().at"), q["noon"], k)
                self.until(pg, "!!%s.state().span && document.querySelector('#wx-%s .rn-when').textContent === '12 pmTomorrow'" % (state, part), 40)
            if k == "tide":
                self.assertEqual(pg.locator("#td-days .td-day > b").nth(1).text_content(), "Tomorrow")
            self.weather(pg, "next")
        # A spot on the map, for tomorrow too
        pg.locator("#ty-pick").tap()
        self.assertEqual(pg.evaluate("[tropoWx.part(), document.querySelector('.ty-map').hidden]"), ["next", False])
        self.assertIn(" Tap anywhere on the map for its weather.", pg.locator("#ty-where").inner_text())
        self.until(pg, "/knots/.test(document.querySelector('.ty-pin b').textContent)", 20)
        self.assertEqual(pg.locator(".ty-pin b").inner_text().replace("\u00a0", " ").replace("\u2060", ""), tile("wind")[1])
        self.assertRegex(pg.locator(".ty-pin small").inner_text().replace("\u00a0", " ").replace("\u2060", ""), r"^swell %s, \d+ °C(, rain)?$" % re.escape(tile("swell")[1]))
        pg.locator("#ty-shut").tap()
        # Today again, with its own; and back
        self.weather(pg, "today")
        self.assertEqual((pg.locator(".ty-days h2").text_content(), pg.locator("#ty-press").is_visible(), tile("wind")[0], pg.locator(".ty-top .ty").count()), ("The week ahead", True, "Wind", 9))
        self.assertTrue(pg.locator("#ty-where").inner_text().startswith("Tides from Whitianga"))
        self.weather(pg, "next")
        self.assertEqual(pg.evaluate("localStorage.getItem('wx.part')"), "today")                                            # (the app starts with today)
        pg.evaluate("(real => { Date.now = () => real() + 864e5; })(Date.now.bind(Date)); tropoToday.paint()")
        self.assertEqual(pg.evaluate("[tropoWx.part(), tropoToday.state().day]"), ["today", 0])
        self.weather(pg, "next")
        self.assertEqual(pg.evaluate("tropoToday.state().Q.key"), pg.evaluate("tabWeather.keyPlus(%s, 1)" % json.dumps(q["key"])))
        pg.evaluate("go('s-gps')")
        pg.evaluate("(real => { Date.now = () => real() + 864e5; })(Date.now.bind(Date))")
        pg.locator("#tab-wx").tap()
        self.assertEqual(pg.evaluate("tropoWx.part()"), "today")
        self.assertEqual(bad, [])

    def test_the_list_of_places(self):
        """Its button is lit while it is open. Hamilton stands in it wherever one is, though it has no tides; other towns are found by name; a place of that name
        elsewhere is another one"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-36.80, 175.80))
        pg.locator("#tab-wx").tap()
        come = "tropoToday.state().D.air && tropoToday.state().D.sea && !tropoToday.state().busy"
        self.until(pg, come, 30)
        lit = lambda b="#ty-other": pg.evaluate("b => (e => [e.classList.contains('on'), e.getAttribute('aria-expanded'), getComputedStyle(e).backgroundColor])(document.querySelector(b))", b)                # noqa: E731
        rows = lambda c=".ty-top": pg.evaluate("c => [...document.querySelectorAll(c + ' .td-places .list button')].map(b => [...b.querySelectorAll('b, small')].map(x => x.textContent))", c)                  # noqa: E731
        dark = lit()
        self.assertEqual(dark[:2], [False, "false"])
        pg.locator("#ty-other").tap()
        self.assertEqual(lit()[:2], [True, "true"])
        self.assertNotEqual(lit()[2], dark[2])
        keep("places")
        l = rows()
        self.assertEqual((len(l), l[0][0], l[1][0], l[-1]), (22, "Where you are", "Whitianga", ["Hamilton", "119 km, tides from Raglan"]))
        self.assertIn(["Whangamatā", "45 km, using the tide at Tauranga"], l)
        self.assertIn(["Slipper Island", "31 km, using the tide at Tauranga"], l)
        # One of the two is open, or neither
        pg.locator("#ty-pick").tap()
        self.assertEqual((lit()[0], lit("#ty-pick")[0], pg.locator(".ty-top .td-places").is_visible()), (False, True, False))
        pg.locator("#ty-other").tap()
        self.assertEqual((lit()[0], lit("#ty-pick")[0], pg.locator(".ty-map").is_visible()), (True, False, False))
        pg.locator(".ty-top .td-places button", has_text="Hamilton").tap()
        self.assertEqual(lit(), dark)
        self.until(pg, "document.getElementById('ty-name').textContent === 'Hamilton' && " + come, 20)
        self.assertEqual(pg.locator("#ty-where").inner_text(), "Tides and sea from Raglan, 35 km away.")
        a, s = pretend_weather.air(0, -37.787, 175.279), pretend_weather.sea(0, -37.8, 174.87)
        said = lambda k: float(re.search(r"[\d.]+", pg.locator(".ty-top .ty[data-t=%s] b" % k).inner_text())[0])                     # noqa: E731
        self.assertAlmostEqual(said("wind"), a["wind_speed_10m"] / 1.852, delta=1.5)
        self.assertAlmostEqual(said("swell"), s["swell_wave_height"], delta=0.12)
        pg.locator("#ty-other").tap()
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.ty-top .td-places .sel b')].map(b => b.textContent)"), ["Hamilton"])
        # By name, with its marks or without them; what is there twice is there once, and what isn't there is said
        find = pg.locator(".ty-top .td-places input")
        for text, want in (("hamil", ["Hamilton", "Hamilton Bay - Pelorus Sound"]), ("cambridge", ["Cambridge"]), ("whangamata", ["Whangamatā"]), ("ngaruawahia", ["Ngāruawāhia"]), ("Taupo", ["Taupō"]), ("russell", ["Russell"]), ("xyz", [])):
            find.fill(text)
            self.assertEqual([r[0] for r in rows()], want, text)
        self.assertEqual(pg.locator(".ty-top .td-places .list").inner_text(), "No place with that name. Choose it on the map instead.")
        find.fill("cambridge")
        pg.locator(".ty-top .td-places .list button").tap()
        self.until(pg, "document.getElementById('ty-name').textContent === 'Cambridge'", 10)
        self.assertRegex(pg.locator("#ty-where").inner_text(), r"^Tides and sea from Raglan, 5\d km away\.$")
        # The Tides page has the same list, and its button is lit too; the other parts go by the town
        self.weather(pg, "tide")
        self.until(pg, "document.getElementById('td-name').textContent === 'Raglan'", 10)
        self.assertRegex(pg.locator("#td-where").inner_text(), r"^The nearest tides to Cambridge, 5\d km away\.")
        pg.locator("#td-other").tap()
        self.assertEqual((lit("#td-other")[0], len(rows("#wx-tide"))), (True, 22))
        pg.locator("#wx-tide .td-places button", has_text="Hamilton").tap()
        self.assertFalse(lit("#td-other")[0])
        self.assertRegex(pg.locator("#td-where").inner_text(), r"^The nearest tides to Hamilton, 35 km away\.")
        self.weather(pg, "wind")
        self.until(pg, "document.querySelector('#wx-wind .wn-at small').textContent === 'Hamilton'", 30)
        self.assertEqual(bad, [])

    def test_places_that_are_always_there(self):
        """Slipper Island, Whangamatā and Hamilton stand in the list from the other end of the country too, and Slipper Island has its own weather and tides"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-45.88, 170.50))
        pg.locator("#tab-wx").tap()
        come = "tropoToday.state().D.air && tropoToday.state().D.sea && !tropoToday.state().busy"
        self.until(pg, come, 30)
        pg.locator("#ty-other").tap()
        l = pg.evaluate("[...document.querySelectorAll('.ty-top .td-places .list button b')].map(b => b.textContent)")
        self.assertEqual((len(l), sorted(l[-3:])), (24, ["Hamilton", "Slipper Island", "Whangamatā"]))
        pg.locator(".ty-top .td-places button", has_text="Slipper Island").tap()
        self.until(pg, "document.getElementById('ty-name').textContent === 'Slipper Island' && " + come, 20)
        a = pretend_weather.air(0, -37.05, 175.95)
        self.assertAlmostEqual(float(re.search(r"[\d.]+", pg.locator(".ty-top .ty[data-t=wind] b").inner_text())[0]), a["wind_speed_10m"] / 1.852, delta=1.5)
        self.weather(pg, "tide")
        self.until(pg, "document.getElementById('td-name').textContent === 'Slipper Island'", 10)
        self.assertRegex(pg.locator("#td-where").inner_text(), "Tauranga")
        self.assertEqual(bad, [])

    def test_the_suns_ring(self):
        """The sun's day on a ring of 24 hours, noon at the top: held against what a watch showed on 29 December 2026, to the minute or so; the
        parts of the ring begin and end where its times say, and the mark is where the time is; and in the evening it is tomorrow's"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-37.75, 175.28))
        pg.locator("#tab-wx").tap()
        self.until(pg, "!!tropoToday.state().at && !tropoToday.state().busy", 30)

        def ring(hour):
            """At that hour of that day: the words on it by their kind, and where its parts are, in hours"""
            pg.evaluate("""h => { const real = window.realNow = window.realNow || Date.now.bind(Date), off = Date.parse("2026-12-29T00:00:00+13:00") + h * 3600000 - real(); Date.now = () => real() + off; tropoToday.paint(); }""", hour)
            return pg.evaluate("""(() => { const s = document.querySelector(".ty-sun svg[role=img]"), at = (x, y) => ((Math.atan2(x, -y) * 12 / Math.PI + 12) % 24 + 24) % 24;
                const parts = [...s.querySelectorAll("path.night, path.dim, path.day")].map(p => { const d = p.getAttribute("d").match(/-?[\\d.]+/g).map(Number), n = p.getTotalLength(); return [p.getAttribute("class"), at(d[0], d[1]), at(d[7], d[8]), n / (2 * Math.PI * d[2]) * 24]; });
                const m = s.querySelector("path.now:not(.o)").getAttribute("d").match(/-?[\\d.]+/g).map(Number);
                return { words: ["d", "s", "t", "u"].map(c => [...s.querySelectorAll("text." + c)].map(t => t.textContent)), parts, now: at(m[0], m[1]), hours: [...s.querySelectorAll("text.o")].map(t => [t.textContent, at(Number(t.getAttribute("x")), Number(t.getAttribute("y")) - 4)]) }; })()""")
        minutes = lambda c, pm=0: int(c.split(":")[0]) * 60 + int(c.split(":")[1]) + 720 * pm                                 # noqa: E731
        r = ring(16 + 39 / 60)
        self.assertEqual(r["words"][:2], [["Today"], ["Sunrise", "Sunset", "Dawn", "Dusk"]])
        rise, down, dawn, dusk = (minutes(v, k % 2) for k, v in enumerate(r["words"][2] + r["words"][3]))
        for mine, watch in ((rise, "5:58"), (down, "20:43"), (dawn, "5:27"), (dusk, "21:14")):
            self.assertLessEqual(abs(mine - minutes(watch)), 1, (r["words"], watch))
        noon = (rise + down) / 120                                                  # (which has a mark of its own, as wide as a quarter of an hour)
        want = [("night", dusk / 60, dawn / 60), ("dim", dawn / 60, rise / 60), ("day", rise / 60, noon), ("dim", noon, noon), ("day", noon, down / 60), ("dim", down / 60, dusk / 60)]
        for (kind, a, b, n), (k, x, y) in zip(r["parts"], want):
            self.assertEqual(kind, k)
            self.assertTrue(abs(a - x) < 0.21 and abs(b - y) < 0.21, (kind, a, b, x, y))
            self.assertAlmostEqual(n, (y - x) % 24, delta=0.4)
        self.assertEqual(len(r["parts"]), len(want))
        self.assertAlmostEqual(r["now"], 16.65, delta=0.05)
        self.assertEqual([t for t, _ in r["hours"]], ["00", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11"])
        self.assertTrue(all(min(abs(a - k), 24 - abs(a - k)) < 0.02 for k, (_, a) in enumerate(r["hours"])), r["hours"])
        keep("ring")
        self.assertEqual([ring(q)["words"][0] for q in (2, 5.5, 21, 21.5, 23.9)], [["Today"], ["Today"], ["Today"], ["Tomorrow"], ["Tomorrow"]])
        self.assertAlmostEqual(ring(21.5)["now"], 21.5, delta=0.05)
        self.assertEqual(bad, [])

    def test_any_spot_on_the_map(self):
        """A button opens a map; a tap on it is the place, for the whole tab: the weather there stands at the pin and in the tiles, another tap is another place. Two taps
        are a step closer in, a point of your own is that point, and the rest of the country is plain land on this map; on the GPS page's it is as satellites see it"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-36.80, 175.80))
        st, _ = h.ask("/api/places", {"name": "The hapuku hole", "kind": "fish", "lat": round(-37.0321 * 1e7), "lon": round(176.2204 * 1e7), "note": ""})
        self.assertEqual(st, 200)
        pg.locator("#tab-wx").tap()
        come = "tropoToday.state().D.air && tropoToday.state().D.sea && !tropoToday.state().busy"
        self.until(pg, come, 30)
        self.assertEqual((pg.locator("#ty-name").inner_text(), pg.locator("#ty-where").inner_text()), ("Where you are", "Tides from Whitianga, 10 km away."))
        self.assertFalse(pg.locator(".ty-map").is_visible())
        pg.locator("#ty-pick").tap()
        still = "(m => m.on === true && !m.need && !m.asked && !m.come && !m.naming)(mapFast.state())"
        self.until(pg, still, 40)
        pg.evaluate("void scrollTo(0, 0)")
        M = "tropoToday.state().map"
        where = lambda la, lo: pg.evaluate("([la, lo]) => { const m = %s, g = TropoMap.lib.grid(la, lo), b = m.el.getBoundingClientRect(); return [b.left + m.sx(g[0]), b.top + m.sy(g[1])]; }" % M, [la, lo])        # noqa: E731
        pin = lambda: pg.evaluate("(b => [b.left + b.width / 2, b.top + b.height / 2])(document.querySelector('.ty-pin i').getBoundingClientRect())")          # noqa: E731
        tile = lambda k: pg.locator(".ty-top .ty[data-t=%s]" % k).inner_text().replace("\u00a0", " ").split("\n")                        # noqa: E731
        said = lambda: pg.locator(".ty-pin span").inner_text().replace("\u00a0", " ").split("\n")                             # noqa: E731
        near = lambda a, b: all(abs(x - y) < 2.5 for x, y in zip(a, b))                                                      # noqa: E731
        self.assertTrue(near(pin(), where(-36.80, 175.80)))
        self.assertTrue(80 < pg.evaluate("%s.w * %s.view.r / 1000" % (M, M)) < 130)

        def tap(la, lo, wait=True):
            pg.touchscreen.tap(*where(la, lo))
            if wait:
                self.until(pg, "(p => p.tap && Math.abs(p.at.lat - %f) < 0.004 && Math.abs(p.at.lon - %f) < 0.004)(tropoToday.state().at)" % (la, lo), 10)
                self.until(pg, come, 20)
        # On the sea: its own wind and its own sea, and the nearest tides
        tap(-36.62, 176.05)
        self.assertEqual((pg.locator("#ty-name").inner_text(), pg.locator("#ty-where").inner_text()), ("10 km east of Red Mercury Island", "The spot you chose on the map. Tides from Huruhi Harbour - Great Mercury Island, 25 km away."))
        a, w = pretend_weather.air(0, -36.62, 176.05), pretend_weather.sea(0, -36.62, 176.05)
        self.assertAlmostEqual(float(re.search(r"[\d.]+", tile("wind")[1])[0]), a["wind_speed_10m"] / 1.852, delta=1.2)
        self.assertAlmostEqual(float(re.search(r"[\d.]+", tile("swell")[1])[0]), w["swell_wave_height"], delta=0.12)
        self.assertAlmostEqual(float(re.search(r"[\d.]+", tile("water")[1])[0]), w["sea_surface_temperature"], delta=0.3)
        self.assertEqual(said()[0], tile("wind")[1])
        self.assertRegex(said()[1], r"^swell %s, \d+ °C(, rain)?$" % re.escape(tile("swell")[1]))
        self.assertTrue(near(pin(), where(-36.62, 176.05)))
        keep("spot")
        # A finger that is held for longer than a tap is no less one
        x, y = where(-36.70, 176.10)
        touch = lambda kind: cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}]})                     # noqa: E731
        cdp = pg.context.new_cdp_session(pg)
        touch("touchStart")
        pg.wait_for_timeout(800)
        touch("touchEnd")
        self.until(pg, "(p => p.tap && Math.abs(p.at.lat + 36.70) < 0.004 && Math.abs(p.at.lon - 176.10) < 0.004)(tropoToday.state().at)", 5)
        tap(-36.62, 176.05)
        # The pin stays on its spot as the map is moved, and goes when that is out of sight
        pg.evaluate("(m => { m.view.x += 60 * m.view.r; m.view.y -= 40 * m.view.r; m.moved(); })(%s)" % M)
        pg.wait_for_timeout(300)
        self.assertTrue(near(pin(), where(-36.62, 176.05)))
        # Two taps: closer in, and the same place
        r = pg.evaluate(M + ".view.r")
        x, y = where(-36.9, 175.98)
        pg.touchscreen.tap(x, y)
        pg.touchscreen.tap(x, y)
        pg.wait_for_timeout(700)
        self.assertAlmostEqual(pg.evaluate(M + ".view.r"), r / 2, places=3)
        self.assertAlmostEqual(pg.evaluate("tropoToday.state().at.at.lat"), -36.62, delta=0.004)
        pg.evaluate("(m => { const g = TropoMap.lib.grid(-37.0, 176.0); m.center(g[0], g[1], 190); })(%s)" % M)
        pg.wait_for_timeout(300)
        # On land: the sea is the nearest tides' place's, and the pin doesn't speak of a swell
        tap(-37.1, 175.70)
        self.assertRegex(pg.locator("#ty-where").inner_text(), r"^The spot you chose on the map\. Tides and sea from [A-Z][^,]+, \d+ km away\.$")
        self.assertRegex(said()[1], r"^\d+ °C(, rain)?$")
        # A point of your own has its name
        self.until(pg, "%s.over.places.length === 1" % M, 10)
        pg.touchscreen.tap(*where(-37.0321, 176.2204))
        self.until(pg, "document.getElementById('ty-name').textContent === 'The hapuku hole'", 10)
        self.until(pg, come, 20)
        # The other parts of the tab are for it too
        self.weather(pg, "wind")
        self.until(pg, "document.querySelector('#wx-wind .wn-at small').textContent === 'The hapuku hole'", 30)
        self.weather(pg, "sea")
        self.until(pg, "document.querySelector('#wx-sea .wn-at small').textContent === 'The hapuku hole' && document.querySelector('#wx-sea .wn-at b').textContent.startsWith('Swell')", 40)
        self.weather(pg, "tide")
        self.assertRegex(pg.locator("#td-name").inner_text() + ": " + pg.locator("#td-where").inner_text(), r"^[A-Z].+: The nearest tides to The hapuku hole, 2\d km away\.")
        # From the list of places, back to the map; which is where it was
        pg.locator("#td-other").tap()
        pg.locator("#wx-tide .td-places .hd button").tap()
        self.assertEqual(pg.evaluate("[tropoWx.part(), document.querySelector('.ty-map').hidden]"), ["today", False])
        # The rest of the country: plain land, and the sea round it; the GPS page's own map has the world there, in its colours
        pg.evaluate("(m => { m.view.r = 3000; const g = TropoMap.lib.grid(-42.3, 173.5); m.center(g[0], g[1]); })(%s)" % M)
        pg.wait_for_timeout(400)
        self.until(pg, still, 40)
        pg.wait_for_timeout(300)
        pg.evaluate("void scrollTo(0, 0)")

        def seen(m, la, lo):
            im = Image.open(io.BytesIO(pg.locator(m).screenshot())).convert("RGB")
            b = pg.locator(m).bounding_box()
            x, y = pg.evaluate("([m, la, lo]) => { const g = TropoMap.lib.grid(la, lo); return [m === '#ty-mapbox' ? tropoToday.state().map : gmap].map(m => [m.sx(g[0]), m.sy(g[1])])[0]; }", [m, la, lo])
            return im.getpixel((int(x * im.width / b["width"]), int(y * im.height / b["height"])))
        land, water = (0x15, 0x1b, 0x18), (0x10, 0x30, 0x4a)
        for la, lo, want in ((-44.1, 170.6, land), (-43.0, 172.2, land), (-43.4, 175.0, water), (-42.2, 169.5, water), (-39.0, 175.9, land), (-39.0, 172.6, water)):
            self.assertLess(max(abs(p - q) for p, q in zip(seen("#ty-mapbox", la, lo), want)), 8, (la, lo, seen("#ty-mapbox", la, lo), want))
        keep("spot-country")
        tap(-43.0, 172.2)
        self.assertRegex(pg.locator("#ty-name").inner_text(), r"^\d+ km [a-z-]+ of Christchurch$|Hanmer Springs$")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!gmap && gmap.w > 0", 10)
        pg.evaluate("(m => { m.view.r = 3000; const g = TropoMap.lib.grid(-42.3, 173.5); m.center(g[0], g[1]); })(gmap)")
        pg.wait_for_timeout(400)
        self.until(pg, still, 40)
        pg.wait_for_timeout(300)
        keep("spot-world")
        for la, lo in ((-43.4, 175.0), (-39.0, 172.6)):
            self.assertLess(max(abs(p - q) for p, q in zip(seen("#g-mapbox", la, lo), water)), 8, (la, lo, seen("#g-mapbox", la, lo)))
        snow, hills, bush = (seen("#g-mapbox", *at) for at in ((-43.6, 170.15), (-43.0, 172.2), (-39.0, 175.9)))
        self.assertTrue(min(snow) > 90 and all(max(c) < 110 and c[1] > c[2] and max(abs(p - q) for p, q in zip(c, land)) > 12 for c in (hills, bush)), (snow, hills, bush))
        # It is kept; and there is a way back to where you are
        pg.reload()
        self.until(pg, "typeof tropoToday !== 'undefined' && !!S && !!gfix")
        pg.locator("#tab-wx").tap()
        self.until(pg, "/Christchurch|Hanmer/.test(document.getElementById('ty-name').textContent)", 10)
        pg.locator("#ty-pick").tap()
        pg.locator("#ty-here").tap()
        self.until(pg, "document.getElementById('ty-name').textContent === 'Where you are'", 10)
        self.assertFalse(pg.locator("#ty-here").is_visible())
        pg.locator("#ty-shut").tap()
        self.assertFalse(pg.locator(".ty-map").is_visible())
        self.assertEqual(bad, [])

    def test_a_map_in_full_screen(self):
        """Every map with the button for it, upright and sideways, on the tablet and on a computer: all of the screen to its last row, over the bars; and as large as it was
        once it is put back"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False, gps={"has": True, "seen": 9, "used": 8, "fix": {"lat": -36.80, "lon": 175.80}})
        for size, app in (((601, 893), True), ((893, 601), True), ((1400, 850), False)):
            pg, bad = self.page(h, "/", size=size, app=app)
            self.until(pg, "typeof tropoToday !== 'undefined' && !!S && !!gfix")
            for box, go in (("#g-mapbox", "go('s-gps')"), ("#ap-mapbox", "go('s-aprs')"), ("#ty-mapbox", "go('s-wx'); tropoToday.map(true)")):
                pg.evaluate("void (() => { %s; })()" % go)
                self.until(pg, "document.querySelector('%s canvas').offsetWidth > 200" % box, 20)
                large = lambda: pg.evaluate("b => (r => [r.width, r.height].map(Math.round))(document.querySelector(b).getBoundingClientRect())", box)            # noqa: E731, B023
                was = large()
                pg.locator(box + " [data-a=full]").click()
                got = pg.evaluate("""b => { const e = document.querySelector(b), r = e.getBoundingClientRect(), W = innerWidth, H = innerHeight;
                    const under = [[3, 3], [W - 3, 3], [3, H - 3], [W - 3, H - 3], [W / 2, H - 3], [3, H / 2], [120, H / 2], [W / 2, 60]].filter(([x, y]) => !e.contains(document.elementFromPoint(x, y)));
                    return [r.left, r.top, W - r.right, H - r.bottom].map(Math.round).concat(under); }""", box)
                self.assertEqual(got, [0, 0, 0, 0], (size, box))
                self.until(pg, "(e => { const c = e.querySelector('canvas').getBoundingClientRect(); return Math.abs(c.height - innerHeight) < 1.5 && Math.abs(c.width - innerWidth) < 1.5; })(document.querySelector('%s'))" % box, 5)
                pg.locator(box + " [data-a=full]").click()
                self.assertEqual(large(), was, (size, box))
            self.assertEqual(bad, [])
            pg.close()

    def test_the_tides_and_the_moon(self):
        """Springs a day or two after the new and the full moon, neaps after the half ones; the moon as it stands here, lit on its left while it grows"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        h, pg, bad, keep = self.sea_and_sky(sky, gps=(-36.8, 175.75))
        self.weather(pg, "tide")
        self.until(pg, "document.getElementById('td-name').textContent === 'Whitianga'", 10)
        at = lambda day: pg.evaluate("s => tabWeather.tideKind(Date.parse(s) / 1000)", day)                                   # noqa: E731
        self.assertEqual([at(d)["kind"] for d in ("2026-12-25T12:00Z", "2026-12-30T00:00Z", "2027-01-01T12:00Z", "2027-01-05T00:00Z", "2027-01-09T00:00Z")], ["spring", "between", "neap", "between", "spring"])
        self.assertEqual([at(d)["big"] for d in ("2026-12-30T00:00Z", "2027-01-05T00:00Z")], [False, True])
        moon = lambda day: pg.evaluate("k => { const m = tabWeather.moonOn(k); return [m.name, Math.round(100 * m.lit)]; }", day)             # noqa: E731
        self.assertEqual([moon(d)[0] for d in ("2026-12-24", "2026-12-28", "2026-12-31", "2027-01-04", "2027-01-08", "2027-01-12", "2027-01-16", "2027-01-20")],
                         ["Full moon", "Waning gibbous", "Last quarter", "Waning crescent", "New moon", "Waxing crescent", "First quarter", "Waxing gibbous"])
        self.assertTrue(moon("2026-12-24")[1] > 98 and moon("2027-01-08")[1] < 2 and 45 < moon("2026-12-31")[1] < 55)
        for gone, lit in ((45, [1, 0]), (90, [1, 0]), (135, [1, 0]), (180, [1, 1]), (225, [0, 1]), (315, [0, 1]), (2, [0, 0])):
            self.assertEqual(pg.evaluate("""g => { const s = tabWeather.moonPicture(g, 100); document.body.append(s); const p = s.querySelector("path"), on = (x, y) => { const q = s.createSVGPoint(); q.x = x; q.y = y; return p.isPointInFill(q) ? 1 : 0; };
                const v = [on(-9, 0), on(9, 0)]; s.remove(); return v; }""", gone), lit, gone)
        # The days: each with its moon, and the sun's hours there
        pg.evaluate("(e => { e.value = '2026-12-31'; e.dispatchEvent(new Event('change')); })(document.getElementById('td-date'))")
        said = pg.evaluate("[...document.querySelectorAll('#td-days .td-day p')].map(p => p.textContent)")
        self.assertRegex(said[0], r"^Last quarter at [78]:\d\d am · (Neap tides · )?sun (5:59|6:00) am to 8:(39|40) pm$")
        self.assertRegex(said[1], r"^Waning crescent · Neap tides · sun 6:0[01] am to 8:(39|40) pm$")
        self.assertEqual(pg.evaluate("document.querySelectorAll('#td-sky .sk-next > div').length"), 4)
        self.assertRegex(pg.locator("#td-kind").inner_text(), r"^(Spring tides|Neap tides|Between .+, getting (bigger|smaller))\. About \d\.\d m from low to high\.$")
        keep("tides-moon")
        self.assertEqual(bad, [])

    def test_where_you_are_on_the_weather_maps(self):
        """The blue dot on the wind, the radar and the satellite: where the GPS says, by its name, which lies over no town's; it goes along; a ring once
        no GPS says so any more; and what is said when it is off the map, and when there is none"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        fix = lambda la, lo: {"has": True, "seen": 9, "used": 8, "fix": {"lat": la, "lon": lo}}                                  # noqa: E731
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False, gps={"has": False})
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoWind !== 'undefined' && !!S")
        pg.locator("#tab-wx").tap()
        words = lambda k: pg.locator("#wx-%s .sky-where" % k).inner_text() if pg.locator("#wx-%s .sky-where" % k).is_visible() else ""         # noqa: E731

        def part(k):
            self.weather(pg, k)
            self.until(pg, "tabWeather.MAPS.%s.W > 0" % k, 10)
            time.sleep(0.3)

        def blue(k, la, lo, view="n"):
            """Whether the dot is there"""
            im = Image.open(io.BytesIO(pg.locator("#wx-%s .sky-map" % k).screenshot())).convert("RGB")
            x, y = self.on(self.BOXES[view], la, lo, k != "sat")
            c = im.getpixel((int(x * im.width), int(y * im.height)))
            return c[0] < 70 and 100 < c[1] < 170 and c[2] > 220
        part("wind")
        self.assertTrue(words("wind").startswith("No position yet, so you aren't on the map."))
        self.assertFalse(pg.locator("#wx-wind .sky-me").is_visible())
        home = (-37.71, 175.21)
        pg.evaluate("go('s-sum')")                              # (remembered on any page, for when no GPS says so)
        h.given(gps=fix(*home))
        self.until(pg, "JSON.parse(localStorage.getItem('wx.at') || '{}').lat === %r" % home[0], 20)
        pg.evaluate("go('s-wx')")
        self.until(pg, "!document.querySelector('#wx-wind .sky-me').hidden", 5)
        for k in ("wind", "rad", "sat"):
            part(k)
            self.assertTrue(blue(k, *home), k)
            self.assertEqual((pg.locator("#wx-%s .sky-me b" % k).inner_text(), words(k)), ("You", ""))
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "you-%s.png" % k))
        # On the way
        h.given(gps=fix(-36.76, 175.98))
        self.until(pg, "gfix && gfix.lon === 175.98", 10)
        time.sleep(5.5)
        self.assertTrue(blue("sat", -36.76, 175.98) and not blue("sat", *home))
        part("rad")
        self.assertTrue(blue("rad", -36.76, 175.98))
        # Its name is on the map, and over no town's, wherever that is
        odd = pg.evaluate("""(() => { const L = drawGpsLink.L, was = gfix, out = []; let r = 7; const dice = () => (r = r * 16807 % 2147483647) / 2147483647;
            for (const k of ["rad", "wind", "sat"]) { tropoWx.pick(k); const C = tabWeather.MAPS[k], q = C.W / C.map.clientWidth, spots = tabWeather.towns().map(t => [t[1], t[2]]);
              for (let i = 0; i < 200; i++) spots.push([-38.6 + 2.6 * dice(), 174.45 + 4.3 * dice()]);
              for (const [lat, lon] of spots) { gfix = { lat, lon }; C.moved(); if (C.me.hidden) continue; const [a, b, c, d] = C.mine;
                const over = C.boxes.reduce((n, [x0, y0, x1, y1]) => n + Math.max(0, Math.min(c, x1) - Math.max(a, x0)) * Math.max(0, Math.min(d, y1) - Math.max(b, y0)), 0) / q / q;
                if (over > 40 || a < 0 || b < 0 || c > C.W || d > C.H) out.push([k, lat, lon, over, a, b, c, d]); } }
            gfix = was; return out; })()""")
        self.assertEqual(odd, [], len(odd))
        # No GPS any more: a ring, and how long ago; also after the page has been opened again
        part("wind")
        h.given(gps={"has": True, "seen": 2})
        self.until(pg, "document.querySelector('#wx-wind .sky-me b').textContent === 'You were here'", 40)
        self.assertRegex(words("wind"), r"^The ring is your last position, (\d+ s|1 min) ago\.$")
        self.assertFalse(blue("wind", -36.76, 175.98))
        pg.reload()
        self.until(pg, "typeof tropoWind !== 'undefined' && !!S")
        pg.locator("#tab-wx").tap()
        self.until(pg, "document.querySelector('#wx-wind .sky-me b').textContent === 'You were here'", 10)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "you-were.png"))
        # Off this map, but on another; and off all of them
        h.given(gps=fix(-43.6, 172.7))
        self.until(pg, "/^You are off this map/.test(document.querySelector('#wx-wind .sky-where').textContent)", 20)
        self.assertEqual(words("wind"), "You are off this map. Switch to New Zealand.")
        pg.locator("#wx-wind [data-v=z]").tap()
        self.until(pg, "!document.querySelector('#wx-wind .sky-me').hidden", 10)
        self.assertTrue(blue("wind", -43.6, 172.7, "z"))
        h.given(gps=fix(-33.86, 151.2))
        self.until(pg, "document.querySelector('#wx-wind .sky-where').textContent === 'You are off this map.'", 20)
        self.assertEqual(bad, [])

    def test_the_weather_tab(self):
        """The Weather tab as a finger goes through it: the Kestrel, the tides, the radar and the satellite with what they show where it
        is on the map, the ducting maps once they are switched on, and a storm of the sun's that is said on the Summary too"""
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/")
        part = lambda k: self.weather(pg, k)                                                                            # noqa: E731

        def keep(name):
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "weather-%s.png" % name), full_page=True)

        def at(where, box, lat, lon, merc):
            """The colour on the map there"""
            im = Image.open(io.BytesIO(pg.locator(where + " .sky-map").screenshot())).convert("RGB")
            y = (lambda d: math.asinh(math.tan(math.radians(d)))) if merc else (lambda d: d)
            return im.getpixel((int((lon - box[0]) / (box[2] - box[0]) * im.width), int((y(box[3]) - y(lat)) / (y(box[3]) - y(box[1])) * im.height)))
        near = (174.4, -38.65, 178.8, -35.95)
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S && !!S.bridge.reading")
        self.assertTrue(pg.evaluate("document.getElementById('wx-warn').hidden && document.getElementById('n-wx').hidden"))
        # The Kestrel is here, and no longer under More
        pg.locator("#tab-wx").tap()
        self.assertEqual(pg.evaluate("[cur, document.querySelector('nav button.on').textContent.trim(), document.getElementById('ttl').textContent, document.getElementById('back').hidden]"),
                         ["s-wx", "Weather!", "Weather", True])
        part("kes")
        self.until(pg, "document.getElementById('w-t').textContent === '21.3°'", 10)
        self.assertFalse(pg.locator("#b-restart").is_visible())
        pg.locator("#wx-kes .fold summary", has_text="Connection").tap()                    # (in its fold: it isn't wanted often)
        self.assertTrue(pg.locator("#b-restart").is_visible())
        pg.evaluate("go('s-more')")
        self.assertFalse(pg.locator("#s-more a[data-go=s-wx]").is_visible())
        # The tides: Whitianga's until there is a position, then the nearest's, then a place that is picked, and any day
        pg.evaluate("go('s-wx')")
        part("tide")
        self.until(pg, "document.getElementById('td-name').textContent === 'Whitianga'", 10)
        said = pg.evaluate("""(() => { const n = Date.now() / 1000, q = Tides.turns(Tides.find("Whitianga"), n, n + 86400).slice(0, 2), f = new Intl.DateTimeFormat("en-NZ", { timeZone: "Pacific/Auckland", hour: "numeric", minute: "2-digit", hour12: true });
            return [q.map(x => f.format(x.t * 1000)), [...document.querySelectorAll("#td-next b")].map(b => b.textContent), document.querySelectorAll("#td-days .td-day").length,
              document.querySelectorAll("#td-days span").length, document.querySelectorAll("#td-curve path").length]; })()""")
        self.assertTrue(all(b.endswith(a) for a, b in zip(said[0], said[1])), said)
        self.assertEqual((said[2], said[4]), (7, 2))
        self.assertTrue(26 <= said[3] <= 28, said)
        keep("tides")
        pg.evaluate("gfix = { lat: -37.67, lon: 176.17 }; go('s-sum'); go('s-wx')")
        self.until(pg, "document.getElementById('td-name').textContent === 'Tauranga'", 5)
        self.assertIn("Nearest to you", pg.locator("#td-where").inner_text())
        pg.locator("#td-other").tap()
        pg.locator("#wx-tide .td-places input").fill("opotiki")
        pg.locator("#wx-tide .td-places .list button").first.tap()
        self.assertEqual(pg.locator("#td-name").inner_text(), "Ōpōtiki Wharf")
        first = pg.evaluate("document.getElementById('td-date').value")
        pg.locator("#td-on").tap()
        self.assertEqual(pg.evaluate("(Date.parse(document.getElementById('td-date').value) - Date.parse('%s')) / 864e5" % first), 7)
        # The radar, in short (test_the_rain_radar has the rest): the shower that will be over Whitianga by now, where it was
        part("rad")
        self.until(pg, "!!tropoRain.state().done", 40)
        pg.evaluate("tropoRain.to(tropoRain.state().list.slice(-1)[0].t)")
        self.assertTrue(self.hot(at("#wx-rad", near, *self.shower(-35), True)))
        # The satellite: its newest is black, so the one before is the newest; the cloud over East Cape is there on the map
        sky.blank = 1
        part("sat")
        self.until(pg, "document.querySelector('#wx-sat input').max === '5' && document.querySelector('#wx-sat .sky-say').hidden", 30)
        pg.locator("#wx-sat .sky-play").tap()
        self.assertGreater(min(at("#wx-sat", near, -37.45, 178.40, False)), 200)
        self.assertLess(max(at("#wx-sat", near, -37.0, 176.6, False)), 90)
        q = [a for a in sky.asked if "wms.cgi" in a]
        self.assertTrue(len(q) == 7 and all("srs=EPSG:4326&bbox=174.4,-38.65,178.8,-35.95&" in a for a in q), q[:1])
        keep("satellite")
        # The ducting maps and the sun's storms have their pages only once those are switched on, under More; the storms were asked for all the same
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#wx-seg [data-p=duct], #wx-seg [data-p=sun]')].map(b => b.offsetParent === null)"), [True, True])
        self.assertEqual((any(a.startswith("/dx/") for a in sky.asked), any(a.startswith("/swpc/") for a in sky.asked)), (False, True))
        pg.evaluate("go('s-more')")
        pg.locator("#s-more a[data-go=s-wxset]").tap()
        self.assertIn("personal hobby use only", pg.locator("#wp-duct-card").inner_text())
        self.assertEqual(pg.evaluate("['wp-sun', 'wp-duct'].map(k => document.getElementById(k).checked)"), [False, False])
        pg.locator("#wp-sun").tap()
        pg.locator("#wp-duct").tap()
        self.until(pg, "tropoWx.shown().sun && tropoWx.shown().duct", 5)
        # A tap for the next map
        part("duct")
        self.until(pg, "document.getElementById('dk-n').textContent === '1 of 29 · hour 6' && document.getElementById('dk-say').hidden && document.getElementById('dk-im').naturalWidth === 466", 40)
        pg.locator("#dk-im").tap()
        self.assertEqual(pg.locator("#dk-n").inner_text(), "2 of 29 · hour 9")
        self.until(pg, "document.getElementById('dk-im').naturalWidth === 466 && document.getElementById('dk-im').src.includes('/f009.png')", 5)
        self.assertEqual(pg.evaluate("document.querySelectorAll('#dk-past button').length"), 8)
        pg.locator("#dk-past button").nth(6).tap()                                                                      # yesterday's
        self.assertIn("'s map", pg.locator("#dk-t").text_content())
        self.assertIn("William R. Hepburn", pg.locator("#dk-notes").inner_text())
        keep("ducting")
        # ... and in no other device's browser
        self.assertEqual(h.ask("/api/tab/set", {"others": True})[0], 200)
        code = h.ask("/api/tab")[1]["others"]["code"]
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", 8080)
        c.request("POST", "/tab/door", "code=" + code, {"Content-Type": "application/x-www-form-urlencoded"})
        guest = c.getresponse().getheader("Set-Cookie").split("tab=")[1].split(";")[0]
        self.assertEqual(h.ask("/api/tab/weather/ducting", cookie=guest)[1], {"ok": True, "on": False, "elsewhere": True})
        self.assertEqual(h.ask("/tab/ducting/f006.png", raw=True, cookie=guest)[0], 404)
        self.assertEqual(h.ask("/tab/ducting/f006.png", raw=True)[0], 200)
        self.assertEqual(h.ask("/tab/ducting/..%2fducting.png", raw=True)[0], 404)
        self.assertEqual(bad, [])
        # A storm: said on the Summary, and a mark on the bar; its button opens the forecast (test_a_storm_that_gps_may_feel has the warning)
        part("sun")
        self.until(pg, "document.getElementById('sn-big').textContent === 'Quiet'", 10)
        keep("solar-quiet")
        h.close()
        os.remove(os.path.join(self.tmp.name, "data", "weather", "sun.json"))
        sky.storm = (5.67, 6.67, 7.67, 6.67, 5.0)
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !document.getElementById('wx-warn').hidden && !document.getElementById('n-wx').hidden", 30)
        self.assertRegex(pg.locator("#wx-warn").inner_text(), r"^Solar storm coming\. A severe solar storm is forecast from .+\. GPS may be poor for hours\.")
        self.assertTrue(pg.locator("#st-see").is_visible())
        pg.locator("#st-ok").tap()
        keep("storm-summary")
        pg.locator("#wx-warn button").tap()
        self.until(pg, "cur === 's-wx' && document.getElementById('sn-big').textContent === 'Storm coming'", 10)
        self.assertEqual(pg.evaluate("document.querySelectorAll('#sn-kp path.k4').length + 10 * document.querySelectorAll('#sn-kp path.k3').length"), 21)
        keep("storm")
        # Away from the internet: the forecast stands, the tides are there, and the radar says why it isn't
        h.given(online=False)
        pg.evaluate("go('s-sum'); go('s-wx')")
        time.sleep(15)                          # (how the network is, is asked every ten seconds, and the page asks every three)
        part("rad")
        self.until(pg, "/^You are offline/.test(document.querySelector('#wx-rad .sky-say').textContent)", 20)
        part("sun")
        self.until(pg, "document.getElementById('sn-big').textContent === 'Storm coming'", 5)
        part("tide")
        self.until(pg, "document.getElementById('td-name').textContent !== '–'", 5)
        # Switched off again, while one of the two is looked at in another window: Weather goes on with Today, and his maps are gone
        part("duct")
        self.until(pg, "document.getElementById('dk-im').complete && document.getElementById('dk-im').naturalWidth === 466", 20)
        time.sleep(1)
        self.assertEqual(h.ask("/api/tab/weather/ducting", {"on": False})[1]["on"], False)
        self.assertEqual(h.ask("/api/tab/set", {"solar": False})[0], 200)
        self.until(pg, "tropoWx.part() === 'today' && !tropoWx.shown().sun && !tropoWx.shown().duct && document.getElementById('n-wx').hidden", 15)
        self.assertEqual(h.ask("/tab/ducting/f006.png", raw=True)[0], 404)
        self.assertEqual(bad, [])

    def test_a_storm_that_gps_may_feel(self):
        """Its page hidden, a storm within three days is told over whichever page is open: when, and how long is left. Only its button closes it, and then it is told no more, but for a
        worse one. What the Summary says stays. With the sun's page switched on it is a tap away"""
        from datetime import datetime
        from zoneinfo import ZoneInfo
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        sky.storm = (5.67, 6.67, 7.0, 6.67, 5.0)
        up = "typeof tropoWx !== 'undefined' && !document.getElementById('storm').hidden"

        def told():
            return " ".join(pg.locator("#storm").inner_text().split())

        def when(t):
            d = datetime.fromtimestamp(t, ZoneInfo("Pacific/Auckland"))
            return "%s %d %s, %d %s" % (d.strftime("%a"), d.day, d.strftime("%b"), d.hour % 12 or 12, "am" if d.hour < 12 else "pm")
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/#msg")
        self.until(pg, up, 40)
        w = h.ask("/api/tab")[1]["sun"]
        m = re.match(r"^GPS could be disrupted A strong solar storm is forecast, grade 3 of 5\. GPS may drop out or wander at times\. .*It could start in (?:(\d+) h )?(\d+) min from (.+? [ap]m) to (.+? [ap]m) Take a paper map", told())
        self.assertTrue(m, told())
        self.assertAlmostEqual(int(m[1] or 0) * 60 + int(m[2]), (w["from"] - time.time()) / 60, delta=1.6)
        self.assertEqual(m[3], when(w["from"]))
        self.assertTrue(m[4] in (when(w["to"]), when(w["to"]).split(", ")[1]), m[4])
        # Over every page; a tap beside it and Escape leave it there
        for page in ("s-msg", "s-gps", "s-wx", "s-fish"):
            pg.evaluate("p => go(p)", page)
            pg.touchscreen.tap(4, 4)
            pg.keyboard.press("Escape")
            self.assertTrue(pg.locator("#storm").is_visible(), page)
        self.assertEqual((pg.evaluate("(e => e.scrollWidth - e.clientWidth)(document.querySelector('#storm .ask-box'))"), pg.locator("#st-see").is_visible()), (0, False))
        pg.locator("#st-ok").tap()
        pg.evaluate("go('s-msg')")                      # (the page asks every three seconds there)
        time.sleep(7)
        self.assertEqual((pg.locator("#storm").is_visible(), h.ask("/api/tab")[1]["sun"]["new"], pg.evaluate("document.getElementById('n-wx').hidden")), (False, False, True))
        # The Summary has it still, with all of it a tap away
        pg.evaluate("go('s-sum')")
        self.assertRegex(pg.locator("#wx-warn").inner_text(), r"^Solar storm coming\. A strong solar storm is forecast from .+\n+Details$")
        pg.locator("#wx-warn button").tap()
        self.assertIn("It could start in", told())
        pg.locator("#st-ok").tap()
        # (one that is on; and none any more)
        pg.evaluate("(n => tropoWx.tab({ app: true, set: {}, net: { online: true }, sun: { level: 5, from: n - 7200, to: n + 9000, now: true, new: true } }))(Math.round(Date.now() / 1000))")
        self.assertRegex(told(), r"^GPS could be disrupted now An extreme solar storm is on, grade 5 of 5\. GPS may be poor for days\. .*It has started up to 2 h (29|30) min to go until about .+ [ap]m Take a paper map")
        pg.evaluate("tropoWx.tab({ app: true, set: {}, net: { online: true }, sun: null })")
        self.assertEqual(pg.evaluate("['storm', 'wx-warn'].map(k => document.getElementById(k).hidden)"), [True, True])
        self.assertEqual(bad, [])
        # The page anew: the storm is the same
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoWx !== 'undefined' && !!S && !document.getElementById('wx-warn').hidden", 30)
        time.sleep(1)
        self.assertFalse(pg.locator("#storm").is_visible())
        # A worse one
        h.close()
        os.remove(os.path.join(self.tmp.name, "data", "weather", "sun.json"))
        sky.storm = (5.67, 7.67, 8.0, 6.67, 5.0)
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(online=True, free=False)
        self.assertEqual(h.ask("/api/tab/set", {"solar": True})[0], 200)
        pg, bad = self.page(h, "/")
        self.until(pg, up, 40)
        self.assertIn("A severe solar storm is forecast, grade 4 of 5. GPS may be poor for hours.", told())
        self.until(pg, "document.getElementById('st-see').offsetParent !== null", 5)
        pg.locator("#st-see").tap()
        self.until(pg, "document.getElementById('sn-big').textContent === 'Storm coming'", 10)
        self.assertEqual((pg.evaluate("[cur, tropoWx.part()]"), pg.locator("#storm").is_visible()), (["s-wx", "sun"], False))
        self.until(pg, "true", 1)
        self.assertFalse(h.ask("/api/tab")[1]["sun"]["new"])
        self.assertEqual(bad, [])
        # In another device's browser it is a line on the Summary, and closes nothing here
        pg, bad = self.page(h, "/", app=False)
        self.until(pg, "typeof tropoWx !== 'undefined' && !!S && !document.getElementById('wx-warn').hidden", 30)
        time.sleep(1)
        self.assertFalse(pg.locator("#storm").is_visible())

    def test_your_position(self):
        """Where you are with no radio: said on the GPS page, the Summary and The tablet, as the tablet's own GPS hears more and more;
        the map and the tides go by it; and a phone's in its place"""
        import socket
        h = self.tablet(gps={"has": False}, addresses=["192.168.1.40"])
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S")
        own = "document.querySelectorAll('#gp-rows small')[0].textContent"                    # (with no radio attached there is no row for one)
        pg.locator("nav button[data-s=s-gps]").tap()
        pg.locator("#gp > summary").tap()
        self.until(pg, own + " === 'No GPS in this tablet'", 10)
        self.assertEqual(pg.evaluate("[document.getElementById('gp-v').textContent, document.getElementById('gp-first').offsetParent === null]"), ["None yet", True])
        h.given(gps={"has": True, "may": False})
        self.until(pg, own + " === 'Needs your permission'", 10)
        pg.locator("#gp-rows button").tap()
        self.assertIn("allow", pg.evaluate("asked"))
        h.given(gps={"has": True, "seen": 0})
        self.until(pg, own + ".startsWith('Looking for satellites')", 10)
        h.given(gps={"has": True, "seen": 0, "ran_s": 400})
        self.until(pg, own + " === 'No satellites in 7 minutes. If it is the same outside, this tablet has no GPS'", 10)
        h.given(gps={"has": True, "seen": 1})
        self.until(pg, own + ".startsWith('Finding you, 1 satellite so far')", 10)
        h.given(gps={"has": True, "seen": 14, "used": 9, "fix": {"lat": -36.7712, "lon": 175.9021, "alt": 3, "kmh": 22.4, "course": 48, "acc": 4.2}})
        self.until(pg, own + " === '9 satellites, within 4 m'", 10)
        self.until(pg, "document.getElementById('gp-v').textContent === 'This tablet, within 4 m' && gfix && gfix.lat === -36.7712", 10)
        self.assertEqual(pg.evaluate("['gp-ll', 'gp-alt', 'gp-kmh', 'g-pos', 'g-pl-here'].map(i => document.getElementById(i).textContent)"),
                         ["-36.77120, 175.90210", "3 m", "22 km/h (12.1 knots)", "–", "Mark where I am"])
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "position.png"), full_page=True)
        now = h.ask("/api/gps/now")[1]                          # (what the 3D map goes by)
        self.assertEqual((now["state"], now["live"], now["fix"]["lat"], now["fix"]["sats"]), ("connected", True, -36.7712, 9))
        # ... the screen stays on for the map, and only for that
        pg.evaluate("window.lit = null; TropoTab.keepOn = on => { lit = on; }; go('s-sum')")
        self.until(pg, "document.getElementById('u-gps').textContent === 'Position from this tablet' && lit === false", 10)
        pg.evaluate("go('s-gps')")
        self.until(pg, "lit === true", 10)
        pg.evaluate("go('s-pi')")
        self.until(pg, "document.getElementById('tab-gps').textContent === '9 satellites, within 4 m' && lit === false", 10)
        pg.evaluate("go('s-wx')")
        pg.locator("#wx-seg [data-p=tide]").tap()
        self.until(pg, "/^Nearest to you, /.test(document.getElementById('td-where').textContent)", 10)
        # A phone that sends its own: switched on, and put first
        pg.evaluate("go('s-gps')")
        pg.locator("#gp-ph > summary").tap()
        pg.locator("#gp-pon").tap()
        self.until(pg, "document.getElementById('gp-to').textContent === '192.168.1.40' && document.getElementById('gp-port').textContent === '10110'", 10)
        pg.locator("#gp-first").select_option("phone")
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(s.close)
        end = time.monotonic() + 15
        while pg.evaluate("document.getElementById('gp-v').textContent") != "A phone" and time.monotonic() < end:
            s.sendto(b"$GPGGA,031520.00,3700.00000,S,17600.00000,E,1,10,0.8,3.4,M,29.1,M,,\r\n$GPRMC,031520.00,A,3700.00000,S,17600.00000,E,0.0,,291226,,,A\r\n", ("127.0.0.1", 10110))
            time.sleep(0.4)
        self.assertEqual(pg.evaluate("[document.getElementById('gp-v').textContent, document.querySelectorAll('#gp-rows small')[1].textContent]"), ["A phone", "From 127.0.0.1, 10 satellites"])
        self.until(pg, "gfix && gfix.lat === -37 && gfix.lon === 176", 5)
        pg.locator("#gp-phat").fill("not an address!")
        pg.locator("#gp-phat").blur()
        self.until(pg, "document.getElementById('toast').textContent.startsWith('Type an address like')", 5)
        self.assertEqual([b for b in bad if "400" not in b], [])

    def test_gps_status(self):
        """The GPS status page: no line to it with no GPS; the tablet's own, as it waits, hears and has a fix; a satellite tapped; the screen stays on for it; and a radio's GPS
        beside it, which goes first while the position comes from it"""
        import fake_lily
        own = {"has": True, "seen": 2, "ran_s": 60, "stars": [["G", 7, 71, 300, 31, 0], ["G", 30, -1, -1, 24, 0]]}
        h = self.tablet(gps={"has": False})
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S")
        pg.evaluate("window.lit = null; TropoTab.keepOn = on => { lit = on; }")
        pg.locator("nav button[data-s=s-gps]").tap()
        pg.wait_for_timeout(2500)
        self.assertTrue(pg.evaluate("$('g-nowrow').hidden"))
        h.given(gps={"has": True, "may": False})
        self.until(pg, "!$('g-nowrow').hidden && $('g-nowv').textContent === 'Not allowed'", 15)
        pg.locator("#g-nowrow").tap()
        self.until(pg, "$('gn-do').textContent === 'Allow it' && $('gn-stars').hidden && $('gn-nostars').hidden", 10)
        pg.locator("#gn-do").tap()
        self.assertIn("allow", pg.evaluate("asked"))
        h.given(gps=own)
        self.until(pg, "$('gn-word').textContent === 'Looking' && /takes 4 satellites/.test($('gn-why').textContent) && lit === true", 15)
        self.assertEqual(pg.evaluate("[document.querySelectorAll('#gn-sky g[data-k]').length, document.querySelectorAll('#gn-bars button').length, $('gn-who').hidden]"), [1, 2, True])
        h.given(gps={"has": True, "seen": 28, "used": 20, "mode": 3, "vdop": 1.3, "pdop": 1.6, "first_s": 38, "held_s": 412, "stars": fake_lily.STARS,
                     "fix": {"lat": -36.7712, "lon": 175.9021, "alt": 3, "kmh": 22.4, "course": 48, "acc": 4.2}})
        self.until(pg, "$('gn-word').textContent === '3D fix' && $('gn-off').textContent === 'within 4.2 m'", 15)
        said = lambda: pg.evaluate("Object.fromEntries([...$('gn-kv').children].reduce((a, e, i) => (i % 2 ? a[a.length - 1].push(e.textContent) : a.push([e.textContent]), a), []))")     # noqa: E731
        s = said()
        self.assertEqual((s["Position"], s["NZTM"], s["Speed"], s["Satellites"], s["SouthPAN"], s["First fix"], s["Dilution"]),
                         ("-36.77120, 175.90210", "1 859 021 E  5 926 580 N", "22 km/h, NE (48°)", "28 heard, 20 used", "Not in use", "took 38 s, kept for 6 min", "HDOP 0.9, VDOP 1.3: good"))
        self.assertEqual(pg.evaluate("[$('gn-sky').querySelectorAll('.used').length, $('gn-sky').querySelectorAll('.heard').length, $('gn-sky').querySelectorAll('.deaf').length]"), [20, 7, 1])
        pg.locator("#gn-bars button[data-k=E5]").tap()
        self.until(pg, "$('gn-one').textContent === 'Galileo 5: 70° up in the SE, signal 45 (strong), in use' && !!$('gn-sky').querySelector('g[data-k=E5] .pick')", 5)
        pg.locator("#gn-sky g[data-k=S122]").tap()
        self.until(pg, "$('gn-one').textContent === 'SouthPAN 122: 29° up in the NNW, signal 37 (fair)'", 5)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "gps-status.png"), full_page=True)
        self.assertEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        # A radio on the cable, with a position of its own: that is where the position here comes from now
        with fake_lily.FakeLily() as r:
            h.given(usb=[{"name": r.port}])
            self.until(pg, "!$('gn-who').hidden && [...$('gn-who').children].map(b => b.textContent).join() === 'T-Beam Supreme,This tablet'", 40)
            self.assertEqual(pg.evaluate("gnWho"), "tablet")                # (the one that was looked at stays)
            pg.locator("#gn-who button", has_text="T-Beam Supreme").tap()
            self.until(pg, "$('gn-off').textContent === 'within 2.8 m' && $('gn-sky').querySelectorAll('.used').length === 20", 15)
            s = said()
            self.assertEqual((s["Receiver"], s["SouthPAN"], s["Speed"]), ("u-blox M10 SPG 5.10", "Its corrections are in use", "Not moving"))
            r.sky = dict(fake_lily.SKY_NONE)
            self.until(pg, "$('gn-word').textContent === 'Looking' && $('gn-off').offsetParent === null", 15)
            r.sky = {"has": False, "fix": False, "word": "No GPS", "why": "None was found when it started.", "sky": []}        # (a radio without one: only the tablet's is left)
            self.until(pg, "$('gn-who').hidden && gnWho === 'tablet'", 15)
            h.given(usb=[])
        pg.evaluate("go('s-sum')")
        self.until(pg, "lit === false", 10)
        self.assertEqual([b for b in bad if "400" not in b], [])

    def test_the_kestrel_that_isnt_there(self):
        """While it is looked for, Weather > Kestrel says what the tablet hears, and why one that was found didn't connect"""
        h = self.tablet(drop=False, ble_heard=4)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S")
        self.weather(pg, "kes")
        says = "document.getElementById('tab-drop').hidden ? '' : document.getElementById('tab-drop').textContent"
        self.until(pg, "/^No Kestrel DROP nearby yet/.test(%s)" % says, 30)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "kestrel.png"))
        time.sleep(32)                      # (two looks more: it is listened for closely while the page is there)
        with open(os.path.join(self.tmp.name, "ble_looks")) as f:
            looks = f.read()
        self.assertTrue(len(looks) >= 3 and "-" not in looks, looks)
        h.given(drop=True, ble_refuses="The connection failed (133)")
        self.until(pg, "/didn't connect: The connection failed .133./.test(%s)" % says, 40)
        h.given(ble_refuses=None)
        self.until(pg, "document.getElementById('w-drop').textContent === 'D3 - 1234567' && document.getElementById('tab-drop').hidden", 40)
        self.assertEqual(pg.evaluate("document.getElementById('w-t').textContent"), "21.3°")
        self.assertEqual(bad, [])

    def test_what_the_kestrel_says(self):
        """The weather to come by the DROP alone, on its page: it listens at first; with a day of readings it says what they mean, with why, and draws them;
        a touch reads a time off. The readings that come in are kept, and the app says that it is to wake for them"""
        import sqlite3
        import test_foretell
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoKestrel !== 'undefined' && !!S && !!S.bridge.reading")
        self.weather(pg, "kes")
        of = "[...document.querySelectorAll('#wx-kes .card')].filter(c => c.offsetParent).map(c => (c.querySelector('h2') || c.querySelector('.h')).textContent)"
        self.until(pg, "!!tropoKestrel.state() && document.getElementById('kf-head').textContent === 'Listening'", 20)
        self.assertEqual(pg.evaluate(of), ["Kestrel forecast", "Now, at the Kestrel", "Connection"])
        self.assertFalse(pg.locator(".kf-three").is_visible())
        # A day of readings that end in what the pretend DROP measures: 1013.2 hPa, 21.34 and 12.4 degrees
        now = time.time()
        last = 1013.2 - test_foretell.foretell.tide(now)
        day = test_foretell.rows([(30, last + 5), (3, last + 4.4), (0, last)], [(20, 14), (8, 24), (0, 21.34)], [(20, 9), (0, 12.4)], now=now - 330)
        db = sqlite3.connect(os.path.join(h.files, "data", "weather", "kestrel.db"), timeout=20)
        kept = db.execute("SELECT press, temp, dew FROM readings").fetchall()
        db.executemany("INSERT OR IGNORE INTO readings VALUES (?, ?, ?, ?, ?)", [(int(t), *more) for t, *more in day])
        db.commit()
        db.close()
        self.assertTrue(kept and set(kept) == {(1013.2, 21.34, 12.4)}, kept)
        pg.evaluate("tropoKestrel.look()")
        self.until(pg, "document.getElementById('kf-head').textContent === 'Strong wind and rain are coming'", 10)
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.kf-three > div')].map(d => d.innerText.split('\\n').map(x => x.trim()).filter(x => x))"),
                         [["Rain, next 12 hours", "Very likely"], ["Wind", "Strong"], ["Confidence", "High", "30 hours of readings"]])
        self.assertEqual(pg.evaluate("document.querySelector('.kf-head').className"), "kf-head kf-bad")
        why = pg.evaluate("[...document.querySelectorAll('#kf-why li')].map(e => e.textContent)")
        self.assertRegex(why[0], r"^The pressure has fallen 4\.[2-5] hPa in 3 hours$")
        self.assertIn("The air is dry: 21 °C, with a dew point of 12 °C", why)
        self.assertEqual(pg.evaluate(of), ["Kestrel forecast", "Now, at the Kestrel", "Last 24 hours", "Connection"])
        said = "[...document.querySelectorAll('#kf-day .h')].map(e => e.textContent)"
        self.assertEqual(pg.evaluate(said), ["1013.2", "21.3", "12.4"])
        self.assertTrue(pg.evaluate("[...document.querySelectorAll('#kf-day path.l')].every(p => p.getAttribute('d').match(/M/g).length === 1 && p.getAttribute('d').match(/L/g).length > 270)"))
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "kestrel-says.png"), full_page=True)
        # Eight hours ago it was at its warmest
        pg.locator("#kf-day").scroll_into_view_if_needed()
        b = pg.locator("#kf-day svg").nth(1).bounding_box()
        pg.locator("#kf-day svg").nth(1).dispatch_event("pointerdown", {"clientX": b["x"] + 40 + (b["width"] - 92) * 16 / 24, "clientY": b["y"] + 60, "pointerType": "touch", "buttons": 1})
        self.assertRegex(pg.locator("#kf-day .note").inner_text(), r"^At \d+:\d\d")
        self.assertAlmostEqual(float(pg.evaluate(said)[1]), 24, delta=0.3)
        self.assertEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        with open(os.path.join(h.files, "state.json")) as f:
            st = json.load(f)
        self.assertEqual((st["drop"], st["text"]), (True, "Kestrel connected"))
        self.assertEqual(bad, [])

    def test_the_card_as_a_finger_loads_it(self):
        h = self.tablet(cards=[card(os.path.join(self.tmp.name, "card"), (200, 40, 160))])
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof gmap !== 'undefined' && document.getElementById('tab-load-sea') !== null")
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!(gmap && gmap.base)")
        for kind, colour in (("sea", (0x3A, 0x7D, 0x94)), ("aerial", (200, 40, 160))):
            pg.evaluate("k => { document.getElementById('g-' + k).open = true; document.getElementById('tab-load-' + k).click(); }", kind)
            self.until(pg, "gmap.layerId === '%s'" % kind)
            self.until(pg, "[...TropoMap.lib.%s.tiles.values()].some(t => t.img)" % kind.upper())
            for _ in range(40):                         # what is on the glass: the map's own pictures
                time.sleep(0.25)
                im = np.asarray(Image.open(io.BytesIO(pg.locator("#g-mapbox").screenshot())).convert("RGB")).astype(int)
                share = (np.abs(im - np.array(colour)).max(axis=2) < 40).mean()
                if share > (0.02 if kind == "sea" else 0.3):
                    break
            self.assertGreater(share, 0.02 if kind == "sea" else 0.3, "%s isn't on the map: %.3f of it" % (kind, share))
            # (its card's buttons: to load newer ones from the card in the slot, and to take it off. The page's own, for a folder on a computer, isn't for here)
            self.until(pg, "document.getElementById('tab-load-%s').textContent.trim() === 'Load newer'" % kind)
            pg.evaluate("k => { document.getElementById('g-' + k).open = true; }", kind)
            self.assertEqual(pg.evaluate("k => [...document.querySelectorAll('#g-' + k + 'card .btns > *')].filter(b => b.offsetWidth).map(b => b.textContent.trim())", kind), ["Load newer", "Remove"])
        # Closer in than the photos go they stay on the map, enlarged: the closest there is
        at = pg.evaluate("(b => TropoMap.lib.grid((b[1] + b[3]) / 2, (b[0] + b[2]) / 2))(TropoMap.lib.AERIAL.info.box)")
        for r in (4, 1, 0.5):
            pg.evaluate("([x, y, r]) => { Object.assign(gmap.view, { x, y, r }); gmap.dirty = true; gmap.kick(); }", [*at, r])
            time.sleep(1)
            im = np.asarray(Image.open(io.BytesIO(pg.locator("#g-mapbox").screenshot())).convert("RGB")).astype(int)
            share = (np.abs(im - np.array((200, 40, 160))).max(axis=2) < 40).mean()
            self.assertGreater(share, 0.8, "%s m to a dot: %.3f of it is photo" % (r, share))
        self.assertEqual(bad, [])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_a_square_is_read_the_same_in_c(self):
        """tools/sea3d/reader.c, as it is in web/sea3d-wasm.js, against the JavaScript that it takes the place of"""
        with open(os.path.join(TOP, "tools", "sea3d", "reader.c"), "rb") as f:
            made_of = hashlib.sha256(f.read()).hexdigest()
        with open(os.path.join(TOP, "app", "src", "main", "python", "tropotab", "web", "sea3d-wasm.js")) as f:
            self.assertIn(made_of, f.read(400), "reader.c has changed: run tools/sea3d/build.sh")
        made = os.path.join(self.tmp.name, "made")
        os.makedirs(made)
        island(made)
        # What the island hasn't: the shipping lane and the plain map's land and sea, land as a rough shape, nothing at all,
        # nothing but, and the numbers' two ends
        rng = np.random.default_rng(7)
        y, x = np.mgrid[0:js.SIDE, 0:js.SIDE]
        deep = -20 - x * 0.5 - y * 0.1 + rng.normal(0, 0.3, x.shape)
        lane = np.where((x > 200) & (x < 420), 254, 11).astype(np.uint8)
        plain = np.where(x < 100, 251, np.where(x < 200, 252, 1)).astype(np.uint8)
        gone = deep.copy()
        gone[rng.random(x.shape) < 0.02] = np.nan
        gone[:, 300:] = np.nan
        ends = np.where((x // 40 + y // 40) % 2, -298.9, 356.2)
        for name, h, k, level in (("3_900_1", deep, lane, 3), ("3_900_2", gone, lane, 3), ("2_900_1", deep * 0.5, plain, 2), ("4_900_1", deep, plain, 4),
                                  ("7_900_1", deep, np.full(x.shape, 9, np.uint8), 7), ("1_900_1", np.full(x.shape, np.nan), np.zeros(x.shape, np.uint8), 1),
                                  ("1_900_2", np.full(x.shape, 0.0), np.full(x.shape, 1, np.uint8), 1), ("1_900_3", ends, np.full(x.shape, 60, np.uint8), 1)):
            with open(os.path.join(made, "t", name + ".png"), "wb") as f, \
                    mock.patch.multiple(js, STEP=js.STEP + (0.1,) * 6, OFFSET=js.OFFSET + (3000,) * 6):    # (a bigger map's levels too)
                f.write(js.pack(h, k, level))
        r = subprocess.run(["node", os.path.join(HERE, "sea3d_same.js"), os.path.join(made, "t")], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        j = json.loads(r.stdout)
        print("a square: %.1f ms in C, %.1f ms in JavaScript" % (j["c_ms"], j["js_ms"]))
        self.assertGreater(j["squares"], 25)
        for k in ("h", "k", "low", "high", "holes", "again", "base", "up", "the Pi's"):
            self.assertEqual(j["worst"][k], 0, (k, j))
        for k, most, how_many in (("even", 1, 0.002), ("lean", 1, 0.002), ("slow again", 1, 0.004), ("corner", 1, 0.002), ("slope", 2, 0.002)):
            self.assertLessEqual(j["worst"][k], most, (k, j))               # (the last of a number's digits, now and then)
            self.assertLess(j["off"][k], how_many * j["cells"], (k, j))
        self.assertEqual(j["off"]["strays"] + j["off"]["tall"], 0, j)

    def numbers(self, pg):
        """What the 3D map has written on it"""
        self.until(pg, "!sea3d.view.moving && !sea3d.view.missing")
        pg.evaluate("sea3d.labels.when = 0; sea3d.dirty()")
        time.sleep(0.6)
        return set(pg.evaluate("[...sea3d.labels.live.entries()].filter(([k, s]) => !s.out).map(([k]) => k.name ? k.name.replace('\u25b2 ', '') : String(k.d))"))

    def test_the_3d_map_is_the_same_picture(self):
        made = os.path.join(self.tmp.name, "made")
        os.makedirs(made)
        island(made)
        m, v = its_list(made)
        folder = os.path.join(self.tmp.name, "data", "maps", "3d", v)
        os.makedirs(os.path.dirname(folder))
        os.rename(made, folder)
        for path in (os.path.join(folder, "map.json"), os.path.join(self.tmp.name, "island.json")):
            with open(path, "w") as f:
                json.dump(m, f)
        os.environ["TROPO_SEA3D"] = path                # (the map this version wants is this one)
        self.addCleanup(os.environ.pop, "TROPO_SEA3D")
        h = self.tablet()

        def as_the_pi(pg):
            def plain(route):
                r = route.fetch()
                text = r.text()
                for s in OWN:
                    self.assertIn(s, text)
                    text = text.replace(s, "")
                route.fulfill(response=r, body=text)
            pg.route(re.compile(r":\d+/3d$"), plain)
        seen = {}
        for how, before in (("tablet", None), ("pi", as_the_pi)):
            pg, bad = self.page(h, "/3d", before)
            self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.got)")
            # (it opens at Whitianga, which isn't on this map)
            pg.evaluate("Object.assign(sea3d.view.cam, { x: 0, y: 0, dist: 4200, yaw: 0.4, tilt: 0.85 }); sea3d.dirty()")
            self.until(pg, "sea3d.view.land.got >= 5")
            for colours in ("dark", "bright"):
                pg.evaluate("k => document.querySelector(`#hues button[data-k=${k}]`).click()", colours)
                time.sleep(0.3)
                self.until(pg, "(() => { const v = sea3d.view, T = v.land; return !v.missing && !v.moving && !(T.todo && T.todo.length) && !T.asking && !T.job; })()")
                time.sleep(0.5)
                im = Image.open(io.BytesIO(pg.screenshot())).convert("RGB").crop((20, 340, 700, 1000))
                seen[how, colours] = np.asarray(im.resize((im.width // 4, im.height // 4), Image.BOX)).astype(int)
                if os.environ.get("KEEP"):
                    im.save(os.path.join(os.environ["KEEP"], "%s-%s.png" % (how, colours)))
            if how == "tablet":
                # A depth over 50 m, and a top deeper than 60, only right in
                look = "([x, y, dist]) => { Object.assign(sea3d.view.cam, { x, y, z: -40, dist, yaw: 0, tilt: 0.3 }); sea3d.dirty(); }"
                pg.evaluate(look, [600, -700, 3000])
                self.assertEqual(self.numbers(pg) & {"31.5", "50.9", "51.2", "Low Top", "Deep Top"}, {"31.5", "50.9", "Low Top"})
                for d, way, name in ((51.2, -1.2, "51.2"), (61.1, -1.5, "Deep Top"), (60.9, -0.2, "Low Top")):
                    pg.evaluate(look, [*deep(d, way), 1000])
                    self.assertIn(name, self.numbers(pg))
                # With less room than the picture needs it still comes to rest: squares aren't let go and fetched again for ever
                pg.evaluate("sea3d.view.land.keep = 6; sea3d.view.cam.dist = 2500; sea3d.dirty()")
                time.sleep(3)
                got = pg.evaluate("sea3d.view.land.got")
                for _ in range(8):
                    pg.evaluate("sea3d.dirty()")
                    time.sleep(0.15)
                self.assertLessEqual(pg.evaluate("sea3d.view.land.got") - got, 1)
                self.assertEqual(pg.evaluate("[sea3d.view.missing, sea3d.view.land.todo.length]"), [0, 0])
                v = pg.evaluate("({drawn: sea3d.view.count, on: sea3d.view.land.tiles.filter(t => t.on).length, as: [...new Set(sea3d.view.land.tiles.filter(t => t.on && t.used >= "
                                "sea3d.view.land.frame - 1).map(t => t.on.as))]})")
                self.assertGreater(v["drawn"], 4, v)
                self.assertEqual(len(v["as"]), 1, v)
                self.assertTrue(v["as"][0].startswith("Bright,"), v)
                self.assertTrue(pg.evaluate("sea3d.view.land.tiles.filter(t => t.h).every(t => t.quick)"), "not read by the C")
            self.assertEqual(bad, [])
        for colours in ("dark", "bright"):
            a, b = seen["tablet", colours], seen["pi", colours]
            self.assertGreater(a.std(), 12, "there is nothing on it")
            off = np.abs(a - b).mean()
            self.assertLess(off, 6, "%s: %.1f of 255 from the Pi's picture on the whole" % (colours, off))

    def test_tracks_on_the_3d_map(self):
        """They have a button of their own there: shown or not, the line behind you cleared, a day deleted, and all of them, from the GPS page too. What is somewhere else stays"""
        made = os.path.join(self.tmp.name, "made")
        os.makedirs(made)
        island(made)
        m, v = its_list(made)
        folder = os.path.join(self.tmp.name, "data", "maps", "3d", v)
        os.makedirs(os.path.dirname(folder))
        os.rename(made, folder)
        for path in (os.path.join(folder, "map.json"), os.path.join(self.tmp.name, "island.json")):
            with open(path, "w") as f:
                json.dump(m, f)
        with mock.patch.dict(os.environ, TROPO_SEA3D=path):
            h = self.tablet()
        pg, bad = self.page(h, "/3d")
        self.until(pg, "!!(window.sea3d && sea3d.view && sea3d.view.land.got && sea3d.wake)")
        import gps_store
        db = gps_store.Store(os.path.join(h.files, "data", "gps", "gps.db"))
        self.addCleanup(db.close)
        noon = lambda ago: time.mktime(time.localtime()[:2] + (time.localtime()[2] - ago, 12, 0, 0, 0, 0, -1))                  # noqa: E731
        for ago, east in ((1, 0), (2, 300), (3, 400000)):        # (the last is nowhere near)
            lat, lon = pg.evaluate("x => Geo.toLL(SCENE.cx + x, SCENE.cy)", east)
            db.add_points([{"lat": lat + 0.0001 * i, "lon": lon, "time": int(noon(ago) + 10 * i), "alt": 3, "seg": i == 0} for i in range(40)])
        days = lambda: [d["day"] for d in h.ask("/api/gps")[1]["days"]]                                                          # noqa: E731
        kept = days()
        self.assertEqual(len(kept), 3)
        rows = "[...document.querySelectorAll('#trk-days > div')].map(r => r.classList.contains('ask') ? r.textContent : r.querySelector('b').textContent + ': ' + r.querySelector('button').textContent)"
        lines = "[sea3d.wake.old, sea3d.wake.new].map(l => l.data ? l.data.length / 6 : 0)"
        pg.locator("#trkon").tap()
        self.until(pg, "document.querySelectorAll('#trk-days > div').length === 2")
        names = [r.split(": ")[0] for r in pg.evaluate(rows)]
        self.assertEqual(names[0], "Yesterday")
        self.assertEqual(pg.evaluate(rows), [n + ": Delete" for n in names])
        self.until(pg, "%s[0] === 78" % lines)
        # Where you have been since: a line, and its own row, which is only the page's
        pg.evaluate("for (let i = 0; i < 30; i++) sea3d.wake.at(8 * i, 5 * i, i === 0, Date.now() / 1000 - 90 + 3 * i); sea3d.wake.list()")
        self.assertEqual(pg.evaluate(rows), ["The line behind you: Clear"] + [n + ": Delete" for n in names])
        self.until(pg, "%s[1] === 29" % lines)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "3d-tracks.png"))
        pg.locator("#trk-days button", has_text="Clear").tap()
        self.until(pg, "%s[1] === 0" % lines)
        self.assertEqual(pg.evaluate(rows), [n + ": Delete" for n in names])
        # Not shown, and shown again
        pg.locator("#s-track").tap()
        self.assertEqual(pg.evaluate("[sea3d.wake.old.shown(), JSON.parse(localStorage.getItem(Object.keys(localStorage).find(k => /\"track\":/.test(localStorage.getItem(k))))).show.track]"), [False, False])
        pg.locator("#s-track").tap()
        # A day, asked about first
        pg.locator("#trk-days button", has_text="Delete").first.tap()
        self.assertTrue(pg.evaluate(rows)[0].startswith("Delete yesterday's track? It goes from the tablet now, and from the radio the next time it is connected."), pg.evaluate(rows))
        self.assertFalse(pg.locator("#trk-all").is_visible())
        pg.locator("#trk-days button", has_text="Keep it").tap()
        self.assertEqual(pg.evaluate(rows), [n + ": Delete" for n in names])
        pg.locator("#trk-days button", has_text="Delete").first.tap()
        pg.locator("#trk-days .ask button", has_text="Delete").tap()
        self.until(pg, "document.querySelectorAll('#trk-days > div').length === 1")
        self.assertEqual(days(), [d for d in kept if d != kept[0]])
        # All that are on this map, with the line behind you
        pg.evaluate("for (let i = 0; i < 30; i++) sea3d.wake.at(8 * i, 5 * i, i === 0, Date.now() / 1000 - 90 + 3 * i); sea3d.wake.list()")
        pg.locator("#trk-all").tap()
        pg.locator("#trk-days .ask button", has_text="Delete").tap()
        self.until(pg, "!document.querySelectorAll('#trk-days > div').length && %s.join() === '0,0'" % lines)
        self.assertEqual(days(), [kept[2]])
        self.assertTrue(pg.evaluate("document.getElementById('trks').textContent").strip().startswith("Show tracks on the mapNo track is saved on this map."))
        # One sheet at a time, and a tap on the map shuts it
        for b, sheet in (("#open", "panel"), ("#mineon", "mine"), ("#trkon", "trks")):
            pg.locator(b).tap()
            self.assertEqual(pg.evaluate("['panel', 'mine', 'trks'].filter(k => !document.getElementById(k).hidden)"), [sheet])
        pg.locator("#map").tap(position={"x": 300, "y": 300})
        self.until(pg, "['panel', 'mine', 'trks'].every(k => document.getElementById(k).hidden) && document.getElementById('trkon').getAttribute('aria-expanded') === 'false'")
        self.assertIsNone(pg.evaluate("document.querySelector('#panel #s-track')"))
        # It is told that you stay where you are, until you are seen to go; and while you stay there is no line
        seen = h.ask("/api/gps/now")[1]
        self.assertNotIn("stays", seen["fix"] or {})
        pg.evaluate("""() => { const at = Geo.toLL(SCENE.cx, SCENE.cy), ask = window.fetch; let n = 0; window.stays = true;
          window.fetch = (u, o) => String(u).includes("/api/gps/now") ? Promise.resolve(new Response(JSON.stringify({ state: "connected", live: true, age: 0,
            fix: { lat: at[0] + 0.0001 * ++n, lon: at[1], speed_kmh: 4, course: 0, sats: 9, hdop: 1, stays: window.stays } }), { headers: { "Content-Type": "application/json" } })) : ask(u, o); }""")
        self.until(pg, "!!(sea3d.radio && sea3d.radio.fix && sea3d.radio.fix.stays)" if pg.evaluate("!!sea3d.radio") else "true")
        time.sleep(4)
        self.assertEqual(pg.evaluate("sea3d.wake.tail.length"), 0)
        pg.evaluate("window.stays = false")
        self.until(pg, "sea3d.wake.tail.length >= 3", 20)
        self.assertEqual(bad, [])


@unittest.skipUnless((sync_playwright or os.environ.get("CI")) and shutil.which("node"), "needs playwright and node")
class StarFix(Pages):
    """More > Star fix, with somebody who turns and lifts the tablet as it asks (fake_tablet.py), under the sky that was over a place at a time"""
    HERE_ = (-36.75, 175.8)

    def setUp(self):
        super().setUp()
        p = mock.patch.dict(os.environ, {"TROPOTAB_LEAN_" + n.upper().replace("-", "_"): os.path.join(HERE, "..", "app", "src", "main", "assets", n + ".lean") for n in ("new-zealand", "world")})
        p.start()
        self.addCleanup(p.stop)

    def night(self, level, side, where=None, **kw):
        poses = json.loads(subprocess.run(["node", os.path.join(HERE, "star_try.js"), "poses", level, side, *map(str, where or self.HERE_)], capture_output=True, text=True, check=True).stdout)
        return dict({"poses": poses, "takes": 0.3, "hand": 0.5}, **kw)

    def did(self, h):
        """What the camera was told"""
        with open(os.path.join(h.files, "stars_did")) as f:
            return f.read().split("\n")[:-1]

    def begun(self, h, level, side, button="#sf-start"):
        pg, bad = self.page(h, "/", lambda c: c.add_init_script(STAR_STUB), size=(601, 914))
        self.until(pg, "typeof tropoStar !== 'undefined' && !!S", 30)
        pg.evaluate("go('s-more')")
        pg.locator("#s-more a[data-go=s-star]").tap()
        self.until(pg, "!!tropoStar.state().S", 10)
        pg.locator("#sf-level [data-v=%s]" % level).tap()
        pg.locator("#sf-side [data-v=%s]" % side).tap()
        pg.locator(button).tap()
        self.until(pg, "tropoStar.busy", 5)
        return pg, bad

    def test_fix(self):
        """High, with the front camera: it says it can look for half a second and can't, and its chip has 40 faults that look like stars. The place comes out all
        the same, is on the GPS page's map with how sure it is, is kept with its photos, and goes when it is told to"""
        import random
        rnd = random.Random(5)
        h = self.tablet(own=True, os=True, online=False, stars=self.night("high", "front", really=2e8, faults=[[rnd.randrange(30, 2530), rnd.randrange(30, 1890)] for _ in range(40)]))
        pg, bad = self.begun(h, "high", "front")
        said, t = [], time.monotonic()
        while pg.evaluate("tropoStar.busy") and time.monotonic() - t < 200:
            w = pg.evaluate("document.getElementById('sr-say').textContent")
            if not said or said[-1] != w:
                said.append(w)
            self.assertFalse(w.startswith("No fix"), pg.evaluate("document.getElementById('star-run').innerText"))
            time.sleep(0.1)
        for w in ("Lay the tablet on its back", "Turn it a quarter turn", "Put the book under the camera end", "Put the book under a long side"):
            self.assertIn(w, said)
        r = pg.evaluate("tropoStar.state().shown.f.result")
        km = pg.evaluate("([lat, lon]) => StarFix.kmBetween(tropoStar.state().shown.f.result, { lat, lon })", list(self.HERE_))
        self.assertLess(km, 1.6, r)
        self.assertLess(r["within"], 2.6)
        self.assertEqual(r["photos"], 6)
        did = self.did(h)
        self.assertIn("set 125000000 1600 0", did)                       # (half a second, then a quarter of that)
        self.assertEqual(did[-1], "close")
        self.until(pg, "document.querySelectorAll('#sf-photos img').length === 6 && [...document.querySelectorAll('#sf-photos img')].slice(0, 2).every(i => i.naturalWidth > 200)", 20)
        self.assertRegex(pg.locator("#sf-card").inner_text(), r"36° 4\d\.\d' S, 175° 4\d\.\d' E[\s\S]*19 times out of 20[\s\S]*quarter|36° 4\d\.\d' S")
        # A rough place first, and that put right by how gravity leans there: on the Coromandel to the north and the west by some 250 m
        self.assertAlmostEqual(math.hypot(*r["plumb"]), 250, delta=60)
        self.assertAlmostEqual(pg.evaluate("(r => StarFix.kmBetween(r, r.rough) * 1000)(tropoStar.state().shown.f.result)"), math.hypot(*r["plumb"]), delta=3)
        self.assertRegex(pg.locator("#sf-why").inner_text(), r"would have moved the fix by (200|250|300) m\. That is taken off")
        self.until(pg, "document.querySelectorAll('#sf-list a').length === 1", 10)
        # On the map: where it says, as large as it is sure
        pg.locator("#sf-map").tap()
        self.until(pg, "cur === 's-gps' && !!gmap && !document.querySelector('.sf-pin').hidden", 10)
        time.sleep(1.2)
        at = pg.evaluate("(() => { const r = document.querySelector('.sf-pin i').getBoundingClientRect(), m = document.getElementById('g-mapbox').getBoundingClientRect(); return [r.left + r.width / 2 - m.left - m.width / 2, r.top + r.height / 2 - m.top - m.height / 2, r.width / 2 * gmap.view.r / 1000]; })()")
        self.assertLess(abs(at[0]) + abs(at[1]), 6, at)
        self.assertAlmostEqual(at[2], r["within"], delta=0.1)
        self.assertIn("Star fix", pg.locator(".sf-pin span").inner_text())
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "star-map.png"))
        # A High one has measured the tilt chip, for those after it
        st = h.ask("/api/tab/star")[1]
        self.assertEqual((st["gain"]["front"]["by"], st["open"], len(st["fixes"])), (270, None, 1))
        self.assertLess(max(st["gain"]["front"]["sd"][k] for k in (0, 1, 3)), 0.004)
        # And away with it
        pg.evaluate("go('s-star')")
        pg.locator("#sf-drop").tap()
        pg.locator("#ask-ok").tap()
        self.until(pg, "document.getElementById('sf-card').hidden && !document.querySelector('#sf-list a') && document.querySelector('.sf-pin').hidden", 10)
        self.assertEqual(h.ask("/api/tab/star")[1]["fixes"], [])
        self.assertEqual([b for b in bad if "400" not in b], [])           # (400: there is no clock to ask, and half a second was too long)

    def test_abroad(self):
        """Under the Himalaya, where a plumb line leans more than nearly anywhere: put right by the world's map of that, and said so"""
        where = (27.71, 85.32)
        h = self.tablet(own=True, os=True, online=False, stars=self.night("medium", "front", where))
        pg, bad = self.begun(h, "medium", "front")
        self.until(pg, "!tropoStar.busy && !!tropoStar.state().shown", 90)
        r = pg.evaluate("tropoStar.state().shown.f.result")
        km = "([lat, lon]) => StarFix.kmBetween(tropoStar.state().shown.f.result%s, { lat, lon })"
        self.assertLess(pg.evaluate(km % "", list(where)), min(3, r["within"]), r)
        self.assertAlmostEqual(math.hypot(*r["plumb"]), 1660, delta=70)
        self.assertIs(r["coarse"], True)
        self.assertRegex(pg.locator("#sf-why").inner_text(), r"would have moved the fix by 1\.[67] km\. That is taken off, by a map of the whole world, which is coarser than New Zealand's own\.")

    def test_second_reading(self):
        """A whole reading more at the same spot, asked for under the first one's fix: the two averaged, surer than either, and kept as a fix of its own"""
        h = self.tablet(own=True, os=True, online=False, stars=self.night("low+low", "front", goes_on=True))
        pg, bad = self.begun(h, "low", "front")
        fix = "tropoStar.state().shown.f"
        for n in (1, 2):
            self.until(pg, "!tropoStar.busy && !!tropoStar.state().shown && (%s.result.readings || [1]).length === %d" % (fix, n), 90)
            if n == 1:
                one = pg.evaluate(fix)
                self.assertEqual(pg.locator("#sf-more").inner_text(), "Take a second reading")
                time.sleep(1.1)                                 # (a fix goes by the second it was begun in)
                pg.evaluate("document.querySelector('#sf-level [data-v=super]').click()")                    # (it goes by what the first one was)
                pg.locator("#sf-more").tap()
                self.until(pg, "tropoStar.busy", 5)
                self.assertEqual(pg.evaluate("document.getElementById('sr-n').textContent"), "Star fix, reading 2")
        two = pg.evaluate(fix)
        a, b = two["result"]["readings"]
        self.assertEqual((two["level"], a["photos"], b["photos"], two["result"]["photos"]), ("low", 2, 2, 4))
        self.assertAlmostEqual(a["lat"], one["result"]["lat"], places=6)
        self.assertNotAlmostEqual(a["lat"], b["lat"], places=5)
        self.assertLess(min(a["lat"], b["lat"]), two["result"]["lat"])
        self.assertLess(two["result"]["lat"], max(a["lat"], b["lat"]))
        self.assertLess(two["result"]["within"], one["result"]["within"])
        self.assertLess(pg.evaluate("([lat, lon]) => StarFix.kmBetween(%s.result, { lat, lon })" % fix, list(self.HERE_)), two["result"]["within"])
        self.assertRegex(pg.locator("#sf-why").inner_text(), r"^The average of 2 readings, 4 photos in all\. They came out [\d.]+ (m|km) apart\.")
        self.assertEqual(pg.locator("#sf-more").inner_text(), "Take another reading")
        if os.environ.get("KEEP"):
            pg.locator("#sf-card").screenshot(path=os.path.join(os.environ["KEEP"], "star-twice.png"))
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "star-page.png"), full_page=True)
        self.assertEqual([f["photos"] for f in h.ask("/api/tab/star")[1]["fixes"]], [2, 2])
        # Opened again later, it is as it was
        pg.locator("#sf-shut").tap()
        pg.locator("#sf-list a").first.tap()
        self.until(pg, "!document.getElementById('sf-card').hidden && /^The average of 2 readings/.test(document.getElementById('sf-why').textContent)", 10)
        self.assertEqual([b for b in bad if "400" not in b], [])

    def test_settings(self):
        """All of it by hand: how long each look is, how sensitive, for how long in all, and by how much the clock is ahead, which moves the place a quarter of
        a degree of longitude to the minute. They are there again the next time"""
        h = self.tablet(own=True, os=True, online=False, stars=self.night("low", "front"))
        pg, bad = self.page(h, "/", lambda c: c.add_init_script(STAR_STUB), size=(601, 914))
        self.until(pg, "typeof tropoStar !== 'undefined' && !!S", 30)
        pg.evaluate("go('s-star')")
        self.until(pg, "!!tropoStar.state().S", 10)
        pg.locator("#sf-adv summary").tap()
        self.assertEqual(pg.evaluate("[...document.getElementById('sf-o-exp').options].map(o => o.textContent)"), ["Automatic", "1/2 s", "1/4 s", "1/8 s", "1/16 s", "1/30 s"])
        for k, v in (("exp", "0.25"), ("iso", "800"), ("long", "4")):
            pg.locator("#sf-o-" + k).select_option(v)
        pg.locator("#sf-o-ahead").fill("60")
        pg.locator("#sf-o-ahead").blur()
        pg.locator("#sf-o-beep").tap()
        pg.locator("#sf-level [data-v=low]").tap()
        self.assertIn("Looks for 1/4 s at a time, and adds 16 looks up", pg.locator("#sf-cam").inner_text())
        self.assertIn("Your own correction of 60 s is used", pg.locator("#sf-clock").inner_text())
        self.assertEqual(pg.locator("#sf-adv-v").inner_text(), "Changed")
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "star-settings.png"), full_page=True)
        pg.locator("#sf-start").tap()
        self.until(pg, "tropoStar.busy", 5)
        self.until(pg, "!tropoStar.busy && !!tropoStar.state().shown", 90)
        self.assertIn("set 250000000 800 0", self.did(h))
        self.assertIn("look 0 of 16", self.did(h))
        r = pg.evaluate("tropoStar.state().shown.f.result")
        self.assertAlmostEqual(r["lon"], self.HERE_[1] + 60 * 360.9856 / 86400, delta=0.1)
        self.assertAlmostEqual(r["lat"], self.HERE_[0], delta=0.1)
        self.assertIn("corrected by the 60 s you gave", pg.locator("#sf-card").inner_text())
        pg, bad = self.page(h, "/", lambda c: c.add_init_script(STAR_STUB), size=(601, 914))
        self.until(pg, "typeof tropoStar !== 'undefined' && !!S", 30)
        pg.evaluate("go('s-star')")
        self.until(pg, "!!tropoStar.state().S", 10)
        self.assertEqual(pg.evaluate("['exp', 'iso', 'long', 'ahead'].map(k => document.getElementById('sf-o-' + k).value).concat(document.getElementById('sf-o-beep').checked)"), ["0.25", "800", "4", "60", False])

    def test_practice(self):
        """Indoors: the camera's rows are longer than Android says, which is put right; the made-up sky's place comes out; and nothing of it is kept"""
        night = self.night("medium", "back", size=[2592, 1944], written=2624)
        for p in night["poses"]:
            del p["dots"], p["ms"]
        h = self.tablet(own=True, os=True, online=False, stars=night)
        pg, bad = self.begun(h, "medium", "back", "#sf-try")
        self.until(pg, "!tropoStar.busy || /^No fix/.test(document.getElementById('sr-say').textContent)", 120)
        self.assertFalse(pg.evaluate("tropoStar.busy"), pg.evaluate("document.getElementById('star-run').innerText"))
        text = pg.locator("#sf-card").inner_text()
        self.assertRegex(text, r"Practice done[\s\S]*over Whitianga\. The answer came out [\d.]+ (m|km) from it")
        self.assertLess(pg.evaluate("StarFix.kmBetween(tropoStar.state().shown.f.result, { lat: -36.8333, lon: 175.7 })"), 9)
        self.until(pg, "(i => !!i && i.naturalWidth > 1000)(document.querySelector('#sf-photos .sf-lit'))", 10)
        self.assertEqual(pg.evaluate("(i => i.naturalHeight > i.naturalWidth)(document.querySelector('#sf-photos .sf-lit'))"), True)           # (upright, as the tablet stands)
        self.assertIn("rows 2624", self.did(h))
        self.assertEqual(h.ask("/api/tab/star")[1]["fixes"], [])
        self.assertEqual(bad, [])

    def test_cloud(self):
        """No stars: it says so, after it has looked for longer. And Stop lets go of the camera, and keeps nothing"""
        h = self.tablet(own=True, os=True, online=False, stars={"poses": [{"felt": [0.1, -0.1, 9.79], "dots": []}], "takes": 0.2})
        pg, bad = self.begun(h, "low", "front")
        self.until(pg, "/^No fix/.test(document.getElementById('sr-say').textContent)", 90)
        self.assertRegex(pg.locator("#sr-more").inner_text(), r"Only \d stars were seen")
        pg.locator("#sr-stop").tap()
        self.until(pg, "!tropoStar.busy && document.getElementById('star-run').hidden", 5)
        # Its photos are kept, to see why
        self.assertRegex(pg.locator("#sf-card").inner_text(), r"No fix[\s\S]*Only \d stars were seen[\s\S]*dots, none named")
        kept = h.ask("/api/tab/star")[1]["fixes"]
        self.assertEqual([f["result"] for f in kept], [None])
        pg.locator("#sf-start").tap()
        self.until(pg, "/^(Lay the|Hold still)/.test(document.getElementById('sr-say').textContent)", 20)
        pg.locator("#sr-stop").tap()
        self.until(pg, "!tropoStar.busy", 20)
        time.sleep(0.5)
        self.assertEqual(self.did(h)[-1], "close")
        self.assertEqual([f["id"] for f in h.ask("/api/tab/star")[1]["fixes"]], [kept[0]["id"]])


# The app's window with its recorder in it (Recorder.java): Android's question is answered by the page's own "says"
FILM_STUB = """window.asked = []; window.says = "yes"; window.TropoTab = Object.fromEntries('allow askCable settings keepOn dim save install quit close browser browse'.split(' ').map(n => [n, () => { asked.push(n); return n === 'browser'; }]));
  Object.assign(TropoTab, { rec: { on: false }, record(v) { asked.push("record " + v); setTimeout(() => { if (says === "yes") { TropoTab.rec = { on: true, from: Date.now() }; } else TropoTab.rec = { on: false }; tropoTab.records(); }, 80); },
    recordEnd() { TropoTab.rec = { on: false, last: "Screen 2026-12-30 21.31.05.mp4" }; }, recording() { const r = TropoTab.rec; return JSON.stringify(r.on ? { on: true, seconds: Math.floor((Date.now() - r.from) / 1000) + 71 } : r); },
    screenshot() { asked.push("shot " + document.getElementById("cap").hidden); setTimeout(() => tropoTab.pictured("Screenshot 2026-12-30 21.30.00.png", null), 50); } });"""


@unittest.skipUnless(sync_playwright or os.environ.get("CI"), "needs playwright")
class ScreenFilm(Pages):
    def test_recorder(self):
        """At the top of every page: a screenshot and a film of the screen, next to each other. While a film is taken the button is its clock, on whichever page, and ends
        it; then it can be seen, saved to Downloads and deleted. No other device sees any of it"""
        h = self.tablet(own=True, os=True, online=False)
        folder = os.path.join(h.files, "data", "screen")
        os.makedirs(folder, exist_ok=True)
        film, shot = "Screen 2026-12-30 21.31.05.mp4", "Screenshot 2026-12-30 21.30.00.png"
        with open(os.path.join(folder, film), "wb") as f:
            f.write(b"\0\0\0\x18ftypmp42" + bytes(2_400_000))
        Image.new("RGB", (800, 1280), (30, 90, 60)).save(os.path.join(folder, shot))
        for wide, high in ((601, 914), (1000, 577)):
            pg, bad = self.page(h, "/", lambda c: c.add_init_script(FILM_STUB), size=(wide, high))
            self.until(pg, "typeof tropoScreen !== 'undefined' && !!S", 30)
            b = pg.locator("#cap-b")
            at = b.bounding_box()
            self.assertGreaterEqual(min(at["width"], at["height"]), 44)
            self.assertGreater(at["x"], wide - 90)
            b.tap()
            two = [pg.locator(q).bounding_box() for q in ("#cap-shot", "#cap-film")]
            self.until(pg, "document.querySelectorAll('#cap-list a').length === 2", 10)
            self.assertRegex(pg.locator("#cap-list").inner_text(), r"Recording, 3\d Dec[\s\S]*2\.4 MB|Screenshot")
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "cap-sheet-%d.png" % wide))
            self.assertEqual(two[0]["y"], two[1]["y"])
            # Android is told no: nothing happens
            pg.evaluate("says = 'no'")
            pg.locator("#cap-film").tap()
            time.sleep(0.4)
            self.assertEqual((pg.evaluate("asked.filter(a => /record/.test(a))"), pg.locator("#cap").is_visible(), b.inner_text().strip()), (["record false"], False, ""))
            # Yes, and with a voice: the clock runs over other pages too
            pg.evaluate("says = 'yes'")
            b.tap()
            pg.locator("#cap-voice").tap()
            pg.locator("#cap-film").tap()
            self.until(pg, "/1:1\\d\\s+Stop/.test(document.getElementById('cap-b').textContent)", 5)
            self.assertEqual(pg.evaluate("asked.filter(a => a !== 'keepOn').pop()"), "record true")
            pg.evaluate("go('s-gps')")
            self.assertTrue(b.is_visible())
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "cap-on-%d.png" % wide))
            b.tap()
            self.until(pg, "!document.getElementById('cap-view').hidden && !!document.querySelector('#cap-view video')", 5)
            self.assertEqual(pg.evaluate("[document.querySelector('#cap-view video').getAttribute('src'), document.querySelector('#cap-view a').download]"), ["/screen/Screen%202026-12-30%2021.31.05.mp4", film])
            # The tablet's own Back shuts it; the voice is remembered
            self.assertTrue(pg.evaluate("tropoTab.back()"))
            self.assertFalse(pg.locator("#cap-view").is_visible())
            b.tap()
            self.assertTrue(pg.locator("#cap-voice").is_checked())
            pg.locator("#cap-voice").tap()
            # A screenshot is taken without the question over it
            pg.locator("#cap-shot").tap()
            self.until(pg, "(i => !!i && i.naturalWidth === 800)(document.querySelector('#cap-view img'))", 5)
            self.assertIn("shot true", pg.evaluate("asked"))
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "cap-view-%d.png" % wide))
            pg.locator("#cv-x").tap()
            self.assertEqual([x for x in bad if "video" not in x.lower() and "media" not in x.lower()], [])
        r = h.ask("/api/tab/screen")[1]["files"]
        self.assertEqual(sorted((f["name"], f["kind"]) for f in r), [(film, "mp4"), (shot, "png")])
        pg.locator("#cap-b").tap()
        pg.locator("#cap-list a", has_text="Screenshot").tap()
        pg.locator("#cap-view .danger").tap()
        pg.locator("#ask-ok").tap()
        self.until(pg, "document.getElementById('cap-view').hidden", 5)
        self.assertEqual(sorted(os.listdir(folder)), [film])
        # In another browser there is neither the button nor any of it
        for bad in ("../tab.json", "Screen.mp4", ".."):
            self.assertNotEqual(h.ask("/api/tab/screen", {"delete": bad})[0], 200)
        pg, _ = self.page(h, "/", size=(601, 914))
        self.until(pg, "!!S", 30)
        self.assertEqual(pg.locator("#cap-b").count(), 0)


CLAUDE_STUB = """Object.assign(window.TropoTab, { claude() { asked.push("claude"); }, keepOn(yes) { TropoTab.lit = yes; } });"""


@unittest.skipUnless(sync_playwright or os.environ.get("CI"), "needs playwright")
class ClaudeIn(Pages):
    """More > Claude (web/tab-claude.js) on the tablet, and the same page as Claude's window has it, in another browser. What the door lets by is test_claude.py's"""

    def window(self, code):
        """Claude's window in a computer's browser, let in with the code"""
        c = self.browser.new_context(viewport={"width": 1280, "height": 800})
        self.addCleanup(c.close)
        w, bad = c.new_page(), []
        w.on("pageerror", lambda e: bad.append(str(e)))
        w.goto("http://127.0.0.1:8081/")
        w.fill("input[name=code]", code)
        w.click("button")
        self.until(w, "typeof tropoClaude !== 'undefined' && tropoClaude.state().me === 'claude' && !!document.getElementById('cw-win')", 30)
        return w, bad

    @staticmethod
    def ask(w, path, body):
        """Claude's window asks for something; what came of it is in window.came"""
        w.evaluate("([path, body]) => { window.came = null; api(path, { body }).then(() => { came = 'done'; }, e => { came = e.message; }); return 0; }", [path, body])

    def keep(self, pg, name):
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "claude-%s.png" % name))

    def test_claude(self):
        h = self.tablet()
        pg, bad = self.page(h, "/", lambda c: c.add_init_script(CLAUDE_STUB))
        self.until(pg, "typeof tropoClaude !== 'undefined' && !!S && !!tropoClaude.state().V", 30)
        pg.evaluate("go('s-more')")
        pg.locator('#s-more a[data-go="s-claude"]').tap()
        self.assertEqual(pg.evaluate("[cur, $('ttl').textContent, TropoTab.lit]"), ["s-claude", "Claude", False])
        # Claude itself: in the tablet's web browser
        pg.locator("#cw-open").tap()
        self.assertIn("claude", pg.evaluate("asked"))
        self.assertFalse(pg.locator("#cw-line").is_visible())
        # Let in for so long: the address and the code for the computer, a line over every page, and the screen stays on
        pg.locator('#cw-long [data-m="30"]').tap()
        pg.locator("#cw-on").tap()
        self.until(pg, "/^\\d{6}$/.test($('cw-code').textContent)", 5)
        self.keep(pg, "on")
        self.assertEqual(pg.locator("#cw-addr").inner_text(), "http://127.0.0.1:8081")
        self.assertRegex(pg.locator("#cw-here").inner_text(), r"^Nobody has come in yet\. It is out again at \d+:\d\d")
        pg.evaluate("go('s-sum')")
        self.until(pg, "!$('cw-line').hidden && TropoTab.lit === true", 5)
        self.assertRegex(pg.locator("#cw-line").inner_text(), r"Claude is let in, until \d+:\d\d")
        w, wbad = self.window(pg.locator("#cw-code").text_content())
        self.assertEqual(w.title(), "Claude's window - Tropo Tab")
        self.until(pg, "/Claude is working this tablet/.test($('cw-line').textContent)", 5)
        # It asks: a box over the page that is open, with all of what it is, and nothing is done till it has its answer
        pg.evaluate("go('s-gps')")
        self.ask(w, "/api/places", {"lat": -370084000, "lon": 1758440000, "name": "Good anchorage", "kind": "spot", "note": "Out of the <b>northerly</b>"})
        self.until(pg, "!$('cw-ask').hidden", 5)
        self.assertTrue(pg.evaluate("$('cw-yes').disabled && $('cw-no').disabled && $('cw-all').disabled"))            # (a finger that was on its way elsewhere)
        pg.evaluate("$('cw-yes').disabled = false; $('cw-yes').click()")
        self.assertTrue(pg.locator("#cw-ask").is_visible())
        self.assertEqual(pg.locator("#cw-q").inner_text(), "Claude wants to put a place on the map.")
        self.assertEqual(pg.evaluate("[...$('cw-what').children].map(e => e.textContent)"), ["Position", "-37.00840, 175.84400", "Name", "Good anchorage", "Kind", "spot", "Note", "Out of the <b>northerly</b>"])
        self.until(w, "/The tablet is asking: put a place on the map/.test($('cw-says').textContent)", 5)
        self.until(pg, "!$('cw-no').disabled", 3)
        self.keep(pg, "asks")
        self.keep(w, "window")
        for q in ("#cw-no", "#cw-yes", "#cw-all"):
            self.assertGreaterEqual(pg.locator(q).bounding_box()["height"], 46, q)
        self.assertIsNone(w.evaluate("came"))
        pg.locator("#cw-yes").tap()
        self.until(w, "came", 5)
        self.assertEqual((w.evaluate("came"), pg.locator("#cw-ask").is_visible()), ("done", False))
        self.assertEqual([p["name"] for p in h.ask("/api/places")[1]["places"]], ["Good anchorage"])
        # What is asked each time has no answer for all of them; and the tablet's Back is a no
        self.ask(w, "/api/chat", {"text": "Hello"})
        self.until(pg, "!$('cw-ask').hidden && !$('cw-no').disabled", 5)
        self.assertFalse(pg.locator("#cw-all").is_visible())
        self.assertTrue(pg.evaluate("tropoTab.back()"))
        self.until(w, "came", 5)
        self.assertEqual((w.evaluate("came"), pg.evaluate("cur")), ("It was turned down on the tablet", "s-gps"))
        self.assertEqual(h.ask("/api/chat")[1]["posts"], [])
        # All ordinary changes from here on
        self.ask(w, "/api/places", {"lat": -370084000, "lon": 1758440000, "name": "Two", "kind": "spot"})
        self.until(pg, "!$('cw-ask').hidden && !$('cw-no').disabled", 5)
        pg.locator("#cw-all").tap()
        self.until(w, "came === 'done'", 5)
        self.ask(w, "/api/places", {"lat": -370084000, "lon": 1758440000, "name": "Three", "kind": "spot"})
        self.until(w, "came === 'done'", 5)
        # It has the tablet show a page, the map at the same place
        w.evaluate("go('s-gps')")
        self.until(w, "!!gmap && !!gmap.view", 20)
        w.evaluate("gmap.center(310000, 90000, 32)")
        w.click("#cw-show")
        self.until(pg, "!!gmap && gmap.view.r === 32 && gmap.view.x === 310000 && gmap.view.y === 90000", 10)
        w.evaluate("go('s-wx')")
        w.click("#cw-show")
        self.until(pg, "cur === 's-wx'", 5)
        # ... and looks at its screen, once that is switched on
        w.click("#cw-see")
        self.until(w, "/That is switched on in More > Claude/.test($('cw-screen').textContent)", 5)
        pg.evaluate("go('s-claude')")
        pg.locator("[data-see=screen]").tap()
        self.until(w, "(i => !i.hidden && i.naturalHeight === 1280)(document.querySelector('#cw-screen img'))", 10)
        w.click("#cs-x")
        # What it did, and what came of it
        self.until(pg, "document.querySelectorAll('#cw-did .tab-row').length >= 8", 5)
        did = pg.locator("#cw-did").inner_text()
        for says in ("Look at this tablet's screen", "Show a page on the tablet\nWeather", "Show a page on the tablet\nGPS", "Allowed with the other changes", "Put a message on Tropo Chat, for everybody on this Wi-Fi\nText: Hello\nYou said no", "You allowed it",
                     "You let Claude in for 30 minutes"):
            self.assertIn(says, did)
        self.assertRegex(pg.locator("#cw-here").inner_text(), "^Claude's window is open.*You have allowed its ordinary changes until then")
        self.keep(pg, "did")
        # Stopped from the line that is over every page
        pg.evaluate("go('s-sum')")
        pg.locator("#cw-line button").tap()
        self.until(pg, "$('cw-line').hidden && TropoTab.lit === false", 5)
        self.until(w, "/^It is out now/.test($('cw-says').textContent)", 10)
        self.assertEqual((bad, wbad), ([], []))

    def test_elsewhere(self):
        """In another device's window there is only whose business this is; and sideways the box has room"""
        h = self.tablet()
        pg, bad = self.page(h, "/", app=False)
        self.until(pg, "typeof tropoClaude !== 'undefined' && !!tropoClaude.state().V", 30)
        pg.evaluate("go('s-claude')")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#s-claude > .card')].filter(c => !c.hidden).map(c => c.id)"), ["cw-card", "cw-may"])        # (this browser has the app's own pass)
        pg, bad = self.page(h, "/", lambda c: c.add_init_script(CLAUDE_STUB), size=(962, 532))
        self.until(pg, "typeof tropoClaude !== 'undefined' && !!S && !!tropoClaude.state().V", 30)
        pg.evaluate("go('s-claude')")
        pg.locator("#cw-on").tap()
        self.until(pg, "/^\\d{6}$/.test($('cw-code').textContent)", 5)
        w, _ = self.window(pg.locator("#cw-code").text_content())
        self.ask(w, "/api/tlink/send", {"text": "A long one. " * 60})
        self.until(pg, "!$('cw-ask').hidden && !$('cw-no').disabled", 5)
        b = pg.locator("#cw-ask .ask-box").bounding_box()
        self.assertTrue(b["y"] >= 0 and b["y"] + b["height"] <= 532, b)
        self.keep(pg, "asks-sideways")
        pg.locator("#cw-no").tap()
        self.assertEqual(bad, [])


STAR_STUB = "window.TropoTab = Object.fromEntries('allow askCable settings keepOn dim save install quit close browser browse'.split(' ').map(n => [n, () => n === 'browser']));"


if __name__ == "__main__":
    unittest.main()
