#!/usr/bin/env python3
# test_tracks.py - the Tracks card on the GPS page (tropotab/tracks.py, web/tab-tracks.js), in Chrome: the tracks of a T-Deck and a T-Display P4 by their cables and of a T-Beam by
# Bluetooth, copied from Tropo Pi's stand-ins for them (tests/fake_lily.py): each radio with its own days, a tap for one of them on the map; what is said while one is copied, once the
# radio has gone, and before there was any; and one that was copied before the card was there.
#
#   python3 tests/test_tracks.py          KEEP=folder keeps pictures of the page

import json
import os
import sqlite3
import struct
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "tropo-pi", "tests")]
import fake_lily  # noqa: E402
from fake_lily import radio_link  # noqa: E402
import test_air as ta  # noqa: E402
import test_page as tp  # noqa: E402

ROWS = "[...document.querySelectorAll('#tr-list .tr-r')].map(b => [b.querySelector('b').textContent, b.querySelector('small').textContent, b.querySelector('.tr-n').textContent])"
DAYS = "[...document.querySelectorAll('#tr-list .g-d')].map(b => b.querySelector('b').textContent + (b.classList.contains('on') ? '*' : ''))"


def noon(ago):
    """Noon here, so many days ago"""
    y, m, d = time.localtime()[:3]
    return int(time.mktime((y, m, d - ago, 12, 0, 0, 0, 0, -1)))


def day(ago):
    return time.strftime("%Y-%m-%d", time.localtime(noon(ago)))


class Walks:
    """A radio that recorded a walk on each of several days: [(days ago, points)], a point every ten seconds from noon; and how long it takes to say sixty of them"""
    walks, slow = (), 0.0

    def its(self):
        return [(noon(ago) + 10 * i, ago, i) for ago, n in self.walks for i in range(n)]

    def _nav(self, q):
        its = self.its()
        self.points = len(its)
        if q[0] != radio_link.NAV_TRACK:
            return super()._nav(q)
        seq = struct.unpack_from("<I", q, 1)[0]
        start = 0 if seq == radio_link.NAV_NONE else seq + 1
        its, more = its[start:start + 60], len(its) > start + 60
        time.sleep(self.slow)
        return struct.pack("<BBIH", (radio_link.FROM_OLDEST if not start else 0) | (radio_link.MORE if more else 0), len(its), start + len(its) - 1, 0) + b"".join(
            struct.pack("<iiIhB", -376500000 - 90000 * ago + 900 * i, 1751500000 + 400 * i, t - radio_link.EPOCH, 40 + i % 200, 0 if i else 1) for t, ago, i in its)


class Beam(Walks, ta.AirLily):
    pass


class Deck(Walks, ta.AirDeck):
    pass


class P4(Walks, fake_lily.FakeP4):
    pass


