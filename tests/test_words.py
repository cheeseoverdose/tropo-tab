#!/usr/bin/env python3
# test_words.py - the Pi's pages in the tablet's words (tropotab/page.py): every sentence it changes is still there to be
# changed, none that a person reads still speaks of a Pi they haven't got, and the scripts are still scripts.

import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
PI = os.path.join(TOP, "tropo-pi", "pi")
os.environ.update(TROPOTAB_FAKE="fake_tablet", TROPOTAB_PI=PI)
os.environ.setdefault("TROPOTAB_FILES", tempfile.mkdtemp(prefix="tropo-tab-"))
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python")]
from tropotab import page  # noqa: E402

FILES = ["panel.html", "map.js", "sat.js", "pi_link.js"] + ["sea3d/" + n for n in os.listdir(os.path.join(PI, "sea3d"))]


def pi(name):
    with open(os.path.join(PI, *name.split("/")), encoding="utf-8") as f:
        return f.read()


def PAGE(name="panel.html"):
    """A page as the tablet shows it"""
    text = page.said(name, pi(name))
    return page.patched(text, page.own(page.DIFFS[name]))[0] if name in page.DIFFS else text


def shown(text):
    """The text without its comments: what may reach the screen (a // inside a string stays, with what follows it)"""
    text = re.sub(r"<!--.*?-->|/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(re.sub(r"(^|\s)//\s.*$", "", line) for line in text.split("\n"))


class TestWords(unittest.TestCase):
    def test_every_sentence_is_there(self):
        for name, says in page.SAYS.items():
            text = pi(name)
            for was, now in says:
                self.assertTrue(was in text, "%s no longer says this, page.py has to follow it: %s" % (name, was))
                self.assertNotEqual(was, now)

    def test_the_edits_fit(self):
        """What is written anew on the page (web/panel.diff) has its place on the Pi's: all of it, and none twice"""
        for name, diff in page.DIFFS.items():
            text, left = page.patched(page.said(name, pi(name)), page.own(diff))
            self.assertEqual(left, [], "%s has changed under these edits: tools/page_diff.py says how to put them right" % name)
            self.assertEqual(page.patched(text, page.own(diff))[1] == [], False)

    @staticmethod
    def written():
        """All that may reach the screen: the page with the tablet's scripts, and what the programs say"""
        mine = os.path.join(TOP, "app", "src", "main", "python", "tropotab")
        text = PAGE() + "".join(page.own(n) for n in sorted(os.listdir(os.path.join(mine, "web"))) if re.match(r"tab.*\.js$", n))
        said = [now for _, now in page.SERVER]
        for n in sorted(os.listdir(mine)):
            if n.endswith(".py") and n != "page.py":
                with open(os.path.join(mine, n), encoding="utf-8") as f:
                    said += [x.value for x in ast.walk(ast.parse(f.read())) if isinstance(x, ast.Constant) and isinstance(x.value, str)]
        return text, shown(text) + "\n" + "\n".join(said)

    def test_signposts(self):
        """Where a text sends one to a page under More, there is a page by that name"""
        text, says = self.written()
        there = set(re.findall(r'data-title="([^"$]+)"', text)) | set(re.findall(r'page\("\w+", "([^"]+)"', text)) | {"Radio by Bluetooth", "LilyGO firmware"}
        said = set(re.findall(r"More (?:>|&gt;) ([A-Z][\w-]*(?: [A-Za-z][\w-]*)*)", says))
        self.assertGreaterEqual(len(said), 6)
        for s in said:
            self.assertTrue(any(s == t or s.startswith(t + " ") for t in there), "there is no page %s under More" % s)

    def test_the_buttons_it_names(self):
        """Where a text says to tap something, there is a button that says so"""
        text, says = self.written()
        there = set(re.sub(r"<[^>]+>", "", b).strip() for b in re.findall(r"<button\b[^>]*>(.*?)</button>", text, re.S)) - {""}
        there |= {"Allow", "OK", "Load"}                                # (Android's own two; and a button whose words the script puts there)
        said = set(re.findall(r"\b[Tt]ap ([A-Z][\w' -]*)", says))
        self.assertGreaterEqual(len(said), 6)
        for s in said:
            self.assertTrue(any(s == b or s.startswith(b + " ") for b in there), "there is no button %s" % s)

    def test_nothing_speaks_of_the_pi(self):
        for name in FILES:
            for line in shown(PAGE(name)).split("\n"):
                if re.search(r"\b([Tt]he|[Tt]his) Pi\b", line):
                    self.fail("%s still says: %s" % (name, line.strip()[:200]))
                for word in ("iPhone", "iPad", "Ethernet", "Raspberry"):
                    if word in line and "Tropo Pi" not in line:
                        self.fail("%s still says %s: %s" % (name, word, line.strip()[:200]))

    def test_other_stations_keep_theirs(self):
        self.assertEqual(page.words("Its Pi didn't answer: any Tropo Pi, the other Pi. The Pi is on"), "Its Pi didn't answer: any Tropo Pi, the other Pi. The tablet is on")

    def test_the_scripts_still_parse(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("needs node")
        with tempfile.TemporaryDirectory() as tmp:
            for name in FILES + ["web/tab.js", "web/tab-unit.js", "web/tab-boards.js", "web/tab-air.js", "web/tab-closer.js", "web/tab-head.js", "web/tab-save.js", "web/tab-own.js", "web/tides.js", "web/tab-weather.js", "web/sunmoon.js", "web/tab-rain.js", "web/tab-field.js", "web/tab-wind.js", "web/tab-sea.js", "web/tab-today.js", "web/bites.js", "web/tab-fish.js", "web/tab-front.js", "web/tab-kestrel.js", "web/rain-worker.js", "web/tab-gps.js", "web/map-fast.js", "web/map-worker.js", "web/map-wasm.js", "web/sea3d-light.js", "web/sea3d-reader.js", "web/sea3d-wasm.js"]:
                if name.startswith("web/"):
                    text = page.own(name[4:])
                elif name.endswith(".html"):
                    text = "\n".join(re.findall(r"<script>(.*?)</script>", PAGE(name), re.S))
                else:
                    text = page.said(name, pi(name))
                path = os.path.join(tmp, "x.js")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
                r = subprocess.run([node, "--check", path], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, name + ": " + r.stderr[:400])

    def test_answers(self):
        """The programs' own words are changed, a person's never"""
        self.assertEqual(page.told({"ok": False, "error": "Not enough room on the Pi"}), {"ok": False, "error": "Not enough room on the tablet"})
        mail = {"items": [{"text": "I left the Pi at home", "who": "ZL1ABC"}], "note": "The Pi waits"}
        self.assertEqual(page.told(mail), {"items": [{"text": "I left the Pi at home", "who": "ZL1ABC"}], "note": "The tablet waits"})
        self.assertEqual(page.told({"job": {"log": ["No file on the Pi"], "title": "x"}})["job"]["log"], ["No file on the tablet"])
        self.assertEqual(page.told({"places": [{"note": "the Pi"}], "error": "the Pi"}, names={"error"}),
                         {"places": [{"note": "the Pi"}], "error": "the tablet"})
        self.assertEqual(page.words("a Tropo Pi, its Pi, the other Pi; this Pi's clock"), "a Tropo Pi, its Pi, the other Pi; this tablet's clock")


if __name__ == "__main__":
    unittest.main()
