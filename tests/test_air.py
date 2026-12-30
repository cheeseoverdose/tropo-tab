#!/usr/bin/env python3
# test_air.py - a T-Beam Supreme without its cable (tropotab/air.py, web/tab-air.js), in Chrome: paired by one press while it is on the cable, and by the code on its screen; then as
# if it were on the cable, away and back, the cable in and out again, off, forgotten. The T-Beam is Tropo Pi's stand-in (tests/fake_lily.py) and its Bluetooth fake_tablet.py's; Android's
# own Bluetooth is tried on an emulator (on_own.py).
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
import test_page as tp  # noqa: E402

ADDRESS, NAME, CODE = "7C:DF:A1:12:1A:2B", "Tropo T-Beam 1A2B", "048213"


class AirLily(fake_lily.FakeLily):
    """... whose firmware has Bluetooth, and says so in its settings"""

    def __init__(self, bt=True, **kw):
        super().__init__(**kw)
        if bt:
            self.settings["bt"] = {"on": True, "up": True, "there": False, "paired": 0, "name": NAME, "addr": ADDRESS}
            self.settings["own"] = [{"head": "Bluetooth", "rows": [{"id": "bt_on", "name": "Bluetooth for a tablet", "note": "It connects without the cable, once the two are paired",
                                                                    "kind": "switch", "value": True}]}]

    def request(self, cmd, q):
        r = super().request(cmd, q)
        if self.settings.pop("bt_pair", False):
            self.settings["bt"]["code"] = CODE
        return r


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
        self.assertEqual(pg.locator("#ar-link button").inner_text(), "T-Beam by Bluetooth")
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
        self.until(pg, "document.getElementById('ar-err').textContent === \"Wrong code. The T-Beam shows a new one now.\"", 15)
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
