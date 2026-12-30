#!/usr/bin/env python3
# test_look.py - how the tablet's pages look, measured: every page, upright and on its side, with all radios' pages shown and a pretend
# forecast in Weather. What is written stands out from what is behind it (WCAG 2: 4.5 to 1, large words 3; and most of it 7);
# nothing is written small; what a finger presses is its size; a page never goes wider than the screen; and the colours that say good, watch and
# bad are told apart by colour-blind eyes too. The colours themselves are at the top of web/tab.css.
#
# Needs playwright, as test_page.py does. WORST=1 prints what is nearest to the limits.

import collections
import os
import re
import time
import unittest
from unittest import mock

import pretend_weather
import test_page

LEAST, LARGE, WELL = 4.5, 3, 7                      # (to 1)
FINGER, SMALLEST = 44, 12.5                         # px of the page: some 7 mm on the tablet, and 2 mm
SIDES = {"upright": (601, 893), "sideways": (962, 532)}
MEASURE = r"""() => {
  const lum = c => { const f = v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const p = lum(a), q = lum(b); return (Math.max(p, q) + 0.05) / (Math.min(p, q) + 0.05); };
  const rgb = s => { const m = /rgba?\(([^)]+)\)/.exec(s); if (!m) return null; const v = m[1].split(/[ ,\/]+/).map(Number); return [v[0], v[1], v[2], v[3] === undefined ? 1 : v[3]]; };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])), hex = c => "#" + c.map(v => Math.round(v).toString(16).padStart(2, "0")).join("");
  // What is behind a thing: every see-through ground up to the first that isn't; and whether a picture is among them, which isn't measured
  const ground = e => { const l = []; let pic = false; for (let x = e; x; x = x.parentElement) { const s = getComputedStyle(x), c = rgb(s.backgroundColor); if (s.backgroundImage !== "none" && x.tagName !== "SELECT") pic = true; if (c && c[3] > 0) { l.push(c); if (c[3] === 1) break; } } let g = [11, 16, 20]; for (const c of l.reverse()) g = over(c, g); return [g, pic]; };
  const fade = e => { let o = 1; for (let x = e; x; x = x.parentElement) o *= Number(getComputedStyle(x).opacity); return o; };
  const seen = e => { const r = e.getBoundingClientRect(); return e.offsetParent !== null && r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== "hidden"; }, text = [], taps = [];
  for (const root of document.querySelectorAll("main > section.on, nav, header, #storm:not([hidden])")) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) {
      const t = n.data.trim(), e = n.parentElement; if (!t || !seen(e)) continue; const s = getComputedStyle(e), c = rgb(e.namespaceURI.endsWith("svg") ? s.fill : s.color), [g, pic] = ground(e); if (!c || pic) continue;
      const f = over([c[0], c[1], c[2], c[3] * fade(e)], g), px = parseFloat(s.fontSize); text.push({ t: t.slice(0, 40), px, large: px >= 24 || px >= 18.66 && Number(s.fontWeight) >= 700, fg: hex(f), bg: hex(g), r: ratio(f, g) });
    }
    for (const e of root.querySelectorAll("button, a[href], input, select, summary, textarea, label.btn")) {
      if (!seen(e) || e.tagName === "A" && getComputedStyle(e).display === "inline") continue;                    // (a link in a sentence is as high as its line)
      const b = e.matches("[type=checkbox], [type=radio]") && e.closest("label, .check") || e, r = b.getBoundingClientRect(); taps.push({ id: e.id || e.dataset.p || e.className || (e.innerText || e.type || "").trim().slice(0, 30), w: r.width, h: r.height });
    }
  }
  return { text, taps, wide: document.documentElement.scrollWidth - innerWidth };
}"""


def light(h):
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))]


