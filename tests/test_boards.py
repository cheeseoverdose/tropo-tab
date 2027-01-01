#!/usr/bin/env python3
# test_boards.py - Tropo put on a T-Beam, a T-Deck, a T-Display P4 or a T3-S3 from the tablet (tropotab/boards.py, esp32.py, web/tab-boards.js): the first time, over other firmware; again, with
# what it has kept; and all that can go wrong. The board is a pretend one (pretend_board.py). With Espressif's emulator at hand (TROPOTAB_QEMU: its qemu-system-xtensa,
# TROPOTAB_QEMU_P4: its qemu-system-riscv32) the same is asked of the program in the chip's own ROM.

import os
import random
import shutil
import socket
import struct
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
QEMU_P4 = os.environ.get("TROPOTAB_QEMU_P4") or shutil.which("qemu-system-riscv32")


class TestBoards(unittest.TestCase):
    def setUp(self):
        self.shop = pretend_board.Shop()
        self.addCleanup(self.shop.close)
        self.new = {"tropo-supreme.bin": pretend_board.image(NEW[:7]), "tropo-beam.bin": pretend_board.image(NEW[:7], seed=2), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16, seed=3),
                    "tropo-relay.bin": pretend_board.image(NEW[:7], mb=4, seed=5)}
        self.shop.put(self.new, NEW, "The T-Beam on the tablet's Bluetooth")
        with mock.patch.dict(os.environ, self.shop.env):
            self.h = run_here.Here(more={"online": True})
        self.addCleanup(self.h.close)

    def board(self, of=pretend_board.Board, **kw):
        b = of(self.h.files, **kw)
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
        self.assertEqual([(x["name"], x["cable"]) for x in v["boards"]], [(n, {"in": n != "T-Display P4", "allowed": n != "T-Display P4"}) for n in ("T-Beam Supreme", "T-Beam 1W", "T-Deck", "T-Display P4", "T3-S3 relay")])
        self.assertIsNone(v["radio"])
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], j["result"]), (None, {"version": NEW[:7], "runs": True}), j)
        self.right(b, self.new["tropo-supreme.bin"])
        for at, n in ((0x9000, 0x7000), (0x310000, 0x200000), (0x510000, 0x2F0000)):
            self.assertEqual(bytes(b.flash[at:at + n]).count(0xFF), n, hex(at))
        self.assertEqual((b.log[0], b.log[-1], b.runs), ("program", "program", NEW[:7]))
        v = self.view()
        self.assertEqual((v["radio"], v["boards"][0]["new"]["subject"]), ({"board": "T-BEAM-SUPREME", "firmware": NEW[:7], "newest": True, "air": False, "takes": False}, "The T-Beam on the tablet's Bluetooth"))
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
        self.assertEqual(self.view()["radio"], {"board": "T-BEAM-SUPREME", "firmware": OLD[:7], "newest": False, "air": False, "takes": False})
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

    def kept(self):
        return sorted(os.listdir(os.path.join(self.h.files, "data", "boards")))

    def fetched(self, **ask):
        if ask:
            self.h.ask("/api/tab/boards", ask)
        end = time.monotonic() + 30
        time.sleep(0.3)
        while (v := self.view())["get"]["running"] or v["looking"]:
            self.assertLess(time.monotonic(), end)
            time.sleep(0.05)
        return v

    def test_pressed_as_the_page_opens(self):
        """The very first time: GitHub hasn't answered yet what there is, and Install waits for that"""
        b = self.board()
        self.shop.late = 1.5
        self.h.ask("/api/tab/boards", {"look": True})
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], b.runs), (None, NEW[:7]), j)

    def test_kept_for_where_there_is_no_internet(self):
        """All of them come by themselves on a Wi-Fi that costs nothing; one that is here goes onto a radio with no internet, a newer one known of or not; and it goes from the tablet when the newer one has come"""
        v = self.view()
        self.assertEqual((v["keep"], [(x["have"], x["here"]) for x in v["boards"]], v["get"]["running"]), (True, [(None, False)] * 5, False))
        v = self.fetched(look=True)
        self.assertEqual([x["here"] for x in v["boards"]], [True, True, True, False, True])
        self.assertEqual((v["boards"][2]["have"], v["boards"][3]["have"], v["get"]["error"]), ({"name": "Tropo Deck and Tropo Beam 1.7", "date": "2026-12-29T07:00:00Z", "sha": NEW, "bytes": len(self.new["tropo-deck.bin"])}, None, None))
        self.assertEqual((len(self.kept()), [n for n in self.kept() if n.endswith(".json")]), (6, ["here.json", "newest.json"]))
        # No internet: it goes on from the tablet, and GitHub isn't asked
        self.h.given(online=False)
        n, b = len(self.shop.asked), self.board(inside=(0, 8), board="T-DECK")
        j = self.done(install="T-DECK")
        self.assertEqual((j["error"], j["result"], len(self.shop.asked)), (None, {"version": NEW[:7], "runs": True}, n), j)
        self.right(b, self.new["tropo-deck.bin"])
        # A newer one is out, and this internet costs something: it is known of, and not fetched
        newer = {n: pretend_board.image("fedcba9", mb=16 if "deck" in n else 4 if "relay" in n else 8, seed=20 + i) for i, n in enumerate(self.new)}
        self.shop.put(newer, "fedcba9" + "0" * 33, "Newer")
        self.h.given(online=True, free=False)
        v = self.fetched(look=True)
        self.assertEqual([(x["here"], bool(x["have"])) for x in v["boards"]], [(False, True)] * 3 + [(False, False), (False, True)])
        # ... and away from it, the older one goes on all the same
        self.h.given(online=False)
        b.flash[0x10000:0x10100] = bytes(256)
        j = self.done(install="T-DECK")
        self.assertEqual((j["error"], j["result"]), (None, {"version": NEW[:7], "runs": True, "older": True}), j)
        self.right(b, self.new["tropo-deck.bin"])
        # So it does when GitHub can't be reached
        self.h.given(online=True)
        self.shop.down = True
        self.assertEqual(self.done(install="T-DECK")["result"], {"version": NEW[:7], "runs": True, "older": True})
        # By a press it comes over any internet, and the older ones are gone then
        self.shop.down = False
        v = self.fetched(fetch=True)
        self.assertEqual(([x["here"] for x in v["boards"]], len(self.kept())), ([True, True, True, False, True], 6))
        self.h.given(online=False)
        self.assertEqual(self.done(install="T-DECK")["result"], {"version": "fedcba9", "runs": True})
        self.right(b, newer["tropo-deck.bin"])

    def test_fetched_only_when_it_is_meant(self):
        """Not by itself once that is turned off; stopped, or damaged on its way, what was there before is there still"""
        self.assertEqual(self.h.ask("/api/tab/boards", {"keep": False})[1]["keep"], False)
        v = self.fetched(look=True)
        self.assertEqual([(bool(x["bytes"]), x["here"]) for x in v["boards"]], [(True, False)] * 3 + [(False, False), (True, False)])
        self.shop.slow = 4
        self.h.ask("/api/tab/boards", {"fetch": True})
        end = time.monotonic() + 20
        while not (v := self.view())["get"]["done"]:
            self.assertLess(time.monotonic(), end)
            time.sleep(0.05)
        self.assertEqual((v["get"]["running"], v["get"]["what"], v["get"]["size"]), (True, "T-Beam Supreme", sum(map(len, self.new.values()))))
        v = self.fetched(stop=True)
        self.assertEqual(([x["have"] for x in v["boards"]], [n for n in self.kept() if n != "newest.json"]), ([None] * 5, []))
        self.shop.slow, self.shop.spoilt = 0, True
        v = self.fetched(fetch=True)
        self.assertEqual((v["get"]["error"], [x["have"] for x in v["boards"]]), ("The download was damaged. Try again", [None] * 5))
        self.shop.spoilt = False
        v = self.fetched(keep=True)             # (turned on, it begins)
        self.assertEqual([x["here"] for x in v["boards"]], [True, True, True, False, True])

    def test_one_from_before(self):
        """A tablet that had one of them before all of them were kept: it is known of"""
        self.fetched(look=True)
        folder = os.path.join(self.h.files, "data", "boards")
        os.remove(os.path.join(folder, "here.json"))
        os.remove(os.path.join(folder, boards.hashlib.sha256(self.new["tropo-beam.bin"]).hexdigest()[:16] + ".bin"))
        files = tempfile.mkdtemp(prefix="tropo-tab-")
        self.addCleanup(shutil.rmtree, files, True)
        shutil.copytree(folder, os.path.join(files, "data", "boards"))
        with mock.patch.dict(os.environ, self.shop.env), run_here.Here(files=files, more={"online": False}) as h:
            self.assertEqual([x["here"] for x in h.ask("/api/tab/boards")[1]["boards"]], [True, False, True, False, True])

    def test_laid_out_anew(self):
        """A Tropo with room for two programs over one that had room for one: its settings, the pairing among them, its tracks and messages stay. And over one that runs its second
        program: what was written is what starts; the other way round too"""
        two = pretend_board.image("fedcba9", seed=11, parts=pretend_board.TWO)
        b = self.board(flash=self.new["tropo-supreme.bin"])
        kept = {at: bytes(range(256)) * 8 for at in (0x9000, 0x310000, 0x5FF000, 0x7FF000)}
        for at, x in kept.items():
            b.flash[at:at + len(x)] = x
        b.flash[0x18E000:0x190000] = b"\x5a" * 0x2000       # (an old program's end, say)

        def stays():
            for at, x in kept.items():
                self.assertEqual(bytes(b.flash[at:at + len(x)]), x, hex(at))
        self.shop.put({"tropo-supreme.bin": two}, "fedcba9" + "0" * 33, "Room for two")
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], b.runs, bytes(b.flash[0x18E000:0x190000]).count(0xFF)), (None, "fedcba9", 0x2000), j)
        self.assertIn("It had an older Tropo on it: its settings, tracks and messages stay", j["log"])
        self.right(b, two)
        stays()
        b.flash[0x18E000:0x18E020] = b"\1" + bytes(31)      # (it was updated by Bluetooth since: the second one runs)
        three = pretend_board.image("0123456", seed=12, parts=pretend_board.TWO)
        self.shop.put({"tropo-supreme.bin": three}, "0123456" + "0" * 33, "The next")
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], b.runs, bytes(b.flash[0x18E000:0x190000]).count(0xFF)), (None, "0123456", 0x2000), j)
        self.assertEqual([x for x in b.log if x[0] in ("wrote", "erased")][-1][:2], ("erased", 0x18E000))           # (that last: until then it was the other one that started)
        stays()
        self.shop.put(self.new, NEW, "An older one")
        self.assertEqual((self.done(install="T-BEAM-SUPREME")["error"], b.runs), (None, NEW[:7]))
        self.right(b, self.new["tropo-supreme.bin"])
        stays()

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

    def test_a_relay(self):
        """A T3-S3, over Meshtastic; again, with its settings kept; and not another board's firmware on it, nor its own on another board"""
        dice = random.Random(8)
        b = self.board(pretend_board.Relay, flash=bytes(dice.randrange(256) for _ in range(1 << 16)) * 64)
        j = self.done(install="T-DECK")
        self.assertEqual((j["code"], j["error"]), ("other", "This looks like a T3-S3 relay, not a T-Deck"))
        j = self.done(install="T-DECK", anyway=True)                                    # (there isn't the room for it, whatever one says)
        self.assertEqual((j["code"], j["error"]), (None, "That firmware is for 16 MB of flash, and this radio has 4 MB. Nothing was changed on it"))
        self.assertFalse([x for x in b.log if x[0] in ("wrote", "erased")])
        j = self.done(install="T3-S3")
        self.assertEqual((j["error"], j["result"]), (None, {"version": NEW[:7], "runs": True}), j)
        self.right(b, self.new["tropo-relay.bin"])
        for at, n in ((0x9000, 0x7000), (0x200000, 0x200000)):
            self.assertEqual(bytes(b.flash[at:at + n]).count(0xFF), n, hex(at))
        self.assertIn("with 4 MB of flash and 2 MB of PSRAM in it", "\n".join(j["log"]))
        v = self.view()
        self.assertEqual((v["radio"], v["boards"][4]["name"], v["boards"][4]["here"]), ({"board": "T3-S3", "firmware": NEW[:7], "newest": True, "air": False, "takes": False}, "T3-S3 relay", True))
        kept = {at: bytes(range(256)) * 8 for at in (0x9000, 0x200000, 0x3FF800)}
        for at, x in kept.items():
            b.flash[at:at + len(x)] = x
        self.shop.files = dict(self.new, **{"tropo-relay.bin": pretend_board.image("fedcba9", mb=4, seed=9)})
        j = self.done(install="T3-S3")
        self.assertEqual((j["error"], b.runs), (None, "fedcba9"), j)
        for at, x in kept.items():
            self.assertEqual(bytes(b.flash[at:at + len(x)]), x, hex(at))
        self.board()
        self.assertEqual(self.done(install="T3-S3")["error"], "This looks like a T-Beam Supreme, not a T3-S3 relay")
        self.board(inside=(0, 8), board="T-DECK")
        self.assertEqual(self.done(install="T3-S3")["error"], "This doesn't look like a T3-S3 relay. It has a different chip")

    def test_a_release_without_it(self):
        """The newest release is from before there was a relay"""
        self.shop.files = {n: f for n, f in self.new.items() if n != "tropo-relay.bin"}
        b = self.board(pretend_board.Relay)
        j = self.done(install="T3-S3")
        self.assertEqual((j["error"], b.flash.count(0xFF)), ("The newest release has no firmware for the T3-S3 relay yet", len(b.flash)))

    def test_with_the_button(self):
        """One that doesn't start its loader by itself: how to is said, and then it goes; its own watchdog starts it at the end"""
        b = self.board(stays=True)
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual(j["code"], "button")
        self.assertIn("Hold BOOT, press RST, let go of BOOT", j["error"])
        b.press()
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], j["result"]["runs"], b.runs, b.log[-1]), (None, True, NEW[:7], "program"), j)

    def test_what_goes_wrong(self):
        b = self.board(spoil=1)
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual(j["error"], "The firmware didn't copy correctly. Nothing is broken. You can try again")
        j = self.done(install="T-BEAM-SUPREME")                                         # and it can
        self.assertEqual((j["error"], b.runs), (None, NEW[:7]))
        self.shop.files = dict(self.new, **{"tropo-supreme.bin": pretend_board.image("fedcba9", seed=9)})
        self.shop.spoilt = True
        j = self.done(install="T-BEAM-SUPREME")
        self.assertEqual((j["error"], b.runs), ("The download was damaged. Try again", NEW[:7]))
        self.shop.spoilt = False
        self.shop.files["tropo-supreme.bin"] = pretend_board.image("fedcba9", seed=9, chip=5)
        self.assertEqual(self.done(install="T-BEAM-SUPREME")["error"], "That is firmware for another chip")
        self.shop.down = True
        self.shop.files = {}
        v = self.h.ask("/api/tab/boards", {"look": True})[1]
        while not v["boards"][0]["error"]:
            time.sleep(0.05)
            v = self.view()
        self.assertEqual(v["boards"][0]["error"], "GitHub answered HTTP 503")
        self.h.given(usb=[])
        self.assertIn("isn't connected", self.done(install="T-BEAM-SUPREME")["error"])
        self.assertEqual(self.h.ask("/api/tab/boards", {"install": "SOMETHING"})[0], 400)
        for wrong in (b"", b"\xe9" * 100, bytes(100000)):
            with self.assertRaises(ValueError):
                esp32.about(wrong)
        self.assertTrue(boards.is_it("abcdef0", NEW) and boards.is_it("v12-3-gabcdef01", NEW) and not boards.is_it("abcdef0-dirty", NEW) and not boards.is_it("1234567", NEW) and not boards.is_it("fake", NEW))


