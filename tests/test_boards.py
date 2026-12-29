#!/usr/bin/env python3
# test_boards.py - Tropo put on a T-Beam or a T-Deck from the tablet (tropotab/boards.py, esp32.py, web/tab-boards.js): the first time, over other firmware; again, with what it has
# kept; and all that can go wrong. The board is a pretend one (pretend_board.py). With Espressif's emulator at hand (TROPOTAB_QEMU: its qemu-system-xtensa) the same is
# asked of the program in the chip's own ROM.

import os
import random
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
os.environ.update(TROPOTAB_FAKE="fake_tablet", TROPOTAB_PI=os.path.join(TOP, "tropo-pi", "pi"))
os.environ.setdefault("TROPOTAB_FILES", tempfile.mkdtemp(prefix="tropo-tab-"))
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python")]
import pretend_board  # noqa: E402
import run_here  # noqa: E402
import test_page as tp  # noqa: E402
from tropotab import boards, esp32  # noqa: E402

OLD, NEW = "1" * 40, "abcdef0123456789abcdef0123456789abcdef01"
QEMU = os.environ.get("TROPOTAB_QEMU") or shutil.which("qemu-system-xtensa")


class TestBoards(unittest.TestCase):
    def setUp(self):
        self.shop = pretend_board.Shop()
        self.addCleanup(self.shop.close)
        self.new = {"tropo-supreme.bin": pretend_board.image(NEW[:7]), "tropo-beam.bin": pretend_board.image(NEW[:7], seed=2), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16, seed=3)}
        self.shop.put(self.new, NEW, "The T-Beam on the tablet's Bluetooth")
        with mock.patch.dict(os.environ, self.shop.env):
            self.h = run_here.Here(more={"online": True})
        self.addCleanup(self.h.close)

    def board(self, **kw):
        b = pretend_board.Board(self.h.files, **kw)
        self.addCleanup(b.close)
        self.h.given(usb=[b.usb()])
        return b

    def view(self):
        return self.h.ask("/api/tab/boards")[1]

    def done(self, s=60, **ask):
        st, j = self.h.ask("/api/tab/boards", ask)
        self.assertEqual(st, 200, j)
        end = time.monotonic() + s
        while j["job"]["running"]:
            self.assertLess(time.monotonic(), end, j["job"])
            time.sleep(0.05)
            j = self.view()
        return j["job"]

    def right(self, b, image):
        """What is in its flash is the image; what the image has nothing for is as it was"""
        for at, part in esp32.parts_of(image):
            self.assertEqual(bytes(b.flash[at:at + len(part)]), part, hex(at))

    def test_the_first_time(self):
        """Over Meshtastic, say: all that it kept is wiped, the image is in its place, and it starts and answers as Tropo"""
        dice = random.Random(8)
        b = self.board(flash=bytes(dice.randrange(256) for _ in range(1 << 16)) * 128)
        v = self.view()
        self.assertEqual((v["cable"], v["radio"], [x["name"] for x in v["boards"]]), ({"in": True, "allowed": True}, None, ["T-Beam Supreme", "T-Beam 1W", "T-Deck"]))
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], j["result"]), (None, {"version": NEW[:7], "runs": True}), j)
        self.right(b, self.new["tropo-supreme.bin"])
        for at, n in ((0x9000, 0x7000), (0x310000, 0x200000), (0x510000, 0x2F0000)):
            self.assertEqual(bytes(b.flash[at:at + n]).count(0xFF), n, hex(at))
        self.assertEqual((b.log[0], b.log[-1], b.runs), ("program", "program", NEW[:7]))
        v = self.view()
        self.assertEqual((v["radio"], v["new"]["subject"]), ({"board": "T-BEAM-SUPREME", "firmware": NEW[:7], "newest": True}, "The T-Beam on the tablet's Bluetooth"))
        self.assertTrue(v["boards"][0]["here"] and not v["boards"][1]["here"])
        # The program first, what starts it after it
        self.assertEqual([x[1] for x in b.log if x[0] == "wrote"], [0x10000, 0x8000, 0])

    def test_a_newer_one(self):
        """Its settings, tracks and messages stay, only what differs is written; without the internet it is the one that is here"""
        old = pretend_board.image(OLD[:7], seed=7)
        old = self.new["tropo-supreme.bin"][:0x10000] + old[0x10000:]
        b = self.board(flash=old)
        kept = {at: bytes(range(256)) * 8 for at in (0x9000, 0x310000, 0x5FF000)}
        for at, x in kept.items():
            b.flash[at:at + len(x)] = x
        end = time.monotonic() + 30
        while not (self.view()["radio"] or {}).get("firmware"):
            self.assertLess(time.monotonic(), end)
            time.sleep(0.1)
        self.h.ask("/api/tab/boards", {"look": True})
        while self.view()["radio"]["newest"] is None:
            time.sleep(0.05)
        self.assertEqual(self.view()["radio"], {"board": "T-BEAM-SUPREME", "firmware": OLD[:7], "newest": False})
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], j["result"]["runs"], b.runs), (None, True, NEW[:7]), j)
        self.right(b, self.new["tropo-supreme.bin"])
        for at, x in kept.items():
            self.assertEqual(bytes(b.flash[at:at + len(x)]), x, hex(at))
        self.assertEqual([x for x in b.log if x[0] in ("wrote", "erased")], [("wrote", 0x10000, len(esp32.parts_of(self.new["tropo-supreme.bin"])[2][1]))])
        # Again, away from the internet, and with nothing to write
        n = len(self.shop.asked)
        self.h.given(online=False)
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], j["result"]["runs"], len(self.shop.asked), len([x for x in b.log if x[0] == "wrote"])), (None, True, n, 1))

    def test_another_board(self):
        """Not a Supreme's firmware on another board, or the other way round, unless it is said again"""
        b = self.board(inside=(0, 8), board="T-DECK")
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["code"], b.flash.count(0xFF)), ("other", len(b.flash)))
        self.assertIn("doesn't look like a T-Beam Supreme", j["error"])
        j = self.done(install="T-DECK")
        self.assertEqual((j["error"], j["result"]["version"]), (None, NEW[:7]))
        self.right(b, self.new["tropo-deck.bin"])
        s = self.board()
        j = self.done(install="T-BEAM-1W")
        self.assertEqual((j["code"], j["error"]), ("other", "This looks like a T-Beam Supreme, not a T-Beam 1W"))
        j = self.done(install="T-BEAM-1W", anyway=True)
        self.assertEqual(j["error"], None)
        self.right(s, self.new["tropo-beam.bin"])

    def test_with_the_button(self):
        """One that doesn't start its loader by itself: how to is said, and then it goes; its own watchdog starts it at the end"""
        b = self.board(stays=True)
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual(j["code"], "button")
        self.assertIn("Hold its BOOT button down", j["error"])
        b.press()
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], j["result"]["runs"], b.runs, b.log[-1]), (None, True, NEW[:7], "program"), j)

    def test_what_goes_wrong(self):
        b = self.board(spoil=1)
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual(j["error"], "What is in the flash isn't what was sent. Nothing is broken: this can be done again")
        j = self.done(install="T-BEAM-SUPREME")                                         # and it can
        self.assertEqual((j["error"], b.runs), (None, NEW[:7]))
        self.shop.files = dict(self.new, **{"tropo-supreme.bin": pretend_board.image("fedcba9", seed=9)})
        self.shop.spoilt = True
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], b.runs), ("The download came damaged: try again", NEW[:7]))
        self.shop.spoilt = False
        self.shop.files["tropo-supreme.bin"] = pretend_board.image("fedcba9", seed=9, chip=5)
        self.assertEqual(self.done(install="T-BEAM-SUPREME")["error"], "That is firmware for another chip")
        self.shop.down = True
        self.shop.files = {}
        v = self.h.ask("/api/tab/boards", {"look": True})[1]
        while not v["error"]:
            time.sleep(0.05)
            v = self.view()
        self.assertEqual(v["error"], "GitHub answered HTTP 503")
        self.h.given(usb=[])
        self.assertIn("isn't on the cable", self.done(install="T-BEAM-SUPREME")["error"])
        self.assertEqual(self.h.ask("/api/tab/boards", {"install": "SOMETHING"})[0], 400)
        for wrong in (b"", b"\xe9" * 100, bytes(100000)):
            with self.assertRaises(ValueError):
                esp32.about(wrong)
        self.assertTrue(boards.is_it("abcdef0", NEW) and boards.is_it("v12-3-gabcdef01", NEW) and not boards.is_it("abcdef0-dirty", NEW) and not boards.is_it("1234567", NEW) and not boards.is_it("fake", NEW))


