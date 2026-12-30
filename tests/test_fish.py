#!/usr/bin/env python3
# test_fish.py - the fishing almanac's sums (web/bites.js) and its book (web/fish.json): a day's times by the light, the moon and the tide, and how
# good days are over a year; the nights of the moon; what one may keep of each fish, as the law has it, and how heavy it is. How it looks and works in
# a browser is in test_page.py.

import json
import os
import re
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "app", "src", "main", "python", "tropotab", "web")

DAYS = """
const W = process.argv[1], B = require(W + "/bites.js"), S = require(W + "/sunmoon.js"), T = require(W + "/tides.js"), H = 3600; T.set(JSON.parse(require("fs").readFileSync(W + "/tides.json")));
const out = {}, flat = d => ({ rate: d.rate, n: d.line.length, times: d.times.map(t => [(t.from - d.from) / H, (t.to - d.from) / H, t.grade, t.night, t.marks.map(m => m.k).sort().join()]) });
out.nothing = flat(B.day(0, 24 * H, [], [5 * H, 21 * H]));
out.dawn = flat(B.day(0, 24 * H, [{ k: "dawn", t: 5.5 * H, to: 6 * H }, { k: "over", t: 6 * H }, { k: "low", t: 6.5 * H }, { k: "high", t: 12.7 * H }], [4.5 * H, 21 * H], 0));
out.moon = [0, 45, 90, 135, 180, 225, 270, 315].map(gone => B.day(0, 24 * H, [{ k: "dawn", t: 5.5 * H, to: 6 * H }, { k: "over", t: 6 * H }], [4.5 * H, 21 * H], gone).rate);
out.night = flat(B.day(0, 24 * H, [{ k: "over", t: 2 * H }, { k: "under", t: 14.4 * H }], [4.5 * H, 21 * H]));
// Over midnight: whole, and one day's alone
const late = [{ k: "over", t: 23.9 * H }, { k: "high", t: 24 * H }];
out.late = [flat(B.day(0, 24 * H, late)), flat(B.day(24 * H, 48 * H, late))];
// A year at Whitianga
const lat = -36.8333, lon = 175.7, port = T.find("Whitianga"), first = Date.parse("2027-01-01T00:00:00+13:00") / 1000; near = [[0, 0], [0, 0], [0, 0]]; out.year = [0, 0, 0, 0, 0, 0]; out.bad = []; let n = 0;
for (let k = 0; k < 365; k++) {
  const a = first + k * 86400, b = a + 86400, d = B.of(S, T, a, b, lat, lon, port); out.year[d.rate]++; n += d.times.length;
  if (!(d.dawn > a && d.dusk < b && d.dusk - d.dawn > 9 * H)) out.bad.push([k, d.dawn, d.dusk]);
  const g = S.gone(a + 43200), far = Math.min(g, 360 - g), w = far < 48 ? 0 : far > 132 ? 2 : 1; near[w][0]++; near[w][1] += d.rate;
  d.times.forEach((t, i) => { if (t.top < a || t.top >= b || t.to - t.from < 2400 || t.to - t.from > 5 * H || !t.marks.length || i && t.from < d.times[i - 1].to || t.top < t.from || t.top > t.to) out.bad.push([k, t]); });
}
out.each = n / 365; out.near = near.map(([k, v]) => v / k);
console.log(JSON.stringify(out));
"""

# Which night of the moon each day of six years is, by the new and the full moons in New Zealand's days
NIGHTS = """
const W = process.argv[1], B = require(W + "/bites.js"), S = require(W + "/sunmoon.js"), at = k => Date.parse(k) / 1000, day = t => Date.parse(new Date(t * 1000).toLocaleDateString("en-CA", { timeZone: "Pacific/Auckland" })) / 864e5;
const moons = S.phases(at("2025-11-01"), at("2032-03-01")).filter(p => p.k === 0 || p.k === 2).map(p => ({ full: p.k === 2, day: day(p.t) })), out = [];
for (let d = at("2026-01-01") / 86400; d < at("2032-01-01") / 86400; d++) { const m = moons.find(q => q.day === d); out.push([B.night(d, moons), m ? (m.full ? "full" : "new") : ""]); }
console.log(JSON.stringify({ out, first: moons.slice(0, 1).map(m => B.night(m.day - 1, moons)), last: B.night(moons[moons.length - 1].day, moons) }));
"""

