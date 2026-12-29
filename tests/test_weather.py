#!/usr/bin/env python3
# test_weather.py - what the Weather tab stands on: the tides (web/tides.js) against LINZ's own printed tables, and what is asked of
# NOAA, RainViewer, Rainbow Weather, Open-Meteo, NASA and the DX Info Centre (tropotab/weather.py), of pretend ones on this computer
# (pretend_weather.py); and how the rain radar's pictures are worked on (web/rain-worker.js, in rain_try.js).
# How it looks and works in a browser is in test_page.py.

import gzip
import io
import json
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
from PIL import Image  # noqa: E402
from tropotab import droid, page, paths, settings, weather  # noqa: E402
os.makedirs(paths.DATA, exist_ok=True)

# Toitū Te Whenua LINZ's tide tables (CC BY 4.0): Whitianga in 2027, and Tauranga in June 2028, which was never used to work the
# waves out. When (Unix time) and how high
LINZ = {
    "Whitianga": [(1806905220, 1.9), (1806926820, 0.8), (1806949680, 2.0), (1806971520, 0.7), (1806994320, 2.0), (1807015800, 0.7), (1807038720, 2.0),
                  (1807060500, 0.6), (1807083360, 2.0), (1814505540, 2.0), (1814526960, 0.7), (1814549700, 2.0), (1814571840, 0.5), (1814595360, 2.1),
                  (1814616900, 0.6), (1814639640, 2.1), (1814661660, 0.4), (1814685060, 2.2), (1814706780, 0.5)],
    "Tauranga": [(1843436160, 1.9), (1843457760, 0.4), (1843480860, 2.0), (1843503240, 0.4), (1843526160, 1.9), (1843547760, 0.4), (1843570680, 1.9),
                 (1843593060, 0.3), (1843616160, 1.9), (1843637760, 0.4), (1843660440, 1.9), (1843682940, 0.3)],
}
TIDES = """
const T = require(process.argv[1] + "/tides.js"); T.set(JSON.parse(require("fs").readFileSync(process.argv[1] + "/tides.json")));
const out = { near: T.near(-36.80, 175.75).slice(0, 2).map(([i, k]) => [T.place(i).name, k]), places: T.count(), turns: {}, order: 0, bad: [] };
for (const [name, a, b] of JSON.parse(process.argv[2])) out.turns[name + a] = T.turns(T.find(name), a, b);
for (let i = 0; i < T.count(); i++) {                       // at every place: a high, a low, a high..., some hours apart
  const q = T.turns(i, 1798700000, 1798700000 + 14 * 86400);
  if (q.length < 50 || q.length > 58) out.bad.push([T.place(i).name, q.length]);
  for (let k = 1; k < q.length; k++) if (q[k].high === q[k - 1].high || q[k].t - q[k - 1].t < 3 * 3600 || (q[k].m > q[k - 1].m) !== q[k].high) out.bad.push([T.place(i).name, q[k]]);
}
const q = T.turns(T.find("Whitianga"), 1806926000, 1806950000); out.half = T.between(q[0], q[1], (q[0].t + q[1].t) / 2) - (q[0].m + q[1].m) / 2;
console.log(JSON.stringify(out));
"""


def until(ok, s=20):
    end = time.monotonic() + s
    while not ok():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


