#!/usr/bin/env python3
# test_unit.py - the switch at the top of the Summary (web/tab-unit.js), as a finger uses it: a button for each unit with the
# radio that is inside it; Auto going by what is plugged into the tablet; each unit's own pages and settings, and no other's; and
# a T-Beam Supreme's settings, link and messages through the page. The T-Beam is Tropo Pi's stand-in for one (its
# tests/fake_lily.py), the DM-32UV RadioFoundry's simulated one where a Tropo checkout has it built (RFOUNDRY_CHECKOUT).
#
# Needs what test_page.py needs. KEEP=folder keeps the pictures.

import os
import time
import unittest

import test_page as tp          # (it says where run_here.py and Tropo Pi's tests are)
import fake_lily

FIRMWARE = os.environ.get("RFOUNDRY_CHECKOUT", os.path.join(tp.TOP, "..", "tropo"))
DM32 = os.access(os.path.join(FIRMWARE, "tests", "host", "navSim"), os.X_OK)
UNITS = {"Auto": "by what is plugged in", "DM-32UV": "2 m + 70 cm, FM and DMR", "T-Beam Supreme": "SX1262, 865 MHz", "T-Deck": "SX1262, 865 MHz",
         "T-Display P4": "SX1262, 433 MHz", "All": "every page and setting"}
ANY = ["Band plans", "APRS", "Packet radio", "Weather station", "Mail", "The tablet"]           # whichever it is, and with none
NO_RADIO = ["Repeater maps", "Satellites", "Callsign and pictures", "Headset jack"]            # a DM-32UV's, that do without one too
OWN = ["DMR data", "Firmware", "Codeplug", "Codeplug backups"]                                  # nobody else's
# What can be seen: More's rows, the tabs of Messages, the ways to send a photo, the cards of Pictures; and the headings with nothing under them
SEEN = """() => {
  const was = cur, seen = e => e.offsetParent !== null, name = e => e.innerText.trim().split("\\n")[0], o = {};
  go("s-more"); o.more = [...document.querySelectorAll("#s-more [data-go]")].filter(seen).map(e => e.querySelector(".grow").innerText.trim().split("\\n")[0]);
  o.bare = [...document.querySelectorAll("#s-more h3")].filter(h => seen(h) && ![...h.nextElementSibling.querySelectorAll("[data-go]")].some(seen)).length;
  go("s-msg"); o.messages = [...document.querySelectorAll("#m-seg button")].filter(seen).map(name);
  go("s-cam"); $("cam-pick").hidden = false; o.photo = [...document.querySelectorAll(".cam-send button")].filter(seen).map(name); $("cam-pick").hidden = true;
  go("s-pics"); o.pictures = [...document.querySelectorAll("#s-pics button[data-go], #s-pics .card h2")].filter(seen).map(name);
  go(was); o.title = $("s-tlk").dataset.title; return o; }"""


