#!/usr/bin/env python3
# test_foretell.py - what the Kestrel by itself says of the weather to come (tropotab/foretell.py): each of its judgments from readings that mean that and nothing else, the
# air's own tide and a DROP that is carried about left out of it, and the readings as they are kept.

import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
os.environ.update(TROPOTAB_FAKE="fake_tablet", TROPOTAB_PI=os.path.join(TOP, "tropo-pi", "pi"))
os.environ.setdefault("TROPOTAB_FILES", tempfile.mkdtemp(prefix="tropo-tab-"))
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python")]
from tropotab import foretell  # noqa: E402

NOW = 1798500000            # 29 December 2026, twenty to one in the afternoon here
os.environ["TZ"] = "Pacific/Auckland"
time.tzset()


def through(points, h):
    """A line through [(hours ago, how much)], at so many hours ago"""
    points = sorted(points, reverse=True)
    if h >= points[0][0]:
        return points[0][1]
    for (a, u), (b, v) in zip(points, points[1:]):
        if b <= h <= a:
            return u + (v - u) * (a - h) / (a - b)
    return points[-1][1]


def rows(press, temp=18.0, dew=10.0, hours=30, now=NOW, tide=True, every=300):
    """Readings as the DROP gives them, with the air's own coming and going in the pressure"""
    out = []
    for k in range(int(hours * 3600 / every), -1, -1):
        t, h = now - k * every, k * every / 3600
        a, d = (through(v, h) if isinstance(v, list) else v for v in (temp, dew))
        out.append((t, through(press, h) + (foretell.tide(t) if tide else 0), a, 100 * 10 ** (7.5 * d / (237.3 + d) - 7.5 * a / (237.3 + a)), d))
    return out


