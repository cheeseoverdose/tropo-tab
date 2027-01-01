#!/usr/bin/env python3
# test_sound.py - the tablet's own sounds: what is under the finger (web/sound.js), what comes of it and what comes by itself (web/tab-sound.js), the storm's
# warning that goes on until it is closed, More > Sounds, and the files themselves (res/raw/s_*.wav). That none of them ever goes into a radio's cable is
# tried by itself: tests/sfx, the app's own Sfx.java and Sound.java on a pretended Android.
#
# The page's part needs playwright, as test_page.py.

import array
import glob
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

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path[:0] = [HERE]
import test_page  # noqa: E402
from test_page import Pages  # noqa: E402

MAIN = os.path.join(TOP, "app", "src", "main")
WEB = os.path.join(MAIN, "python", "tropotab", "web")
RAW = os.path.join(MAIN, "res", "raw")
# The app round the page, which keeps what it is asked to play: [name, kind, so many times as high, as loud as it goes]
APP = test_page.APP + " window.heard = []; window.volume = null; Object.assign(window.TropoTab, { sound(...a) { heard.push(a); }, sounds(...a) { volume = a; }, " \
                      "sounded: () => '{}', dim() {}, record() {}, recordEnd() {}, recording: () => '{}', screenshot() {} });"
TOUCH, NEWS, WARNING, ASKED = 0, 1, 2, 3
SAYS = {"done": ["Saved", "Moved", "Clock set", "Saved to the radio", "Renamed: join \u201cX\u201d now"],
        "error": ["The code is six digits", "It didn't install", "Upload failed", "No position yet", "This tablet has no such camera", "The recording didn't go", "Type the new name first",
                  "The radio holds 8 at most. Remove one first", "That point has been deleted", "Can't reach the radio", "The map isn't here"],
        "info": ["Checking nzart.org.nz\u2026", "Stopping", "Reading the mailbox now", "Updated, in part: see the note"], "ready": ["Installed", "Sea floor map loaded", "Updated"],
        "sent": ["Sending", "On its way over the 70 cm link", "Sending: the radio keys itself (VOX)"], "delete": ["Deleted", "Removed", "It's gone"], "picture": ["Picture received: Robot 36"], None: ["Something new: see Messages"]}


def names():
    """The sounds that the app knows of"""
    with open(os.path.join(MAIN, "java", "tropo", "tab", "Sfx.java"), encoding="utf-8") as f:
        return re.findall(r'"(\w+)"', re.search(r"NAMES = \{(.*?)\}", f.read(), re.S).group(1))


def wav(name):
    """(how many samples a second, the samples from -1 to 1). Only what Sfx.java reads: 44 bytes, then 16-bit samples of one channel"""
    with open(os.path.join(RAW, "s_%s.wav" % name), "rb") as f:
        b = f.read()
    assert b[:4] == b"RIFF" and b[8:16] == b"WAVEfmt " and b[36:40] == b"data", name
    size, kind, chans, rate, _, _, bits = (int.from_bytes(b[i:i + n], "little") for i, n in ((16, 4), (20, 2), (22, 2), (24, 4), (28, 4), (32, 2), (34, 2)))
    assert (size, kind, chans, bits) == (16, 1, 1, 16) and int.from_bytes(b[40:44], "little") == len(b) - 44, name
    a = array.array("h", b[44:])
    return rate, [v / 32768 for v in a]