@unittest.skipIf(tp.sync_playwright is None and not os.environ.get("CI"), "needs playwright")
class TestBoardsPage(unittest.TestCase):
    setUpClass = classmethod(tp.TestPage.setUpClass.__func__)
    setUp, tablet, page, until = (getattr(tp.TestPage, n) for n in ("setUp", "tablet", "page", "until"))

    def test_the_page(self):
        """From nothing on the cable to Tropo running on it, as a person sees it"""
        shop = pretend_board.Shop()
        self.addCleanup(shop.close)
        shop.put({"tropo-supreme.bin": pretend_board.image(NEW[:7], size=400000), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16)}, NEW, "The T-Beam on the tablet's Bluetooth")
        with mock.patch.dict(os.environ, shop.env):
            h = self.tablet(online=True)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoUnit !== 'undefined' && !!S")
        text = lambda k: pg.locator("#bd-" + k).inner_text()                                                                     # noqa: E731

        def keep(name):
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "boards-%s.png" % name), full_page=True)
        pg.evaluate("go('s-more')")
        pg.locator('#s-more a[data-go="s-tbfw"]').tap()
        self.until(pg, "document.getElementById('bd-new').textContent.startsWith('Newest: 29 December')", 10)
        self.assertEqual((text("state"), text("how"), pg.locator("#bd-go").is_disabled()), ("No radio on the cable", "Plug it into the tablet with a USB-C cable that carries data, and pick which one it is.", True))
        self.assertIn("\u201cThe T-Beam on the tablet's Bluetooth\u201d", text("new"))
        keep("none")
        b = pretend_board.Board(h.files, inside=(0, 8), board="T-DECK")
        self.addCleanup(b.close)
        h.given(usb=[b.usb()])
        self.until(pg, "document.getElementById('bd-state').textContent === 'A LilyGO board is on the cable' && !document.getElementById('bd-go').disabled", 10)
        self.assertEqual(text("go"), "Put Tropo on the T-Beam Supreme")
        pg.locator("#bd-go").tap()                                                              # the wrong one
        self.until(pg, "document.getElementById('bd-title').textContent === \"It didn't go in\"", 40)
        self.assertIn("doesn't look like a T-Beam Supreme", text("end"))
        self.assertTrue(pg.locator("#bd-any").is_visible())
        keep("wrong")
        s = pretend_board.Board(h.files, slow=0.01)
        self.addCleanup(s.close)
        h.given(usb=[s.usb()])
        pg.locator("#bd-which button", has_text="T-Beam Supreme").tap()
        pg.locator("#bd-go").tap()
        self.until(pg, "/^Writing abcdef0, \\d+ %$/.test(document.getElementById('bd-step').textContent)", 40)
        self.assertEqual((text("state"), pg.locator("#bd-go").is_disabled()), ("Putting Tropo on the T-Beam Supreme", True))
        keep("writing")
        self.until(pg, "document.getElementById('bd-title').textContent === 'Done'", 60)
        self.assertEqual(text("step"), "It runs Tropo %s now." % NEW[:7])
        self.until(pg, "document.getElementById('bd-state').textContent === 'The T-Beam Supreme is on the cable'", 20)
        self.assertEqual((text("how"), text("go")), ("It has the newest Tropo (%s)." % NEW[:7], "Install it again"))
        self.assertEqual(pg.locator("#bd-which button.there").inner_text().split("\n")[0], "T-Beam Supreme")
        keep("done")
        self.assertEqual(bad, [])


