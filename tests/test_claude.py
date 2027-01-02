#!/usr/bin/env python3
# test_claude.py - Claude let in to work the tablet (tropotab/claude.py, web/tab-claude.js): the door, with a made-up Claude at it. What it can't have, what it is asked
# about and by whose word it goes on, and that nothing that comes through that door can answer for whoever holds the tablet.
#
#   python3 tests/test_claude.py

import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_here  # noqa: E402

PORT = 8081
# Everything the page can ask for, as Flask has it: [[how, where], ...]
ROUTES = """
import json, os, sys
from tropotab import panel, paths
p = panel.Panel(paths.setup(first=True))
print("ROUTES" + json.dumps(sorted([m, r.rule] for r in p.tp.app.url_map.iter_rules() for m in r.methods if m not in ("HEAD", "OPTIONS"))))
"""


def until(get, ok, s=20):
    end = time.monotonic() + s
    while True:
        v = get()
        if ok(v) or time.monotonic() > end:
            return v
        time.sleep(0.05)


class TestRules(unittest.TestCase):
    """Every request that there is has an answer of its own: what it is called to whoever is asked, and whether it is asked about at all"""
    @classmethod
    def setUpClass(cls):
        import tempfile
        cls.tmp = tempfile.TemporaryDirectory(prefix="tropo-claude-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.env = dict(os.environ, TROPOTAB_FAKE="fake_tablet", TROPOTAB_FILES=cls.tmp.name, TROPOTAB_PI=run_here.PI,
                       PYTHONPATH=os.pathsep.join([HERE, os.path.join(TOP, "app", "src", "main", "python")]))
        r = subprocess.run([sys.executable, "-c", ROUTES], env=cls.env, capture_output=True, text=True, timeout=120)
        line = [n for n in r.stdout.splitlines() if n.startswith("ROUTES")]
        assert line, r.stderr[-2000:]
        cls.routes = json.loads(line[0][6:])
        for k in ("TROPOTAB_FAKE", "TROPOTAB_FILES", "TROPOTAB_PI"):
            os.environ[k] = cls.env[k]
        sys.path.insert(0, os.path.join(TOP, "app", "src", "main", "python"))
        from tropotab import claude
        cls.claude = claude

    @staticmethod
    def like(rule):
        """An address of that form"""
        rule = re.sub(r"<any\((\w+)[^)]*\):\w+>", r"\1", rule)
        return re.sub(r"<int:\w+>", "7", re.sub(r"<(?:path:|int:)?\w+>", lambda m: "7" if "int:" in m.group() else "abc12", rule))

    def test_each_has_its_words(self):
        n, used = 0, set()
        for how, rule in self.routes:
            if how == "GET":
                continue
            kind, words = self.claude.rule(how, self.like(rule), {})
            hit = [r for r in self.claude.RULES if r[1].fullmatch(how + " " + self.like(rule))]
            self.assertTrue(hit, "%s %s: nothing says what this is (tropotab/claude.py, RULES)" % (how, rule))
            self.assertIn(kind, ("free", "quiet", "change", "each", "never"), rule)
            self.assertEqual(hit[0], next(r for r in self.claude.RULES if r[1].fullmatch(how + " " + self.like(rule))), rule)
            used.add(self.claude.RULES.index(hit[0]))
            n += 1
        self.assertGreater(n, 90)
        # ... and none of the rules is for something that isn't there any more, or stands behind another that takes all of its own
        self.assertEqual([self.claude.RULES[i][1].pattern for i in range(len(self.claude.RULES)) if i not in used], [])

    def test_what_goes_on_the_air_is_always_asked(self):
        c = self.claude
        for how, path, j in (("POST", "/api/send", {"photo": "ab12", "mode": "robot36"}), ("POST", "/api/tone", {}), ("POST", "/api/aprs/beacon", {}), ("POST", "/api/packet/aprs", {"to": "ZL1ABC", "text": "Hello"}),
                             ("POST", "/api/packet/aprs/msg/3/again", {}), ("POST", "/api/dmr/send", {"text": "x"}), ("POST", "/api/dmr/file", None), ("POST", "/api/tlink/send", {"text": "x"}), ("POST", "/api/tlink/settings", {"on": True}),
                             ("POST", "/api/memos/rec/ab12/fm", {}), ("POST", "/api/mail/checkin", {}), ("POST", "/api/board", {"settings": {"beacon": True}}), ("POST", "/api/packet/settings", {"on": True}),
                             ("DELETE", "/api/places/3", None), ("POST", "/api/gps/delete", {"days": ["2027-01-01"]}), ("POST", "/api/firmware/install", {"tag": "x"}), ("POST", "/api/tab/boards", {"install": "deck"}),
                             ("POST", "/api/tab/update", {"op": "put"}), ("POST", "/api/tab/off", {}), ("POST", "/api/system/poweroff", {}), ("POST", "/api/camera/take", {}), ("POST", "/api/cpedit/write", {}),
                             ("POST", "/api/something/new", {}), ("PATCH", "/api/places", {}), ("POST", "/api/tab/boards/", {})):
            self.assertEqual(c.rule(how, path, j)[0], "each", path)
        for path, j in (("/api/tab/claude", {"answer": 1, "yes": True}), ("/api/tab/set", {"others": True}), ("/api/tab/set", {"lit": True, "claude_sees": {"screen": True}}), ("/api/tab/own", {"join": {}}), ("/api/tab/air", {"op": "pair"}),
                        ("/api/tab/weather/rainbow", {"key": "x"}), ("/api/link/open", None), ("/api/link/tx", None)):
            self.assertEqual(c.rule("POST", path, j)[0], "never", path)
        for path, kind in (("/camera/live.jpg", "never"), ("/api/link/rx", "never"), ("/codeplug/a/b.bin", "never"), ("/tab/claude/screen.jpg", "screen"), ("/api/chat", "messages"), ("/api/summary", "messages"), ("/api/mail/7", "messages"),
                           ("/memos/rec/ab.wav", "messages"), ("/api/packet/aprs/ZL1ABC", "messages"), ("/photos/ab/thumb.jpg", "pictures"), ("/received/ab.jpg", "pictures"), ("/live.jpg", "pictures"), ("/api/packet", "free"), ("/api/status", "free"), ("/", "free")):
            self.assertEqual(c.rule("GET", path)[0], kind, path)
        self.assertEqual(c.rule("POST", "/api/stop")[0], "free")                   # (to stop a radio that sends nobody has to be asked)
        self.assertEqual(c.rule("POST", "/api/tab/update", {"op": "look"})[0], "free")

    def test_all_of_what_is_sent_is_told(self):
        said = self.claude.lines({"to": "ZL1ABC", "text": "a" * 2000, "ack": True, "lat": -370084000, "lon": 1758440000, "op": "x", "days": ["a", "b"], "note": "", "settings": {"beacon": False, "call": None}})
        d = dict(map(tuple, said))
        self.assertEqual(d["Position"], "-37.00840, 175.84400")
        self.assertEqual((d["To"], d["Asks for a receipt"], d["Days"], d["Beacon"], d["Note"], d["Callsign"], d["Op"]), ("ZL1ABC", "on", "a, b", "off", "(nothing)", "(nothing)", "x"))
        self.assertTrue(d["Text"].startswith("a" * 1500 + "…") and "500 more letters" in d["Text"])
        many = self.claude.lines({"setting %d" % i: i for i in range(40)})
        self.assertEqual((len(many), many[-1]), (12, ["And", "29 more settings"]))