class TestTides(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_tides_are_linzs(self):
        spans = []
        for name, rows in LINZ.items():         # (a table is of some days, then of some others)
            at = [0] + [k for k in range(1, len(rows)) if rows[k][0] - rows[k - 1][0] > 86400] + [len(rows)]
            spans += [(name, rows[a][0] - 7200, rows[b - 1][0] + 7200, rows[a:b]) for a, b in zip(at, at[1:])]
        r = subprocess.run(["node", "-e", TIDES, os.path.join(TOP, "app", "src", "main", "python", "tropotab", "web"),
                            json.dumps([s[:3] for s in spans])], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        got = json.loads(r.stdout)
        for name, a, b, rows in spans:
            mine = got["turns"][name + str(a)]
            self.assertEqual(len(mine), len(rows), name)
            for (t, m), x in zip(rows, mine):
                self.assertLess(abs(x["t"] - t), 6 * 60, (name, t, x))
                self.assertLess(abs(x["m"] - m), 0.11, (name, t, x))
        self.assertEqual((got["places"], got["bad"]), (192, []))
        self.assertEqual(got["near"][0][0], "Whitianga")
        self.assertAlmostEqual(got["half"], 0, places=6)


class TestSun(unittest.TestCase):
    def sun(self, storm=(), g="0", at=None):
        return weather.sun_of(pretend_weather.scales(g), pretend_weather.forecast(storm), at or time.time())

    def test_grades(self):
        """As NOAA has it: a 5- is a G1 already, and a 9- isn't a G5 yet"""
        for kp, g in ((0, 0), (4.33, 0), (4.67, 1), (5.33, 1), (5.67, 2), (6.33, 2), (6.67, 3), (7.33, 3), (7.67, 4), (8.67, 4), (9.0, 5)):
            self.assertEqual(weather.grade(kp), g, kp)

    def test_quiet(self):
        s = self.sun()
        self.assertEqual((s["now"]["g"], s["ahead"][0]["blackout3"], len(s["ahead"])), (0, 1, 3))
        self.assertTrue(all(g == 0 for _, _, g, _ in s["kp"]))
        self.assertEqual({w for *_, w in s["kp"]}, {"o", "e", "p"})
        self.assertIsNone(weather.warning(s, time.time()))
        self.assertIsNone(weather.warning(self.sun((5.0, 6.33, 5.0)), time.time()))      # a storm, but none that GPS feels
        self.assertIsNone(weather.warning(None, time.time()))

    def test_a_storm_coming(self):
        now = time.time()
        s = self.sun((5.67, 6.67, 7.67, 6.67, 5.0))
        w = weather.warning(s, now)
        first = (now // 10800 + 9) * 10800
        self.assertEqual(w, {"level": 4, "from": first, "to": first + 3 * 10800, "now": False})
        self.assertTrue(weather.warning(s, first + 60)["now"])                          # ... and once it is there
        self.assertIsNone(weather.warning(s, first + 3 * 10800 + 60))                   # ... and over
        self.assertIsNone(weather.warning(s, now + 4 * 86400))                          # what was foretold days ago isn't a forecast now

    def test_a_storm_now(self):
        now = time.time()
        self.assertEqual(weather.warning(self.sun(g="3"), now), {"level": 3, "from": None, "to": None, "now": True})
        self.assertIsNone(weather.warning(self.sun(g="3"), now + 4 * 3600))             # that was hours ago
        self.assertIsNone(weather.warning(self.sun(g="2"), now))
        old = self.sun(g="0")
        old["now"]["r"] = 3                     # a flare that takes HF out for an hour: not GPS
        self.assertIsNone(weather.warning(old, now))
        old["now"]["r"] = 4
        self.assertEqual(weather.warning(old, now)["level"], 4)

    def test_as_it_was_written_before(self):
        """The Kp as rows under a row of names, all of it text: until March 2026"""
        rows = [["time_tag", "kp", "observed", "noaa_scale"]] + [[r["time_tag"].replace("T", " "), "%.2f" % r["kp"], r["observed"], r["noaa_scale"]] for r in pretend_weather.forecast((7.0,))]
        s = weather.sun_of(pretend_weather.scales(), rows, time.time())
        self.assertEqual(s["kp"], self.sun((7.0,))["kp"])

    def test_something_else(self):
        for scales, kp in (({}, []), ({"0": {}}, [{}]), (pretend_weather.scales(), []), (pretend_weather.scales(), [{"time_tag": "soon", "kp": 1}])):
            with self.assertRaises((KeyError, TypeError, ValueError)):
                weather.sun_of(scales, kp, time.time())


class TestFetched(unittest.TestCase):
    def setUp(self):
        self.sky = pretend_weather.Sky()
        self.addCleanup(self.sky.__exit__)
        for k, v in self.sky.env.items():
            p = mock.patch.object(weather, k[9:], v)
            p.start()
            self.addCleanup(p.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(weather, "FOLDER", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.net = {"online": True, "free": True}
        p = mock.patch.object(droid, "network", lambda: self.net)
        p.start()
        self.addCleanup(p.stop)
        settings.put(ducting=False)
        self.addCleanup(lambda: settings.put(ducting=False))

    def test_the_sun(self):
        w = weather.Weather()
        self.sky.storm = (7.0, 7.0)
        v = w.sun_view()
        self.assertIsNone(v["sun"])
        self.assertTrue(until(lambda: w.sun_view()["sun"]))
        self.assertEqual(w.sun_view()["warning"]["level"], 3)
        self.assertEqual(len(self.sky.asked), 2)                    # once, however often the page asks
        again = weather.Weather()                                   # the app started again, away from the internet
        self.net["online"] = False
        self.assertEqual(again.sun_view()["warning"]["level"], 3)
        self.assertEqual(len(self.sky.asked), 2)

    def test_the_sun_when_it_goes_wrong(self):
        self.sky.down = {"swpc"}
        w = weather.Weather()
        w.sun_look()
        self.assertEqual((w.sun, w.sun_error), (None, "NOAA doesn't give it now (HTTP 503)"))
        self.sky.down = set()
        w.sun_look()
        self.assertIsNone(w.sun_error)
        with mock.patch.object(weather, "fetch", lambda *a, **k: (b"[1, 2]", {})), mock.patch("builtins.print"):
            w.sun_look()
        self.assertIn("answer has changed", w.sun_error)
        self.assertIsNotNone(w.sun)                                 # what was there stands

    def test_the_radar(self):
        w = weather.Weather()
        with mock.patch.dict(os.environ, TROPOTAB_RADAR="x"):
            r = w.radar()
            self.assertEqual((r["host"], len(r["frames"])), (self.sky.at, 13))
            self.assertEqual(r["frames"], sorted(r["frames"]))
            w.radar()
            self.assertEqual(self.sky.asked, ["/rain.json"])
        os.environ.pop("TROPOTAB_RADAR", None)
        self.assertIn("isn't one of its own", weather.Weather().radar()["error"])        # pictures from anywhere else aren't shown
        for bad in (b"{}", b"no", b'{"host": "https://a.rainviewer.com", "radar": {"past": [{"time": 1, "path": "/v2/../x?y"}]}}'):
            with mock.patch.object(weather, "fetch", lambda *a, bad=bad, **k: (bad, {})):
                self.assertIn("RainViewer's answer", weather.Weather().radar()["error"])
        self.sky.down = {"rain"}
        self.assertIn("HTTP 503", weather.Weather().radar()["error"])

        self.sky.down = set()
        w = weather.Weather()                   # a tile of it, for a page that may not look into RainViewer's own
        os.environ["TROPOTAB_RADAR"] = "x"
        self.addCleanup(os.environ.pop, "TROPOTAB_RADAR", None)
        t = w.radar()["frames"][-1][0]
        self.assertEqual(w.rain_tile(t, 5, 31, 19)[:8], weather.PNG)
        self.assertEqual(self.sky.asked[-1], "/v2/radar/%x/512/5/31/19/2/0_0.png" % t)
        self.assertIsNone(w.rain_tile(t + 1, 5, 31, 19))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_rain_worked_out(self):
        """web/rain-worker.js: colours back into dBZ, squares made smooth, which pictures are new, and which way the rain goes"""
        r = subprocess.run(["node", os.path.join(HERE, "rain_try.js")], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.stdout.strip(), "fine", r.stderr[-2000:])

    def test_the_rain_ahead(self):
        """Rainbow Weather's prediction: nothing without a key; one that they don't take isn't kept, and neither is it told; tiles are
        counted, and fetched once; and when they say no, it leaves them alone for a while and says why"""
        sky, w = self.sky, weather.Weather()
        self.assertEqual((w.rain_ahead(), w.bow_view(True)["on"], sky.asked), (None, False, []))
        with self.assertRaisesRegex(weather.WeatherError, "doesn't look like a key"):
            w.bow_set("no key: a sentence?")
        with self.assertRaisesRegex(weather.WeatherError, "doesn't take that key"):
            w.bow_set("another-key-12345")
        self.assertFalse(w.bow_view(True)["on"])
        w.bow_set(" a-key-of-\nmine-123 ")
        self.assertNotIn("mine", json.dumps([w.bow_view(True), w.bow_view(False)]))
        a = w.rain_ahead()
        self.assertEqual((a["steps"][0], a["steps"][-1], a["at"] % 600, 0 <= time.time() - a["at"] < 600), (0, 14400, 0, True))
        n = len(sky.asked)
        self.assertEqual(w.rain_ahead(), a)                                     # (the same one, for as long as it serves)
        self.assertEqual(len(sky.asked), n)
        im = Image.open(io.BytesIO(w.bow_tile(a["at"], 1800, 7, 126, 77)))
        self.assertEqual((im.size, sky.asked[-1]), ((256, 256), "/bow/precip-global/%d/1800/7/126/77?color=dbz_u8" % a["at"]))
        w.bow_tile(a["at"], 1800, 7, 126, 77)
        self.assertEqual((len(sky.asked), w.bow_view(True)["used"], sky.used), (n + 1, 2, 2))
        for wrong in ((a["at"] - 600, 0, 7, 126, 77), (a["at"], 1801, 7, 126, 77), (a["at"], 0, 8, 1, 1), (a["at"], 0, 7, 128, 77)):
            self.assertIsNone(w.bow_tile(*wrong))
        w = weather.Weather()                                                   # kept over a start
        self.assertEqual((w.rain_ahead(), w.bow_view(True)["used"], w.bow_view(False)["can"]), (a, 2, False))
        sky.key = "changed"
        with self.assertRaisesRegex(weather.WeatherError, "doesn't take the key any more"):
            w.bow_tile(a["at"], 3600, 7, 126, 77)
        n = len(sky.asked)
        self.assertEqual((w.rain_ahead(), len(sky.asked)), (None, n))
        self.assertIn("any more", w.bow_view(True)["say"])
        w.bow["rest"] = 0                                                       # a new one after its time, and the old one's tiles gone
        w.bow["at"] -= 6 * 3600
        sky.key = "a-key-of-mine-123"
        folder = os.path.join(weather.FOLDER, "rainbow")
        os.rename(os.path.join(folder, os.listdir(folder)[0]), os.path.join(folder, "%d_0_7_1_1.png" % w.bow["at"]))
        self.assertEqual((w.rain_ahead()["at"], w.bow_view(True)["say"], os.listdir(folder)), (a["at"], "", []))
        with mock.patch.object(weather, "fetch", mock.Mock(side_effect=weather.WeatherError("no", 429))), self.assertRaisesRegex(weather.WeatherError, "used up"):
            w.bow_tile(a["at"], 0, 7, 126, 77)
        w.bow_set("")
        self.assertEqual((w.bow_view(True)["on"], w.bow_view(True)["used"], os.path.exists(folder)), (False, 2, False))
        with open(os.path.join(weather.FOLDER, "rainbow.json")) as f:
            self.assertNotIn("mine", f.read())

    def test_the_wind(self):
        """The map that is looked at first, and once however often the page asks; the others after it, a minute apart; and all of them there
        when the app starts again away from the internet. Each place's hours are the ones that Open-Meteo gave for it"""
        sky, w = self.sky, weather.Weather()
        v = w.wind_view("n")
        self.assertEqual((v["maps"], v["error"], v["busy"]), ({}, None, True))
        self.assertTrue(until(lambda: "n" in w.wind_view("n")["maps"]))
        for _ in range(5):
            w.wind_view("n")
        asked = [a for a in sky.asked if a.startswith("/wind")]
        self.assertEqual((sky.places, len(asked)), (26 * 17, 3))
        self.assertTrue(all("&models=ecmwf_ifs&" in a and "&cell_selection=nearest" in a and len(a) < 3000 for a in asked), asked[0])
        with open(w.wind_file("n")) as f:
            j = json.load(f)
        self.assertEqual((j["nx"], j["ny"], j["box"], j["from"] % 3600, 0 <= time.time() - j["from"] < 3700, len(j["speed"])), (26, 17, [174.4, -38.65, 178.8, -35.95], 0, True, 121))
        for h, row, col in ((0, 0, 0), (0, 16, 25), (30, 3, 20), (120, 9, 1)):
            s, d, g = pretend_weather.wind((j["from"] + 3600 * h - j["at"]) / 3600, -35.95 - 2.7 * row / 16, 174.4 + 4.4 * col / 25)
            k = row * 26 + col
            self.assertAlmostEqual(j["speed"][h][k] / 10, s, delta=0.3)
            self.assertAlmostEqual(j["gust"][h][k] / 10, g, delta=0.4)
            self.assertLess(abs((j["way"][h][k] - d + 180) % 360 - 180), 1.5)
        # The others, a minute apart, for some while after somebody has looked
        w.due()
        self.assertFalse(until(lambda: sky.places > 442, 0.4))
        for name, places in (("i", 442 + 374), ("z", 442 + 374 + 360)):
            w.wind_asked -= 66
            w.due()
            self.assertTrue(until(lambda: name in w.wind_view("n")["maps"]), name)
            self.assertEqual(sky.places, places)
        self.assertLess(sum(nx * ny for _, nx, ny in weather.WIND_MAPS.values()) * 4 + 442 * 4, 10000)         # (a day of looking at it, of the 10,000 that are free)
        w.wind_asked -= 66
        w.due()
        self.assertFalse(until(lambda: sky.places > 1176, 0.4))
        # Older than three hours, the one in sight is asked for again, the others not yet; and none once nobody looks any more
        w.winds.update(n=w.winds["n"] - 3 * 3600 - 1, i=w.winds["i"] - 3 * 3600 - 1)
        w.wind_seen -= weather.WIND_SEEN_S
        w.due()
        self.assertFalse(until(lambda: sky.places > 1176, 0.4))
        w.wind_view("n")
        self.assertTrue(until(lambda: sky.places == 1176 + 442 and not w.going))
        self.net["online"] = False
        w = weather.Weather()
        self.assertEqual((sorted(w.wind_view("z")["maps"]), w.wind_view("z")["busy"]), (["i", "n", "z"], False))
        os.unlink(w.wind_file("z"))
        self.assertEqual(sorted(w.wind_view("z")["maps"]), ["i", "n"])
        # The page has the same three maps
        for name, (box, _, _) in weather.WIND_MAPS.items():
            self.assertRegex(page.own("tab-weather.js"), r"\b%s: \{ name: \"[^\"]+\", box: \[%s\]" % (name, re.escape(", ".join("%g" % v for v in box))))

    def test_the_wind_when_it_goes_wrong(self):
        sky, w = self.sky, weather.Weather()
        for kind, said, rest in (("Minutely", "a minute", 0.5), ("Hourly", "an hour", 1800), ("Daily", "a day", 21600)):
            sky.enough = kind
            with mock.patch.object(weather, "WIND_APART_S", 0.5):
                w.wind_look("n")
            self.assertEqual(w.wind_error, "Open-Meteo has given as much as it does in " + said)
            self.assertAlmostEqual(w.wind_rest - time.monotonic(), rest, delta=1)
        n = len(sky.asked)
        self.assertFalse(w.wind_view("n")["busy"])                              # (left alone for as long as that)
        self.assertEqual((len(sky.asked), w.wind_view("n")["maps"]), (n, {}))
        sky.enough, sky.models, sky.gusts = None, ("ecmwf_ifs_next", ""), False  # a model that has another name now: the best there is, then
        with mock.patch("builtins.print") as said:
            w.wind_look("i")
        self.assertIn("ecmwf_ifs", str(said.call_args))
        self.assertEqual((w.wind_error, w.wind_view("i")["best"], list(w.winds)), (None, True, ["model", "i"]))
        with open(w.wind_file("i")) as f:
            self.assertIsNone(json.load(f)["gust"])
        self.assertEqual(len([a for a in sky.asked if "models=" in a]), 2 + 1 + 1 + 1)
        sky.down = {"wind"}
        w.wind_look("i")
        self.assertEqual((w.wind_error, list(w.wind_view("i")["maps"])), ("Open-Meteo doesn't give it now (HTTP 503)", ["i"]))         # what was there stands
        for bad in (b"[]", b"{}", b"no", b'[{"hourly": {}}]', b'{"hourly": {"time": []}}'):
            with mock.patch.object(weather, "fetch", lambda *a, bad=bad, **k: (bad, {})), mock.patch("builtins.print"):
                w.wind_look("i")
            self.assertIn("answer has changed", w.wind_error)

    def test_two_maps_of_the_wind_in_a_minute(self):
        """More places than anybody gets in a minute: the rest of the second map comes in the next one"""
        sky, w = self.sky, weather.Weather()
        sky.minute = (600, 1.5)
        w.wind_look("n")
        with mock.patch.object(weather, "WIND_APART_S", 1.6):
            w.wind_look("i")
        self.assertEqual((w.wind_error, sorted(w.winds), sky.places, len([a for a in sky.asked if a.startswith("/wind")])), (None, ["i", "n"], 442 + 374, 3 + 1 + 3))

    def test_what_the_wind_is_read_of(self):
        def at(t0, speed, way=None, gust=None, unit="km/h", n=None):
            n = len(speed) if n is None else n
            return {"hourly_units": {"time": "unixtime", "wind_speed_10m": unit, "wind_direction_10m": "°", "wind_gusts_10m": unit},
                    "hourly": {"time": [t0 + 3600 * h for h in range(n)], "wind_speed_10m": speed, "wind_direction_10m": way or [359.6] * n, "wind_gusts_10m": gust or [30.04] * n}}
        t0 = 1798500000 // 3600 * 3600
        day = [float(h) for h in range(24)]
        # (the hour changed between two questions: from the later one on, as far as both go; and as far as nothing is missing)
        t, s, d, g = weather.wind_of([at(t0, day), at(t0 + 3600, day[:20] + [None] * 4)])
        self.assertEqual((t, len(s), s[0], s[-1], d[0], g[0]), (t0 + 3600, 20, [10, 0], [200, 190], [0, 0], [300, 300]))
        for wrong in ([], [at(t0, day, unit="mp/h")], [at(t0, day), at(t0 + 60, day)], [at(t0, day[:11])], [at(t0, [None] * 24)]):
            with self.assertRaises(ValueError):
                weather.wind_of(wrong)
        # (an hour that is missing at the start is left out; one gust that is, is the hour's beside it, or the wind; and with most of them gone there are none)
        t, s, d, g = weather.wind_of([at(t0, [None] + day[1:], gust=[None, None, None, 50.0] + [60.0] * 19 + [None])])
        self.assertEqual((t, len(s), s[0], [v[0] for v in g[:4]], g[-1]), (t0 + 3600, 23, [10], [10, 500, 500, 600], [600]))
        self.assertIsNone(weather.wind_of([at(t0, day, gust=[1.0] * 12 + [None] * 12)])[3])

    def test_what_comes_packed(self):
        """A packed answer is unpacked, and no more of it than was wanted"""
        class Said(io.BytesIO):
            headers = {"Content-Encoding": "gzip"}
        with mock.patch.object(weather.urllib.request, "urlopen", lambda *a, **k: Said(gzip.compress(b"x" * 5000))):
            self.assertEqual(weather.fetch("http://x", "It", 5000)[0], b"x" * 5000)
            with self.assertRaisesRegex(weather.WeatherError, "more than it should"):
                weather.fetch("http://x", "It", 4999)
        with mock.patch.object(weather.urllib.request, "urlopen", lambda *a, **k: Said(b"not packed at all")), self.assertRaisesRegex(weather.WeatherError, "came broken"):
            weather.fetch("http://x", "It", 5000)

    def test_the_satellite(self):
        w = weather.Weather()
        r = w.satellite("ir")
        self.assertEqual((r["newest"], r["guess"], r["layer"]), (self.sky.newest(), False, "Himawari_AHI_Band13_Clean_Infrared"))
        self.assertEqual(w.satellite("day")["layer"], "Himawari_AHI_Band3_Red_Visible_1km")
        self.assertEqual(len(self.sky.asked), 2)
        self.sky.down = {"gibs"}                # it doesn't say when its newest is from: taken to be as old as they mostly are
        r = weather.Weather().satellite("ir")
        self.assertTrue(r["guess"])
        self.assertTrue(2400 < time.time() - r["newest"] < 3700 and r["newest"] % 600 == 0)
        with mock.patch.object(weather, "GIBS", "http://127.0.0.1:9"):
            self.assertIn("Can't reach NASA", weather.Weather().satellite("ir")["error"])

    def test_ducting(self):
        w = weather.Weather()
        w.due()
        self.assertEqual(w.duct_view(), {"on": False})
        self.assertTrue(until(lambda: "sun" not in w.going))
        self.sky.asked.clear()
        w.duct_set(True)
        self.assertTrue(until(lambda: w.duct_view()["looked"]))
        v = w.duct_view()
        self.assertEqual(([m["h"] for m in v["maps"]], v["error"], v["busy"]), ([int(h) for h in pretend_weather.HOURS], None, None))
        # The past week, the oldest first, as his page has it: a map of each weekday
        self.assertEqual(sorted(p["day"] for p in v["past"]), sorted(weather.WEEK))
        self.assertEqual([p["day"] for p in v["past"]], [weather.WEEK[(time.gmtime(time.time() - 86400 * k).tm_wday + 1) % 7] for k in range(7, 0, -1)])
        self.assertEqual((self.sky.asked[0], len(self.sky.asked)), ("/dx/tropo_aus.html", 37))
        self.assertTrue(self.sky.asked[1].endswith("/fcst/aus006.png?v20261228"))
        with open(w.duct_file("f006"), "rb") as f:
            self.assertEqual(f.read(4), b"\x89PNG")
        # Twice a day and no more: nothing is due now, and at the next time his page alone is asked when nothing is new
        self.assertFalse(w.duct_due(time.time()))
        self.assertTrue(w.duct_due(v["next"] + 1))
        self.assertLess(v["next"] - time.time(), 43200 + 1)
        self.sky.asked.clear()
        w.duct_look()
        self.assertEqual(self.sky.asked, ["/dx/tropo_aus.html"])
        # The next day's: each asked for by its mark, and only what is another comes
        self.sky.made, self.sky.changed = "v20261229", {"f%s" % h for h in pretend_weather.HOURS} | {"p2"}
        before = {n: os.stat(w.duct_file(n)).st_mtime_ns for n in ("f006", "p2", "p3")}
        self.sky.asked.clear()
        w.duct_look()
        self.assertEqual(len(self.sky.asked), 37)
        after = {n: os.stat(w.duct_file(n)).st_mtime_ns for n in before}
        self.assertEqual({n: after[n] != before[n] for n in before}, {"f006": True, "p2": True, "p3": False})
        # Kept over a start; his site down: what is here stays
        self.sky.down = {"dx"}
        w = weather.Weather()
        w.duct_look()
        v = w.duct_view()
        self.assertEqual((len(v["maps"]), len(v["past"]), v["error"]), (29, 7, "the DX Info Centre doesn't give it now (HTTP 503)"))
        # Off: nothing of his is left
        w.duct_set(False)
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "ducting")), [])
        self.assertFalse(w.duct_view()["on"])

    def test_ducting_switched_off_on_the_way(self):
        w = weather.Weather()
        w.duct_set(True)
        self.assertTrue(until(lambda: len(w.maps) > 3))
        w.duct_set(False)
        self.assertTrue(until(lambda: "ducting" not in w.going))
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "ducting")), [])

    def test_ducting_from_a_page_that_is_another(self):
        """His page says nothing of its maps: the ones that are known are looked for, and nothing but a map is taken for one"""
        w, was = weather.Weather(), weather.fetch
        settings.put(ducting=True)
        with mock.patch.object(weather, "fetch", lambda url, *a, **k: (b"<html>new and better</html>", {}) if url.endswith(".html") else was(url, *a, **k)):
            w.duct_look()
            self.assertEqual((len(w.duct_view()["maps"]), w.duct_view()["error"]), (29, None))
            self.sky.asked.clear()
            w.duct_look()                       # (no mark to go by: each is asked whether it is another)
            self.assertEqual(len(self.sky.asked), 36)
        with mock.patch.object(weather, "fetch", lambda url, *a, **k: (b"<html>who are you?</html>", {})):
            os.remove(w.duct_file("f006"))
            w.duct_look()
        self.assertIn("isn't a map", w.duct_view()["error"])
        self.assertFalse(os.path.exists(w.duct_file("f006")))

    def test_when_the_maps_are_looked_for(self):
        """After 18:50 and 06:50 UTC, each tablet some minutes later than that"""
        w = weather.Weather()
        w.duct["off"] = 600
        day = 1798675200                        # midnight, UTC
        w.duct["looked"] = day + 7 * 3600 + 60  # (07:01, after the first of the two)
        self.assertFalse(w.duct_due(day + 12 * 3600))
        self.assertEqual(w.duct_next(day + 12 * 3600), day + 19 * 3600)
        self.assertFalse(w.duct_due(day + 19 * 3600 - 1))
        self.assertTrue(w.duct_due(day + 19 * 3600))
        w.duct["looked"] = day + 19 * 3600 + 30
        self.assertFalse(w.duct_due(day + 86400 + 7 * 3600 - 1))
        self.assertTrue(w.duct_due(day + 86400 + 7 * 3600))
        w.duct["looked"] = day + 9 * 86400      # a clock that was wrong
        self.assertTrue(w.duct_due(day + 12 * 3600))


class TestFiles(unittest.TestCase):
    def test_what_comes_with_it(self):
        t, c = json.loads(page.own("tides.json")), json.loads(page.own("wx-coast.json"))
        self.assertIn("LINZ", t["credit"])
        self.assertIn("LINZ", c["credit"])
        self.assertTrue(len(c["land"]) > 30 and len(c["lakes"]) > 5 and {k for _, _, _, on, _ in c["towns"] for k in on} == set("niz"))
        self.assertTrue(paths.WEB)


if __name__ == "__main__":
    unittest.main()
