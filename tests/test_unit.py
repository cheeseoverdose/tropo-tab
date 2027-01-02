#!/usr/bin/env python3
# test_unit.py - the switch at the top of the Summary (web/tab-unit.js), as a finger uses it: a button for each unit with the
# radio that is inside it; Auto going by what is plugged into the tablet; each unit's own pages and settings, and no other's; with
# no radio attached none of all that, on any page; and
# a T-Beam Supreme's settings, link and messages through the page, a T-Deck's, which is told there which radio is inside it, a
# T-Display P4's, whose port is another kind, and a relay's on a T3-S3, which has no GPS. Those are Tropo Pi's stand-ins for them (its tests/fake_lily.py), the DM-32UV
# RadioFoundry's simulated one where a Tropo checkout has it built (RFOUNDRY_CHECKOUT).
#
# Needs what test_page.py needs. KEEP=folder keeps the pictures.

import json
import os
import time
import unittest

import test_page as tp          # (it says where run_here.py and Tropo Pi's tests are)
import fake_lily

FIRMWARE = os.environ.get("RFOUNDRY_CHECKOUT", os.path.join(tp.TOP, "..", "tropo"))
DM32 = os.access(os.path.join(FIRMWARE, "tests", "host", "navSim"), os.X_OK)
UNITS = {"Auto": "whichever is attached", "DM-32UV": "2 m + 70 cm, FM and DMR", "T-Beam Supreme": "SX1262, 865 MHz", "T-Deck": "SX1262, 865 or 433 MHz",
         "T-Display P4": "SX1262, 433 MHz", "T3-S3 relay": "SX1262, 865 MHz", "All": "show everything"}
ANY = ["Band plans", "APRS", "Packet radio", "Mail", "Weather pages", "Star fix", "Claude", "Tablet"]           # whichever it is
LILY = ["Radio by Bluetooth", "LilyGO firmware"]                   # a LilyGO radio's, and with none: what connects one, and what puts Tropo on it
OWN = ["Repeater maps", "Satellites", "Callsign", "Headset jack", "DMR data", "DM-32UV firmware", "Codeplug", "Codeplug backups"]                 # a DM-32UV's, nobody else's
# What can be seen: More's rows, the tabs of Messages, the ways to send a photo, the cards of Pictures; and the headings with nothing under them
SEEN = """() => {
  const was = cur, seen = e => e.offsetParent !== null, name = e => e.innerText.trim().split("\\n")[0], o = {};
  go("s-more"); o.more = [...document.querySelectorAll("#s-more [data-go]")].filter(seen).map(e => e.querySelector(".grow").innerText.trim().split("\\n")[0]);
  o.bare = [...document.querySelectorAll("#s-more h3")].filter(h => seen(h) && ![...h.nextElementSibling.querySelectorAll("[data-go]")].some(seen)).length;
  go("s-msg"); o.messages = [...document.querySelectorAll("#m-seg button")].filter(seen).map(name);
  go("s-cam"); $("cam-pick").hidden = false; o.photo = [...document.querySelectorAll(".cam-send button")].filter(seen).map(name); $("cam-pick").hidden = true;
  go("s-pics"); o.pictures = [...document.querySelectorAll("#s-pics button[data-go], #s-pics .card h2")].filter(seen).map(name); o.receive = seen($("rx-on"));
  go("s-sum"); o.sum = [...document.querySelectorAll("#s-sum .rows .grow")].filter(seen).map(name); o.fold = $("tab-unit-f").open && !seen($("tab-unit-v"));
  go("s-gps"); o.gps = [seen($("g-state")), [...document.querySelectorAll("#gp-rows .tab-row span:first-child")].map(e => e.firstChild.data)]; go("s-cam"); o.ask = seen($("cam-ask")); go("s-pi"); o.cable = seen($("tab-cables"));
  go(was); o.title = $("s-tlk").dataset.title; return o; }"""