def loud(rate, x):
    """How loud a sound is at its loudest, an eighth of a second at a time, in dB under full scale: with the low and the very high counted less, about as an ear does"""
    lo, k, g, top, p, h = 0.0, math.exp(-2 * math.pi * 500 / rate), math.exp(-1 / (0.125 * rate)), 0.0, 0.0, 0.0
    for v in x + [0.0] * (rate // 5):
        lo = lo * k + v * (1 - k)
        h = v - lo
        p = p * g + h * h * (1 - g)
        top = max(top, p)
    return 10 * math.log10(top + 1e-12)


class Files(unittest.TestCase):
    def test_every_sound_is_there(self):
        """What the app can play, what there is a file of, and what can be listened to in More > Sounds are the same"""
        n = names()
        self.assertEqual(len(n), len(set(n)))
        self.assertEqual(sorted(n), sorted(os.path.basename(p)[2:-4] for p in glob.glob(os.path.join(RAW, "*"))))
        with open(os.path.join(WEB, "tab-sound.js"), encoding="utf-8") as f:
            page = f.read()
        self.assertEqual(sorted(re.findall(r'\["(\w+)", "[A-Z]', re.search(r"const LIST = \[(.*?)\n  const ", page, re.S).group(1))), sorted(n))

    def test_how_loud_they_are(self):
        """Each short enough, none over the top or cut off, and a tap softer than a message, that softer than a warning"""
        v = {n: wav(n) for n in names()}
        for n, (rate, x) in v.items():
            self.assertIn(rate, (24000, 48000), n)
            self.assertLess(max(map(abs, x)), 0.95, n)
            self.assertGreater(max(map(abs, x)), 0.1, n)
            self.assertLess(abs(x[-1]), 0.02, n)
            self.assertLess(max(map(abs, x[:4])), 0.2, n)
        at = {n: loud(*q) for n, q in v.items()}
        long = {n: len(x) / r for n, (r, x) in v.items()}
        taps = ("tap", "press", "nav", "back", "tab", "on", "off", "tick", "open", "close", "deny")
        self.assertTrue(all(long[n] < 0.32 for n in taps) and all(s < (7 if n == "storm" else 3) for n, s in long.items()), long)
        self.assertEqual(min(taps, key=at.get), "tick")
        news = ("message", "chat", "mail", "memo", "ready", "done", "error")
        self.assertLess(max(at[n] for n in taps), min(at[n] for n in news) - 1, at)
        self.assertLess(max(at[n] for n in news), at["warn"] - 2, at)
        self.assertTrue(max(at[n] for n in news) + 2 < at["storm"] <= at["warn"], at)           # (a buzzer a long way off, not in one's ear)

    @unittest.skipUnless(shutil.which("javac") or os.environ.get("CI"), "needs a JDK")
    def test_never_into_a_radio(self):
        """Sfx.java and Sound.java themselves, on a pretended Android whose sound outputs say what comes out of them (tests/sfx)"""
        with tempfile.TemporaryDirectory(prefix="tropo-sfx-") as out:
            src = glob.glob(os.path.join(HERE, "sfx", "**", "*.java"), recursive=True) + [os.path.join(MAIN, "java", "tropo", "tab", n + ".java") for n in ("Sfx", "Sound")]
            r = subprocess.run(["javac", "-nowarn", "-encoding", "UTF-8", "-d", out] + src, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-3000:])
            r = subprocess.run(["java", "-ea", "-cp", out, "SfxTry", RAW], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-3000:])