class TestP4(TestBoards):
    """The same with a T-Display P4: another chip, a serial port's before it, a release of its own"""
    test_the_first_time = test_a_newer_one = test_another_board = test_a_relay = test_a_release_without_it = test_with_the_button = test_what_goes_wrong = None
    test_kept_for_where_there_is_no_internet = test_fetched_only_when_it_is_meant = test_one_from_before = test_laid_out_anew = None

    def setUp(self):
        super().setUp()
        self.p4 = pretend_board.image(NEW[:7], size=1300000, mb=16, seed=4, chip=18, revs=(100, 199))
        self.shop.put_p4(self.p4, NEW, "The P4 from a tablet")

    def lines(self, b):
        with open(os.path.join(self.h.files, "lines.txt")) as f:
            return [tuple(x.split()[1:]) for x in f if x.split()[0] == b.port]

    def test_a_p4_the_first_time(self):
        """Over LilyGO's own firmware: at the higher speed; what that one kept is wiped, what is written isn't wiped before it too; and it starts and answers as Tropo"""
        dice = random.Random(8)
        b = self.board(pretend_board.P4, flash=bytes(dice.randrange(256) for _ in range(1 << 16)) * 256)
        self.assertEqual([x["cable"]["in"] for x in self.view()["boards"]], [False, False, False, True, False])
        self.assertIn("isn't connected", self.done(install="T-DECK")["error"])
        j = self.done(install="T-DISPLAY-P4")
        self.assertEqual((j["error"], j["result"]), (None, {"version": NEW[:7], "runs": True}), j)
        self.right(b, self.p4)
        for at, n in ((0x9000, 0x7000), (0x610000, 0x200000), (0x810000, 0x7F0000)):
            self.assertEqual(bytes(b.flash[at:at + n]).count(0xFF), n, hex(at))
        self.assertEqual([x[1] for x in b.log if x[0] == "wrote"], [0x490000, 0x410000, 0x110000, 0x90000, 0x10000, 0x8000, 0x2000])        # what starts it last
        self.assertFalse([x for x in b.log if x[0] == "erased" and 0x410000 <= x[1] < 0x610000])
        self.assertEqual((b.bauds[0], b.log[-1], b.runs), (921600, "program", NEW[:7]))
        self.assertIn("An ESP32-P4, revision 1.3, aa:bb:dd:ee:ff:02", "\n".join(j["log"]))
        self.assertEqual(self.lines(b)[-1], ("0", "0"))
        v = self.view()
        self.assertEqual((v["radio"], v["boards"][3]["new"]["name"], v["boards"][3]["here"]), ({"board": "T-DISPLAY-P4", "firmware": NEW[:7], "newest": True, "air": False, "takes": False}, "Tropo P4 1.8", True))

    def test_a_newer_one_on_a_p4(self):
        """Its settings, tracks and messages stay, and only what differs is written: most of it is the same here"""
        old = pretend_board.image(OLD[:7], size=1300000, mb=16, seed=7, chip=18, revs=(100, 199))
        b = self.board(pretend_board.P4, flash=self.p4[:0x10000] + old[0x10000:0x90000] + self.p4[0x90000:])
        kept = {at: bytes(range(256)) * 8 for at in (0x9000, 0x610000, 0xFF0000)}
        for at, x in kept.items():
            b.flash[at:at + len(x)] = x
        end = time.monotonic() + 30
        while (self.view()["radio"] or {}).get("firmware") != OLD[:7]:
            self.assertLess(time.monotonic(), end)
            time.sleep(0.1)
        j = self.done(install="T-DISPLAY-P4")
        self.assertEqual((j["error"], j["result"]["runs"], b.runs), (None, True, NEW[:7]), j)
        self.right(b, self.p4)
        for at, x in kept.items():
            self.assertEqual(bytes(b.flash[at:at + len(x)]), x, hex(at))
        self.assertEqual([x[:2] for x in b.log if x[0] in ("wrote", "erased")], [("wrote", 0x10000)])

    def test_a_p4_it_is_not_for(self):
        """A newer chip than the firmware is built for, and another chip on such a cable: nothing is changed on them"""
        b = self.board(pretend_board.P4, rev=301)
        self.assertEqual(self.done(install="T-DISPLAY-P4")["error"], "This P4 has a chip of revision 3.1, and the firmware is for 1.0 to 1.99. Nothing was changed on it")
        self.assertEqual((b.flash.count(0xFF), b.log[-1], self.lines(b)[-1]), (len(b.flash), "program", ("0", "0")))           # (and it runs again)
        b = self.board(pretend_board.P4, kind=9)
        self.assertEqual(self.done(install="T-DISPLAY-P4")["error"], "That radio has a different chip. Nothing is broken. You can try again")
        self.assertEqual((b.flash.count(0xFF), b.log[-1]), (len(b.flash), "program"))
        self.shop.put_p4(self.new["tropo-deck.bin"], NEW, "Another board's by mistake")
        self.assertEqual(self.done(install="T-DISPLAY-P4")["error"], "That is firmware for another chip")

    def test_a_p4_with_its_buttons(self):
        b = self.board(pretend_board.P4, stays=True)
        j = self.done(install="T-DISPLAY-P4")
        self.assertEqual(j["code"], "button")
        self.assertIn("use the lower pair of buttons: hold BOOT, press Reset", j["error"])
        b.press()
        j = self.done(install="T-DISPLAY-P4")
        self.assertEqual((j["error"], j["result"]["runs"], b.runs, b.log[-1]), (None, True, NEW[:7], "program"), j)

    def test_a_cable_that_is_slow(self):
        """Where the higher speed isn't to be had it is written at the first one"""
        for quickest in (0, 460800):
            b = self.board(pretend_board.P4, quickest=quickest)
            j = self.done(install="T-DISPLAY-P4")
            self.assertEqual((j["error"], b.runs), (None, NEW[:7]), (quickest, j))
            self.assertEqual("higher speed" in "\n".join(j["log"]), quickest > 0)
            self.right(b, self.p4)

    def test_no_release_of_it(self):
        """The other boards' is had all the same"""
        self.shop.p4 = None
        self.board(pretend_board.P4)
        self.assertEqual(self.done(install="T-DISPLAY-P4")["error"], "GitHub shows no release of the T-Display P4's firmware. Try again later")
        self.assertEqual([bool(x["bytes"]) for x in self.view()["boards"]], [True, True, True, False, True])

    def test_a_programming_cable_like_it(self):
        """A DM-32UV's cable can have the P4's chip in it: while that radio is on it, there is no P4"""
        cable = {"name": "x", "vid": 0x1A86, "pid": 0x55D3, "allowed": True}
        for radio, there in (({"board": "DM-32UV"}, False), (None, True)):
            panel = mock.Mock(**{"bridge_status.return_value": {"gps": {"state": "connected", "radio": radio}}, "jobs.job": None})
            with mock.patch.object(boards.droid, "usb_list", return_value=[cable]), mock.patch.object(boards.droid, "network", return_value={"online": False, "free": False}):
                self.assertEqual(boards.Boards(panel).view()["boards"][3]["cable"]["in"], there)


