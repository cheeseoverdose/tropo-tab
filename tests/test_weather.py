#!/usr/bin/env python3
# test_weather.py - what the Weather tab stands on: the tides (web/tides.js) against LINZ's own printed tables, and what is asked of
# NOAA, RainViewer, Rainbow Weather, NASA and the DX Info Centre (tropotab/weather.py), of pretend ones on this computer
# (pretend_weather.py); and how the rain radar's pictures are worked on (web/rain-worker.js, in rain_try.js).
# How it looks and works in a browser is in test_page.py.

import gzip
import io
import json
import os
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
    # On 27 and 28 December 2026: Tauranga's table, by what the Nautical Almanac of 2026-27 has for Whangamatā (high water 6 minutes sooner, low
    # water 8, a mean level of 1.1 m for 1.13, a range of 1.06 times as much)
    "Whangamatā": [(1798296960, 0.01), (1798320420, 2.13), (1798342380, 0.11), (1798364880, 2.02),
                   (1798386480, 0.01), (1798410000, 2.13), (1798432020, 0.11), (1798454520, 1.92)],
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
        self.assertEqual((got["places"], got["bad"]), (269, []))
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
        for k in "SWPC RADAR GIBS DUCTING RAINBOW".split():
            p = mock.patch.object(weather, k, self.sky.env["TROPOTAB_" + k])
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
        settings.put(ducts=False, storm="")
        self.addCleanup(lambda: settings.put(ducts=False, storm=""))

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
        self.assertEqual((w.sun, w.sun_error), (None, "NOAA isn't working right now (HTTP 503)"))
        self.sky.down = set()
        w.sun_look()
        self.assertIsNone(w.sun_error)
        with mock.patch.object(weather, "fetch", lambda *a, **k: (b"[1, 2]", {})), mock.patch("builtins.print"):
            w.sun_look()
        self.assertIn("NOAA has changed how it answers", w.sun_error)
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
        self.assertIn("something unexpected", weather.Weather().radar()["error"])        # pictures from anywhere else aren't shown
        for bad in (b"{}", b"no", b'{"host": "https://a.rainviewer.com", "radar": {"past": [{"time": 1, "path": "/v2/../x?y"}]}}'):
            with mock.patch.object(weather, "fetch", lambda *a, bad=bad, **k: (bad, {})):
                self.assertRegex(weather.Weather().radar()["error"], "^RainViewer (has changed how it answers|sent something unexpected)")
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
        with self.assertRaisesRegex(weather.WeatherError, "isn't a key"):
            w.bow_set("no key: a sentence?")
        with self.assertRaisesRegex(weather.WeatherError, "didn't accept that key"):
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
        with self.assertRaisesRegex(weather.WeatherError, "doesn't accept the key any more"):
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

    def test_what_comes_packed(self):
        """A packed answer is unpacked, and no more of it than was wanted"""
        class Said(io.BytesIO):
            headers = {"Content-Encoding": "gzip"}
        with mock.patch.object(weather.urllib.request, "urlopen", lambda *a, **k: Said(gzip.compress(b"x" * 5000))):
            self.assertEqual(weather.fetch("http://x", "It", 5000)[0], b"x" * 5000)
            with self.assertRaisesRegex(weather.WeatherError, "more than it should"):
                weather.fetch("http://x", "It", 4999)
        with mock.patch.object(weather.urllib.request, "urlopen", lambda *a, **k: Said(b"not packed at all")), self.assertRaisesRegex(weather.WeatherError, "was damaged"):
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
        self.assertEqual((len(v["maps"]), len(v["past"]), v["error"]), (29, 7, "The DX Info Centre isn't working right now (HTTP 503)"))
        # Off: nothing of his is left
        w.duct_set(False)
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "ducting")), [])
        self.assertFalse(w.duct_view()["on"])

    def test_a_storm_is_told_until_it_is_closed(self):
        """Looked for every few hours though its page doesn't show; told as new until its warning is closed, and then again only when it is worse, hours sooner, or another storm"""
        self.assertFalse(settings.get("solar"))
        self.sky.storm = (5.67, 6.67, 7.0, 6.67, 5.0)
        w = weather.Weather()
        w.due()
        self.assertTrue(until(lambda: w.sun and "sun" not in w.going))
        self.assertLessEqual(weather.SUN_S, 86400)
        # (kept for hours, then asked for again, with nobody looking)
        self.sky.asked.clear()
        w.sun_tried -= 3600
        w.due()
        self.assertEqual(self.sky.asked, [])
        w.sun["at"] -= weather.SUN_S + 1
        w.due()
        self.assertTrue(until(lambda: self.sky.asked and "sun" not in w.going))
        first = w.told()
        self.assertEqual((first["level"], first["now"], first["new"]), (3, False, True))
        self.assertTrue(0 < first["from"] - time.time() < 72 * 3600)
        w.storm_closed()
        self.assertFalse(w.told()["new"])
        self.assertFalse(weather.Weather().told()["new"])                                  # (after a start too)
        # The same storm an hour or two sooner or later, longer, or here at last: closed is closed
        closed, now = settings.get("storm"), time.time()
        same = lambda **k: weather.another(dict({"level": 3, "from": first["from"], "to": first["to"], "now": False}, **k), closed, now)     # noqa: E731
        self.assertFalse(same(**{"from": first["from"] - 3 * 3600}) or same(to=first["to"] + 86400) or weather.another({"level": 3, "from": None, "to": None, "now": True}, closed, first["from"] + 60))
        self.assertTrue(same(level=4) and same(**{"from": first["from"] - 7 * 3600}) and same(**{"from": first["to"] + 7 * 3600, "to": first["to"] + 86400}))
        self.assertTrue(weather.another({"level": 3, "from": None, "to": None, "now": True}, closed, first["from"] - 7 * 3600))              # (on now, long before it was to be)
        self.assertTrue(same() is False and weather.another(first, "", now) and weather.another(first, "what?", now))
        self.sky.storm = ()
        w.sun_look()
        self.assertIsNone(w.told())
        w.storm_closed()                        # (none to close)
        self.assertEqual(settings.get("storm"), closed)

    def test_ducting_hidden(self):
        """Its page switched off: nothing of his is fetched, and what an older version left goes"""
        w = weather.Weather()
        w.duct_set(True)
        self.assertTrue(until(lambda: w.duct_view()["looked"]))
        settings.put(ducts=False)
        self.sky.asked.clear()
        w = weather.Weather()
        self.assertEqual((w.duct_view(), os.listdir(os.path.join(self.tmp.name, "ducting"))), ({"on": False}, []))
        w.due()
        self.assertTrue(until(lambda: not w.going))
        self.assertEqual([a for a in self.sky.asked if a.startswith("/dx/")], [])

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
        settings.put(ducts=True)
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
