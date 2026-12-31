#!/usr/bin/env python3
# test_fields.py - the wind and the sea (tropotab/fields.py): what is asked of Open-Meteo and of NOAA's CoastWatch, of pretend ones on this
# computer (pretend_weather.py), how it is kept, and what happens when they say no; and the sun, the moon and the kind of tide, which are
# worked out in the page (web/sunmoon.js), against an almanac. How it looks and works in a browser is in test_page.py.

import json
import math
import os
import re
import shutil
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
import pretend_weather  # noqa: E402
from tropotab import droid, fields, page, paths, weather  # noqa: E402
os.makedirs(paths.DATA, exist_ok=True)


def until(ok, s=20):
    end = time.monotonic() + s
    while not ok():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


class TestFields(unittest.TestCase):
    def setUp(self):
        self.sky = pretend_weather.Sky()
        self.addCleanup(self.sky.__exit__)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.net = {"online": True, "free": True}
        for what, name, v in ((weather, "FOLDER", self.tmp.name), (droid, "network", lambda: self.net), (fields, "ALGAE", self.sky.env["TROPOTAB_ALGAE"].split()), (fields, "MINUTE", 1 << 30)):
            p = mock.patch.object(what, name, v)
            p.start()
            self.addCleanup(p.stop)
        w, s = self.sky.env["TROPOTAB_WIND"], self.sky.env["TROPOTAB_SEA"]
        for d in ({"wind": (w,) + fields.KINDS["wind"][1:], "sea": (s,) + fields.KINDS["sea"][1:]}, {"air": (w,) + fields.PLACES["air"][1:], "sea": (s,) + fields.PLACES["sea"][1:]}):
            p = mock.patch.dict(fields.KINDS if "wind" in d else fields.PLACES, d)
            p.start()
            self.addCleanup(p.stop)

    def read(self, kind, name):
        with open(fields.Fields.file(kind, name)) as f:
            return json.load(f)

    def test_the_wind(self):
        """The map that is looked at first, and once however often the page asks; the others after it, a minute apart; and all of them there
        when the app starts again away from the internet. Each place's hours are the ones that Open-Meteo gave for it"""
        sky, f = self.sky, fields.Fields()
        v = f.view("wind", "n")
        self.assertEqual((v["maps"], v["error"], v["busy"]), ({}, None, True))
        self.assertTrue(until(lambda: "n" in f.view("wind", "n")["maps"]))
        for _ in range(5):
            f.view("wind", "n")
        asked = [a for a in sky.asked if a.startswith("/wind")]
        self.assertEqual((sky.places, len(asked)), (22 * 14, 3))
        self.assertTrue(all("&models=ecmwf_ifs&" in a and "&cell_selection=nearest" in a and len(a) < 3000 for a in asked), asked[0])
        j = self.read("wind", "n")
        self.assertEqual((j["nx"], j["ny"], j["box"], j["from"] % 3600, 0 <= time.time() - j["from"] < 3700, len(j["what"]["speed"]["rows"])), (22, 14, [174.4, -38.65, 178.8, -35.95], 0, True, 121))
        for h, row, col in ((0, 0, 0), (0, 13, 21), (30, 3, 17), (120, 9, 1)):
            s, d, g = pretend_weather.wind((j["from"] + 3600 * h - j["at"]) / 3600, -35.95 - 2.7 * row / 13, 174.4 + 4.4 * col / 21)
            k = row * 22 + col
            for name, want, off in (("speed", s, 0.3), ("gust", g, 0.4)):
                self.assertAlmostEqual(j["what"][name]["rows"][h][k] / j["what"][name]["by"], want, delta=off)
            self.assertLess(abs((j["what"]["way"]["rows"][h][k] - d + 180) % 360 - 180), 1.5)
        # The others, a minute apart, for some while after somebody has looked
        f.due()
        self.assertFalse(until(lambda: sky.places > 308, 0.4))
        for name, places in (("i", 308 + 374), ("z", 308 + 374 + 360)):
            f.asked -= 66
            f.due()
            self.assertTrue(until(lambda: name in f.view("wind", "n")["maps"]), name)
            self.assertEqual(sky.places, places)
        f.asked -= 66
        f.due()
        self.assertFalse(until(lambda: sky.places > 1042, 0.4))
        # Older than three hours, the one in sight is asked for again, the others not yet; and none once nobody looks any more
        f.index.update({"wind-n": f.index["wind-n"] - 3 * 3600 - 1, "wind-i": f.index["wind-i"] - 3 * 3600 - 1})
        f.seen["wind"] -= fields.SEEN_S
        f.due()
        self.assertFalse(until(lambda: sky.places > 1042, 0.4))
        f.view("wind", "n")
        self.assertTrue(until(lambda: sky.places == 1042 + 308 and not f.going))
        self.net["online"] = False
        f = fields.Fields()
        self.assertEqual((sorted(f.view("wind", "z")["maps"]), f.view("wind", "z")["busy"]), (["i", "n", "z"], False))
        os.unlink(f.file("wind", "z"))
        self.assertEqual(sorted(f.view("wind", "z")["maps"]), ["i", "n"])
        # The page has the same three maps
        for name, (box, _, _) in fields.MAPS.items():
            self.assertRegex(page.own("tab-weather.js"), r"\b%s: \{ name: \"[^\"]+\", box: \[%s\]" % (name, re.escape(", ".join("%g" % v for v in box))))

    def test_when_it_goes_wrong(self):
        sky, f = self.sky, fields.Fields()
        for kind, said, rest in (("Minutely", "a minute", 0.5), ("Hourly", "an hour", 1800), ("Daily", "a day", 21600)):
            sky.enough = kind
            with mock.patch.object(fields, "APART_S", 0.5):
                f.map_get("wind", "n")
            self.assertEqual(f.error["wind"], "Open-Meteo has given as much as it does in " + said)
            self.assertAlmostEqual(f.rest["wind"] - time.monotonic(), rest, delta=1)
        n = len(sky.asked)
        self.assertFalse(f.view("wind", "n")["busy"])                           # (left alone for as long as that)
        self.assertEqual((len(sky.asked), f.view("wind", "n")["maps"]), (n, {}))
        sky.enough, sky.models, sky.gusts = None, ("ecmwf_ifs_next", ""), False  # a model that has another name now: the best there is, then
        with mock.patch("builtins.print") as said:
            f.map_get("wind", "i")
        self.assertIn("ecmwf_ifs", str(said.call_args))
        v = f.view("wind", "i")
        self.assertEqual((v["error"], v["best"], list(v["maps"])), (None, True, ["i"]))
        self.assertNotIn("gust", self.read("wind", "i")["what"])
        self.assertEqual(len([a for a in sky.asked if "models=" in a]), 2 + 1 + 1 + 1)
        sky.down = {"wind"}
        f.map_get("wind", "i")
        v = f.view("wind", "i")
        self.assertEqual((v["error"], list(v["maps"])), ("Open-Meteo isn't working right now (HTTP 503)", ["i"]))         # what was there stands
        for bad in (b"[]", b"{}", b"no", b'[{"hourly": {}}]', b'{"hourly": {"time": []}}'):
            with mock.patch.object(weather, "fetch", lambda *a, bad=bad, **k: (bad, {})), mock.patch("builtins.print"):
                f.map_get("wind", "i")
            self.assertIn("Open-Meteo has changed how it answers", f.error["wind"])

    def test_two_maps_in_a_minute(self):
        """More places than anybody gets in a minute: the second map waits for the next one, and a spot that is picked meanwhile doesn't. When there is
        less left than was thought (the app was started again, say), the rest of the map comes in the next minute too"""
        sky, f = self.sky, fields.Fields()
        sky.minute = (600, 1.5)
        asked = lambda: len([a for a in sky.asked if a.startswith("/wind")])                                                 # noqa: E731
        with mock.patch.object(fields, "APART_S", 1.6), mock.patch.object(fields, "MINUTE", 540):
            t = time.monotonic()                                                # (the near map's wind and its sea both in one)
            f.map_get("wind", "n")
            f.map_get("sea", "n")
            self.assertEqual((f.error, sorted(f.index), 500 < sky.places <= 540), ({}, ["sea-n", "wind-n"], True))
            self.assertLess(time.monotonic() - t, 1.4)
            time.sleep(1.6)
            f, sky.places, sky.asked[:] = fields.Fields(), 0, []
            f.index.clear()
            f.map_get("wind", "n")
            f._go("wind", lambda: f.map_get("wind", "i"))
            for k in range(8):
                self.assertTrue(until(lambda k=k: f.place("air", -36.0 - k / 10, 176.0)["data"], 0.7), f.error)
            self.assertEqual((asked(), sky.places, f.going), (3 + 1 + 8, 308 + 150 + 8, {"wind"}))
            self.assertTrue(until(lambda: not f.going))
            self.assertEqual((f.error, sorted(f.index), sky.places, asked()), ({}, ["wind-i", "wind-n"], 308 + 8 + 374, 3 + 8 + 3))
            time.sleep(1.6)
            f.map_get("wind", "n")
            f.lately.clear()
            f.map_get("wind", "i")
        self.assertEqual((f.error, asked()), ({}, 3 + 8 + 3 + 3 + 1 + 3))

    def test_the_sea(self):
        """Asked of the places that have a sea near alone; the swell every three hours, the current every hour; and one that it has nothing of
        doesn't spoil the others"""
        sky, f = self.sky, fields.Fields()
        f.map_get("sea", "n")
        j = self.read("sea", "n")
        wet = [p is not None for p in fields.places_of("n", wet=True)]
        self.assertTrue(180 < sum(wet) <= 540 - 308, sum(wet))
        self.assertEqual(sky.places, sum(wet))
        self.assertEqual({k: (v["step"], len(v["rows"])) for k, v in j["what"].items()}, {
            "swell": (3, 41), "swell_way": (3, 41), "every": (3, 41), "chop": (3, 41), "chop_way": (3, 41), "chop_every": (3, 41), "current": (1, 121), "current_way": (1, 121), "warm": (6, 21)})
        for i, (la, lo) in enumerate(fields.places_of("n")):
            if wet[i] and i % 37 == 0 and not sky.land(la, lo):
                for h in (0, 9):
                    want = pretend_weather.sea((j["from"] + 3 * 3600 * h - j["at"]) / 3600, la, lo)
                    self.assertAlmostEqual(j["what"]["swell"]["rows"][h][i] / 100, want["swell_wave_height"], delta=0.02)
                    self.assertAlmostEqual(j["what"]["current"]["rows"][3 * h][i] / 100, want["ocean_current_velocity"], delta=0.07)
                    self.assertLess(abs((j["what"]["swell_way"]["rows"][h][i] - want["swell_wave_direction"] + 180) % 360 - 180), 1.5)
            if not wet[i]:
                self.assertIsNone(j["what"]["swell"]["rows"][0][i])
        self.assertTrue(fields.on_land(-37.78, 175.28) and fields.on_land(-43.5, 172.0) and not fields.on_land(-36.7, 176.1) and not fields.on_land(-41.0, 174.45))
        # An error for all that were asked because of one: found out, and the rest is there
        sky.inland = "No data is available for this location"
        with mock.patch.object(fields, "places_of", lambda name, wet=False, was=fields.places_of: was(name)):
            f = fields.Fields()
            f.map_get("sea", "i")
        rows = self.read("sea", "i")["what"]["swell"]["rows"][0]
        self.assertTrue(100 < sum(v is not None for v in rows) < 374 and rows[0] is not None, rows)
        self.assertEqual(f.error, {})

    def test_a_place(self):
        """Three days back and seven ahead, of the air and of the sea; one serves for an hour, and stays for when there is no internet"""
        sky, f = self.sky, fields.Fields()
        first = f.place("air", -36.83, 175.70)
        self.assertEqual((first["error"], first["busy"]), (None, first["data"] is None), first)     # (on its way, or here already)
        self.assertTrue(until(lambda: f.place("air", -36.83, 175.70)["data"]))
        d = f.place("air", -36.84, 175.71)["data"]
        self.assertEqual((sky.places, len(d["press"]), d["from"], sorted(d)), (1, 241, int(time.time() // 3600 - 72) * 3600, sorted("at from lat lon speed way gust rain cloud press temp".split())))
        want = pretend_weather.air(-72 + 100 - (time.time() % 3600) / 3600, -36.83, 175.70)
        self.assertAlmostEqual(d["press"][100], want["pressure_msl"], delta=0.1)
        self.assertAlmostEqual(d["rain"][100], want["precipitation"], delta=0.1)
        f.place_get("sea", -36.83, 175.70)
        d = f.place("sea", -36.83, 175.70)["data"]
        self.assertEqual(sorted(d), sorted("at from lat lon swell swell_way every chop chop_way chop_every current current_way warm".split()))
        # Inland there is none, which is said, whichever way Open-Meteo says it
        for sky.inland in (None, "No data is available for this location"):
            f.rest.clear()
            f.place_get("sea", -38.45, 175.9)
            self.assertEqual(f.place("sea", -38.45, 175.9)["error"], "There is no sea forecast for that place")
        self.net["online"] = False
        f = fields.Fields()
        self.assertTrue(f.place("air", -36.83, 175.70)["data"] and not f.place("air", -36.83, 175.70)["busy"])
        self.assertIsNone(f.place("air", -45.0, 170.0)["data"])
        for k in range(fields.PLACES_KEPT + 5):
            f.place_get("air", -40.0 - k / 10, 172.0)
        self.assertEqual(len(os.listdir(os.path.join(self.tmp.name, "places"))), fields.PLACES_KEPT)
        # The air and the sea of a place come at once: a file that the other one has just put in its place, or taken away, is no harm
        there = os.listdir(os.path.join(self.tmp.name, "places"))
        with mock.patch("tropotab.fields.os.listdir", return_value=there + ["gone.json", "sea_-36.60_176.05.json.part"]):
            f.place_get("air", -47.0, 168.0)
        self.assertTrue(f.place("air", -47.0, 168.0)["data"])

    def test_the_wind_aloft(self):
        """What carries the rain: one question for all of New Zealand, which serves for hours; the two heights' mean, to the east and to the north; the old one for as long as
        it has this hour in it, when there is none to be had; and else it is said that there is none"""
        with mock.patch.object(fields.weather.Weather, "online", staticmethod(lambda: False)):
            self.assertEqual(fields.Fields().aloft(), {"error": "no wind yet"})
        f = fields.Fields()
        a = f.aloft()
        self.assertEqual((a["nx"], a["ny"], a["box"], self.sky.places, len(self.sky.asked)), (7, 7, fields.MAPS["z"][0], 49, 1))
        self.assertEqual((a["from"] % 3600, len(a["u"]), len(a["v"]), {len(r) for r in a["u"] + a["v"]}), (0, 18, 18, {49}))
        self.assertTrue(a["from"] <= time.time() - 5.9 * 3600 and time.time() < a["from"] + 17 * 3600)
        for row, la in ((0, -30.5), (3, -39.2), (6, -47.9)):
            for i in (0, 6):
                self.assertAlmostEqual(a["u"][5][7 * row + i], pretend_weather.GOES[1] * 111.32 * math.cos(math.radians(la)), delta=0.6)
                self.assertAlmostEqual(a["v"][5][7 * row + i], pretend_weather.GOES[0] * 110.95, delta=0.6)
        f.aloft()
        self.assertEqual(fields.Fields().aloft(), {k: v if k != "box" else list(v) for k, v in a.items()})      # (kept over a start)
        self.assertEqual(len(self.sky.asked), 1)
        f.up["at"] -= 4 * 3600
        self.sky.enough = "Hourly"
        self.assertEqual(f.aloft(), a)
        self.assertEqual(f.aloft(), a)
        self.assertEqual((len(self.sky.asked), f.error["aloft"]), (2, "Open-Meteo has given as much as it does in an hour"))
        f.up["from"] -= 86400
        self.assertEqual(f.aloft(), {"error": "Open-Meteo has given as much as it does in an hour"})
        self.sky.enough = None
        f.rest.clear()
        self.assertEqual(f.aloft()["u"], a["u"])

    def test_the_algae(self):
        """The newest day, of all three maps; the other server when the first has none; and an answer that is another"""
        sky, f = self.sky, fields.Fields()
        f.view("algae", "n")
        self.assertTrue(until(lambda: len(f.view("algae", "n")["maps"]) == 3))
        j = self.read("algae", "n")
        self.assertTrue((j["nx"], j["ny"]) in ((53, 33), (54, 33), (53, 34), (54, 34)), (j["nx"], j["ny"]))
        self.assertTrue(abs(j["box"][0] - 174.4) < 0.09 and abs(j["box"][3] + 35.95) < 0.09 and j["box"][1] < j["box"][3], j["box"])
        at = lambda j, la, lo: j["green"][round((j["box"][3] - la) / (j["box"][3] - j["box"][1]) * (j["ny"] - 1)) * j["nx"] + round((lo - j["box"][0]) / (j["box"][2] - j["box"][0]) * (j["nx"] - 1))]     # noqa: E731
        self.assertAlmostEqual(at(j, -36.6, 176.2), pretend_weather.green(-36.6, 176.2), delta=0.5)
        self.assertIsNone(at(j, -37.8, 175.3))
        self.assertEqual((j["day"] % 86400, j["day"] // 86400), (5400, int(time.time() // 86400) - 2))        # (when they came over that day)
        self.assertLess(self.read("algae", "z")["nx"], 90)                      # (every third square of the country's)
        n = len(sky.asked)
        f.view("algae", "i")
        self.assertFalse(until(lambda: len(sky.asked) > n, 0.3))
        north = j["green"]                                                      # the same from a server that has it the other way up
        sky.upside = True
        f.index.clear()
        with mock.patch("builtins.print"):
            f.algae_get()
        self.assertEqual((f.error, self.read("algae", "n")["green"]), ({}, north))
        sky.upside, sky.down = False, {"algae"}
        f = fields.Fields()
        f.index.clear()
        with mock.patch("builtins.print"):
            f.algae_get()
        self.assertEqual((f.error, any(a.startswith("/green/two.json?") for a in sky.asked)), ({}, True))
        sky.down, sky.green_day = set(), 300
        f.index.clear()
        with mock.patch("builtins.print"):
            f.algae_get()
        self.assertIn("CoastWatch has changed how it answers", f.error["algae"])

    def test_what_is_read(self):
        def at(t0, speed, way=None, gust=None, unit="km/h"):
            n = len(speed)
            return {"hourly_units": {"time": "unixtime", "wind_speed_10m": unit, "wind_direction_10m": "°", "wind_gusts_10m": unit},
                    "hourly": {"time": [t0 + 3600 * h for h in range(n)], "wind_speed_10m": speed, "wind_direction_10m": way or [359.6] * n, "wind_gusts_10m": gust or [30.04] * n}}
        t0, needs = 1798500000 // 3600 * 3600, "speed way"
        day = [float(h) for h in range(24)]
        # (the hour changed between two questions: from the later one on, as far as both go; and as far as nothing is missing)
        t, r = fields.rows_of([at(t0, day), at(t0 + 3600, day[:20] + [None] * 4)], fields.OF_WIND, needs)
        self.assertEqual((t, len(r["speed"]), r["speed"][0], r["speed"][-1]), (t0 + 3600, 20, [1.0, 0.0], [20.0, 19.0]))
        self.assertEqual((fields._whole("way", r["way"])[0], fields._whole("gust", r["gust"])[0]), ([0, 0], [300, 300]))
        for wrong in ([], [None], [at(t0, day, unit="mp/h")], [at(t0, day), at(t0 + 60, day)], [at(t0, day[:11])], [at(t0, [None] * 24)], [at(t0, ["1"] * 24)]):
            with self.assertRaises(ValueError):
                fields.rows_of(wrong, fields.OF_WIND, needs)
        # An hour that is missing at the start is left out; one gust that is, is the hour's beside it, or the wind; and with most of them gone there are none
        t, r = fields.rows_of([at(t0, [None] + day[1:], gust=[None, None, None, 50.0] + [60.0] * 19 + [None])], fields.OF_WIND, needs)
        g = fields.patched(r["gust"], r["speed"])
        self.assertEqual((t, len(r["speed"]), [v[0] for v in g[:4]], g[-1]), (t0 + 3600, 23, [1.0, 50.0, 50.0, 60.0], [60.0]))
        self.assertIsNone(fields.patched([[1.0]] * 12 + [[None]] * 12))


SUN = """
const S = require(process.argv[1] + "/sunmoon.js"), nz = t => new Date(t * 1000).toISOString().slice(0, 16) + "Z";
const day = s => Date.parse(s) / 1000, out = {};
out.sun = [...S.sun(-36.83, 175.70, day("2026-12-28T11:00Z"), day("2026-12-29T11:00Z")), ...S.dusk(-36.83, 175.70, day("2026-12-28T11:00Z"), day("2026-12-29T11:00Z")), ...S.moon(-36.83, 175.70, day("2026-12-28T11:00Z"), day("2026-12-29T11:00Z"))].map(e => [nz(e.t), e.up]);
out.phases = S.phases(day("2026-12-20T00:00Z"), day("2027-01-20T00:00Z")).map(p => [nz(p.t), p.k]);
out.over = ["2026-12-30T00:00Z", "2027-01-08T00:00Z", "2027-06-20T00:00Z", "2028-02-29T00:00Z"].flatMap(d => S.over(175.70, day(d), day(d) + 86400)).map(e => [nz(e.t), e.up]);
out.lit = [day("2026-12-24T01:28Z"), day("2027-01-07T20:24Z")].map(S.lit);
console.log(JSON.stringify(out));
"""


class TestSunAndMoon(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_against_an_almanac(self):
        """What PyEphem 4.2.1 (VSOP87 and ELP 2000) has for the same: Whitianga on 29 December 2026, and the month's moons, within two minutes"""
        r = subprocess.run(["node", "-e", SUN, paths.WEB], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stderr, "")
        j = json.loads(r.stdout)

        def minutes(s):
            return int(s[8:10]) * 1440 + int(s[11:13]) * 60 + int(s[14:16])
        for k, want in ALMANAC.items():
            self.assertEqual([v[1] for v in j[k]], [v[1] for v in want], (k, j[k]))
            for a, b in zip(j[k], want):
                self.assertLess(abs(minutes(a[0]) - minutes(b[0])), 4 if k == "phases" else 2, (k, a, b))
        self.assertGreater(j["lit"][0], 0.995)
        self.assertLess(j["lit"][1], 0.005)


# In the order that SUN asks: the sun up and down, first and last light (the sun 6 degrees under), the moon (which rises after midnight again)
ALMANAC = {
    "sun": [("2026-12-28T16:59Z", True), ("2026-12-29T07:39Z", False), ("2026-12-28T16:28Z", True), ("2026-12-29T08:10Z", False), ("2026-12-28T22:33Z", False)],
    "over": [("2026-12-30T05:44Z", False), ("2026-12-30T18:06Z", True), ("2027-01-08T00:33Z", True), ("2027-01-08T12:57Z", False), ("2027-06-20T01:09Z", False), ("2027-06-20T13:33Z", True), ("2028-02-29T02:51Z", True),
             ("2028-02-29T15:13Z", False)],            # overhead, and underfoot
    "phases": [("2026-12-24T01:28Z", 2), ("2026-12-30T18:59Z", 3), ("2027-01-07T20:24Z", 0), ("2027-01-15T20:34Z", 1)],
}
if __name__ == "__main__":
    unittest.main()