@unittest.skipUnless(QEMU, "needs Espressif's emulator")
class TestTheRomItself(unittest.TestCase):
    def test_the_real_rom(self):
        """The program in the chip's own ROM, run by the emulator: it is found, it writes what it is sent and nothing beside that, and says rightly what is there"""
        folder = tempfile.mkdtemp(prefix="tropo-tab-")
        self.addCleanup(shutil.rmtree, folder)
        dice = random.Random(5)
        old = bytes(dice.randrange(256) for _ in range(1 << 16)) * 128
        with open(os.path.join(folder, "flash.bin"), "wb") as f:
            f.write(old)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([QEMU, "-nographic", "-machine", "esp32s3", "-m", "4M", "-drive", "file=%s/flash.bin,if=mtd,format=raw" % folder, "-global", "driver=esp32s3.gpio,property=strap_mode,value=0x07",
                              "-serial", "tcp:127.0.0.1:%d,server,nowait" % port], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        import serial
        end = time.monotonic() + 20
        while True:
            try:
                ser = serial.serial_for_url("socket://127.0.0.1:%d" % port, timeout=0.1)
                break
            except serial.SerialException:
                self.assertLess(time.monotonic(), end)
                time.sleep(0.2)
        self.addCleanup(ser.close)
        rom = esp32.Rom(ser)
        while not rom.hello():
            self.assertLess(time.monotonic(), end)
        rom.chip()
        rom.attach(8)
        image = pretend_board.image("0123456", size=90000)
        parts, want = esp32.parts_of(image), bytearray(old)
        for at, b in parts:
            self.assertFalse(rom.same(at, b))
            rom.write(at, b)
            self.assertTrue(rom.same(at, b))
            want[at:at + len(b)] = b
        rom.erase(0x9000, 0x7000)
        want[0x9000:0x10000] = b"\xff" * 0x7000
        self.assertTrue(rom.same(0x9000, b"\xff" * 0x7000))
        with open(os.path.join(folder, "flash.bin"), "rb") as f:
            self.assertEqual(f.read(), bytes(want))


if __name__ == "__main__":
    unittest.main()