class TestJudge(unittest.TestCase):
    def way(self, *a, now=NOW, **kw):
        return foretell.judge(rows(*a, now=now, **kw), now)

    def test_each_of_them(self):
        fall = lambda n: [(30, 1012), (3, 1012), (0, 1012 - n)]                                                                  # noqa: E731
        for want, press, kw in (
                ("storm", fall(8), {}), ("wind", fall(4.2), {}), ("rain", fall(2), {"dew": 15.5}), ("maybe", fall(2), {"dew": 12.5}), ("dry", fall(2), {"dew": 7.0}),
                ("maybe", [(30, 1012), (12, 1012), (0, 1006.5)], {"dew": 12.0}), ("worse", [(30, 1012), (12, 1012), (0, 1008.4)], {}),
                ("front", [(30, 1012), (9, 1010), (3, 1004), (0, 1006.5)], {"temp": [(3.5, 19), (2, 14), (0, 14)], "dew": [(3.5, 15), (2, 9), (0, 9)]}),
                ("turn", [(30, 1012), (9, 1010), (3, 1004), (0, 1006.5)], {"dew": 12.0}), ("fast", [(30, 1000), (3, 1000), (0, 1004.5)], {}),
                ("better", [(30, 1004), (3, 1004), (0, 1006.2)], {}), ("slowly", [(30, 1008), (12, 1008), (0, 1011.6)], {}),
                ("damp", [(30, 1012), (0, 1012)], {"temp": 14.0, "dew": 13.2}), ("fine", [(30, 1012), (20, 1012), (8, 1017), (0, 1017)], {}), ("same", [(30, 1012), (0, 1012)], {})):
            j = self.way(press, **kw)
            self.assertEqual(j["way"], want, (press, kw, j))
            self.assertIn(want, foretell.WAYS)
            self.assertTrue(j["head"] and j["more"].endswith(".") and j["why"] and j["rain"] and j["wind"] and 1 <= j["sure"] <= 3, j)
        self.assertEqual((self.way(fall(8))["sure"], self.way(fall(8))["wind"], self.way(fall(8))["rain"]), (3, "gale likely", "very likely"))
        self.assertEqual(self.way(fall(3), dew=16.0)["rain"], "very likely")
        self.assertEqual(self.way(fall(2))["why"][:2], ["The pressure has fallen 2.0 hPa in 3 hours", "It is 2.0 hPa lower than 12 hours ago, and 2.0 hPa lower than yesterday at this time"])
        self.assertEqual(self.way([(30, 1012), (0, 1012)])["why"][:2], ["The pressure has hardly moved in 3 hours", "It is the same as 12 hours ago, and the same as yesterday at this time"])

    def test_the_airs_own_tide(self):
        """A steady pressure is steady at every hour of the day, though the DROP shows it going up and down by two hectopascals; and without that being known it isn't"""
        still = [(30, 1015), (0, 1015)]
        said = {self.way(still, now=NOW + 3600 * h)["way"] for h in range(24)}
        self.assertEqual(said, {"same"})
        p = [r[1] for r in rows(still)]
        self.assertTrue(1.2 < max(p) - min(p) < 2.5, max(p) - min(p))
        self.assertLess(min(foretell.Series(rows(still, now=NOW + 3600 * h), calm=False).change(1, NOW + 3600 * h, 3) for h in range(24)), -0.7)
        hour = lambda t: time.localtime(t).tm_hour                                                                               # noqa: E731
        day = [NOW + 300 * k for k in range(288)]
        self.assertTrue(hour(max(day, key=foretell.tide)) in (9, 10, 11), hour(max(day, key=foretell.tide)))         # (summer time: an hour later by the clock)

    def test_carried_about(self):
        """Up a hill in ten minutes, and down again later: no weather; and it says so"""
        r = rows([(30, 1012), (0, 1012)])
        up = [(t, p - (6 if NOW - 4 * 3600 < t < NOW - 3600 else 0), *more) for t, p, *more in r]
        j = foretell.judge(up, NOW)
        self.assertEqual((j["way"], j["jumps"]), ("same", 2), j)
        self.assertIn("The Kestrel was carried up and down again, which is allowed for", j["why"])
        j = foretell.judge([(t, p - (6 if t > NOW - 3600 else 0), *more) for t, p, *more in r], NOW)
        self.assertEqual((j["way"], j["jumps"]), ("same", 1))
        self.assertIn("The Kestrel was carried about 50 m up, which is allowed for", j["why"])
        # On foot, over an hour: no weather is as fast as that either. And after an hour that there are no readings of
        j = foretell.judge([(t, p - 20 * min(1, max(0, (t - NOW + 7200) / 3600)), *more) for t, p, *more in r], NOW)
        self.assertEqual((j["way"], j["why"][-1]), ("same", "The Kestrel was carried about 170 m up, which is allowed for"), j)
        j = foretell.judge([(t, p + (9 if t > NOW - 3600 else 0), *more) for t, p, *more in r if not NOW - 7000 < t < NOW - 3600], NOW)
        self.assertEqual((j["way"], j["why"][-1]), ("same", "The Kestrel was carried about 70 m down, which is allowed for"), j)
        # A real fall goes on through it
        j = foretell.judge([(t, p - (6 if t > NOW - 3600 else 0), *more) for t, p, *more in rows([(30, 1012), (3, 1012), (0, 1007.5)])], NOW)
        self.assertEqual(j["way"], "wind")

    def test_too_little_to_go_by(self):
        falls = [(3, 1012), (0, 1008)]
        self.assertEqual(foretell.judge([], NOW)["head"], "No reading from the Kestrel")
        self.assertEqual(foretell.judge(rows(falls, hours=5, now=NOW - 7200), NOW)["way"], None)
        j = self.way(falls, hours=0.5)
        self.assertEqual((j["way"], j["head"]), (None, "Listening"))
        self.assertIn("There are 30 minutes", j["more"])
        j = self.way(falls, hours=1.2)
        self.assertEqual((j["way"] in ("rain", "maybe", "dry", "wind"), j["sure"]), (True, 1), j)
        self.assertEqual(self.way(falls, hours=5)["sure"], 2)
        # A gap in the night: what is on both sides of it counts, and it isn't said to have listened all the while
        r = [x for x in rows([(30, 1012), (12, 1012), (0, 1006.5)], dew=12.0) if not NOW - 11 * 3600 < x[0] < NOW - 4 * 3600]
        j = foretell.judge(r, NOW)
        self.assertEqual((j["way"], round(j["hours"])), ("maybe", 4))
        # Without the humidity, the pressure alone
        j = foretell.judge([(t, p, None, None, None) for t, p, *_ in rows([(30, 1012), (3, 1012), (0, 1010)])], NOW)
        self.assertEqual((j["way"], j["spread"]), ("maybe", None))

    def test_the_night(self):
        still, evening = [(30, 1022), (0, 1022)], NOW + 8 * 3600
        self.assertEqual(self.way(still, temp=6.0, dew=0.0, now=evening)["also"], ["Frost is likely by morning, with a dew point of 0 °C"])
        self.assertEqual(self.way(still, temp=14.0, dew=11.5, now=evening)["also"], ["Fog or a heavy dew is likely by morning"])
        self.assertEqual(self.way(still, temp=20.0, dew=11.5, now=evening)["also"], [])
        self.assertIn("thunderstorm", self.way([(30, 1012), (12, 1012), (0, 1008.4)], temp=28.0, dew=19.0)["also"][0])


class TestLog(unittest.TestCase):
    def test_what_is_kept(self):
        """A reading every fifteen seconds is one row for every five minutes, their mean; for a month; and there when the app starts again"""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "weather", "kestrel.db")
            log = foretell.Log(path)
            for k in range(80):
                log.add({"time": NOW - 1200 + 15 * k, "press_hpa": 1010 + k / 100, "temp_c": 20.0, "rh": 50.0 if k % 2 else None, "dew_c": None})
            log.add({"time": NOW, "press_hpa": None, "temp_c": 20})
            log.add({"time": NOW, "press_hpa": 0.0, "temp_c": 20})
            got = log.rows(0)
            self.assertTrue(4 <= len(got) <= 5, got)
            self.assertEqual({r[0] % 300 for r in got}, {150})
            self.assertEqual({r[2:] for r in got}, {(20.0, 50.0, None)})
            self.assertTrue(all(b[1] > a[1] for a, b in zip(got, got[1:])))
            log = foretell.Log(path)
            self.assertEqual(log.rows(0), got)
            log.add({"time": NOW + 32 * 86400, "press_hpa": 1000.0})
            self.assertEqual(len(log.rows(0)), 1)


if __name__ == "__main__":
    unittest.main()
