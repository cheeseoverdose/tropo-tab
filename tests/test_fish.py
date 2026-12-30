#!/usr/bin/env python3
# test_fish.py - the fishing almanac's sums (web/bites.js) and its book (web/fish.json): a day's times by the light, the moon and the tide, and how
# good days are over a year. How it looks and works in a browser is in test_page.py.

import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "app", "src", "main", "python", "tropotab", "web")

DAYS = """
const W = process.argv[1], B = require(W + "/bites.js"), S = require(W + "/sunmoon.js"), T = require(W + "/tides.js"), H = 3600; T.set(JSON.parse(require("fs").readFileSync(W + "/tides.json")));
const out = {}, flat = d => ({ rate: d.rate, n: d.line.length, times: d.times.map(t => [(t.from - d.from) / H, (t.to - d.from) / H, t.grade, t.night, t.marks.map(m => m.k).sort().join()]) });
out.nothing = flat(B.day(0, 24 * H, [], [5 * H, 21 * H]));
out.dawn = flat(B.day(0, 24 * H, [{ k: "dawn", t: 5.5 * H, to: 6 * H }, { k: "over", t: 6 * H }, { k: "low", t: 6.5 * H }, { k: "high", t: 12.7 * H }], [4.5 * H, 21 * H]));
out.night = flat(B.day(0, 24 * H, [{ k: "over", t: 2 * H }, { k: "under", t: 14.4 * H }], [4.5 * H, 21 * H]));
// Over midnight: whole, and one day's alone
const late = [{ k: "over", t: 23.9 * H }, { k: "high", t: 24 * H }];
out.late = [flat(B.day(0, 24 * H, late)), flat(B.day(24 * H, 48 * H, late))];
// A year at Whitianga
const lat = -36.8333, lon = 175.7, port = T.find("Whitianga"), first = Date.parse("2027-01-01T00:00:00+13:00") / 1000; out.year = [0, 0, 0, 0, 0, 0]; out.bad = []; let n = 0;
for (let k = 0; k < 365; k++) {
  const a = first + k * 86400, b = a + 86400, d = B.of(S, T, a, b, lat, lon, port); out.year[d.rate]++; n += d.times.length;
  if (!(d.dawn > a && d.dusk < b && d.dusk - d.dawn > 9 * H)) out.bad.push([k, d.dawn, d.dusk]);
  d.times.forEach((t, i) => { if (t.top < a || t.top >= b || t.to - t.from < 2400 || t.to - t.from > 5 * H || !t.marks.length || i && t.from < d.times[i - 1].to || t.top < t.from || t.top > t.to) out.bad.push([k, t]); });
}
out.each = n / 365;
console.log(JSON.stringify(out));
"""


class TestBites(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_days(self):
        r = subprocess.run(["node", "-e", DAYS, WEB], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.stderr, "")
        j = json.loads(r.stdout)
        self.assertEqual(j["nothing"], {"rate": 1, "n": 145, "times": []})
        # First light, the moon overhead and low tide at once is the best there is; a high tide alone at noon is no time by itself
        d = j["dawn"]
        self.assertEqual((d["rate"], len(d["times"])), (5, 1))
        a, b, grade, night, why = d["times"][0]
        self.assertTrue(4.5 <= a <= 5.5 and 7 <= b <= 8, d)
        self.assertEqual((grade, night, why), (2, False, "dawn,low,over"))
        # The moon's times by themselves are fair ones; what is in the night is said to be, and doesn't make the day
        d = j["night"]
        self.assertEqual([t[2:] for t in d["times"]], [[0, True, "over"], [0, False, "under"]])
        self.assertLessEqual(d["rate"], 2)
        one, two = j["late"]
        self.assertEqual((one["times"], len(two["times"])), ([], 1))
        self.assertTrue(two["times"][0][0] < 0 < two["times"][0][1])
        # Over a year: most days are middling, and few are the best or the worst
        self.assertEqual(j["bad"], [])
        self.assertEqual(sum(j["year"]), 365)
        self.assertTrue(all(n >= 12 for n in j["year"][1:]), j["year"])
        self.assertLess(j["year"][5], 60)
        self.assertGreater(j["year"][3], j["year"][1])
        self.assertTrue(2.5 < j["each"] < 4.5, j["each"])


class TestBook(unittest.TestCase):
    def test_it_fits_together(self):
        with open(os.path.join(WEB, "fish.json"), encoding="utf-8") as f:
            b = json.load(f)
        fish = {x["id"]: x for x in b["fish"]}
        self.assertEqual((len(fish), len(b["areas"]), len(b["nights"])), (19, 8, 30))
        for x in fish.values():
            self.assertRegex(x["months"], r"^[0-3]{12}$", x["name"])
            self.assertIn(x["kind"], ("game", "reef", "deep"))
            self.assertGreaterEqual(max(x["months"]), "2", x["name"])
            for k in ("where", "how"):
                self.assertTrue(x[k].endswith(".") and len(x[k]) < 90, (x["name"], x[k]))
        for a in b["areas"]:
            self.assertTrue(set(a["fish"]) <= set(fish) and set(a["fish"].values()) <= {1, 2, 3}, a["name"])
            self.assertTrue(-38.2 < a["lat"] < -36.3 and 175.4 < a["lon"] < 178.6, a["name"])
            self.assertTrue(any(fish[k]["kind"] == "game" for k in a["fish"]), a["name"])
        # Where nobody may fish is said for each stretch that has such a place
        shut = {a["id"]: " ".join(a["shut"]) for a in b["areas"]}
        for k, name in (("whitianga", "Cathedral Cove"), ("aldermen", "High Protection Areas"), ("whangamata", "High Protection Area"), ("mayor", "Marine Reserve"), ("tauranga", "Astrolabe"), ("whakatane", "Volkner Rocks")):
            self.assertIn(name, shut[k])
        self.assertEqual(sum(n for _, n, _ in b["club"]["catch"]), 943)
        self.assertEqual([n[0] for n in b["nights"]][::15] + [b["nights"][-1][0]], ["Whiro", "Rākau-nui", "Mutuwhenua"])


if __name__ == "__main__":
    unittest.main()