# What one person may keep between North Cape and Cape Runaway since 1 November 2026: the least length (cm) and how many a day, 0 where there is no such limit.
# From the Fisheries (Recreational Management Controls) Notice (No. 2) 2026: clauses 4.1, 8, 10 and 11, and what it has for southern bluefin
LAW = {"Blue cod": (30, 0), "Blue moki": (40, 0), "Bluenose": (0, 5), "Butterfish": (35, 0), "Flatfish": (25, 0), "Grey mullet": (0, 20), "Gurnard": (25, 0), "H\u0101puku and bass": (0, 2), "Kingfish": (75, 3), "Red cod": (25, 0),
       "Red moki": (40, 0), "Sand flounder": (23, 0), "Snapper": (30, 7), "Southern bluefin tuna": (0, 1), "Tarakihi": (25, 10), "Trevally": (25, 0), "Trumpeter": (35, 0)}


class TestBites(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_days(self):
        r = subprocess.run(["node", "-e", DAYS, WEB], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.stderr, "")
        j = json.loads(r.stdout)
        self.assertEqual(j["nothing"], {"rate": 1, "n": 145, "times": []})
        # First light, the moon overhead and low tide at once is the best there is, at the new moon; a high tide alone at noon is no time by itself
        d = j["dawn"]
        self.assertEqual((d["rate"], len(d["times"])), (5, 1))
        a, b, grade, night, why = d["times"][0]
        self.assertTrue(4.5 <= a <= 5.5 and 7 <= b <= 8, d)
        self.assertEqual((grade, night, why), (2, False, "dawn,low,over"))
        # The moon's times by themselves are fair ones; what is in the night is said to be, and doesn't make the day
        d = j["night"]
        self.assertEqual([t[2:] for t in d["times"]], [[0, True, "over"], [0, False, "under"]])
        self.assertLessEqual(d["rate"], 3)
        # The same day by where the moon is: best when it is new, slowest when it is full, alike before and after
        m = j["moon"]
        self.assertEqual((m[1:4], m[0] > m[2] > m[4]), (m[:4:-1], True), m)
        one, two = j["late"]
        self.assertEqual((one["times"], len(two["times"])), ([], 1))
        self.assertTrue(two["times"][0][0] < 0 < two["times"][0][1])
        # Over a year: most days are middling, and few are the best or the worst
        self.assertEqual(j["bad"], [])
        self.assertEqual(sum(j["year"]), 365)
        self.assertTrue(all(n >= 12 for n in j["year"][1:]), j["year"])
        self.assertLess(j["year"][5], 60)
        self.assertGreater(j["year"][3], j["year"][1])
        # (within four days of the new moon, of the full moon, and between)
        self.assertTrue(j["near"][0] > 3.8 and 2.6 < j["near"][1] < 3.6 and j["near"][2] < 2.1, j["near"])
        self.assertTrue(2.5 < j["each"] < 4.5, j["each"])

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_nights(self):
        """The new moon's day is the first night and the full moon's the sixteenth, always and they alone; between them they come in their order, one left out or twice at most now and then"""
        r = subprocess.run(["node", "-e", NIGHTS, WEB], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.stderr, "")
        j = json.loads(r.stdout)
        self.assertEqual((len(j["out"]), j["first"], j["last"]), (2191, [None], None))
        for i, (n, moon) in enumerate(j["out"]):
            self.assertEqual({0: "new", 15: "full"}.get(n, ""), moon, i)
            self.assertIn((n - j["out"][i - 1][0]) % 30 if i else 1, (0, 1, 2), i)
        self.assertGreater(sum((b[0] - a[0]) % 30 == 1 for a, b in zip(j["out"], j["out"][1:])), 2050)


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
        # What it is called is its most common name, never its scientific one, nor one that few would know
        self.assertEqual([x["name"] for x in b["fish"]], ["Snapper", "Kingfish", "Kahawai", "Trevally", "Tarakihi", "Gurnard", "John Dory", "Hāpuku and bass", "Bluenose", "Striped marlin", "Blue marlin", "Spearfish", "Swordfish",
                                                          "Yellowfin tuna", "Bigeye tuna", "Southern bluefin tuna", "Albacore tuna", "Skipjack tuna", "Mahimahi"])
        self.assertEqual({x["name"]: x["also"] for x in b["fish"] if x.get("also")}, {"Swordfish": "broadbill", "Hāpuku and bass": "groper"})
        science = "chrysophrys pagrus seriola arripis pseudocaranx nemadactylus chelidonichthys zeus polyprion hyperoglyphe kajikia makaira tetrapturus xiphias thunnus katsuwonus coryphaena".split()
        said = json.dumps([{k: v for k, v in x.items() if k != "photo"} for x in b["fish"]] + [b["areas"], b["limits"], b["clubs"], b["nights"]]).lower()
        self.assertEqual([s for s in science if s in said], [])
        for a in b["areas"]:
            self.assertTrue(set(a["fish"]) <= set(fish) and set(a["fish"].values()) <= {1, 2, 3}, a["name"])
            self.assertTrue(-38.2 < a["lat"] < -36.3 and 175.4 < a["lon"] < 178.6, a["name"])
            self.assertTrue(any(fish[k]["kind"] == "game" for k in a["fish"]), a["name"])
        # Where nobody may fish is said for each stretch that has such a place
        shut = {a["id"]: " ".join(s if isinstance(s, str) else s[0] for s in a["shut"]) for a in b["areas"]}
        for k, name in (("whitianga", "Cathedral Cove"), ("aldermen", "High Protection Areas"), ("whangamata", "High Protection Area"), ("mayor", "Marine Reserve"), ("tauranga", "Astrolabe"), ("whakatane", "Volkner Rocks")):
            self.assertIn(name, shut[k])
        self.assertIn("Cape Colville", shut["mercury"])
        self.assertTrue(all(len(s) == 3 and s[2].startswith("https://www.mpi.govt.nz/") for a in b["areas"] for s in a["shut"] if not isinstance(s, str)))
        # (one that has months of its own for a fish has the fish)
        for a in b["areas"]:
            self.assertTrue(set(a.get("months", {})) <= set(a["fish"]) and all(re.fullmatch("[0-3]{12}", m) for m in a.get("months", {}).values()), a["name"])
        # The Bay's boats bring home these five all year, and 40 in 100 of its snapper between May and September: never out of season
        self.assertEqual([k for k in ("snapper", "kahawai", "trevally", "tarakihi", "gurnard") if min(fish[k]["months"]) < "2"], [])
        self.assertEqual([n[0] for n in b["nights"]][::15] + [b["nights"][-1][0]], ["Whiro", "Rākau-nui", "Mutuwhenua"])

    def test_what_was_caught(self):
        """The clubs' catches season by season, where Tauranga's club had its fish from, and what people brought home at the ramps: whole, and saying what the words about each stretch say"""
        with open(os.path.join(WEB, "fish.json"), encoding="utf-8") as f:
            b = json.load(f)
        fish, areas, clubs = {x["id"] for x in b["fish"]}, {a["id"]: a for a in b["areas"]}, {c["at"]: c for c in b["clubs"]["list"]}
        self.assertEqual(sorted([a for c in clubs.values() for a in c["areas"]] + ["mayor", "tauranga"]), sorted(areas))
        sums = {}
        for at, c in clubs.items():
            self.assertTrue(set(c["catch"]) <= fish | {"black"}, at)
            self.assertEqual({tuple(v is None for v in l) for l in c["catch"].values()}, {tuple(v is None for v in c["catch"]["striped"])}, at)  # (a season that isn't there isn't for any of its fish)
            self.assertTrue(all(len(l) == len(b["clubs"]["seasons"]) == 5 and max(v or 0 for v in l) > 0 for l in c["catch"].values()), at)
            sums[at] = {k: sum(v or 0 for v in l) for k, l in c["catch"].items()}
        # (as added up from the yearbooks)
        self.assertEqual((sums["Whitianga"]["striped"], sums["Tauranga"]["striped"], sums["Waihau Bay"]["bluefin"], sums["Whakatāne"]["yellowfin"], sums["Tairua"]["snapper"], sums["Whangamatā"]["kingfish"]), (531, 473, 565, 279, 1003, 45))
        self.assertEqual({at: sum(v is None for v in c["catch"]["striped"]) for at, c in clubs.items()}, {"Whitianga": 0, "Tairua": 1, "Whangamatā": 1, "Tauranga": 0, "Whakatāne": 1, "Waihau Bay": 0})
        # "more marlin, yellowfin tuna and swordfish to its name than any other", "most of the southern bluefin tuna"
        for kinds in (("striped", "blue", "black"), ("yellowfin",), ("broadbill",)):
            self.assertEqual(max(sums, key=lambda at: sum(sums[at].get(k, 0) for k in kinds)), "Whitianga", kinds)
        self.assertEqual(max(sums, key=lambda at: sums[at]["bluefin"]), "Waihau Bay")
        self.assertTrue(set(b["spots"]["from"]) <= set(areas) and all(set(l) <= fish and all(0 < n <= b["spots"]["of"][k] for k, n in l.items()) for l in b["spots"]["from"].values()))
        self.assertEqual([(a, k) for a, l in b["spots"]["from"].items() for k in l if k not in areas[a]["fish"]] + [(a, k) for c in clubs.values() for a in c["areas"] for k in c["catch"] if k != "black" and k not in areas[a]["fish"]], [])
        # "more snapper, kahawai, gurnard and tarakihi each than at any other ramp"
        ramps = {at: {k: v / n for k, v in c.items()} for at, _, n, c in b["ramps"]}
        self.assertEqual(({a for _, a, _, _ in b["ramps"]} <= set(areas), [max(ramps, key=lambda at: ramps[at][k]) for k in ("snapper", "kahawai", "gurnard", "tarakihi")]), (True, ["Whakatāne"] * 4))
        self.assertTrue(all(1.0 < r["snapper"] < 2.7 for r in ramps.values()), ramps)

    def test_photographs(self):
        """Each fish has one, a free one, with whose it is, its licence and where it is from; all of one size, and there are no others"""
        with open(os.path.join(WEB, "fish.json"), encoding="utf-8") as f:
            b = json.load(f)
        self.assertEqual(sorted(os.listdir(os.path.join(WEB, "fish"))), sorted(x["id"] + ".webp" for x in b["fish"]))
        for x in b["fish"]:
            who, licence, page = x["photo"]
            self.assertTrue(who.strip() == who != "", x["name"])
            self.assertRegex(licence, r"^(CC BY(-SA)? [234]\.0|CC0|public domain)$", x["name"])
            self.assertRegex(page, r"^https://commons\.wikimedia\.org/wiki/File:[^ ]+\.(jpg|jpeg|JPG|png)$", x["name"])
            with open(os.path.join(WEB, "fish", x["id"] + ".webp"), "rb") as f:
                d = f.read()
            self.assertEqual((d[:4], d[8:16], d[23:26]), (b"RIFF", b"WEBPVP8 ", b"\x9d\x01\x2a"), x["name"])
            self.assertEqual(tuple(int.from_bytes(d[i:i + 2], "little") & 0x3FFF for i in (26, 28)), (720, 360), x["name"])
            self.assertLess(len(d), 90000, x["name"])

    def test_limits(self):
        """What one may keep is what the law says; each limit of a fish in the list finds it"""
        with open(os.path.join(WEB, "fish.json"), encoding="utf-8") as f:
            b = json.load(f)
        have = b["limits"]
        self.assertEqual({x[0]: (x[1], x[2]) for x in have["list"]}, LAW)
        self.assertEqual([x[0] for x in have["list"]], sorted(LAW, key=lambda s: s.replace("\u0101", "a")))
        self.assertEqual((have["all"], have["past"]), (20, {"Snapper": [27, 10], "Blue cod": [33, 0]}))
        fish = {x["id"]: x["name"] for x in b["fish"]}
        for name, _, _, k, *more in have["list"]:
            self.assertTrue(not k or fish[k].startswith(name), (name, k))
            self.assertEqual(bool(k), any(n == name or n.startswith(name + " ") for n in fish.values()), name)
        self.assertEqual([x[4] for x in have["list"] if len(x) > 4], ["No more than 3 from a trip of more than one day."])
        self.assertEqual([a["id"] for a in b["areas"] if a.get("past")], ["eastcape"])

    def test_weights(self):
        """How heavy a fish is by its length: from the least that one may keep on, and in the order of what people do catch: what is usual is among them, and the heaviest is no lighter than the usual"""
        with open(os.path.join(WEB, "fish.json"), encoding="utf-8") as f:
            b = json.load(f)
        least = {x[3]: x[1] for x in b["limits"]["list"] if x[3] and x[1]}
        for x in b["fish"]:
            self.assertEqual("w" in x, "by" in x, x["name"])
            self.assertTrue("kg" in x or "big" in x, x["name"])
            if "w" in x:
                kg = [x["w"][0] * cm ** x["w"][1] / 1000 for cm in x["by"]]
                self.assertTrue(x["by"] == sorted(set(x["by"])) and x["by"][0] >= least.get(x["id"], 0) and 2.6 < x["w"][1] < 3.4, x["name"])
                if x["id"] in least:
                    self.assertEqual(x["by"][0], least[x["id"]], x["name"])
                self.assertTrue(kg[0] < x["kg"] < kg[-1], (x["name"], kg, x["kg"]))
                self.assertTrue(all(g > kg[-1] * 0.9 for g, *_ in x.get("big", [])), (x["name"], kg[-1]))
            for g, year, *_ in x.get("big", []):
                self.assertTrue(g > x.get("kg", 0) and 1920 < year <= 2026, x["name"])
        # (a snapper of 50 cm is some two and a half kilos, a kingfish of a metre twelve)
        w = {x["id"]: x["w"] for x in b["fish"] if "w" in x}
        for k, cm, kg in (("snapper", 50, 2.5), ("kingfish", 100, 12.2), ("albacore", 70, 7.6), ("hapuku", 100, 14.4)):
            self.assertAlmostEqual(w[k][0] * cm ** w[k][1] / 1000, kg, delta=0.06, msg=k)


if __name__ == "__main__":
    unittest.main()