@unittest.skipIf(tp.sync_playwright is None and not os.environ.get("CI"), "needs playwright")
class TestUnit(unittest.TestCase):
    setUpClass = classmethod(tp.TestPage.setUpClass.__func__)
    setUp, tablet, page, until = (getattr(tp.TestPage, n) for n in ("setUp", "tablet", "page", "until"))

    def lily(self, **kw):
        r = fake_lily.FakeLily(**kw)
        self.addCleanup(r.close)
        return r, {"name": r.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}

    def p4(self, **kw):
        r = fake_lily.FakeP4(**kw)
        self.addCleanup(r.close)
        return r, {"name": r.port, "vid": 0x1A86, "pid": 0x55D3, "chip": "CdcAcm", "product": "USB Single Serial"}

    def deck(self, **kw):
        r = fake_lily.FakeDeck(**kw)
        self.addCleanup(r.close)
        return r, {"name": r.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}

    def lines(self, h, port):
        """How the port's two control lines have been: every (DTR, RTS)"""
        with open(os.path.join(h.files, "lines.txt")) as f:
            return {tuple(x.split()[1:]) for x in f if x.split()[0] == port}

    def note(self, pg, says, s=40):
        self.until(pg, "document.getElementById('tab-unit-note').textContent.includes(%r)" % says, s)

    def pick(self, pg, name):
        on = "[...document.querySelectorAll('#tab-unit button.on b')].some(b => b.textContent === %r)" % name
        for _ in range(4):                      # (on a slow computer what comes in above it can move it from under the finger, and the page that has just begun fold it once more)
            try:
                if not pg.evaluate("document.getElementById('tab-unit-f').open"):
                    pg.locator("#tab-unit-f > summary").tap(timeout=4000)
                pg.locator("#tab-unit button", has=pg.locator("b", has_text=name)).first.tap(timeout=4000)
                pg.wait_for_function(on, timeout=4000)
                return
            except Exception:
                pass
        self.fail("%s was tapped four times and isn't on" % name)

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
        self.assertEqual((o["fold"], "Radio" in o["sum"], o["gps"][0], o["ask"]), (True, True, True, True))

    def none(self, pg, own=()):
        """No radio attached: nothing of one anywhere, but what gets one attached"""
        o = self.seen(pg)
        self.assertEqual(sorted(o["more"]), sorted(LILY + ["Weather pages", "Star fix", "Claude", "Tablet", *own]))
        self.assertEqual((o["messages"], o["photo"], o["pictures"], o["receive"], o["sum"]), ([], ["On Tropo Chat"], ["Camera"], False, ["GPS", "Kestrel"]), o)
        self.assertEqual((o["fold"], o["gps"][0], o["ask"], o["cable"]), (False, False, False, False), o)
        self.assertNotIn("The radio", o["gps"][1])
        self.assertEqual(pg.evaluate("msgSeg"), "chat")

    SSTV = ("Send a picture", "Camera", "Sent and received")
    ALL_WAYS = ("As SSTV", "Over DMR data", "Over the", "In an email")

    def test_a_button_for_each(self):
        h = self.tablet()
        for size in ((601, 893), (962, 532), (360, 740)):
            pg, bad = self.page(h, "/", size=size)
            self.note(pg, "No radio is attached")
            row = pg.locator("#tab-unit-f > summary")                               # a row that opens
            self.assertEqual((row.inner_text().split(), pg.locator("#tab-unit .tab-units").is_visible()), (["Radio", "Not", "attached"], False))
            for _ in range(3):                                                      # (on a slow computer what comes in above it can move it from under the finger)
                row.tap()
                try:
                    pg.locator("#tab-unit .tab-units button").first.wait_for(timeout=4000)
                    break
                except Exception:
                    self.assertFalse(pg.evaluate("document.getElementById('tab-unit-f').open"))
            b = pg.evaluate("[...document.querySelectorAll('#tab-unit .tab-units button')].map(b => [b.querySelector('b').innerText, b.querySelector('small').innerText, "
                            "[...b.children].every(c => c.scrollWidth <= b.clientWidth) && b.scrollWidth <= b.clientWidth, b.getBoundingClientRect().height])")
            self.assertEqual({x[0]: x[1] for x in b}, UNITS)
            self.assertTrue(all(x[2] and x[3] >= 48 for x in b), (size, b))          # all of its words in it, and big enough for a finger
            self.assertEqual(pg.evaluate("document.querySelector('#s-sum .col').firstElementChild.id"), "tab-unit")
            self.assertEqual(bad, [])

    def test_no_radio(self):
        """Nothing attached: nothing of a radio on any page; and each unit's pages to look at, if one picks it"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "No radio is attached")
        self.none(pg)
        for name, link in (("T-Beam Supreme", "865 MHz link"), ("T-Deck", "865 MHz link"), ("T3-S3 relay", "865 MHz link"), ("T-Display P4", "70 cm link")):
            self.pick(pg, name)
            self.its(self.seen(pg), ANY + [name] + LILY, link)
            self.assertEqual(h.ask("/api/tab")[1]["set"]["radios"], "auto")
        self.note(pg, "Use the USB-C socket farther from its headphone socket")
        for name, says in (("T-Display P4", "farther from its headphone socket to see and change its settings"), ("T-Deck", "Connect the T-Deck to see and change its settings")):
            self.pick(pg, name)
            pg.evaluate("go('s-lily')")             # its own page: no form with nothing to fill it, and it says why
            self.until(pg, "document.getElementById('ly-note').innerText.includes(%r)" % says)
            self.assertFalse(pg.is_visible("#ly-set"))
            self.assertEqual(pg.inner_text("#ttl"), name)
            pg.evaluate("go('s-sum')")
        self.note(pg, "It isn't attached. Its pages show until you pick Auto.")
        self.assertFalse(pg.is_visible("#tab-unit-ask"))
        self.pick(pg, "DM-32UV")
        self.its(self.seen(pg), ANY + OWN, "70 cm link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV)
        self.pick(pg, "Auto")
        self.none(pg)
        # One that is picked isn't there the next time it is opened, and All is
        self.pick(pg, "DM-32UV")
        pg.reload()
        self.until(pg, "document.querySelector('#tab-unit button.on') && document.querySelector('#tab-unit button.on b').textContent === 'Auto' && !!S")
        self.none(pg)
        self.pick(pg, "All")
        everything = ANY + OWN + ["LilyGO radio"] + LILY, "Radio link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV + ("By radio",)
        self.its(self.seen(pg), *everything)
        end = time.monotonic() + 15
        while h.ask("/api/tab")[1]["set"]["radios"] != "all" and time.monotonic() < end:
            time.sleep(0.2)
        pg.reload()
        self.until(pg, "document.querySelector('#tab-unit button.on') && document.querySelector('#tab-unit button.on b').textContent === 'All' && !!S")
        self.its(self.seen(pg), *everything)
        self.assertEqual(bad, [])

    def test_what_is_kept(self):
        """With no radio, what came by radio is kept: a line under Tropo Chat says so and shows it; what is new shows by itself, and goes once it is read"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "No radio is attached")
        pg.locator("nav button[data-s=s-msg]").tap()
        self.until(pg, "document.getElementById('m-chat').offsetParent !== null")
        time.sleep(1)
        self.assertFalse(pg.locator("#tab-kept").is_visible())                      # (nothing is)
        self.assertEqual(h.ask("/api/packet/aprs", {"to": "ZL2XYZ-9", "text": "Back at six"})[0], 200)
        pg.evaluate("go('s-sum')")
        pg.locator("nav button[data-s=s-msg]").tap()
        self.until(pg, "document.getElementById('tab-kept').offsetParent !== null", 15)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "unit-kept.png"))
        pg.locator("#tab-kept a").tap()
        self.until(pg, "document.getElementById('k-clist').innerText.includes('ZL2XYZ-9')", 15)
        seen = "[...document.querySelectorAll('#m-seg button')].filter(e => e.offsetParent !== null).map(e => e.dataset.m)"
        self.assertEqual(pg.evaluate(seen), ["aprs", "mail", "voice", "chat"])
        pg.evaluate("go('s-sum')")
        pg.locator("nav button[data-s=s-msg]").tap()
        self.assertEqual(pg.evaluate("[%s, msgSeg]" % seen), [[], "chat"])            # (once: the next time it is as before)
        # One that has just come, and isn't read: it has its tab, until it is
        pg.evaluate("document.getElementById('m-b-aprs').hidden = false; go('s-sum'); drawKind(S)")
        pg.evaluate("go('s-msg'); mSeg('aprs')")
        self.assertEqual(pg.evaluate(seen), ["aprs", "chat"])
        pg.evaluate("document.getElementById('m-b-aprs').hidden = true; drawKind(S)")
        self.assertEqual(pg.evaluate("[%s, msgSeg]" % seen), [["aprs", "chat"], "aprs"])       # not from under who reads it
        pg.evaluate("go('s-sum'); go('s-msg')")
        self.assertEqual(pg.evaluate("[%s, msgSeg]" % seen), [[], "chat"])
        self.assertEqual(bad, [])

    def test_a_slow_start(self):
        """What the scripts after the switch put on More is there, however late they come"""
        h = self.tablet()

        def late(pg):
            pg.route("**/tab-boards.js", lambda r: (time.sleep(3), r.continue_()))
        pg, bad = self.page(h, "/", before=late)
        self.until(pg, "document.readyState === 'complete' && !!S", 30)
        self.none(pg)
        self.assertEqual(bad, [])

    def test_a_t_beam_plugged_in(self):
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "No radio is attached")
        self.none(pg)
        r, usb = self.lily()
        h.given(usb=[usb])
        self.note(pg, "The T-Beam Supreme is connected")
        self.its(self.seen(pg), ANY + ["T-Beam Supreme"] + LILY, "865 MHz link")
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
        self.until(pg, "document.getElementById('ly-save').disabled && document.getElementById('ly-save').innerText === 'Save to the radio'")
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
        # Unplugged, with another's pages picked: all of it goes, after a while (a plug that is moved isn't unplugged), but not the page from under who is typing
        pg.evaluate("go('s-sum')")
        self.pick(pg, "T-Deck")
        pg.evaluate("go('s-lily')")
        h.given(usb=[])
        time.sleep(5)
        self.assertEqual(pg.evaluate("[cur, tropoUnit.none()]"), ["s-lily", False])
        pg.evaluate("go('s-tlk')")
        pg.locator("#t-text").tap()
        pg.locator("#t-text").fill("Almost th")
        self.until(pg, "tropoUnit.none()", 40)
        time.sleep(4)
        self.assertEqual(pg.evaluate("cur"), "s-tlk")
        pg.evaluate("document.activeElement.blur()")
        self.until(pg, "cur === 's-sum'", 10)
        self.note(pg, "No radio is attached")
        self.none(pg)
        self.assertEqual(bad, [])

    def saved(self, pg):
        self.until(pg, "document.getElementById('ly-save').disabled && document.getElementById('ly-save').innerText === 'Save to the radio'")

    def inside(self, pg):
        """What each button says is in its radio"""
        return dict(pg.evaluate("[...document.querySelectorAll('#tab-unit .tab-units button')].map(b => [b.querySelector('b').innerText, b.querySelector('small').innerText])"))

    def test_to_everyone(self):
        """A button that says that everyone gets it, under Messages and on the link's page; and what came to everyone, with whom it is from"""
        r, usb = self.lily()
        h = self.tablet(usb=[usb], drop=False)
        pg, bad = self.page(h, "/")
        self.note(pg, "The T-Beam Supreme is connected")
        text = "ids => ids.map(i => { const e = document.getElementById(i); return e.offsetParent === null ? null : e.textContent.trim(); })"
        pg.evaluate("go('s-msg')")
        self.assertEqual(pg.evaluate(text, ["k-new", "k-all"]), ["New message", "Send to everyone"])
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "all-list.png"), full_page=True)
        pg.locator("#k-all").tap()
        self.until(pg, "document.getElementById('k-tt').textContent === 'To everyone'", 5)
        self.assertEqual(pg.evaluate(text, ["k-send", "k-ackrow", "k-tofield"]), ["Send to everyone", None, None])
        self.assertIn("Every Tropo radio in range gets this", pg.evaluate(text, ["k-allnote"])[0])
        pg.locator("#k-text").fill("Hut is full")
        pg.locator("#k-send").tap()
        self.until(pg, "document.getElementById('k-bubs').textContent.includes('sent to everyone')", 20)
        self.assertEqual([(m["station"], m["msgno"], m["text"]) for m in r.packet.msgs], [("ALL", "", "Hut is full")])
        r.packet.add_msg(0, "ZL2XYZ-7", "Room at the next one")
        r.packet.msgs[0]["read"] = 2                                # (as its firmware says it: to everyone, not read yet)
        self.until(pg, "/Room at the next oneZL2XYZ-7 · /.test(document.getElementById('k-bubs').textContent)", 20)
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "all-thread.png"), full_page=True)
        self.until(pg, "true", 1)
        pg.locator("#k-back").tap()
        self.until(pg, "document.getElementById('k-clist').innerText.replace(/\\s+/g, ' ').startsWith('Everyone ZL2XYZ-7: Room at the next one')", 10)
        pg.locator("#k-new").tap()                                  # (one to somebody is as it was)
        self.assertEqual(pg.evaluate(text, ["k-send", "k-allnote"]) + [pg.is_visible("#k-ackrow"), pg.is_visible("#k-tofield")], ["Send", None, True, True])
        # The link's own page
        pg.evaluate("go('s-tlk')")
        self.until(pg, "document.getElementById('t-who').offsetParent !== null", 10)
        self.assertEqual(pg.evaluate(text, ["t-send"]), ["Send"])
        pg.locator("#t-who button", has_text="To everyone").tap()
        self.assertEqual(pg.evaluate(text, ["t-send", "t-tofield", "t-files", "t-size"]), ["Send to everyone", None, None, None])
        pg.locator("#t-text").fill("Net at eight")
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "all-link.png"), full_page=True)
        pg.locator("#t-send").tap()
        self.until(pg, "document.getElementById('t-list').textContent.includes('To everyone · sending')", 20)
        self.assertEqual([g[:2] for g in r.got], [("QST", 5)])
        for j in r.jobs.values():
            j[0] = fake_lily.radio_lily.ST_SENT
        self.until(pg, "document.getElementById('t-list').textContent.includes('Sent to everyone')", 20)
        time.sleep(3)                                               # (and it stays as it was picked, whatever the page reads meanwhile)
        self.assertEqual(pg.evaluate(text, ["t-send"]), ["Send to everyone"])
        pg.locator("#t-who button", has_text="To one callsign").tap()
        self.assertEqual(pg.evaluate(text, ["t-send"]), ["Send"])
        time.sleep(3)
        self.assertEqual(pg.evaluate(text, ["t-send"]), ["Send"])
        self.assertEqual(bad, [])
        # The DM-32UV can't yet: no button among its pages. Nor can a radio of LilyGO's with older firmware, and that is said
        pg.evaluate("go('s-sum')")
        self.pick(pg, "DM-32UV")
        pg.evaluate("go('s-msg')")
        self.assertEqual(pg.evaluate(text, ["k-all"]), [None])
        h.given(usb=[])
        old, usb = self.lily(uid=b"TBSUPR\xa1\xb2\xc3\xd4\xe5\x07")
        old.version = old.version.replace(b",MSG_ALL", b"")
        h.given(usb=[usb])
        pg.evaluate("go('s-sum')")
        self.pick(pg, "Auto")
        self.until(pg, "S.bridge.gps.radio && S.bridge.gps.radio.everyone === false", 40)
        pg.evaluate("go('s-msg'); if (!document.getElementById('k-back').offsetParent) 0; else document.getElementById('k-back').click()")
        pg.locator("#k-all").tap()
        self.until(pg, "/newest firmware first/.test(document.getElementById('toast').textContent)", 5)
        self.assertFalse(pg.is_visible("#k-thread"))

    def test_a_t_deck_plugged_in(self):
        """One straight from the box: the Summary says that it hasn't been told which radio is inside it, and its page asks that first. Then its band is
        the link's name, and its messages go; and one with the other radio in its place"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "No radio is attached")
        r, usb = self.deck(told=False)
        h.given(usb=[usb])
        self.note(pg, "The T-Deck is connected")
        self.until(pg, "document.getElementById('tab-unit-ask').offsetParent !== null")
        self.assertEqual(pg.inner_text("#tab-unit-ask p"), "This T-Deck hasn't been told which radio is inside it.")
        self.its(self.seen(pg), ANY + ["T-Deck"] + LILY, "70 cm link")              # (what it takes itself for)
        self.assertEqual((pg.evaluate("[...document.querySelectorAll('#tab-unit button.there b')].map(b => b.innerText)"), self.inside(pg)["T-Deck"]), (["T-Deck"], "SX1262, 433 MHz"))
        self.assertEqual(r.host, 1)
        if os.environ.get("KEEP"):
            pg.locator("#tab-unit").screenshot(path=os.path.join(os.environ["KEEP"], "unit-tdeck-asks.png"))
        pg.locator("#tab-unit-ask button").tap()
        self.until(pg, "cur === 's-lily' && document.querySelector('#ly-first #lo-deck') && document.getElementById('lo-deck').offsetParent !== null")
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "unit-tdeck-first.png"))
        pg.select_option("#lo-deck", "1")
        pg.locator("#ly-save").tap()
        self.saved(pg)
        self.assertEqual(r.puts, [{"deck": 1}])
        self.until(pg, "document.getElementById('ly-freq_mhz').value === '865.000' && !document.getElementById('ly-first').childElementCount && document.getElementById('lo-deck').value === '1'")
        self.until(pg, "KIND.link === '865 MHz link' && KIND.radio === 'SX1262, 865 MHz'")
        pg.evaluate("go('s-sum')")
        self.until(pg, "document.getElementById('tab-unit-ask').offsetParent === null")
        self.assertEqual(self.inside(pg), UNITS | {"Auto": "T-Deck", "T-Deck": "SX1262, 865 MHz"})
        self.its(self.seen(pg), ANY + ["T-Deck"] + LILY, "865 MHz link")
        # What only it has, and a message there and back
        pg.evaluate("go('s-lily')")
        self.assertIn("Tropo Deck", pg.inner_text("#ly-now"))
        for there, what in ((False, "#ly-contrast"), (False, "#ly-usb_charge"), (True, "#ly-track_m"), (True, "#lo-kb_light"), (True, "#lo-volume")):
            self.assertEqual(pg.is_visible(what), there, what)
        pg.locator("#lo-night").tap()
        pg.locator("#ly-save").tap()
        self.saved(pg)
        self.assertEqual(r.puts[1:], [{"night": True}])
        pg.evaluate("go('s-tlk')")
        self.until(pg, "document.getElementById('t-state').innerText === 'On, 865.000 MHz'")
        pg.fill("#t-to", "ZL2XYZ-9")
        pg.fill("#t-text", "On my way up")
        pg.locator("#t-send").tap()
        end = time.monotonic() + 20
        while not r.got and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual([(g[0], g[4]) for g in r.got], [("ZL2XYZ-9", b"On my way up")])
        r.came("ZL2XYZ-9", 5, "Kettle's on".encode())
        self.until(pg, "document.getElementById('t-list').innerText.includes(\"Kettle's on\")")
        # One with the 433 MHz radio in its place, which has been told so
        t, usb = self.deck(deck=0)
        h.given(usb=[usb])
        self.until(pg, "KIND.link === '70 cm link' && KIND.radio === 'SX1262, 433 MHz'", 40)
        pg.evaluate("go('s-sum')")
        self.note(pg, "The T-Deck is connected")
        self.assertEqual((self.inside(pg)["T-Deck"], pg.is_visible("#tab-unit-ask")), ("SX1262, 433 MHz", False))
        self.its(self.seen(pg), ANY + ["T-Deck"] + LILY, "70 cm link")
        self.assertEqual(bad, [])

    def test_a_p4_plugged_in(self):
        """Its port's two control lines are never put on (they are its reset and its BOOT button), its speed goes up, and its page
        has what only it has"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "No radio is attached")
        r, usb = self.p4()
        h.given(usb=[usb])
        self.note(pg, "The T-Display P4 is connected")
        self.its(self.seen(pg), ANY + ["T-Display P4"] + LILY, "70 cm link")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#tab-unit button.there b')].map(b => b.innerText)"), ["T-Display P4"])
        self.assertEqual((r.bauds, r.host), ([921600], 1))
        self.assertEqual(self.lines(h, r.port), {("0", "0")})
        end = time.monotonic() + 20                 # and nothing on this cable can key it: no word of that when the tablet runs low
        while not self.told(h).get("lily") and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual((self.told(h)["lily"], self.told(h)["text"]), (True, "Radio connected"))
        pg.evaluate("go('s-lily')")
        self.until(pg, "!document.getElementById('ly-set').disabled && document.getElementById('ly-call').value === 'ZL0TST' && document.getElementById('lo-night')")
        self.assertIn("Tropo P4", pg.inner_text("#ly-now"))
        self.assertFalse(pg.is_visible("#ly-contrast"))
        pg.locator("#lo-night").tap()
        pg.select_option("#lo-sleep_s", "0")
        pg.locator("#ly-save").tap()
        self.until(pg, "document.getElementById('ly-save').disabled && document.getElementById('ly-save').innerText === 'Save to the radio'")
        self.assertEqual(r.puts, [{"night": True, "sleep_s": 0}])
        if os.environ.get("KEEP"):
            pg.locator("#ly-own").screenshot(path=os.path.join(os.environ["KEEP"], "unit-p4-own.png"))
        pg.evaluate("go('s-tlk')")
        self.until(pg, "document.getElementById('t-state').innerText === 'On, 432.650 MHz'")
        pg.fill("#t-to", "ZL2XYZ-9")
        pg.fill("#t-text", "On my way up")
        pg.locator("#t-send").tap()
        end = time.monotonic() + 20
        while not r.got and time.monotonic() < end:
            time.sleep(0.1)
        self.assertEqual([(g[0], g[4]) for g in r.got], [("ZL2XYZ-9", b"On my way up")])
        # A T-Beam in its place: that one's port has both lines on, as any other has
        t, usb = self.lily()
        h.given(usb=[usb])
        self.note(pg, "The T-Beam Supreme is connected")
        self.assertEqual((self.lines(h, t.port), self.lines(h, r.port)), ({("1", "1")}, {("0", "0")}))
        self.assertEqual(bad, [])

    def test_a_relay_plugged_in(self):
        """It has no GPS: where it stands is told to it here, by the tablet's own position; and nothing says that one is awaited, or a track of it"""
        h = self.tablet()
        pg, bad = self.page(h, "/")
        self.note(pg, "No radio is attached")
        r = fake_lily.FakeRelay()
        self.addCleanup(r.close)
        h.given(usb=[{"name": r.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}])
        self.note(pg, "The T3-S3 relay is connected")
        self.its(self.seen(pg), ANY + ["T3-S3 relay"] + LILY, "865 MHz link")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#tab-unit button.there b')].map(b => b.innerText)"), ["T3-S3 relay"])
        pg.evaluate("go('s-gps')")
        self.until(pg, "document.getElementById('gp-rows').textContent.includes('Connected, no GPS in it')", 15)
        self.assertEqual(pg.inner_text("#g-state"), "Connected, no GPS in it")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('#tr-list .tr-r b')].map(b => b.textContent)"), [])
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "unit-relay-gps.png"), full_page=True)
        pg.evaluate("go('s-lily')")
        self.until(pg, "!document.getElementById('ly-set').disabled && document.getElementById('ly-call').value === 'RELAY1' && document.getElementById('lo-place')")
        now = pg.inner_text("#ly-now")
        self.assertTrue("Hears\nZL2XYZ-9, -92 dBm" in now and "Tropo Relay" in now and "GPS" not in now and "Unread" not in now, now)
        for there, what in ((True, "#ly-contrast"), (False, "#ly-usb_charge"), (False, "#ly-track_m"), (True, "#lo-wifi_pw"), (True, "#bd-own")):
            self.assertEqual(pg.is_visible(what), there, what)
        here = pg.locator("#ly-own button", has_text="Use my position")
        here.tap()
        self.until(pg, "document.getElementById('toast').textContent === 'No position yet'", 5)
        h.given(gps={"has": True, "seen": 9, "used": 8, "fix": {"lat": -37.787012, "lon": 175.279304}})
        self.until(pg, "gfix !== null", 40)
        here.tap()
        self.assertEqual(pg.input_value("#lo-place"), "-37.78701, 175.27930")
        pg.fill("#lo-wifi_ssid", "Home")
        pg.fill("#lo-wifi_pw", "not so secret")
        if os.environ.get("KEEP"):
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "unit-relay.png"), full_page=True)
        pg.locator("#ly-save").tap()
        self.saved(pg)
        self.assertEqual(r.puts, [{"place": "-37.78701, 175.27930", "wifi_ssid": "Home", "wifi_pw": "not so secret"}])
        self.assertEqual(bad, [])

    def told(self, h):
        """What the app's service was last told"""
        try:
            with open(os.path.join(h.files, "state.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    @unittest.skipUnless(DM32, "needs a Tropo checkout with cpsSim and navSim built (RFOUNDRY_CHECKOUT)")
    def test_one_for_the_other(self):
        """The DM-32UV on the cable, then a T-Beam in its place, with one of the DM-32UV's pages open"""
        import stand_in_radio
        dm = stand_in_radio.StandIn(FIRMWARE)
        self.addCleanup(dm.close)
        h = self.tablet(usb=[{"name": dm.port}])
        pg, bad = self.page(h, "/")
        self.note(pg, "The DM-32UV is connected")
        self.its(self.seen(pg), ANY + OWN, "70 cm link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV)
        pg.evaluate("go('s-fw')")
        r, usb = self.lily()
        h.given(usb=[usb])
        self.until(pg, "cur === 's-sum'", 40)
        self.note(pg, "The T-Beam Supreme is connected")
        self.its(self.seen(pg), ANY + ["T-Beam Supreme"] + LILY, "865 MHz link")
        # One picked by hand stays while one is on the cable, whichever, and it says which that is
        self.pick(pg, "DM-32UV")
        self.note(pg, "The T-Beam Supreme is connected. What you send goes through it")
        self.its(self.seen(pg), ANY + OWN, "70 cm link", ("APRS", "Mail", "Voice", "Tropo Chat"), self.ALL_WAYS, self.SSTV)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