class TestDoor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["TROPOTAB_CLAUDE"] = "4"                     # (how long an answer is waited for)
        cls.addClassCleanup(os.environ.pop, "TROPOTAB_CLAUDE")
        cls.h = run_here.Here()
        cls.addClassCleanup(cls.h.close)

    def setUp(self):
        self.addCleanup(lambda: self.own({"on": 0, "sees": {"messages": False, "pictures": False, "screen": False}}))
        self.addCleanup(lambda: self.h.ask("/api/tab/set", {"others": False}))

    def own(self, body=None):
        """The tablet's own window asks"""
        code, j = self.h.ask("/api/tab/claude", body)
        self.assertEqual(code, 200, j)
        return j

    def door(self, path, body=None, cookie=None, method=None, form=None, x=True, port=PORT, name="claude"):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        h, data = {"X-Tropo": "1"} if x else {}, None
        if cookie:
            h["Cookie"] = name + "=" + cookie
        if form is not None:
            data, h["Content-Type"] = form, "application/x-www-form-urlencoded"
        elif body is not None:
            data, h["Content-Type"] = json.dumps(body), "application/json"
        try:
            c.request(method or ("GET" if data is None else "POST"), path, data, h)
            r = c.getresponse()
            out = r.read()
        finally:
            c.close()
        return r.status, json.loads(out) if r.headers.get("Content-Type", "").startswith("application/json") else out, r.headers

    def come_in(self, minutes=60):
        code = self.own({"on": minutes})["code"]
        s, _, h = self.door("/tab/door", form="code=" + code)
        self.assertEqual((s, h["Location"]), (303, "/"))
        self.assertTrue("HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"] and "Max-Age" not in h["Set-Cookie"])
        return re.search(r"claude=([^;]+)", h["Set-Cookie"]).group(1)

    def asks(self, me, path, body=None, method=None, **kw):
        """Claude asks for something that the tablet is asked about: (the question, wait())"""
        out = {}
        t = threading.Thread(target=lambda: out.update(r=self.door(path, body, me, method, **kw)))
        t.start()
        q = until(lambda: (self.h.ask("/api/status")[1]["pi"]["tab"]["claude"] or {}).get("asks"), bool, 3)

        def wait():
            t.join(20)
            return out["r"][0], out["r"][1]
        return (q or [None])[-1], wait

    # --- In and out ---
    def test_shut_until_it_is_opened(self):
        self.assertIsNone(self.own()["now"])
        self.assertIsNone(self.h.ask("/api/status")[1]["pi"]["tab"]["claude"])
        self.assertTrue(until(self.shut, bool, 5))
        with self.assertRaisesRegex(AssertionError, "For 30, 60, 180 minutes"):
            self.own({"on": 100000})

    def test_the_code(self):
        v = self.own({"on": 30})
        self.assertRegex(v["code"], r"^\d{6}$")
        self.assertEqual((v["addresses"], v["long"]), (["http://127.0.0.1:8081"], 30))
        self.assertTrue(1790 < v["now"]["left"] <= 1800)
        s, page, _ = self.door("/")
        self.assertEqual(s, 401)
        self.assertIn(b"More &gt; Claude", page)
        self.assertEqual(self.door("/api/status")[0], 401)
        # Whoever is let in elsewhere isn't here, the tablet's own window's pass neither
        self.assertEqual(self.door("/api/status", cookie=self.h.key)[0], 401)
        self.assertEqual(self.door("/api/status", cookie=self.h.key, name="tab")[0], 401)
        wrong = "%06d" % ((int(v["code"]) + 1) % 1000000)
        for _ in range(8):
            self.assertEqual(self.door("/tab/door", form="code=" + wrong)[0], 401)
        new = self.own()["code"]
        self.assertNotEqual(new, v["code"])
        self.assertIn(b"Too many", self.door("/tab/door", form="code=" + new)[1])

    def test_out_is_out(self):
        me = self.come_in()
        c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)           # a connection that stays open
        self.addCleanup(c.close)
        c.request("GET", "/api/status", headers={"Cookie": "claude=" + me})
        self.assertEqual(c.getresponse().read()[:1], b"{")
        self.own({"on": 0})
        try:
            c.request("GET", "/api/status", headers={"Cookie": "claude=" + me})
            self.assertEqual(c.getresponse().status, 403)
        except (http.client.HTTPException, OSError):
            pass                                                                 # (it was closed already: as good)
        self.assertTrue(until(self.shut, bool, 5))
        # Another day another code, and what was let in before isn't
        self.own({"on": 60})
        self.assertEqual(self.door("/api/status", cookie=me)[0], 401)
        did = [d["words"] for d in self.own()["did"]]
        self.assertEqual(did[:3], ["You let Claude in for an hour", "You stopped it: Claude is out", "You let Claude in for an hour"])

    def shut(self):
        try:
            self.door("/")
        except OSError:
            return True
        return False

    def test_it_isnt_let_in_by_the_other_doors(self):
        """Its cookie is no good at the tablet's own door, or at the one for other devices"""
        me = self.come_in()
        self.h.ask("/api/tab/set", {"others": True})
        for port in (8080, int(self.h.address.rsplit(":", 1)[1])):
            for name in ("claude", "tab"):
                self.assertIn(self.door("/api/status", cookie=me, port=port, name=name)[0], (401, 403))

    # --- What it sees ---
    def test_what_it_sees(self):
        me = self.come_in()
        self.assertEqual(self.door("/", cookie=me)[0], 200)
        self.assertEqual(self.door("/api/tab", cookie=me)[1]["app"], False)
        v = self.door("/api/tab/claude", cookie=me)[1]
        self.assertEqual(v["me"], "claude")
        self.assertFalse({"code", "addresses", "did"} & set(v))
        self.assertNotIn(self.own()["code"], json.dumps([v, self.door("/api/tab", cookie=me)[1], self.door("/api/status", cookie=me)[1]]))
        for path, which in (("/api/mail", "messages"), ("/api/chat", "messages"), ("/api/summary", "messages"), ("/api/photos", "pictures"), ("/tab/claude/screen.jpg", "screen")):
            s, j, _ = self.door(path, cookie=me)
            self.assertEqual(s, 403, path)
            self.assertIn("More > Claude", j["error"])
            self.own({"sees": {which: True}})
            self.assertEqual(self.door(path, cookie=me)[0], 200, path)
            self.own({"sees": {which: False}})
            self.assertEqual(self.door(path, cookie=me)[0], 403, path)
        # What it has seen of those is told once
        did = [d["words"] for d in self.own()["did"]]
        self.assertEqual((did.count("look at messages, mail and voice memos"), did.count("look at pictures"), did.count("look at this tablet's screen")), (1, 1, 1))
        # The tablet's own, whatever is switched on
        for path in ("/camera/live.jpg", "/api/tab/own", "/api/tab/star", "/api/tab/screen", "/api/link/rx"):
            self.assertEqual(self.door(path, cookie=me)[0], 403, path)

    def test_the_screen(self):
        me = self.come_in()
        self.own({"sees": {"screen": True}})
        s, data, h = self.door("/tab/claude/screen.jpg", cookie=me)
        self.assertEqual((s, h["Content-Type"], h["Cache-Control"], data[:2]), (200, "image/jpeg", "no-store", b"\xff\xd8"))
        self.h.given(screen=False)
        self.addCleanup(self.h.given, screen=True)
        s, j, _ = self.door("/tab/claude/screen.jpg", cookie=me)
        self.assertEqual((s, j["error"]), (409, "Tropo isn't in front on the tablet"))
        self.assertEqual(self.h.ask("/tab/claude/screen.jpg", raw=True)[0], 403)    # (for its window alone)

    # --- What it does ---
    def test_yes_no_and_no_answer(self):
        me = self.come_in()
        post = {"text": "Back at the ramp by five", "who": "Claude"}
        q, wait = self.asks(me, "/api/chat", post)
        self.assertEqual((q["words"], q["what"], q["all"], q["picture"]), ("put a message on Tropo Chat, for everybody on this Wi-Fi", [["Text", "Back at the ramp by five"], ["Name", "Claude"]], False, None))
        self.assertEqual(self.h.ask("/api/chat")[1]["posts"], [])                 # (nothing yet)
        self.own({"answer": q["id"], "yes": True})
        self.assertEqual(wait()[0], 200)
        self.assertEqual([p["text"] for p in self.h.ask("/api/chat")[1]["posts"]], ["Back at the ramp by five"])
        # Each time anew
        q, wait = self.asks(me, "/api/chat", {"text": "And another"})
        self.own({"answer": q["id"], "yes": False})
        self.assertEqual(wait(), (403, {"ok": False, "error": "It was turned down on the tablet"}))
        # ... and what was turned down isn't asked again at once
        began = time.monotonic()
        self.assertEqual(self.door("/api/chat", {"text": "And another"}, me)[:2], (403, {"ok": False, "error": "That was turned down on the tablet just now"}))
        self.assertLess(time.monotonic() - began, 2)
        # Nobody there: no
        q, wait = self.asks(me, "/api/tone", {})
        self.assertEqual(q["words"], "send a test tone on the radio")
        self.assertEqual(wait(), (403, {"ok": False, "error": "Nobody answered on the tablet, so it wasn't done"}))
        self.assertEqual(self.h.ask("/api/tab/claude", {"answer": q["id"], "yes": True})[0], 400)     # (and too late is too late)
        self.assertEqual(len(self.h.ask("/api/chat")[1]["posts"]), 1)
        self.assertEqual([d["how"] for d in self.own()["did"][:3]], ["none", "no", "yes"])
        self.h.ask("/api/chat/" + self.h.ask("/api/chat")[1]["posts"][0]["id"], method="DELETE")

    def test_which_picture_and_which_way(self):
        """What is asked about shows the picture that it is; and what it does with something, where the words don't say that already"""
        me = self.come_in()
        for path, body, words, what, picture in (
                ("/api/send", {"photo": "ab12", "mode": "robot36"}, "send a picture on the radio", [["Mode", "robot36"]], "/photos/ab12/thumb.jpg"),
                ("/api/chat", {"text": "Look", "camera": "20270102-1"}, "put a message on Tropo Chat, for everybody on this Wi-Fi", [["Text", "Look"]], "/camera/20270102-1/thumb.jpg"),
                ("/api/firmware/map", {"op": "erase"}, "erase the contour map on the radio", [], None),
                ("/api/firmware/radios", {"op": "install", "tag": "v9"}, "write firmware to several radios", [["Version", "v9"]], None),
                ("/api/sat/radio", {"op": "wipe"}, "do something that Tropo has no words for (POST /api/sat/radio)", [["Op", "wipe"]], None),
                ("/api/something", {"op": "x", "call": ""}, "do something that Tropo has no words for (POST /api/something)", [["Op", "x"], ["Callsign", "(nothing)"]], None)):
            q, wait = self.asks(me, path, body)
            self.assertEqual((q["words"], q["what"], q["picture"]), (words, what, picture), path)
            self.own({"answer": q["id"], "yes": False})
            self.assertEqual(wait()[0], 403)

    def test_ordinary_changes_until_it_is_out(self):
        me = self.come_in()
        place = lambda name: {"lat": -370084000, "lon": 1758440000, "name": name, "kind": "spot"}                # noqa: E731
        q, wait = self.asks(me, "/api/places", place("One"))
        self.assertTrue(q["all"])
        self.own({"answer": q["id"], "yes": True, "all": True})
        self.assertEqual(wait()[0], 200)
        self.assertEqual(self.door("/api/places", place("Two"), me)[0], 200)      # (not asked any more)
        self.assertTrue(self.own()["changes"])
        mine = {p["name"]: p["id"] for p in self.h.ask("/api/places")[1]["places"]}
        self.assertEqual(sorted(mine), ["One", "Two"])
        # But not what is asked each time, which says which one it is
        q, wait = self.asks(me, "/api/places/%d" % mine["One"], method="DELETE")
        self.assertEqual((q["words"], q["what"], q["all"]), ("delete a place from the map", [["Name", "One"]], False))
        self.own({"answer": q["id"], "yes": True, "all": True})
        self.assertEqual(wait()[0], 200)
        q, wait = self.asks(me, "/api/places/%d" % mine["Two"], method="DELETE")
        self.assertIsNotNone(q)
        self.own({"answer": q["id"], "yes": False})
        self.assertEqual(wait()[0], 403)
        # In again, all is asked about again
        me = [self.own({"on": 0}), self.come_in()][1]
        q, wait = self.asks(me, "/api/places", place("Three"))
        self.own({"answer": q["id"], "yes": False})
        self.assertEqual(wait()[0], 403)
        for p in self.h.ask("/api/places")[1]["places"]:
            self.h.ask("/api/places/%d" % p["id"], method="DELETE")

    def test_it_answers_for_nobody(self):
        """Nothing that comes by this door, or by the one for other devices, says yes to what it asks, lets it in for longer or has it see more"""
        me = self.come_in()
        q, wait = self.asks(me, "/api/tone", {})
        for body in ({"answer": q["id"], "yes": True}, {"on": 180}, {"sees": {"screen": True}}, {"clear": True}):
            self.assertEqual(self.door("/api/tab/claude", body, me)[:2], (403, {"ok": False, "error": "That can only be done on the tablet itself"}))
            self.assertEqual(self.door("/api/tab/claude", body, me, x=False)[0], 403)
        for body in ({"claude_sees": {"screen": True}}, {"others": True}, {"lit": True, "others": True}):
            self.assertEqual(self.door("/api/tab/set", body, me)[0], 403)
        self.assertEqual(wait()[0], 403)
        self.assertFalse(any(self.own()["sees"].values()))
        self.assertFalse(self.h.ask("/api/tab")[1]["others"]["on"])
        self.assertEqual(self.h.ask("/api/tab/set", {"claude_sees": {"screen": True, "messages": True, "pictures": True}})[0], 400)     # (one way to it, in its own page)
        # A guest with the other code neither
        code = self.h.ask("/api/tab/set", {"others": True})[1]["others"]["code"]
        h = self.door("/tab/door", form="code=" + code, port=8080)[2]
        guest = re.search(r"tab=([^;]+)", h["Set-Cookie"]).group(1)
        self.assertEqual(self.door("/api/tab/claude", cookie=guest, port=8080, name="tab")[1]["me"], "guest")
        self.assertEqual(self.door("/api/tab/claude", {"on": 180}, guest, port=8080, name="tab")[0], 403)

    def test_only_from_its_page(self):
        """Another web page that is open in the same browser can't have it ask for anything (its own header is missing)"""
        me = self.come_in()
        self.assertEqual(self.door("/api/tone", {}, me, x=False)[:2], (403, {"ok": False, "error": "Only from Tropo's own page"}))
        self.assertEqual(self.h.ask("/api/status")[1]["pi"]["tab"]["claude"]["asks"], [])

    def test_what_the_page_does_by_itself(self):
        """A message stays unread, and the clock as it is, though the page in its window says otherwise as it opens"""
        me = self.come_in()
        for path in ("/api/chat/read", "/api/clock", "/api/tab/weather/sun", "/api/packet/aprs/ZL1ABC/read"):
            self.assertEqual(self.door(path, {"time": 1}, me)[:2], (200, {"ok": True}), path)
        self.assertEqual(self.h.ask("/api/status")[1]["pi"]["tab"]["claude"]["asks"], [])

    def test_so_many_at_once(self):
        me = self.come_in()
        waits = [self.asks(me, path, {})[1] for path in ("/api/tone", "/api/aprs/beacon", "/api/tab/off")]
        until(lambda: len(self.h.ask("/api/status")[1]["pi"]["tab"]["claude"]["asks"]), lambda n: n == 3, 3)
        s, j, _ = self.door("/api/camera/take", {}, me)
        self.assertEqual((s, j["error"]), (403, "The tablet is asking about something else. Wait for its answer"))
        self.own({"on": 0})                             # stopped: all of them are a no
        self.assertEqual({w()[0] for w in waits}, {403})

    def test_a_page_shown(self):
        me = self.come_in()
        self.assertEqual(self.door("/api/tab/claude/show", {"page": "s-gps", "view": {"x": 1.5, "y": 2, "r": 8}, "layer": "aerial"}, me)[0], 200)
        a = self.h.ask("/api/status")[1]["pi"]["tab"]["claude"]["show"]
        self.assertEqual((a["page"], a["view"], a["layer"]), ("s-gps", {"x": 1.5, "y": 2.0, "r": 8.0}, "aerial"))
        self.door("/api/tab/claude/show", {"page": "s-wx"}, me)
        self.assertGreater(self.h.ask("/api/status")[1]["pi"]["tab"]["claude"]["show"]["n"], a["n"])
        for page in ("s-gps'); alert(1", "", None, "x"):
            self.assertEqual(self.door("/api/tab/claude/show", {"page": page}, me)[0], 400)
        self.assertEqual(self.h.ask("/api/tab/claude/show", {"page": "s-wx"})[0], 403)

    def test_what_it_did_is_kept(self):
        me = self.come_in()
        self.door("/api/firmware/check", {}, me)
        self.door("/api/link/open", {}, me)
        did = self.own()["did"]
        self.assertEqual([(d["words"], d["how"]) for d in did[:2]], [("use the codeplug editor", "never"), ("look for newer firmware", "free")])
        with open(os.path.join(self.h.files, "data", "claude.json")) as f:
            self.assertEqual(json.load(f)["did"][-1]["words"], "use the codeplug editor")
        self.assertEqual([d["words"] for d in self.own({"clear": True})["did"]], ["You cleared this list"])


if __name__ == "__main__":
    unittest.main()
