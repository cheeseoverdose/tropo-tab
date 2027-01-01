#!/usr/bin/env python3
# test_still.py - a tablet or a phone that lies still leaves no track (still.py): a pretend receiver that wanders as real ones do, by a
# window and in a room, and ways that do go somewhere. The T-Beam's firmware has the same sum with the same pretend receiver
# (tropo-deck's host/test_still.c, with more of it)

import math
import os
import random
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "app", "src", "main", "python"))
from tropotab import still                                                                                             # noqa: E402

LAT, LON = -36.83, 175.7
KY, KX = 111319.5, 111319.5 * math.cos(math.radians(LAT))
# How far its place wanders (metres) and how slowly (seconds), twice; its speed's fault (m/s, s); jumps of that; how far off it says it is
AIRS = {"open sky": (1.5, 300, 0.8, 30, 0.05, 2, 0, 0, 3.5), "a window": (8, 240, 6, 25, 0.3, 3, 1 / 120, 1, 9), "a room": (18, 300, 12, 30, 0.5, 4, 1 / 60, 1.5, 18)}


def goes(air, at, hours, seed, kept=True, behind=False):
    """(km it went, km of track, how much of the time it was still, the farthest off it was). behind: the line behind you on the 3D map instead of a track: where it says it is, from 4 m
    on, but nothing while it is taken to stay, as it is until it is seen to go"""
    g = random.Random(seed).gauss
    f1, s1, f2, s2, sv, vs, often, jump, says = AIRS[air]
    pick = random.Random(seed + 1)
    e1, e2, w, j, v = ([f * g(0, 1), f * g(0, 1)] for f in (f1, f2, 0, 0, 0))
    was, sg, s, point, went, odo, quiet, off = at(0), 0.0, still.Still(rests=behind), None, 0.0, 0.0, 0, 0.0
    p = [was[0] + e1[0], was[1] + e1[1]]
    n = int(hours * 3600)
    for t in range(1, n):
        now = at(t)
        for i in (0, 1):
            e1[i] += -e1[i] / s1 + f1 * math.sqrt(2 / s1) * g(0, 1)
            e2[i] += -e2[i] / s2 + f2 * math.sqrt(2 / s2) * g(0, 1)
            w[i] += -w[i] / vs + sv * math.sqrt(2 / vs) * g(0, 1)
            j[i] *= 0.85
        if pick.random() < often:
            j[0] += jump * g(0, 1)
            j[1] += jump * g(0, 1)
        sg += -sg / 60 + 0.25 * math.sqrt(2 / 60) * g(0, 1)
        for i in (0, 1):
            v[i] += 0.6 * (now[i] - was[i] + w[i] + j[i] - v[i])
            p[i] += v[i] + 0.12 * (now[i] + e1[i] + e2[i] - p[i] - v[i])
        went += math.hypot(now[0] - was[0], now[1] - was[1])
        was, kmh = now, 3.6 * math.hypot(*v)
        x, y = p
        if kept:
            lat, lon = s.fix(t, LAT + y / KY, LON + x / KX, says * math.exp(sg), kmh, math.degrees(math.atan2(*v)) % 360 if kmh > 0.3 else None)
            if not behind:
                x, y = (lon - LON) * KX, (lat - LAT) * KY
        quiet += s.stays
        off = max(off, math.hypot(x - now[0], y - now[1]))
        if behind and s.stays:
            continue
        if point is None or math.hypot(x - point[0], y - point[1]) >= (4 if behind else 12):
            odo += math.hypot(x - point[0], y - point[1]) if point else 0
            point = x, y
    return went / 1000, odo / 1000, quiet / n, off


def table(t):
    return 0.0, 0.0


def walk(t):            # 1.3 m/s along a beach and back, and five minutes' rest in the middle
    m = 1.3 * (min(t, 900) + max(0, t - 1200))
    return (m if m < 1500 else 3000 - m), 0.0


def drift(t):
    return 0.25 * t, 0.1 * t


def car(t):
    return 14.0 * t, 0.0


class TestStill(unittest.TestCase):
    def test_on_a_table(self):
        for air, most in (("open sky", 0.0), ("a window", 0.25), ("a room", 0.8)):
            was = goes(air, table, 3, 5, kept=False)[1]
            _, km, quiet, _ = goes(air, table, 3, 5)
            self.assertLessEqual(km, most, air)
            self.assertGreater(quiet, 0.95, air)
            self.assertLessEqual(km, was / 5, air)
        self.assertGreater(goes("a room", table, 3, 5, kept=False)[1], 4)       # (what it was before)

    def test_the_line_behind_you(self):
        """On the 3D map, which draws where you are said to be as it comes: no scribble in a room, and the way you go"""
        for air, most in (("open sky", 0.0), ("a window", 0.15), ("a room", 0.35)):
            km = goes(air, table, 1, 5, behind=True)[1]
            self.assertLessEqual(km, most, air)
        self.assertGreater(goes("a room", table, 1, 5, kept=False)[1], 1.2)     # (what it was before, by steps three times as long)
        for name, at, hours in (("walk", walk, 0.6), ("car", car, 0.5)):
            went, km, _, _ = goes("open sky", at, hours, 7, behind=True)
            self.assertAlmostEqual(km / went, 1, delta=0.08, msg=name)

    def test_what_goes_somewhere(self):
        for name, at, hours, off in (("walk", walk, 0.6, 20), ("drift", drift, 1, 30), ("car", car, 0.5, 45)):
            went, km, _, far = goes("open sky", at, hours, 7)
            self.assertAlmostEqual(km / went, 1, delta=0.06, msg=name)
            self.assertLess(far, off, name)
        went, km, quiet, _ = goes("open sky", walk, 0.6, 7)
        self.assertGreater(quiet, 0.1)                                          # (its rest)

    def test_without_a_speed(self):
        """A receiver that says none, or no accuracy: its places alone, and they have to be sure for longer"""
        s = still.Still()
        for t in range(200):
            s.fix(t, LAT, LON)
        self.assertTrue(s.stays)
        for t in range(200, 320):
            s.fix(t, LAT + 1.4 * (t - 200) / KY, LON)
        self.assertFalse(s.stays)
        # ... and one that is away for a time and comes back somewhere else
        s = still.Still()
        for t in range(100):
            s.fix(t, LAT, LON, 4, 0.1, None)
        self.assertTrue(s.stays)
        for t in range(700, 730):
            at = s.fix(t, LAT + 900 / KY, LON, 4, 0.1, None)
        self.assertAlmostEqual((at[0] - LAT) * KY, 900, delta=1)


if __name__ == "__main__":
    unittest.main()