@unittest.skipIf(tp.sync_playwright is None and not os.environ.get("CI"), "needs playwright")
class TestBoardsPage(unittest.TestCase):
    setUpClass = classmethod(tp.TestPage.setUpClass.__func__)
    setUp, tablet, page, until = (getattr(tp.TestPage, n) for n in ("setUp", "tablet", "page", "until"))

    def test_the_page(self):
        """From nothing on the cable to Tropo running on it, as a person sees it"""
        shop = pretend_board.Shop()
        self.addCleanup(shop.close)
        shop.put({"tropo-supreme.bin": pretend_board.image(NEW[:7], size=400000), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16)}, NEW, "The T-Beam on the tablet's Bluetooth")
        shop.put_p4(pretend_board.image(NEW[:7], mb=16, chip=18, revs=(100, 199)), NEW, "The P4 from a tablet")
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
        self.assertEqual((text("state"), text("how"), pg.locator("#bd-go").is_disabled()), ("No radio connected", "Plug it in with a USB-C cable that carries data, then choose which radio it is.", False))
        # (two of the five have no release here)
        self.until(pg, "document.getElementById('bk-how').textContent === 'You can install what is here without internet.'", 20)
        row = lambda n: pg.locator("#bk-all .check", has_text=n).inner_text().split("\n")                                       # noqa: E731
        self.assertEqual((row("T-Deck"), row("T-Beam 1W"), row("P4")), (["T-Deck", "Tropo 1.7, 29 December", "Newest"], ["T-Beam 1W", "Not here yet"], ["T-Display P4", "Tropo 1.8, 30 December", "Newest"]))
        self.assertIn("\u201cThe T-Beam on the tablet's Bluetooth\u201d", text("new"))
        keep("none")
        b = pretend_board.Board(h.files, inside=(0, 8), board="T-DECK")
        self.addCleanup(b.close)
        h.given(usb=[b.usb()])
        self.until(pg, "document.getElementById('bd-state').textContent === 'Radio without Tropo' && !document.getElementById('bd-go').disabled", 10)
        self.assertEqual((text("go"), pg.locator("#bd-help").is_visible()), ("Install on the T-Beam Supreme", False))
        pg.locator("#bd-go").tap()                                                              # the wrong one
        self.until(pg, "document.getElementById('bd-title').textContent === \"It didn't install\"", 40)
        self.assertIn("doesn't look like a T-Beam Supreme", text("end"))
        self.assertTrue(pg.locator("#bd-any").is_visible())
        keep("wrong")
        s = pretend_board.Board(h.files, slow=0.01)
        self.addCleanup(s.close)
        h.given(usb=[s.usb()])
        pg.locator("#bd-which button", has_text="T-Beam Supreme").tap()
        pg.locator("#bd-go").tap()
        self.until(pg, "/^Writing abcdef0, \\d+ %$/.test(document.getElementById('bd-step').textContent)", 40)
        self.assertEqual((text("state"), pg.locator("#bd-go").is_disabled()), ("Installing Tropo on the T-Beam Supreme", True))
        keep("writing")
        self.until(pg, "document.getElementById('bd-title').textContent === 'Done'", 60)
        self.assertEqual(text("step"), "Now running Tropo %s." % NEW[:7])
        self.until(pg, "document.getElementById('bd-state').textContent === 'T-Beam Supreme connected'", 20)
        self.assertEqual((text("how"), text("go")), ("Up to date (Tropo %s)." % NEW[:7], "Install again"))
        self.assertEqual(pg.locator("#bd-which button.there").inner_text().split("\n")[0], "T-Beam Supreme")
        keep("done")
        # A T-Display P4 in its place: its plug says which it is
        q = pretend_board.P4(h.files)
        self.addCleanup(q.close)
        h.given(usb=[q.usb()])
        self.until(pg, "document.getElementById('bd-go').textContent === 'Install on the T-Display P4' && !document.getElementById('bd-go').disabled", 20)
        self.assertEqual((text("state"), text("how")), ("Radio plugged in", "It doesn't answer as Tropo. It has other firmware, or it is still starting."))
        self.assertIn("Newest: 30 December", text("new"))
        self.assertIn("\u201cThe P4 from a tablet\u201d", text("new"))
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#s-tbfw [data-for]')].filter(e => !e.hidden).every(e => e.dataset.for === 'p4')"), True)
        keep("p4")
        pg.locator("#bd-go").tap()
        self.until(pg, "document.getElementById('bd-state').textContent === 'T-Display P4 connected' && document.getElementById('bd-title').textContent === 'Done'", 60)
        self.assertEqual((text("step"), text("how")), ("Now running Tropo %s." % NEW[:7], "Up to date (Tropo %s)." % NEW[:7]))
        keep("p4-done")
        self.assertEqual(bad, [])


    def test_a_relay(self):
        """A T3-S3 from its box: what it is for is said before anything is put on it, another board's firmware isn't, and then it runs as the relay"""
        shop = pretend_board.Shop()
        self.addCleanup(shop.close)
        shop.put({"tropo-supreme.bin": pretend_board.image(NEW[:7]), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16), "tropo-relay.bin": pretend_board.image(NEW[:7], mb=4)}, NEW, "A relay")
        with mock.patch.dict(os.environ, shop.env):
            h = self.tablet(online=True)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoUnit !== 'undefined' && !!S")
        go, text, tile = pg.locator("#bd-go"), lambda k: pg.locator("#bd-" + k).inner_text(), lambda n: pg.locator("#bd-which button", has_text=n)     # noqa: E731
        said = lambda: pg.evaluate("[...document.querySelectorAll('#s-tbfw [data-for]')].filter(e => !e.hidden).map(e => e.textContent).join(' ')")       # noqa: E731
        pg.evaluate("go('s-tbfw')")
        self.until(pg, "document.getElementById('bd-new').textContent.startsWith('Newest: 29 December')", 10)
        self.assertIn("Fit the aerial before you turn the radio on", said())
        tile("T3-S3").tap()
        for says in ("Fit the aerial before you plug it in", "a relay: two radios that can’t hear each other reach each other through it", "needs no memory card", "SX1262 radio for 868 and 915 MHz"):
            self.assertIn(says, said())
        self.assertEqual((text("keeps"), go.inner_text()), ("its settings", "Install on the T3-S3 relay"))
        go.tap()                                                                                # nothing is there yet
        self.assertEqual(pg.locator("#bd-help li").count(), 3)
        self.assertNotIn("Switch", pg.locator("#bd-help").inner_text())
        self.assertIn("hold BOOT, press RST, then let go of BOOT", pg.locator("#bd-help").inner_text())
        b = pretend_board.Relay(h.files)
        self.addCleanup(b.close)
        h.given(usb=[b.usb()])
        self.until(pg, "document.getElementById('bd-state').textContent === 'Radio without Tropo'", 10)
        tile("T-Deck").tap()
        self.assertEqual(text("keeps"), "your callsign, settings, tracks and messages")
        go.tap()
        self.until(pg, "document.getElementById('bd-title').textContent === \"It didn't install\"", 40)
        self.assertEqual(text("end"), "This looks like a T3-S3 relay, not a T-Deck")
        tile("T3-S3").tap()
        go.tap()
        self.until(pg, "document.getElementById('bd-title').textContent === 'Done' && document.getElementById('bd-state').textContent === 'T3-S3 relay connected'", 60)
        self.assertEqual((text("step"), text("how")), ("Now running Tropo %s." % NEW[:7], "Up to date (Tropo %s)." % NEW[:7]))
        self.until(pg, "document.querySelector('#s-more a[data-go=s-lily] .grow').textContent.startsWith('T3-S3 relay')", 20)
        self.assertEqual(bad, [])

    def test_when_no_radio_is_seen(self):
        """Install pressed with nothing that it could go onto: what to try, for the radio that is chosen, and what is on the USB port; until the radio is there"""
        shop = pretend_board.Shop()
        self.addCleanup(shop.close)
        shop.put({"tropo-supreme.bin": pretend_board.image(NEW[:7], size=400000), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16)}, NEW, "The T-Deck too")
        with mock.patch.dict(os.environ, shop.env):
            h = self.tablet(online=True)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoUnit !== 'undefined' && !!S")
        go, tile, said = pg.locator("#bd-go"), lambda n: pg.locator("#bd-which button", has_text=n), lambda: pg.locator("#bd-help").inner_text()        # noqa: E731
        pg.evaluate("go('s-tbfw')")
        self.until(pg, "document.getElementById('bd-new').textContent.startsWith('Newest: 29 December')", 10)
        tile("T-Deck").tap()
        self.assertEqual((go.inner_text(), pg.locator("#bd-help").is_visible()), ("Install on the T-Deck", False))
        go.tap()
        self.assertTrue(said().startswith("The tablet doesn’t see the T-Deck\n"), said())
        self.assertIn("Unplug the cable and switch the T-Deck off. Hold the trackball pressed in, switch it on, plug the cable in and let go. Its screen stays dark.", said())
        self.assertIn("On the tablet\u2019s USB port now: nothing.", said())
        self.assertEqual((pg.locator("#bd-help li").count(), h.ask("/api/tab/boards")[1]["job"]), (4, None))
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "boards-help.png"), full_page=True)
        # The steps are those of the radio that is chosen
        tile("T-Display P4").tap()
        self.assertEqual(pg.locator("#bd-help li").count(), 5)
        self.assertIn("The tablet doesn’t see the T-Display P4\n", said())
        self.assertIn("farther from the headphone socket", said())
        tile("T-Deck").tap()
        # Something that is no radio of these
        h.given(usb=[], usb_others=[{"vid": 0x46D, "pid": 0xC31C, "product": "USB Keyboard"}])
        self.until(pg, "document.getElementById('bd-help').textContent.includes('On the tablet\u2019s USB port now: USB Keyboard (046D:C31C), which isn’t one of these radios.')", 10)
        h.given(usb=[{"name": "/dev/none"}], usb_others=[])
        self.until(pg, "document.getElementById('bd-help').textContent.includes('a DM-32UV programming cable (1A86:7523)')", 10)
        # There it is: the page goes on by itself. A radio that it can't be says so when it is pressed
        b = pretend_board.Board(h.files, inside=(0, 8), board="T-DECK")
        self.addCleanup(b.close)
        h.given(usb=[b.usb()])
        self.until(pg, "document.getElementById('bd-state').textContent === 'Radio without Tropo' && document.getElementById('bd-help').hidden", 10)
        tile("T-Display P4").tap(force=True)
        self.assertEqual((pg.locator("#toast").inner_text(), go.inner_text()), ("What is on the cable isn’t a T-Display P4.", "Install on the T-Deck"))
        go.tap()
        self.until(pg, "document.getElementById('bd-title').textContent === 'Done'", 60)
        self.until(pg, "document.getElementById('bd-state').textContent === 'T-Deck connected'", 20)
        tile("T-Beam Supreme").tap(force=True)
        self.assertEqual((pg.locator("#toast").inner_text(), go.inner_text()), ("The T-Deck is on the cable. Unplug it first.", "Install again"))
        self.assertEqual(bad, [])

    def test_android_has_not_been_asked(self):
        """Its question went by unseen, or got a No: Install has it asked again, and goes on once the answer is Yes"""
        shop = pretend_board.Shop()
        self.addCleanup(shop.close)
        shop.put({"tropo-deck.bin": pretend_board.image(NEW[:7], mb=16)}, NEW, "The T-Deck")
        with mock.patch.dict(os.environ, shop.env):
            h = self.tablet(online=True)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoUnit !== 'undefined' && !!S")
        b = pretend_board.Board(h.files, inside=(0, 8), board="T-DECK")
        self.addCleanup(b.close)
        h.given(usb=[dict(b.usb(), allowed=False)])
        pg.evaluate("go('s-tbfw')")
        self.until(pg, "document.getElementById('bd-state').textContent === 'Radio plugged in' && document.getElementById('bd-new').textContent !== ''", 10)
        self.assertIn("tap Install and it asks again", pg.locator("#bd-how").inner_text())
        pg.locator("#bd-which button", has_text="T-Deck").tap()
        self.assertEqual(pg.evaluate("asked.filter(a => String(a).includes('askCable')).length"), 0)
        pg.locator("#bd-go").tap()
        self.until(pg, "asked.filter(a => String(a).includes('askCable')).length === 1", 5)
        self.until(pg, "document.getElementById('bd-step').textContent.startsWith('Android asks')", 10)
        h.given(usb=[b.usb()])
        self.until(pg, "document.getElementById('bd-title').textContent === 'Done'", 60)
        self.assertEqual(bad, [])

    def test_kept_on_the_tablet(self):
        """The card for it: all of them fetched by a press, what has come shown as it comes; by itself when that is on; and what it says without internet"""
        shop = pretend_board.Shop()
        self.addCleanup(shop.close)
        files = {"tropo-supreme.bin": pretend_board.image(NEW[:7], size=1400000), "tropo-beam.bin": pretend_board.image(NEW[:7], seed=2, size=1200000), "tropo-deck.bin": pretend_board.image(NEW[:7], mb=16, size=1700000),
                 "tropo-relay.bin": pretend_board.image(NEW[:7], mb=4, size=1000000)}
        shop.put(files, NEW, "The T-Deck too")
        shop.put_p4(pretend_board.image(NEW[:7], mb=16, chip=18, size=6000000, revs=(100, 199)), NEW, "The P4 from a tablet")
        mb = ["%.1f MB" % (len(f) / 1e6) for f in (files["tropo-supreme.bin"], files["tropo-beam.bin"], files["tropo-deck.bin"], shop.p4[0], files["tropo-relay.bin"])]
        all_ = "%.1f MB" % ((sum(map(len, files.values())) + len(shop.p4[0])) / 1e6)
        with mock.patch.dict(os.environ, shop.env):
            h = self.tablet(online=True, free=False)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoUnit !== 'undefined' && !!S")
        how, get = "document.getElementById('bk-how').textContent", pg.locator("#bk-get")

        def keep(name):
            if os.environ.get("KEEP"):
                pg.screenshot(path=os.path.join(os.environ["KEEP"], "kept-%s.png" % name), full_page=True)
        pg.evaluate("go('s-tbfw')")
        self.until(pg, "document.getElementById('bk-get').textContent === 'Download (%s)'" % all_, 15)        # (not by itself: this internet costs something)
        self.assertEqual(pg.evaluate(how), "Download it once and you can install it without internet.")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#bk-all .val')].map(e => e.textContent)"), mb)
        keep("nothing")
        shop.slow = 2
        get.tap()
        self.until(pg, "/^Downloading, [\\d.]+ of %s\\.$/.test(%s)" % (all_, how), 10)
        self.assertEqual(get.inner_text(), "Stop")
        self.until(pg, "parseFloat(document.getElementById('bk-bar').firstChild.style.width) > 20", 20)
        keep("coming")
        self.until(pg, how + " === 'All of it is here. You can install it without internet.'", 30)
        self.assertEqual((get.inner_text(), pg.locator("#bk-bar").is_visible(), pg.evaluate("[...document.querySelectorAll('#bk-all .val')].every(e => e.textContent === 'Newest')")), ("Check for new firmware", False, True))
        keep("all")
        # A newer one is out: what is here is for the place without internet
        shop.slow = 0
        shop.put({n: pretend_board.image("fedcba9", mb=16 if "deck" in n else 4 if "relay" in n else 8, seed=30 + i) for i, n in enumerate(files)}, "fedcba9" + "0" * 33, "Newer")
        with mock.patch.object(shop, "p4", shop.p4):
            pg.evaluate("api('/api/tab/boards', { body: { look: true } })")
            self.until(pg, how + ".startsWith('New firmware is out.')", 10)
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#bk-all .val')].map(e => e.textContent)"), ["1.7 is out"] * 3 + ["Newest", "1.7 is out"])
        keep("newer")
        h.given(online=False)
        self.until(pg, "document.getElementById('bd-new').textContent === 'You are offline, so it installs the one on the tablet: Tropo 1.7 of 29 December.'", 10)
        self.assertTrue(get.is_disabled())
        keep("offline")
        # On a Wi-Fi that costs nothing it comes by itself; not when that is off
        pg.locator("#bk-keep").tap()
        self.until(pg, "B_keep() === false".replace("B_keep()", "document.getElementById('bk-keep').checked"), 5)
        h.given(online=True, free=True)
        pg.evaluate("go('s-more'); go('s-tbfw')")
        time.sleep(3)
        self.assertTrue(pg.evaluate(how).startswith("New firmware is out."))
        pg.locator("#bk-keep").tap()
        self.until(pg, how + " === 'All of it is here. You can install it without internet.'", 20)
        self.assertEqual(bad, [])

    def test_no_firmware_and_no_internet(self):
        h = self.tablet(online=False)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoUnit !== 'undefined' && !!S")
        b = pretend_board.Board(h.files, inside=(0, 8), board="T-DECK")
        self.addCleanup(b.close)
        h.given(usb=[b.usb()])
        pg.evaluate("go('s-tbfw')")
        self.until(pg, "document.getElementById('bd-state').textContent === 'Radio without Tropo'", 10)
        pg.locator("#bd-go").tap()
        self.assertIn("The firmware isn’t on the tablet yet\n", pg.locator("#bd-help").inner_text())
        self.assertFalse(pg.locator("#bd-help ol").is_visible())
        self.assertEqual(bad, [])


