#!/usr/bin/env python3
# test_air.py - a T-Beam Supreme or a T-Deck without its cable (tropotab/air.py, web/tab-air.js), in Chrome: paired by one press while it is on the cable, and by the code on its screen;
# then as if it were on the cable, away and back, the cable in and out again, off, forgotten; and two of them paired. The radios are Tropo Pi's stand-ins (tests/fake_lily.py) and their
# Bluetooth fake_tablet.py's; Android's own Bluetooth is tried on an emulator (on_own.py).
#
#   python3 tests/test_air.py          KEEP=folder keeps pictures of the pages

import json
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tropo-pi", "tests")]
import fake_lily  # noqa: E402
from fake_lily import radio_lily  # noqa: E402
import test_page as tp  # noqa: E402

ADDRESS, NAME, CODE = "7C:DF:A1:12:1A:2B", "Tropo T-Beam 1A2B", "048213"
DECK_ADDRESS, DECK, DECK_CODE = "7C:DF:A1:12:3C:4D", "Tropo T-Deck 3C4D", "731940"


class _Air:
    """... whose firmware has Bluetooth, and says so in its settings"""
    is_on, name_, address_, code_ = True, NAME, ADDRESS, CODE

    def __init__(self, bt=True, **kw):
        super().__init__(**kw)
        if bt:
            self.settings["bt"] = {"on": self.is_on, "up": self.is_on, "there": False, "paired": 0, "name": self.name_ if self.is_on else "", "addr": self.address_ if self.is_on else ""}
            self.settings.setdefault("own", []).append({"head": "Bluetooth", "rows": [{"id": "bt_on", "name": "Bluetooth for a tablet", "note": "It connects without the cable, once the "
                                                        "two are paired", "kind": "switch", "value": self.is_on}]})

    def request(self, cmd, q):
        r = super().request(cmd, q)
        bt = self.settings.get("bt")
        if bt and not bt["on"] and radio_lily.own_rows(self.settings)["bt_on"]["value"]:
            bt.update(on=True, up=True, name=self.name_, addr=self.address_)
        if self.settings.pop("bt_pair", False):
            bt["code"] = self.code_
        return r


class AirLily(_Air, fake_lily.FakeLily):
    pass


class AirDeck(_Air, fake_lily.FakeDeck):
    """A T-Deck's is off until somebody turns it on"""
    is_on, name_, address_, code_ = False, DECK, DECK_ADDRESS, DECK_CODE