# How the two common kinds of colour blindness see a colour (Machado, Oliveira and Fernandes, 2009, all of it), and how far two then are apart (Euclid's, in OKLab, x 100)
EYES = {"all": ((1, 0, 0), (0, 1, 0), (0, 0, 1)), "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
        "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881))}


def lab(c):
    r, g, b = c
    v = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    x, y, z = (max(0, q) ** (1 / 3) for q in v)
    return 0.2104542553 * x + 0.793617785 * y - 0.0040720468 * z, 1.9779984951 * x - 2.428592205 * y + 0.4505937099 * z, 0.0259040371 * x + 0.7827717662 * y - 0.808675766 * z


def apart(a, b, eye):
    p, q = (lab([min(1, max(0, sum(m * v for m, v in zip(row, light(h))))) for row in EYES[eye]]) for h in (a, b))
    return 100 * sum((x - y) ** 2 for x, y in zip(p, q)) ** 0.5


def inks():
    with open(os.path.join(test_page.TOP, "app", "src", "main", "python", "tropotab", "web", "tab.css"), encoding="utf-8") as f:
        css = f.read()
    return css, dict(re.findall(r"--([\w-]+):(#[0-9a-f]{6});", css.split("}", 1)[0]))


class TestLook(test_page.Pages):
    def test_good_watch_and_bad(self):
        """Told apart by every eye, each on a card and on a tile; and what a colour is called is in one place only"""
        css, ink = inks()
        for eye, least in (("all", 15), ("protan", 8), ("deutan", 8)):
            for a, b in (("accent", "warn"), ("accent", "bad"), ("warn", "bad")):
                self.assertGreater(apart(ink[a], ink[b], eye), least, (eye, a, b))
        lum = lambda h: sum(w * v for w, v in zip((0.2126, 0.7152, 0.0722), light(h)))                                    # noqa: E731
        for name in ("fg", "dim2", "dim", "accent", "warn", "bad", "blue"):
            for ground in ("bg", "bar", "card", "well", "tile"):
                self.assertGreater((lum(ink[name]) + 0.05) / (lum(ink[ground]) + 0.05), LEAST, (name, ground))
        self.assertNotRegex(css, r"font-size:(?:[0-9]|1[01]|12)(?:\.\d+)?px(?<!12\.5px)")

    def test_every_page(self):
        sky = pretend_weather.Sky()
        self.addCleanup(sky.__exit__)
        with mock.patch.dict(os.environ, sky.env):
            h = self.tablet(own=True, os=True, online=True, free=False, gps={"has": True, "seen": 9, "used": 8, "fix": {"lat": -36.80, "lon": 175.80}})
        h.ask("/api/chat", {"text": "Kia ora", "who": "Kim"})
        for side, size in SIDES.items():
            pg, bad = self.page(h, "/", lambda c: c.add_init_script(test_page.FILM_STUB), size=size)
            self.until(pg, "typeof tropoFront !== 'undefined' && !!S && !!gfix && !!tropoFront.state().D.air", 40)
            got = {"none": pg.evaluate(MEASURE)}
            pg.evaluate("tropoUnit.pick('all')")
            # (a storm that GPS may feel, with all that is said of it)
            pg.evaluate("""n => { const is = solar => tropoWx.tab({ app: true, set: { solar }, net: { online: true }, sun: { level: 4, from: n + 90000, to: n + 130000, now: false } });
                is(false); document.querySelector("#wx-warn button").click(); is(true); }""", int(time.time()))
            got["storm"] = pg.evaluate(MEASURE)
            pg.evaluate("document.getElementById('st-ok').click()")
            h.ask("/api/tab/set", {"solar": True})
            h.ask("/api/tab/weather/ducting", {"on": True})
            self.until(pg, "tropoWx.shown().sun && tropoWx.shown().duct", 15)
            ids = [i for i in pg.evaluate("[...document.querySelectorAll('main > section[id]')].map(s => s.id)") if i != "s-wx"]
            shown = [("go", i, 0.5) for i in ids] + [("wx", p, 2.5) for p in ("today", "next", "wind", "rad", "sat", "kes", "tide", "sea", "sun", "duct")]
            for how, name, wait in shown:
                pg.evaluate("([how, name]) => { if (how === 'wx') { tropoWx.pick(name); name = 's-wx'; } go(name); }", [how, name])
                time.sleep(wait)
                pg.evaluate("document.querySelectorAll('main > section.on details').forEach(d => { d.open = true; })")
                time.sleep(0.4)
                got[name] = pg.evaluate(MEASURE)
            texts = [dict(t, page=p) for p, v in got.items() for t in v["text"]]
            taps = [dict(t, page=p) for p, v in got.items() for t in v["taps"]]
            self.assertGreater(len(texts), 2500)
            self.assertGreater(len(taps), 500)
            faint = [t for t in texts if t["r"] < (LARGE if t["large"] else LEAST) - 0.005]
            small = [t for t in taps if min(t["w"], t["h"]) < FINGER - 0.5 and "tm-credit" not in t["id"]]                # (a map's makers: a line under it, with more room round it than is seen)
            well = sum(t["r"] >= WELL for t in texts) / len(texts)
            print("%s: %d words and numbers, %d %% of them 7 : 1 or more, the least %.1f; %d to press, the smallest %d px" % (side, len(texts), 100 * well, min(t["r"] for t in texts), len(taps), min(min(t["w"], t["h"]) for t in taps)), flush=True)
            if os.environ.get("WORST"):
                for k, n in collections.Counter((t["fg"], t["bg"], round(t["r"], 1)) for t in texts if t["r"] < WELL).most_common(16):
                    print("  ", k, n, next(t["page"] + ": " + t["t"] for t in texts if (t["fg"], t["bg"]) == k[:2]))
            with self.subTest(side=side):
                self.assertEqual({(t["page"], t["t"], t["fg"], t["bg"], round(t["r"], 2)) for t in faint}, set(), "too faint")
                self.assertEqual({(t["page"], t["id"], round(t["w"]), round(t["h"])) for t in small}, set(), "too small for a finger")
                self.assertEqual({(t["page"], t["t"], t["px"]) for t in texts if t["px"] < SMALLEST}, set(), "written too small")
                self.assertEqual({p: v["wide"] for p, v in got.items() if v["wide"] > 0}, {}, "wider than the screen")
                self.assertGreater(well, 0.85)
                self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
