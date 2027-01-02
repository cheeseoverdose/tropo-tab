#!/usr/bin/env python3
# test_position.py - where you are when no radio says (tropotab/position.py): what a phone sends over a network, by UDP and TCP and both
# ways round, on this computer; the tablet's own receiver, pretend (fake_tablet.py); which of them goes first; and the track.
# How it shows on the page is in test_page.py.

import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
PI = os.path.join(TOP, "tropo-pi", "pi")
FILES = tempfile.mkdtemp(prefix="tropo-tab-")
os.environ.update(TROPOTAB_FAKE="fake_tablet", TROPOTAB_PI=PI)
os.environ.setdefault("TROPOTAB_FILES", FILES)
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python"), PI]
from tropotab import droid, paths, position, settings  # noqa: E402
os.makedirs(paths.DATA, exist_ok=True)
import gps_store  # noqa: E402

PORT = 30000 + os.getpid() % 2000


def said(body):
    x = 0
    for c in body.encode():
        x ^= c
    return b"$%s*%02X\r\n" % (body.encode(), x)


# Off Whitianga: 36 degrees 46.272' S, 175 degrees 54.126' E
RMC = said("GPRMC,031520.00,A,3646.27200,S,17554.12600,E,12.1,048.2,291226,,,A")
GGA = said("GPGGA,031520.00,3646.27200,S,17554.12600,E,1,10,0.8,3.4,M,29.1,M,,")
NONE = said("GPRMC,031521.00,V,,,,,,,291226,,,N")
BLIND = said("GPGGA,031521.00,,,,,0,03,,,M,,M,,")


def until(ok, s=10):
    end = time.monotonic() + s
    while not ok():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


class TestNmea(unittest.TestCase):
    def test_a_position(self):
        n = position.Nmea()
        n.feed(GGA + RMC)
        self.assertEqual(n.fix, {"lat": -36.7712, "lon": 175.9021, "alt": 3, "time": 1798514120, "speed_kmh": 22.4, "course": 48, "sats": 10, "hdop": 0.8, "age_ms": 0})

    def test_in_pieces(self):
        """As it comes over a connection: in bits of any size, amid others"""
        n = position.Nmea()
        data = b"half a line\r\n" + said("GPGSV,3,1,10,01,40,083,46") + GGA + said("GPGSA,A,3,01,02,,,,,,,,,,,1.5,0.8,1.2") + RMC
        for k in range(0, len(data), 7):
            n.feed(data[k:k + 7])
        self.assertEqual((n.fix["lat"], n.fix["sats"]), (-36.7712, 10))

    def test_what_isnt(self):
        n = position.Nmea()
        n.feed(RMC.replace(b"3646", b"3647"))                       # one that came wrong
        n.feed(NONE + BLIND + b"$GPRMC,,A,,,,,,,,,,*00\r\n" + bytes(range(256)) * 9 + b"\n" + said("GPRMC,1,A,99999,S,1,E,,,") + said("GPRMC,031520,A,0,N,0,E,,,291226"))
        self.assertIsNone(n.fix)
        self.assertEqual(n.sats, 3)                                 # (it is a GPS, though, and hears that many)
        n.feed(b"$GNRMC,031520,A,3646.272,S,17554.126,E,,,291226\n")    # no sum, no speed and course, another's letters
        self.assertEqual((n.fix["lon"], n.fix["speed_kmh"], n.fix["course"], n.fix["alt"]), (175.9021, None, None, None))

    def test_one_that_sends_no_rmc(self):
        n = position.Nmea()
        n.feed(GGA)
        self.assertEqual((n.fix["lat"], n.fix["alt"], n.fix["speed_kmh"]), (-36.7712, 3, None))