@unittest.skipIf(tp.sync_playwright is None and not os.environ.get("CI"), "needs playwright")
class TestUnit(unittest.TestCase):
    setUpClass = classmethod(tp.TestPage.setUpClass.__func__)
    setUp, tablet, page, until = (getattr(tp.TestPage, n) for n in ("setUp", "tablet", "page", "until"))

    def lily(self, **kw):
        r = fake_lily.FakeLily(**kw)
        self.addCleanup(r.close)
        return r, {"name": r.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}

    def note(self, pg, says, s=40):
        self.until(pg, "document.getElementById('tab-unit-note').innerText.includes(%r)" % says, s)

    def pick(self, pg, name):
        pg.locator("#tab-unit button", has=pg.locator("b", has_text=name)).first.tap()

    def seen(self, pg):
        o = pg.evaluate(SEEN)
        self.assertEqual(o["bare"], 0, "a heading with nothing under it: %s" % o)
        return o

    def its(self, o, more, title, messages=("APRS", "Mail", "Tropo Chat"), photo=("Over the", "In an email"), pictures=("Camera", "BY RADIO")):
        """Those pages, and only those"""
        self.assertEqual(sorted(o["more"]), sorted(more + [title]))
        self.assertEqual((o["title"], o["messages"]), (title, list(messages)))
        photo = (*photo, "On Tropo Chat")       # (with any radio, and with none)
        self.assertEqual([[p for p in photo if x.startswith(p)] for x in o["photo"]], [[p] for p in photo], o["photo"])
        self.assertEqual([x.upper() for x in o["pictures"]], [x.upper() for x in pictures])

    SSTV = ("Send a picture", "Camera", "Sent and heard")
    ALL_WAYS = ("By SSTV", "Over DMR data", "Over the", "In an email")

    def test_a_button_for_each(self):
        h = self.tablet()
        for size in ((601, 893), (962, 532), (360, 740)):
            pg, bad = self.page(h, "/", size=size)
            self.note(pg, "Nothing is on the cable")
            b = pg.evaluate("[...document.querySelectorAll('#tab-unit button')].map(b => [b.querySelector('b').innerText, b.querySelector('small').innerText, "
                            "[...b.children].every(c => c.scrollWidth <= b.clientWidth) && b.scrollWidth <= b.clientWidth, b.getBoundingClientRect().height])")
            self.assertEqual({x[0]: x[1] for x in b}, UNITS)
            self.assertTrue(all(x[2] and x[3] >= 48 for x in b), (size, b))          # all of its words in it, and big enough for a finger
            self.assertEqual(pg.evaluate("document.querySelector('#s-sum .col').firstElementChild.id"), "tab-unit")
            self.assertEqual(bad, [])

    def test_no_radio(self):
        """Nothing plugged in: what does without a radio, or is the same with any; and each unit's pages to look at"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "Nothing is on the cable")
        self.its(self.seen(pg), ANY + NO_RADIO, "Radio link", photo=("By SSTV", "Over the", "In an email"), pictures=self.SSTV)
        for name, link in (("T-Beam Supreme", "865 MHz link"), ("T-Deck", "865 MHz link"), ("T-Display P4", "70 cm link")):
            self.pick(pg, name)
            self.its(self.seen(pg), ANY + [name], link)
            self.assertEqual(h.ask("/api/tab")[1]["set"]["unit"], {"T-Beam Supreme": "tbeam", "T-Deck": "tdeck", "T-Display P4": "p4"}[name])
        self.note(pg, "doesn't answer over USB yet")
        pg.evaluate("go('s-lily')")                 # its own page: no form with nothing to fill it, and it says why
        self.until(pg, "document.getElementById('ly-note').innerText.includes(\"doesn't answer over USB yet\")")
        self.assertFalse(pg.is_visible("#ly-set"))
        self.assertEqual(pg.inner_text("#ttl"), "T-Display P4")
        pg.evaluate("go('s-sum')")
        self.pick(pg, "DM-32UV")
        self.its(self.seen(pg), ANY + NO_RADIO + OWN, "70 cm link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV)
        self.pick(pg, "All")
        self.its(self.seen(pg), ANY + NO_RADIO + OWN + ["LilyGO radio"], "Radio link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV + ("By radio",))
        # Kept, for the next time it is opened
        pg.reload()
        self.until(pg, "document.querySelector('#tab-unit button.on') && document.querySelector('#tab-unit button.on b').innerText === 'All'")
        self.assertEqual(bad, [])

    def test_a_t_beam_plugged_in(self):
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "Nothing is on the cable")
        r, usb = self.lily()
        h.given(usb=[usb])
        self.note(pg, "The T-Beam Supreme is on the cable")
        self.its(self.seen(pg), ANY + ["T-Beam Supreme"], "865 MHz link")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#tab-unit button.there b')].map(b => b.innerText)"), ["T-Beam Supreme"])
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "unit-tbeam.png"))
        end = time.monotonic() + 20
        while r.time is None and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual(r.host, 1)                 # it is told that this end runs on a battery
        self.assertIsNotNone(r.time)                # ... and the time, as its GPS has none yet
        # Its settings, read and changed on its own page; what it refuses is said, and stays in its box
        pg.evaluate("go('s-lily')")
        self.until(pg, "!document.getElementById('ly-set').disabled && document.getElementById('ly-call').value === 'ZL0TST'")
        pg.fill("#ly-call", "zl2tdk")
        pg.locator("#ly-save").tap()
        self.until(pg, "document.getElementById('ly-save').disabled && document.getElementById('ly-save').innerText === 'Save on the radio'")
        self.assertEqual((r.settings["call"], r.puts), ("ZL2TDK", [{"call": "ZL2TDK"}]))
        # A message there and back over its link
        pg.evaluate("go('s-tlk')")
        self.until(pg, "document.getElementById('t-state').innerText === 'On, 865.000 MHz'")
        self.assertFalse(pg.is_visible("#t-onoff"))             # it is always on
        pg.fill("#t-to", "ZL2XYZ-9")
        pg.fill("#t-text", "On my way up")
        pg.locator("#t-send").tap()
        end = time.monotonic() + 20
        while not r.got and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual([(g[0], g[4]) for g in r.got], [("ZL2XYZ-9", b"On my way up")])
        next(iter(r.jobs.values()))[0] = fake_lily.radio_lily.ST_DELIVERED
        self.until(pg, "document.getElementById('t-list').innerText.includes('has it')")
        r.came("ZL2XYZ-9", 5, "Kettle's on".encode())
        self.until(pg, "document.getElementById('t-list').innerText.includes(\"Kettle's on\")")
        # Unplugged: what is a T-Beam's goes, after a while (a plug that is moved isn't unplugged)
        pg.evaluate("go('s-lily')")
        h.given(usb=[])
        time.sleep(5)
        self.assertEqual(pg.evaluate("cur"), "s-lily")
        self.until(pg, "cur === 's-sum'", 40)
        self.note(pg, "Nothing is on the cable")
        self.assertEqual(bad, [])

    @unittest.skipUnless(DM32, "needs a Tropo checkout with cpsSim and navSim built (RFOUNDRY_CHECKOUT)")
    def test_one_for_the_other(self):
        """The DM-32UV on the cable, then a T-Beam in its place, with one of the DM-32UV's pages open"""
        import stand_in_radio
        dm = stand_in_radio.StandIn(FIRMWARE)
        self.addCleanup(dm.close)
        h = self.tablet(usb=[{"name": dm.port}])
        pg, bad = self.page(h, "/")
        self.note(pg, "The DM-32UV is on the cable")
        self.its(self.seen(pg), ANY + NO_RADIO + OWN, "70 cm link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV)
        pg.evaluate("go('s-fw')")
        r, usb = self.lily()
        h.given(usb=[usb])
        self.until(pg, "cur === 's-sum'", 40)
        self.note(pg, "The T-Beam Supreme is on the cable")
        self.its(self.seen(pg), ANY + ["T-Beam Supreme"], "865 MHz link")
        # One picked by hand stays, whatever is on the cable, and it says which that is
        self.pick(pg, "DM-32UV")
        self.note(pg, "The T-Beam Supreme is the one on the cable")
        self.its(self.seen(pg), ANY + NO_RADIO + OWN, "70 cm link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