class Page(Pages):
    def open(self, at="/", **more):
        h = self.tablet(**more)
        was, test_page.APP = test_page.APP, APP
        try:
            pg, bad = self.page(h, at)
        finally:
            test_page.APP = was
        self.until(pg, "typeof tropoTab !== 'undefined' && !!S && !!window.tropoSounds && !!volume")
        self.took(pg)
        return h, pg, bad

    def took(self, pg, wait=0.0):
        """What has been heard since the last time: [(name, kind)]"""
        time.sleep(wait)
        return [tuple(x[:2]) for x in pg.evaluate("heard.splice(0)")]

    def comes(self, pg, name, s=6):
        """... until this one is: what was heard till then"""
        end, got = time.monotonic() + s, []
        while time.monotonic() < end:
            got += self.took(pg)
            if name in [n for n, _ in got]:
                return got
            time.sleep(0.05)
        self.fail("never heard: %s, but %s" % (name, got))

    def test_under_the_finger(self):
        """Each kind of thing has its own sound, once; what a script does has none; and one that can't be used says so"""
        h, pg, bad = self.open()
        tap = lambda sel: (pg.locator(sel).first.scroll_into_view_if_needed(), self.took(pg), pg.locator(sel).first.tap(), self.took(pg, 0.15))[-1]          # noqa: E731
        # the pages on the bar, each a note higher than the one before
        high = []
        for id in ("s-sum", "s-msg", "s-pics", "s-gps", "s-wx", "s-fish", "s-more"):
            pg.locator("nav > button[data-s=%s]" % id).tap()
            v = [x for x in pg.evaluate("heard.splice(0)") if x[1] == TOUCH]
            self.assertEqual([x[0] for x in v], ["nav"], id)
            high.append(v[0][2])
        self.assertEqual(high, sorted(high))
        self.assertGreater(high[-1], 1.8 * high[0])
        # a row that leads to a page, back, a tab, a fold-out open and shut, a switch on and off, by its box and by its words
        self.assertEqual(tap("#s-more a[data-go=s-sounds]"), [("nav", TOUCH)])
        self.assertEqual(tap("#back"), [("back", TOUCH)])
        pg.evaluate("go('s-wx')")
        self.assertEqual(tap("#wx-seg [data-p=tide]"), [("tab", TOUCH)])
        pg.evaluate("go('s-gps')")
        self.assertEqual((tap("#gp > summary"), tap("#gp > summary")), ([("open", TOUCH)], [("close", TOUCH)]))
        pg.evaluate("go('s-pi')")
        self.took(pg)
        for n in ("on", "off", "on"):
            self.assertEqual(tap("#tab-screen"), [(n, TOUCH)])
        pg.evaluate("go('s-call')")
        self.assertEqual(tap("#callsign"), [("tick", TOUCH)])
        # the tablet's own Back and Home, and Back with nowhere to go
        self.assertEqual((pg.evaluate("tropoTab.back()"), self.took(pg, 0.1)), (True, [("back", TOUCH)]))
        pg.evaluate("void tropoTab.home()")
        self.assertEqual(self.took(pg, 0.1), [("nav", TOUCH)])
        self.assertEqual((pg.evaluate("tropoTab.back()"), self.took(pg, 0.1)), (False, []))
        # a map: closer, farther, where I am, over the whole screen and back
        pg.evaluate("go('s-gps')")
        self.until(pg, "!!document.querySelector('#g-mapbox .tm-btns')")
        self.took(pg, 0.3)
        for b, n in (("in", "tap"), ("out", "tap"), ("me", "locate"), ("full", "open"), ("full", "close")):
            pg.locator("#g-mapbox .tm-btns [data-a=%s]" % b).tap()
            self.assertEqual(self.took(pg, 0.2)[0], (n, TOUCH), b)
        self.took(pg, 1.2)
        # a button that is a label with a file behind it: once, though the browser clicks both
        pg.evaluate("go('s-send')")
        with pg.expect_file_chooser() as c:
            self.assertEqual(tap("#s-send label.btn:has(input[type=file])"), [("tap", TOUCH)])
        self.assertTrue(c.value)
        # the main button is another than the rest; one that is off says no
        self.assertEqual(pg.evaluate("[document.querySelector('.primary'), document.getElementById('cap-b')].map(b => tropoSound.what(b)[0])"), ["press", "tap"])
        pg.evaluate("(() => { go('s-pi'); const b = document.getElementById('tab-look'); b.disabled = true; b.scrollIntoView({ block: 'center' }); })()")
        r = pg.locator("#tab-look").bounding_box()
        self.took(pg)
        pg.touchscreen.tap(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
        self.assertEqual(self.took(pg, 0.15), [("deny", TOUCH)])
        # a slider ticks on its way, higher and higher, and not for every dot of it
        pg.evaluate("(() => { go('s-sounds'); document.getElementById('so-level').value = 0; document.getElementById('so-level').scrollIntoView({ block: 'center' }); })()")
        r = pg.locator("#so-level").bounding_box()
        self.took(pg)
        pg.mouse.move(r["x"] + 9, r["y"] + r["height"] / 2)
        pg.mouse.down()
        for i in range(1, 31):
            pg.mouse.move(r["x"] + 9 + (r["width"] - 18) * i / 30, r["y"] + r["height"] / 2)
            time.sleep(0.03)
        v = [x for x in pg.evaluate("heard.splice(0)") if x[0] == "tick"]
        pg.mouse.up()
        self.assertTrue(6 <= len(v) <= 24, v)
        self.assertEqual([x[2] for x in v], sorted(x[2] for x in v))
        # what a script presses is silent, and so is another device's browser
        self.took(pg, 1.2)
        pg.evaluate("(() => { document.getElementById('tab-screen').click(); document.querySelector('nav button').click(); document.querySelector('#gp > summary').click(); })()")
        self.assertEqual([x for x in self.took(pg, 0.3) if x[1] == TOUCH], [])
        self.assertEqual([b for b in bad if "ERR_" not in b], [])

    def test_the_3d_map_and_the_rest(self):
        """A page of its own, with nothing of the panel's: what is tapped on it sounds the same"""
        h = self.tablet()
        was, test_page.APP = test_page.APP, APP
        try:
            pg, bad = self.page(h, "/3d")
        finally:
            test_page.APP = was
        self.until(pg, "!!window.tropoSound && !!document.getElementById('open')")
        got = pg.evaluate("""[...document.querySelectorAll('button, a[href], input, select, summary')].map(e => [e.id || e.textContent.trim(), (tropoSound.what(e) || [null])[0], e.type])""")
        self.assertGreater(len(got), 15)
        self.assertEqual([g for g in got if g[1] is None and g[2] != "range"], [])
        v = dict((g[0], g[1]) for g in got)
        self.assertEqual([v[k] for k in ("open", "in", "gps", "s-water", "get")], ["open", "tap", "locate", "off", "press"])

    def test_everything_has_a_sound(self):
        """On every page, whatever a finger can press: what has none is a label whose box is pressed with it, a slider, or a map"""
        h, pg, bad = self.open()
        self.assertGreater(len(pg.evaluate("[...document.querySelectorAll('main > section')].map(s => s.id)")), 25)
        none = pg.evaluate("""async () => { const bad = []; let n = 0;
          for (const s of document.querySelectorAll('main > section')) { go(s.id); await new Promise(r => setTimeout(r, 120)); for (const d of s.querySelectorAll('details')) d.open = true;
            for (const e of document.querySelectorAll('main > section.on *, header *, nav *')) { if (!e.getClientRects().length) continue;
              if (!e.matches('button, a[href], summary, select, input, textarea, [role=button], [role=tab], [role=radio]') && typeof e.onclick !== 'function') continue; n++;
              if (!tropoSound.what(e) && !e.matches('input[type=range], canvas, .tm-btns, [data-sound=""]')) bad.push(s.id + ' ' + e.tagName + ' ' + (e.id || e.className) + ' ' + e.textContent.trim().slice(0, 30)); } }
          return [n, [...new Set(bad)]]; }""")
        self.assertGreater(none[0], 400)
        self.assertEqual(none[1], [])

    def test_what_comes_of_it(self):
        """The short lines at the bottom, by what they say; what is posted, marked, taken and deleted; and what doesn't work"""
        h, pg, bad = self.open()
        for want, all in SAYS.items():
            self.assertEqual(pg.evaluate("l => l.map(m => tropoSounds.sort(m))", all), [want] * len(all), all)
        pg.evaluate("toast('Saved')")
        self.assertEqual(self.took(pg, 0.1), [("done", NEWS)])
        # a question opens and closes; a no isn't an error
        pg.evaluate("void ask('Really?', 'Yes')")
        self.assertEqual(self.took(pg, 0.1), [("open", TOUCH)])
        pg.locator("#ask-no").tap()
        self.assertEqual(self.took(pg, 0.2), [("tap", TOUCH), ("close", TOUCH)])
        # a point of interest, and it deleted: each once, though the page says it too
        id = pg.evaluate("api('/api/places', { body: { name: 'Reef', lat: -36.9, lon: 176.1 } }).then(j => { toast('Saved'); return (j.places || [j.place]).find(p => p.name === 'Reef').id; })")
        self.assertIn(("pin", NEWS), self.took(pg, 0.6))
        time.sleep(1)
        pg.evaluate("id => api('/api/places/' + id, { method: 'DELETE' }).then(() => toast('Deleted'))", id)
        self.assertEqual(self.took(pg, 0.6), [("delete", NEWS)])
        # Tropo Chat: posted; and a photo taken
        pg.evaluate("api('/api/chat', { body: { text: 'Hello', who: 'Kim' } })")
        self.comes(pg, "sent")
        pg.evaluate("api('/api/camera/take', { body: {} })")
        self.comes(pg, "shutter", 15)
        # what doesn't work, by what was said of it
        time.sleep(1)
        self.took(pg)
        pg.evaluate("api('/api/camera/9999', { method: 'DELETE' }).catch(e => toast(e.message))")
        self.assertEqual(self.took(pg, 1.0), [("error", NEWS)])
        pg.evaluate("api('/api/tab/set', { body: { camera: 'sideways', nonsense: 1 } }).catch(e => toast(e.message))")
        self.comes(pg, "error")

    def test_what_comes_by_itself(self):
        """A radio, the Kestrel and the GPS that come and go, messages by their kinds, a job that has ended: each once, and not what was so already"""
        h, pg, bad = self.open()
        pg.evaluate("clearTimeout(pollT); polling = true;")             # (nothing of its own comes between)
        time.sleep(0.4)
        gps = "(state, fix) => drawGpsLink({ state, info: fix ? { fix: { lat: -36.9, lon: 176.1 }, flags: ['fix'] } : null })"
        pg.evaluate("window.gps = " + gps)
        self.took(pg)
        pg.evaluate("gps('no cable'); gps('no cable')")
        self.assertEqual(self.took(pg, 0.1), [])
        pg.evaluate("gps('connected'); gps('connected')")
        self.assertEqual(self.took(pg, 0.2), [("connect", NEWS)])
        time.sleep(0.6)
        pg.evaluate("gps('up to date', true)")
        self.assertEqual(self.took(pg, 0.2), [("fix", NEWS)])
        pg.evaluate("gps('no answer')")
        self.assertEqual(self.took(pg, 1.0), [])                       # (gone for a moment is not gone)
        time.sleep(3.4)
        pg.evaluate("gps('no answer')")
        self.assertEqual(self.took(pg, 0.2), [("disconnect", NEWS)])
        # what is unread: one more of a kind, and not what was unread as the page opened
        u = "n => drawPkBadge(Object.assign({ aprs: 0, email: 0, memos: 0, mailbox: 0, chat: 0, dmr: 0, tlink: 0 }, n))"
        pg.evaluate("window.unread = " + u)
        pg.evaluate("unread({}); unread({ aprs: 2 })")
        self.assertEqual(self.comes(pg, "message"), [("message", NEWS)])
        for k, n in (("chat", "chat"), ("email", "mail"), ("memos", "memo")):
            pg.evaluate("k => unread({ aprs: 2, [k]: 1 })", k)
            self.assertEqual(self.comes(pg, n), [(n, NEWS)])
            pg.evaluate("unread({ aprs: 2 })")
        self.assertEqual(self.took(pg, 0.8), [])
        # a job for the radio, and a picture that has gone out
        pg.evaluate("(() => { const now = Date.now() / 1000, j = { id: 7, title: 'A job', running: true, step: '' }; drawRadioJob({ job: j }); drawRadioJob({ job: Object.assign({}, j, { running: false, finished: now, result: {} }) }); })()")
        self.assertEqual(self.comes(pg, "ready"), [("ready", NEWS)])
        time.sleep(1)
        pg.evaluate("(() => { const t = Date.now() / 1000; drawTx({ state: 'idle' }); drawTx({ state: 'error', finished: t, error: 'No cable' }); })()")
        self.assertEqual(self.comes(pg, "error"), [("error", NEWS)])
        self.assertEqual([b for b in bad if "ERR_" not in b], [])

    def test_silent_while_it_sends(self):
        """While audio is on its way into a radio, or a memo is recorded, nothing at all is asked for; a radio that sends by itself disturbs nobody"""
        h, pg, bad = self.open()
        pg.evaluate("clearTimeout(pollT); polling = true;")
        time.sleep(0.4)
        tap = "nav > button[data-s=s-msg]"
        for state in ("preparing", "countdown", "sending"):
            pg.evaluate("s => { S.sender = { state: s, via: 'card' }; }", state)
            self.took(pg)
            pg.locator(tap).tap()
            pg.evaluate("(() => { toast('Saved'); tropoSounds.say('message'); tropoSound.play('chat', 3); tropoSound.play('storm', 2); })()")
            self.assertEqual(self.took(pg, 0.3), [], state)
        pg.evaluate("S.sender = { state: 'sending', via: 'radio' }")
        pg.locator(tap).tap()
        self.assertEqual(self.took(pg, 0.2), [("nav", TOUCH)])
        pg.evaluate("S.sender = { state: 'idle' }; document.getElementById('tab-rec') && document.getElementById('tab-rec').classList.add('on')")
        if pg.evaluate("!!document.getElementById('tab-rec')"):
            pg.locator(tap).tap()
            self.assertEqual(self.took(pg, 0.2), [])
            pg.evaluate("document.getElementById('tab-rec').classList.remove('on')")
            self.assertEqual(self.comes(pg, "recstop"), [("recstop", NEWS)])

    def test_the_storm(self):
        """The storm's warning sounds as it comes up and each minute until it is closed, and not while a radio sends; then it says that it is over"""
        h, pg, bad = self.open()
        pg.evaluate("(() => { const was = window.setTimeout; window.setTimeout = (f, t, ...a) => was(f, t === 60000 ? 3000 : t, ...a); })()")        # (a minute is three seconds)
        pg.evaluate("tropoWx.tab = () => {}; document.getElementById('storm').hidden = false")            # (the tablet knows of none, and would close it)
        v = self.comes(pg, "storm")
        t = time.monotonic()
        self.assertEqual(v, [("storm", WARNING)])
        self.assertEqual(self.comes(pg, "storm", 8), [("storm", WARNING)])
        self.assertTrue(2.5 < time.monotonic() - t < 5, time.monotonic() - t)
        pg.evaluate("clearTimeout(pollT); polling = true; S.sender = { state: 'sending', via: 'card' }")
        self.assertEqual(self.took(pg, 6.5), [])
        pg.evaluate("S.sender = { state: 'idle' }")
        self.comes(pg, "storm", 8)
        pg.locator("#st-ok").tap()
        self.assertEqual(self.comes(pg, "eased"), [("press", TOUCH), ("eased", NEWS)])
        self.assertEqual(self.took(pg, 6.5), [])

    def test_its_page(self):
        """More > Sounds: each kind off and on again, how loud, both kept and told to the app; and each of them can be listened to, with the taps off too"""
        h, pg, bad = self.open()
        self.assertEqual(pg.evaluate("volume"), [True, True, True, 70])
        pg.evaluate("go('s-sounds')")
        kept = lambda: pg.evaluate("api('/api/tab').then(j => ['snd_touch', 'snd_news', 'snd_warn', 'snd_level'].map(k => j.set[k]))")          # noqa: E731
        pg.locator("#so-touch").tap()
        self.until(pg, "volume[0] === false", 5)
        self.until(pg, "document.getElementById('mo-sounds').textContent === ''", 5)
        pg.locator("#so-news").tap()
        self.until(pg, "volume.join() === 'false,false,true,70'", 5)
        self.assertEqual(pg.evaluate("document.getElementById('mo-sounds').textContent"), "Only warnings")
        time.sleep(0.5)
        self.assertEqual(kept(), [False, False, True, 70])
        r = pg.locator("#so-level").bounding_box()
        pg.touchscreen.tap(r["x"] + r["width"] * 0.3, r["y"] + r["height"] / 2)
        v = self.until(pg, "volume[3] !== 70 && volume[3]", 5)
        self.assertTrue(20 <= v <= 40 and v % 5 == 0, v)
        time.sleep(0.5)
        self.assertEqual(kept(), [False, False, True, v])
        self.took(pg)
        rows = pg.locator("#so-list button")
        self.assertEqual(rows.count(), len(names()))
        for i in (0, 13, rows.count() - 1):
            rows.nth(i).tap()
            self.assertEqual(self.took(pg, 0.15), [(rows.nth(i).get_attribute("data-k"), ASKED)])          # (and no tap of its own)
        # it opens as it was left
        pg.reload()
        self.until(pg, "typeof tropoSounds !== 'undefined' && !!volume")
        self.assertEqual(pg.evaluate("volume"), [False, False, True, v])
        pg.evaluate("go('s-sounds')")
        self.assertEqual(pg.evaluate("['so-touch', 'so-news', 'so-warn'].map(i => document.getElementById(i).checked)"), [False, False, True])
        self.assertTrue(pg.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        if os.environ.get("KEEP"):
            pg.evaluate("scrollTo(0, 0)")
            pg.screenshot(path=os.path.join(os.environ["KEEP"], "sounds.png"), full_page=True)
        self.assertEqual([b for b in bad if "ERR_" not in b], [])
        # another device's browser has no such page, and asks nobody for a sound
        pg, bad = self.page(h, "/", app=False)
        self.until(pg, "typeof tropoSound !== 'undefined' && typeof tropoTab !== 'undefined'")
        self.assertEqual(pg.evaluate("[!!document.getElementById('s-sounds'), tropoSound.on, tropoSound.play('tap')]"), [False, False, False])


if __name__ == "__main__":
    unittest.main()