class TestPhone(unittest.TestCase):
    tests = 0

    def setUp(self):
        TestPhone.tests += 1
        self.port = PORT + 10 * TestPhone.tests
        self.addr = "127.0.8.%d" % (1 + os.getpid() % 250)
        self.net = {"online": False, "gateway": None}
        p = mock.patch.object(droid, "network", lambda: self.net)
        p.start()
        self.addCleanup(p.stop)
        for n in ("AGAIN_S",):
            p = mock.patch.object(position, n, 0.6)
            p.start()
            self.addCleanup(p.stop)
        settings.put(phone_at="")
        self.p = position.Phone(self.port, (self.port + 1, self.port + 2), self.addr)
        threading.Thread(target=self.p.run, daemon=True).start()
        self.addCleanup(lambda: self.p.set(False))

    def test_sent_here(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(s.close)
        s.sendto(RMC, (self.addr, self.port))
        time.sleep(0.3)
        self.assertIsNone(self.p.nmea.fix)                          # not switched on: nothing is listened to
        self.p.set(True)
        self.assertTrue(until(lambda: (s.sendto(GGA + RMC, (self.addr, self.port)), time.sleep(0.05), self.p.live)[2]))
        self.assertEqual((self.p.who, self.p.nmea.fix["sats"]), ("127.0.0.1", 10))
        self.p.set(False)
        self.assertFalse(self.p.live)
        self.assertTrue(until(lambda: self._free()))

    def _free(self):
        try:
            socket.create_server((self.addr, self.port)).close()
            return True
        except OSError:
            return False

    def _open(self):
        try:
            socket.create_connection((self.addr, self.port), timeout=1).close()
            return True
        except OSError:
            return False

    def test_a_phone_that_connects(self):
        # (something else has the port at first: it is tried again)
        with socket.create_server((self.addr, self.port)):
            self.p.set(True)
            self.assertTrue(until(lambda: "is in use" in (self.p.why or "")))
        self.assertTrue(until(self._open))
        self.assertIsNone(self.p.why)
        for _ in range(3):                                          # (and comes back)
            c = socket.create_connection((self.addr, self.port))
            c.sendall(GGA[:20])
            time.sleep(0.05)
            c.sendall(GGA[20:] + RMC)
            self.assertTrue(until(lambda: self.p.live))
            self.p.nmea = position.Nmea()
            c.close()

    def phone(self, port, *say):
        """An app that gives its position to who connects"""
        s = socket.create_server((self.addr, port))
        self.addCleanup(s.close)

        def give():
            try:
                while True:
                    c, _ = s.accept()
                    try:
                        for _ in range(100):
                            c.sendall(b"".join(say))
                            time.sleep(0.1)
                    except OSError:
                        pass
                    c.close()
            except OSError:
                pass
        threading.Thread(target=give, daemon=True).start()
        return s

    def test_a_phone_that_is_asked(self):
        """On its hotspot: who the Wi-Fi goes through, at the first port or at the second"""
        self.net["gateway"] = self.addr
        self.phone(self.port + 2, NONE, BLIND)
        self.p.set(True)
        self.assertTrue(until(lambda: self.p.nmea.sats == 3))
        self.assertFalse(self.p.live)
        settings.put(phone_at="%s:%d" % (self.addr, self.port + 3))       # ... or at an address that was typed
        self.phone(self.port + 3, GGA, RMC)
        self.p.set(False)
        time.sleep(1.2)
        self.p.set(True)
        self.assertTrue(until(lambda: self.p.live))
        self.assertEqual(self.p.who, self.addr)

    def test_one_that_answers_and_isnt_a_gps(self):
        self.net["gateway"] = self.addr
        self.phone(self.port + 1, b"220 hello\r\n")
        self.phone(self.port + 2, RMC)
        self.p.set(True)
        self.assertTrue(until(lambda: self.p.live, 12))


class TestPosition(unittest.TestCase):
    OWN = {"has": True, "seen": 12, "used": 9, "fix": {"lat": -36.8, "lon": 175.75, "alt": 2, "kmh": 3.2, "course": 90, "acc": 4.0}}

    def setUp(self):
        self.given, self.gps = {"state": "no cable"}, {"has": True, "seen": 0, "used": 0}
        self.path = os.path.join(paths.FILES, "tablet.json")
        self.tell()
        settings.put(position="radio", track=False, phone=False)
        self.db = os.path.join(tempfile.mkdtemp(), "gps.db")
        self.p = position.Position(lambda: {"service": "active", "gps": dict(self.given)}, lambda: gps_store.Store(self.db), position.Phone(PORT + 9, (), "127.0.0.1"))
        self.addCleanup(lambda: settings.put(position="radio", track=False, phone=False))
        import fake_tablet
        fake_tablet._gps.update(until=0.0, began=None)

    def tell(self, **gps):
        self.gps = dict(self.gps, **gps)
        with open(self.path + ".part", "w") as f:
            json.dump({"gps": self.gps}, f)
        os.replace(self.path + ".part", self.path)

    def radio(self, lat=-36.9, age=1.0, flags=("ready", "fix")):
        self.given = {"state": "up to date", "info_at": time.monotonic() - age, "info": {"flags": list(flags), "fix": {"lat": lat, "lon": 175.8, "sats": 7}}}

    def at(self):
        self.p.step()
        g = self.p.status()["gps"]
        return g.get("from"), (g.get("info") or {}).get("fix", {}).get("lat")

    def test_the_tablets_own(self):
        self.tell(**self.OWN)
        self.assertEqual(self.at(), (None, None))                   # nobody looks: it stays off
        self.assertFalse(self.p.view()["tablet"]["running"])
        self.p.looked = time.monotonic()
        self.assertEqual(self.at(), ("tablet", -36.8))
        st = self.p.status()["gps"]
        self.assertEqual((st["state"], st["info"]["flags"], st["info"]["fix"]["sats"], st["info"]["fix"]["speed_kmh"]), ("no cable", ["fix"], 9, 3.2))
        v = self.p.view()
        self.assertEqual((v["uses"], v["tablet"]["acc"], v["tablet"]["seen"]), ("tablet", 4.0, 12))
        # A radio with a position goes first, and the tablet's rests then; one whose position is old, or that has none, doesn't
        self.radio()
        self.p.looked = time.monotonic()
        self.assertEqual(self.at(), (None, -36.9))
        self.assertEqual(self.p.view()["uses"], "radio")
        self.radio(age=60)
        self.assertEqual(self.at(), ("tablet", -36.8))
        self.radio(flags=("ready",))
        self.assertEqual(self.at(), ("tablet", -36.8))
        self.assertEqual(self.p.status()["gps"]["info"]["flags"], ["ready", "fix"])
        # ... unless it is told otherwise
        self.radio()
        settings.put(position="tablet")
        self.assertEqual(self.at(), ("tablet", -36.8))
        self.assertEqual(self.given["info"]["fix"]["lat"], -36.9)   # what the bridge says is left as it is

    STARS = [["G", 2, 62, 48, 44, 1], ["G", 5, 18, 210, 33, 1], ["R", 1, 40, 120, 38, 1], ["E", 3, 48, 75, 42, 1], ["E", 25, -1, -1, 21, 0], ["S", 122, 29, 342, 37, 1]]

    def see(self, who=""):
        """The GPS status page, as it asks: {who: what is said of it}, and which is first"""
        r = self.p.receivers(who)
        self.p.step()
        r = self.p.receivers(who)
        return {x["who"]: x for x in r}, [x["who"] for x in r]

    def test_the_status_page(self):
        self.tell(**dict(self.OWN, stars=self.STARS, mode=3, vdop=1.1, pdop=1.4, first_s=34, held_s=61, chip="Broadcom"))
        r, who = self.see("none")
        self.assertEqual((who, r["tablet"]["word"], r["tablet"]["fix"], self.p.view()["tablet"]["running"]), (["tablet"], "Resting", False, False))  # (the row on the GPS page: it isn't put on for that)
        r, who = self.see()
        t = r["tablet"]
        self.assertEqual((t["fix"], t["word"], t["used"], t["heard"], t["off_m"], t["off_own"], t["hdop"], t["vdop"], t["corrected"], t["first_s"], t["held_s"], t["uses"]),
                         (True, "3D fix", 9, 12, 4.0, True, 0.9, 1.1, True, 34, 61, True))
        self.assertEqual((t["stars"], t["where"]["lat"], t["where"]["speed_kmh"]), (self.STARS, -36.8, 3.2))
        self.assertNotIn("stars", self.p.view()["tablet"])          # (the card on the GPS page, each second and a half, has no need of them)
        # With a radio that has a position: both are there, its own first and in use; the tablet's comes on only while it is the one that is looked at
        self.radio()
        self.given["radio"] = {"id": "x", "board": "T-DECK", "lily": True, "sky": False}
        self.p.watched, self.p.own = -1e9, None
        import fake_tablet
        fake_tablet._gps.update(until=0.0)
        r, who = self.see()
        self.assertEqual((who, r["radio"]["uses"], r["tablet"]["uses"], r["radio"]["word"], r["tablet"]["word"]), (["radio", "tablet"], True, False, "Fix", "Resting"))
        self.assertFalse(r["radio"]["sky"])
        r, who = self.see("tablet")
        self.assertEqual((who, r["tablet"]["word"], r["tablet"]["uses"]), (["radio", "tablet"], "3D fix", False))

    def test_the_status_page_without_a_fix(self):
        for gps, word, why in (({"may": False}, "Not allowed", "permission"), ({"may": True, "on": False}, "Switched off", "Location"), ({"on": True}, "Looking", "no satellites"),
                               ({"seen": 2}, "Looking", "takes 4"), ({"seen": 7}, "Looking", "hears enough"), ({"seen": 0, "ran_s": 400}, "Looking", "No satellites in 6 minutes")):
            self.tell(**gps)
            r, _ = self.see()
            self.assertEqual((r["tablet"]["fix"], r["tablet"]["word"]), (False, word), gps)
            self.assertIn(why, r["tablet"]["why"])
            self.assertEqual("button" in r["tablet"], word in ("Not allowed", "Switched off"))
        self.tell(has=False)
        self.assertEqual(self.see(), ({}, []))                      # no GPS at all: no page

    def test_the_status_page_of_a_phone(self):
        settings.put(phone=True)
        r, who = self.see()
        self.assertEqual((who, r["phone"]["word"]), (["tablet", "phone"], "Waiting"))
        ph = self.p.phone
        ph.nmea.feed(GGA + RMC)
        r, _ = self.see("phone")
        self.assertEqual((r["phone"]["word"], r["phone"]["stars"], r["phone"]["off_own"]), ("Fix", [], False))
        for body in ("GPGSV,2,1,05,02,62,048,44,05,18,210,33,13,45,160,,40,29,342,37,1", "GPGSV,2,2,05,30,,,24,1", "GPGSV,1,1,01,02,62,048,47,8", "GLGSV,1,1,02,65,40,120,38,66,66,020,,1",
                     "GBGSV,1,1,01,34,75,200,46,1", "GNGSA,A,3,02,05,,,,,,,,,,,1.4,0.9,1.1,1", "GNGSA,A,3,65,,,,,,,,,,,,1.4,0.9,1.1,2", "GNGSA,A,3,34,,,,,,,,,,,,1.4,0.9,1.1,4"):
            ph.nmea.feed(said(body))
        r, _ = self.see("phone")
        self.assertEqual(r["phone"]["stars"], [["G", 2, 62, 48, 47, 1], ["G", 5, 18, 210, 33, 1], ["G", 13, 45, 160, 0, 0], ["G", 30, -1, -1, 24, 0], ["R", 1, 40, 120, 38, 1], ["R", 2, 66, 20, 0, 0],
                                               ["C", 34, 75, 200, 46, 1], ["S", 127, 29, 342, 37, 0]])
        self.assertEqual((r["phone"]["word"], r["phone"]["heard"]), ("3D fix", 6))
        # (and rubbish in them is left alone)
        for body in ("GPGSV,x,1,05,02,62,048,44", "GPGSV,1,1,01,ab,62,048,44", "GPGSA,A,,,", "GPGSV", "GNGSA,A,9,x,,,,,,,,,,,,,,"):
            ph.nmea.feed(said(body))
        self.assertEqual(len(self.see("phone")[0]["phone"]["stars"]), 8)

    def test_a_tablet_without_one(self):
        self.tell(has=False)
        self.p.looked = time.monotonic()
        self.assertEqual(self.at(), (None, None))
        self.assertEqual((self.p.view()["uses"], self.p.view()["tablet"]["has"]), (None, False))

    def test_a_phone(self):
        settings.put(phone=True)
        threading.Thread(target=self.p.phone.run, daemon=True).start()
        self.p.step()
        self.addCleanup(lambda: self.p.phone.set(False))
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(s.close)
        self.assertTrue(until(lambda: (s.sendto(GGA + RMC, ("127.0.0.1", PORT + 9)), time.sleep(0.05), self.p.phone.live)[2]))
        self.assertEqual(self.at(), ("phone", -36.7712))
        self.tell(**self.OWN)
        self.p.looked = time.monotonic()
        self.assertEqual(self.at(), ("tablet", -36.8))              # (nearer at hand)
        settings.put(position="phone")
        self.assertEqual(self.at(), ("phone", -36.7712))
        with mock.patch.object(position, "LIVE_S", -1):
            self.assertEqual(self.p.now(), None)

    def test_a_track(self):
        """A point every so often, on the move; none while the radio says where you are, or while it isn't wanted"""
        settings.put(track=True)
        self.assertTrue(self.p.busy())
        clock = [time.monotonic()]
        with mock.patch.object(position, "STEP_S", 0), mock.patch.object(position, "KEEP_S", 1e9):
            for k in range(10):                                     # (nobody looks: the track keeps it on)
                self.tell(**dict(self.OWN, fix=dict(self.OWN["fix"], lat=-36.8 + 0.0001 * k)))
                with mock.patch.object(time, "time", lambda k=k: 1798500000 + 5 * k):
                    self.p.step()
            self.assertEqual(len(self.p.track), 5)                  # 11 m each: every other one
            self.assertEqual([t["seg"] for t in self.p.track], [True, False, False, False, False])
            self.radio()
            self.p.step()
            self.assertEqual(len(self.p.track), 5)
            settings.put(track=False)
            self.p.step()
        self.assertEqual((self.p.track, clock and self.p.busy()), ([], False))
        db = gps_store.Store(self.db)
        self.addCleanup(db.close)
        days = db.summary()["days"]
        self.assertEqual((len(days), days[0]["points"]), (1, 5))
        self.assertAlmostEqual(days[0]["dist_m"], 89, delta=2)


if __name__ == "__main__":
    unittest.main()