@unittest.skipIf(tp.sync_playwright is None and not os.environ.get("CI"), "needs playwright")
class TestTracks(tp.Pages):
    def radio(self, kind, walks, slow=0.0):
        r = kind()
        self.addCleanup(r.close)
        r.walks, r.slow = walks, slow
        return r

    def usb(self, r):
        """How it is on the tablet's socket"""
        return [{"name": r.port, "vid": 0x1A86, "pid": 0x55D3, "chip": "Ch34x", "product": "USB Single Serial"} if isinstance(r, P4) else
                {"name": r.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}]

    def rows(self, pg, *want, s=40):
        """The card's rows come to be so: (name, what the line under it begins with, days)"""
        end, got = time.monotonic() + s, None
        while time.monotonic() < end:
            got = pg.evaluate(ROWS)
            if len(got) == len(want) and all(g[0] == w[0] and g[1].startswith(w[1]) and g[2] == w[2] for g, w in zip(got, want)):
                return got
            time.sleep(0.2)
        self.fail("%r isn't %r" % (got, want))

    def keep(self, pg, name):
        if os.environ.get("KEEP"):
            pg.locator("#toast").evaluate("e => e.hidden = true") if pg.locator("#toast").count() else None
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "tracks-%s.png" % name), full_page=True)

    def named(self, pg, *ago):
        return pg.evaluate("d => d.map(dayName)", [day(a) for a in ago])

    def test_each_radio_and_its_days(self):
        deck, p4, beam = self.radio(Deck, [(9, 70), (4, 50), (1, 200)]), self.radio(P4, [(4, 30), (2, 40)]), self.radio(Beam, [(n, 20) for n in range(20, 2, -2)] + [(0, 5)], 0.4)
        h = self.tablet(drop=False)
        pg, bad = self.page(h, "/")
        self.until(pg, "typeof tropoAir !== 'undefined' && !!S")
        # No radio yet: how they get here
        pg.evaluate("go('s-gps')")
        self.until(pg, "document.getElementById('tr-how').offsetParent !== null")
        self.assertEqual(pg.evaluate("[%s, document.getElementById('tr-now').hidden]" % ROWS), [[], True])
        self.keep(pg, "none")
        pg.locator("#tr-air").tap()
        self.assertEqual(pg.evaluate("cur"), "s-air")
        pg.evaluate("go('s-gps')")
        # A T-Deck on the cable: all it has recorded, by itself
        h.given(usb=self.usb(deck))
        self.rows(pg, ("T-Deck", "Cable. Copied just now, recording", "3 days"))
        self.assertFalse(pg.locator("#tr-how").is_visible())
        self.until(pg, "gpsDays.length === 3 && !document.getElementById('g-daycard').hidden", 15)
        a = self.named(pg, 1, 4, 9)
        self.until(pg, "JSON.stringify(%s) === %s" % (DAYS, json.dumps(json.dumps([a[0] + "*"] + a[1:], ensure_ascii=False, separators=(",", ":")))), 10)
        pg.locator("#tr-list .g-d").nth(1).tap()
        self.until(pg, "document.getElementById('g-dayt').textContent === %s && gmapDay === %s" % (json.dumps(a[1]), json.dumps(day(4))), 10)
        self.assertEqual(pg.evaluate(DAYS), [a[0], a[1] + "*", a[2]])
        self.keep(pg, "deck")
        # It goes on recording, and that is asked for at once
        deck.walks = deck.walks + [(0, 30)]
        pg.locator("#tr-now").tap()
        self.rows(pg, ("T-Deck", "Cable. Copied just now", "4 days"), s=8)
        self.until(pg, "document.getElementById('tr-now').textContent === 'Get them now' && !document.getElementById('tr-now').disabled", 20)
        # A P4 in its place
        h.given(usb=self.usb(p4))
        self.rows(pg, ("T-Display P4", "Cable. Copied just now, recording", "2 days"), ("T-Deck", "Not connected. Copied just now", "4 days"))
        # A T-Beam by Bluetooth, which is slower: how far it is
        h.given(usb=[], air=[{"address": ta.ADDRESS, "name": ta.NAME, "code": ta.CODE, "tty": beam.port}])
        pg.evaluate("go('s-air')")
        pg.locator("#ar-look").tap()
        self.until(pg, "document.getElementById('ar-code').offsetParent !== null", 25)
        pg.locator("#ar-code").fill(ta.CODE)
        pg.locator("#ar-put").tap()
        self.until(pg, "document.getElementById('ar-state').textContent === %s" % json.dumps(ta.NAME + " connected"), 40)
        pg.evaluate("go('s-gps')")
        self.rows(pg, ("T-Beam Supreme", "Bluetooth. Copied just now, recording", "10 days"), ("T-Display P4", "Not connected", "2 days"), ("T-Deck", "Not connected", "4 days"))
        pg.locator("#tr-list .tr-r").first.tap()
        self.until(pg, "%s.length === 5" % DAYS, 5)
        b = self.named(pg, 0, 4, 6, 8, 10)
        self.assertEqual(pg.evaluate(DAYS), [b[0], b[1] + "*"] + b[2:])                 # (the day that is still on the map is one of its own too)
        self.keep(pg, "beam")
        pg.locator("#tr-list .tr-more", has_text="All 10 days").tap()
        self.assertEqual(len(pg.evaluate(DAYS)), 10)
        pg.locator("#tr-list .tr-r").nth(1).tap()
        self.assertEqual(pg.evaluate(DAYS), [self.named(pg, 2)[0], b[1] + "*"])
        pg.locator("#tr-list .g-d").first.tap()
        self.until(pg, "document.getElementById('g-dayt').textContent === %s" % json.dumps(self.named(pg, 2)[0]), 10)
        # A day that is deleted is nobody's any more
        j = h.ask("/api/gps/delete", {"days": [day(2)]})[1]
        self.assertTrue(j["ok"], j)
        self.rows(pg, ("T-Beam Supreme", "Bluetooth.", "10 days"), ("T-Display P4", "Not connected", "1 day"), ("T-Deck", "Not connected", "4 days"), s=15)
        h.given(air=[])
        self.rows(pg, ("T-Beam Supreme", "Not connected. Copied ", "10 days"), ("T-Display P4", "Not connected", "1 day"), ("T-Deck", "Not connected", "4 days"))
        self.until(pg, "document.getElementById('tr-now').hidden", 10)
        self.assertEqual(h.ask("/api/tab/tracks", {"now": True})[0], 400)
        self.assertEqual([b for b in bad if "400" not in b], [])

    def test_copied_before(self):
        """A radio whose track was copied before the card was there: once more from its oldest, so that its days are known; and nothing is there twice"""
        deck = self.radio(Deck, [(6, 150), (3, 90), (1, 10)], 0.8)
        h = self.tablet(usb=self.usb(deck), drop=False)
        db = os.path.join(h.files, "data", "gps", "gps.db")
        points = lambda: sqlite3.connect(db).execute("SELECT COUNT(*) FROM points").fetchone()[0]              # noqa: E731
        pg, bad = self.page(h, "/")
        self.until(pg, "!!S")
        pg.evaluate("go('s-gps')")
        got = set()
        end = time.monotonic() + 30
        while time.monotonic() < end and not any("Copied" in g for g in got):
            got |= {r[1] for r in pg.evaluate(ROWS)}
            time.sleep(0.05)
        self.assertTrue(any(g.startswith("Cable. Copying ") and g.endswith(" of 250 points") for g in got), got)
        self.assertEqual(points(), 250)
        h.given(usb=[])
        self.rows(pg, ("T-Deck", "Not connected", "3 days"))
        c = sqlite3.connect(db)
        c.execute("DELETE FROM meta WHERE k LIKE 'tab-track:%'")
        c.commit()
        c.close()
        self.until(pg, "%s.length === 0" % ROWS, 10)
        h.given(usb=self.usb(deck))
        self.rows(pg, ("T-Deck", "Cable. Copied just now", "3 days"))
        self.assertEqual(points(), 250)
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