@unittest.skipIf(tp.sync_playwright is None and not os.environ.get("CI"), "needs playwright")
class TestAir(tp.Pages):
    def setUp(self):
        super().setUp()
        self.r = None

    def lily(self, **kw):
        self.r = AirLily(**kw)
        self.addCleanup(self.r.close)
        return {"name": self.r.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}

    def about(self, **kw):
        return dict({"address": ADDRESS, "name": NAME, "code": CODE, "tty": self.r.port}, **kw)

    def deck(self, **kw):
        self.d = AirDeck(**kw)
        self.addCleanup(self.d.close)
        return {"name": self.d.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}

    def deck_about(self, **kw):
        return dict({"address": DECK_ADDRESS, "name": DECK, "code": DECK_CODE, "tty": self.d.port}, **kw)

    def state(self, pg, what, s=40):
        self.until(pg, "document.getElementById('ar-state').textContent === %s" % json.dumps(what), s)

    def keep(self, pg, name):
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "air-%s.png" % name), full_page=True)

    def told(self, h):
        with open(os.path.join(h.files, "state.json")) as f:
            return json.load(f)

    def open_(self, h, **kw):
        pg, bad = self.page(h, "/", **kw)
        self.until(pg, "typeof tropoAir !== 'undefined' && !!S")
        return pg, bad

    def test_by_the_cable(self):
        """It is on the cable: one press. Then the cable out, and in again"""
        usb = self.lily()
        h = self.tablet(usb=[usb], air=[self.about()], drop=False)
        pg, bad = self.open_(h)
        self.until(pg, "document.getElementById('tab-unit-note').textContent.startsWith('The T-Beam Supreme is connected')", 30)
        self.assertEqual(pg.locator("#ar-link button").inner_text(), "Radio by Bluetooth")
        pg.locator("#ar-link button").tap()
        self.state(pg, "Not paired yet")
        self.until(pg, "document.getElementById('ar-go').offsetParent !== null", 20)
        self.assertFalse(pg.locator("#ar-look").is_visible())
        self.keep(pg, "cable")
        pg.locator("#ar-go").tap()
        self.state(pg, "Connected by cable", 40)
        self.assertEqual(pg.evaluate("[document.getElementById('ar-how').textContent, document.getElementById('ar-err').hidden]"), ["Bluetooth takes over when you unplug it.", True])
        self.assertEqual(self.r.puts[-1], {"bt_pair": True})
        # Out with it: Bluetooth
        h.given(usb=[])
        self.state(pg, NAME + " connected", 40)
        self.keep(pg, "connected")
        pg.evaluate("go('s-sum')")
        self.until(pg, "document.getElementById('tab-unit-note').textContent === 'The T-Beam Supreme is connected by Bluetooth.'", 20)
        self.assertEqual(pg.evaluate("[document.getElementById('u-radio').textContent, document.getElementById('w-cable').textContent, document.getElementById('mo-air').textContent]"),
                         ["T-Beam Supreme by Bluetooth", "By Bluetooth", "Connected"])
        self.keep(pg, "summary")
        end = time.monotonic() + 15
        while not self.told(h)["air"] and time.monotonic() < end:
            time.sleep(0.3)
        self.assertEqual((self.told(h)["air"], self.told(h)["lily"], self.told(h)["text"]), (True, True, "T-Beam connected by Bluetooth"))
        # Its own page: read from it, and changed on it, as by the cable
        pg.evaluate("go('s-lily')")
        self.until(pg, "document.getElementById('ly-call').value === 'ZL0TST' && !!document.getElementById('lo-bt_on') && document.getElementById('lo-bt_on').checked", 30)
        pg.locator("#ly-beacon_text").fill("On the hill")
        pg.locator("#ly-save").tap()
        self.until(pg, "document.getElementById('toast').textContent === 'Saved to the radio'", 20)
        self.assertEqual(self.r.settings["beacon_text"], "On the hill")
        pg.evaluate("go('s-gps')")
        self.until(pg, "document.getElementById('g-state').textContent.startsWith('Up to date')", 30)
        # The cable goes before it
        h.given(usb=[usb])
        pg.evaluate("go('s-air')")
        self.state(pg, "Connected by cable", 40)
        self.until(pg, "document.getElementById('tab-unit-note').textContent.startsWith('The T-Beam Supreme is connected')", 30)
        self.assertEqual(bad, [])

    def test_by_its_code(self):
        """No cable: looked for, a wrong code, the right one; away and back; off and on; forgotten"""
        self.lily()
        h = self.tablet(air=[self.about(), self.about(address="7C:DF:A1:12:99:99", name="Tropo T-Beam 9999", away=True)], drop=False)
        pg, bad = self.open_(h)
        # Its pages and settings: none of them before it is attached, all of them while it is, by Bluetooth as by the cable
        its = "['s-aprs', 's-tlk', 's-lily', 's-mailset'].filter(p => document.querySelector(`#s-more [data-go=${p}]`).offsetParent !== null || cur !== 's-more' && !document.querySelector(`#s-more [data-go=${p}]`).classList.contains('tab-off')).length"
        pg.evaluate("go('s-more'); void (tropoUnit.GRACE.air = 6000)")
        self.assertEqual(pg.evaluate("[tropoUnit.none(), %s]" % its), [True, 0])
        pg.locator('#s-more a[data-go="s-air"]').tap()
        self.state(pg, "Not paired yet")
        self.assertFalse(pg.locator("#ar-go").is_visible())
        pg.locator("#ar-look").tap()
        self.until(pg, "document.getElementById('ar-look').textContent === 'Searching\\u2026'", 5)
        self.until(pg, "document.getElementById('ar-code').offsetParent !== null", 25)
        self.assertEqual(pg.evaluate("[[...document.querySelectorAll('#ar-list b')].map(b => b.textContent), document.getElementById('ar-which').textContent]"),
                         [[NAME], "Type the code on the " + NAME + "'s screen"])
        self.keep(pg, "code")
        pg.locator("#ar-code").fill("12345")
        pg.locator("#ar-put").tap()
        self.until(pg, "document.getElementById('toast').textContent === 'The code is six digits'", 5)
        pg.locator("#ar-code").fill("123 456")
        pg.locator("#ar-put").tap()
        self.until(pg, "document.getElementById('ar-err').textContent === \"Wrong code. The radio shows a new one now.\"", 15)
        self.state(pg, "Not paired yet")
        self.keep(pg, "wrong")
        pg.locator("#ar-code").fill(CODE)
        pg.locator("#ar-put").tap()
        self.state(pg, NAME + " connected", 40)
        self.until(pg, "document.getElementById('mo-air').textContent === 'Connected'", 20)
        self.until(pg, "!tropoUnit.none() && %s === 4" % its, 20)
        self.keep(pg, "its-pages")
        # Away and back
        h.given(air=[self.about(away=True)])
        self.state(pg, "Looking for the " + NAME, 40)
        end = time.monotonic() + 15
        while self.told(h)["air"] and time.monotonic() < end:
            time.sleep(0.3)
        self.assertEqual((self.told(h)["air"], self.told(h)["drop"], self.told(h)["text"]), (False, True, "Looking for the T-Beam by Bluetooth"))    # (it wakes for that now and then)
        self.until(pg, "document.getElementById('mo-air').textContent === 'Paired'", 20)
        self.until(pg, "tropoUnit.none() && %s === 0" % its, 30)
        h.given(air=[self.about()])
        self.state(pg, NAME + " connected", 40)
        self.until(pg, "!tropoUnit.none() && %s === 4" % its, 20)
        # Off, and on again
        pg.locator("#ar-on").tap()
        self.state(pg, "Off")
        self.until(pg, "!(S.bridge.cable || '').startsWith('ble:') && document.getElementById('mo-air').textContent === 'Off'", 20)
        pg.locator("#ar-on").tap()
        self.state(pg, NAME + " connected", 40)
        # Forgotten
        pg.locator("#ar-forget").tap()
        pg.locator("#ask-ok").tap()
        self.state(pg, "Not paired yet")
        self.until(pg, "!(S.bridge.cable || '').startsWith('ble:') && document.getElementById('mo-air').textContent === ''", 20)
        with open(os.path.join(h.files, "bonds.json")) as f:
            self.assertEqual(json.load(f), [])
        self.assertEqual(bad, [])

    def test_a_t_deck(self):
        """A T-Deck, on the cable and then without it: its Bluetooth, which is off as it comes, is turned on by that"""
        usb = self.deck()
        h = self.tablet(usb=[usb], air=[self.deck_about()], drop=False)
        pg, bad = self.open_(h)
        self.until(pg, "document.getElementById('tab-unit-note').textContent.startsWith('The T-Deck is connected')", 30)
        pg.evaluate("go('s-air')")
        self.until(pg, "document.getElementById('ar-ph').textContent === 'Pair your T-Deck' && document.getElementById('ar-go').offsetParent !== null", 20)
        self.keep(pg, "deck-cable")
        pg.locator("#ar-go").tap()
        self.state(pg, "Connected by cable", 40)
        self.assertEqual(self.d.puts[-1], {"bt_on": True, "bt_pair": True})
        h.given(usb=[])
        self.state(pg, DECK + " connected", 40)
        pg.evaluate("go('s-sum')")
        self.until(pg, "document.getElementById('tab-unit-note').textContent === 'The T-Deck is connected by Bluetooth.'", 20)
        self.assertEqual(pg.evaluate("document.getElementById('u-radio').textContent"), "T-Deck by Bluetooth")
        end = time.monotonic() + 15
        while not self.told(h)["air"] and time.monotonic() < end:
            time.sleep(0.3)
        self.assertEqual((self.told(h)["air"], self.told(h)["lily"], self.told(h)["text"]), (True, True, "T-Deck connected by Bluetooth"))
        # Its own page, read from it and changed on it that way
        pg.evaluate("go('s-lily')")
        self.until(pg, "document.getElementById('ly-call').value === 'ZL0TST' && !!document.getElementById('lo-bt_on') && !!document.getElementById('lo-brightness')", 30)
        pg.locator("#ly-beacon_text").fill("At the hut")
        pg.locator("#ly-save").tap()
        self.until(pg, "document.getElementById('toast').textContent === 'Saved to the radio'", 20)
        self.assertEqual(self.d.settings["beacon_text"], "At the hut")
        self.assertEqual(bad, [])

    def test_two_of_them(self):
        """A T-Beam and a T-Deck, both paired: the one that is about is used, one can be had first, and one forgotten"""
        self.lily()
        self.deck(bt=True)
        beam, deck, no = self.about(), self.deck_about(), lambda t: dict(t, away=True)
        h = self.tablet(air=[beam, deck], drop=False)
        pg, bad = self.open_(h)
        names = "[...document.querySelectorAll('#ar-all button')].map(b => b.querySelector('b').textContent + ': ' + b.querySelector('small').textContent)"
        pg.evaluate("go('s-air')")
        for t in (beam, deck):
            if t is deck:                   # one is connected: there is a button for another
                self.assertFalse(pg.locator("#ar-look").is_visible())
                pg.locator("#ar-more").tap()
            pg.locator("#ar-look").tap()
            self.until(pg, "document.querySelectorAll('#ar-list button').length === 2 && document.getElementById('ar-look').textContent === 'Search again'", 25)
            pg.locator("#ar-list button", has_text=t["name"]).tap()
            self.assertEqual(pg.evaluate("document.getElementById('ar-which').textContent"), "Type the code on the " + t["name"] + "'s screen")
            pg.locator("#ar-code").fill(t["code"])
            pg.locator("#ar-put").tap()
            self.state(pg, t["name"] + " connected", 40)
            self.until(pg, "document.getElementById('ar-pair').hidden", 10)
        self.assertEqual(pg.evaluate(names), [DECK + ": Connected", NAME + ": Paired"])
        self.keep(pg, "two")
        # The T-Deck goes: the T-Beam is about, and it is used from then on
        h.given(air=[beam, no(deck)])
        self.state(pg, NAME + " connected", 60)
        self.until(pg, "document.getElementById('tab-unit-note').textContent === 'The T-Beam Supreme is connected by Bluetooth.'", 20)
        self.assertEqual(pg.evaluate(names), [NAME + ": Connected", DECK + ": Paired"])
        # Both about: the one that is used stays, until the other is tapped
        h.given(air=[beam, deck])
        time.sleep(3)
        self.assertEqual(pg.evaluate("document.getElementById('ar-state').textContent"), NAME + " connected")
        pg.locator("#ar-all button", has_text=DECK).tap()
        self.state(pg, DECK + " connected", 40)
        # One forgotten: the other goes on, and there is no list any more
        pg.locator("#ar-forget").tap()
        pg.locator("#ask-ok").tap()
        self.state(pg, NAME + " connected", 60)
        self.assertFalse(pg.locator("#ar-all").is_visible())
        with open(os.path.join(h.files, "bonds.json")) as f:
            self.assertEqual(json.load(f), [ADDRESS])
        self.assertEqual(bad, [])

    def test_a_firmware_from_before_it(self):
        """... on the cable: it says to put the newest on it, and leads there. And from another device nothing is paired"""
        usb = self.lily(bt=False)
        h = self.tablet(usb=[usb], drop=False)
        pg, bad = self.open_(h, size=(1080, 727))
        pg.evaluate("go('s-air')")
        self.state(pg, "Not paired yet", 40)
        self.until(pg, "document.getElementById('ar-fw').offsetParent !== null", 20)
        self.assertFalse(pg.locator("#ar-go").is_visible())
        self.keep(pg, "older")
        self.assertEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0)
        pg.locator("#ar-fw").tap()
        self.assertEqual(pg.evaluate("cur"), "s-tbfw")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