class TestTheRomItself(unittest.TestCase):
    """The program in the chip's own ROM, run by the emulator: it is found, it writes what it is sent and nothing beside that, and says rightly what is there"""

    def rom(self, of, emulator, machine, straps, mb, *more):
        folder = tempfile.mkdtemp(prefix="tropo-tab-")
        self.addCleanup(shutil.rmtree, folder)
        dice = random.Random(5)
        self.old, self.path = bytes(dice.randrange(256) for _ in range(1 << 16)) * (16 * mb), os.path.join(folder, "flash.bin")
        with open(self.path, "wb") as f:
            f.write(self.old)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = subprocess.Popen([emulator, "-nographic", "-machine", machine, *more, "-drive", "file=%s,if=mtd,format=raw" % self.path, "-global", "driver=%s.gpio,property=strap_mode,value=%s" % (machine, straps),
                              "-serial", "tcp:127.0.0.1:%d,server,nowait" % port], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        import serial
        self.end = time.monotonic() + 20
        while True:
            try:
                ser = serial.serial_for_url("socket://127.0.0.1:%d" % port, timeout=0.1)
                break
            except serial.SerialException:
                self.assertLess(time.monotonic(), self.end)
                time.sleep(0.2)
        self.addCleanup(ser.close)
        rom = of(ser)
        while not rom.hello():
            self.assertLess(time.monotonic(), self.end)
        return rom

    def writes(self, rom, image, wiped):
        want = bytearray(self.old)
        for at, b in esp32.parts_of(image):
            self.assertFalse(rom.same(at, b))
            rom.write(at, b)
            self.assertTrue(rom.same(at, b))
            want[at:at + len(b)] = b
        for at, n in wiped:
            rom.erase(at, n)
            want[at:at + n] = b"\xff" * n
            self.assertTrue(rom.same(at, b"\xff" * n))
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), bytes(want))

    @unittest.skipUnless(QEMU, "needs Espressif's emulator")
    def test_an_s3(self):
        rom = self.rom(esp32.Rom, QEMU, "esp32s3", "0x07", 8, "-m", "4M")
        rom.chip()
        rom.attach(8)
        self.writes(rom, pretend_board.image("0123456", size=90000), [(0x9000, 0x7000)])

    @unittest.skipUnless(QEMU_P4, "needs Espressif's emulator")
    def test_a_p4(self):
        with tempfile.NamedTemporaryFile(suffix=".bin") as fuses:                      # (revision 1.3, and its number)
            b = bytearray(1024)
            struct.pack_into("<III", b, 0x44 - 0x2C, 0xDDEEFF02, 0xAABB, 0x13)
            fuses.write(b)
            fuses.flush()
            rom = self.rom(esp32.RomP4, QEMU_P4, "esp32p4", "0x302", 16, "-drive", "file=%s,if=none,format=raw,id=efuse" % fuses.name, "-global", "driver=nvram.esp32p4.efuse,property=drive,value=efuse")
            rom.faster()
            self.assertEqual({k: v for k, v in rom.chip().items() if k in ("mac", "rev")}, {"mac": "aa:bb:dd:ee:ff:02", "rev": 103})
            rom.attach(16)
            self.writes(rom, pretend_board.image("0123456", size=90000, mb=16, chip=18, revs=(100, 199)), [(0x9000, 0x7000), (0xF80000, 0x80000)])


if __name__ == "__main__":
    unittest.main()
