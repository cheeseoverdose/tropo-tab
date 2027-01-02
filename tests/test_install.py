#!/usr/bin/env python3
# test_install.py - Tropo OS's installer (os/install.py) from its first question to its last, with a pretend tablet: "adb" and
# "heimdall" here are small programs that answer as the real ones do, and whoever is at the keyboard does on the tablet what the
# installer says. And the ways it can go wrong: another tablet, an old bootloader, an account left on it, a file that came damaged.
#
# All of that once more with the real Heimdall, which has a pretend tablet in Download Mode on its USB (loke.c): $HEIMDALL, or the
# system's. That needs gcc, and libusb's header (libusb-1.0-0-dev).

import functools
import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(TOP, "os"))
import stamp  # noqa: E402

ROM = "lineage-24.0-20261208-UNOFFICIAL-gta2swifi.zip"
GOOD = {"mode": "android", "props": {"ro.product.model": "SM-T380", "ro.bootloader": "T380DXS4CUD3", "ro.boot.revision": "5",
                                     "ro.build.version.release": "9", "sys.oem_unlock_allowed": "0"},
        "battery": 84, "data": "2621440:4096", "accounts": ["com.google", "com.osp.app.signin"], "did": [], "allowed": False,
        "services": {"tropo-bridge.service": True, "ssh.service": True}, "asked": [],
        "table": {"BOOT": 65536, "RECOVERY": 65536, "SYSTEM": 7176192, "CACHE": 614400, "HIDDEN": 163840, "USERDATA": 0}}

TOOL = r'''#!{python}
import json, os, sys
P = {state!r}
s = json.load(open(P)); a = sys.argv[1:]
def keep(): json.dump(s, open(P, "w"))
def end(text="", code=0): print(text); sys.exit(code)
if os.path.basename(sys.argv[0]) == "systemctl":
    a = [x for x in a if x != "--no-block"]
    if a[0] == "is-active": sys.exit(0 if s["services"].get(a[-1]) else 3)
    assert a[0] in ("stop", "start") and len(a) == 2 and a[1] in s["services"], a
    s["services"][a[1]] = a[0] == "start"; s["asked"].append(" ".join(a)); keep(); sys.exit(0)
if os.path.basename(sys.argv[0]) == "adb":
    if a == ["devices"]:
        m = s["mode"]
        print("List of devices attached")
        if m == "android": print("5200abcdef\t" + ("device" if s["allowed"] else "unauthorized"))
        if m == "sideload": print("5200abcdef\tsideload")
        if m == "recovery": print("5200abcdef\tunauthorized")      # (as the real one is, at its menus)
        s["allowed"] = True; keep(); sys.exit(0)
    assert a[0] == "-d", a
    a = a[1:]
    if a[0] == "sideload":
        if s["mode"] != "sideload": end("adb: sideload connection failed", 1)
        import time
        time.sleep(s.get("slow", 0))
        s["did"].append("sideload " + os.path.basename(a[1])); s["mode"] = "recovery"; keep(); end("serving: 47%")
    if s["mode"] != "android": end("error: no devices/emulators found", 1)
    if a == ["reboot", "download"]: s["mode"] = "download"; s["did"].append("download"); keep(); end()
    if a[:2] == ["shell", "getprop"]: end(s["props"].get(a[2], ""))
    if a == ["shell", "dumpsys", "battery"]: end("Current Battery Service state:\n  AC powered: false\n  level: %d\n  scale: 100" % s["battery"])
    if a == ["shell", "stat", "-f", "-c", "%b:%S", "/data"]: end(s["data"])
    if a == ["shell", "dumpsys", "account"]: end("User UserInfo{{0:Owner:13}}:\n  Accounts: %d\n" % len(s["accounts"]) + "\n".join("    Account {{name=me@x, type=%s}}" % t for t in s["accounts"]))
    raise SystemExit("adb? " + " ".join(a))
if a == ["version"]: end("v2.1.0")
if a == ["detect"]:
    if s.get("unseen"): s["unseen"] -= 1; keep(); end("ERROR: Failed to detect compatible download-mode device.", 1)
    end("Device detected") if s["mode"] == "download" else end("ERROR: Failed to detect compatible download-mode device.", 1)
if a[0] != "print-pit" and (s["services"].get("tropo-bridge.service") or s["services"].get("ModemManager.service")):
    end("ERROR: Protocol initialisation failed!", 1)           # (somebody else has been talking to it)
if s["mode"] != "download" and a[0] != "print-pit": end("ERROR: Failed to detect compatible download-mode device.", 1)
if a[0] == "download-pit":
    open(a[a.index("--output") + 1], "wb").write(b"table"); s["did"].append("pit"); keep(); end("PIT file download successful.")
if a[0] == "print-pit":
    end("".join("--- Entry #%d ---\nPartition Name: %s\nPartition Block Count: %d\n\n" % (i, n, c) for i, (n, c) in enumerate(s["table"].items())))
if a[0] == "flash":
    assert "--no-reboot" in a and "--repartition" not in a and [x for x in a if x[:2] == "--" and x.isupper()] == ["--RECOVERY"], a
    assert open(a[a.index("--RECOVERY") + 1], "rb").read().startswith(b"recovery")
    if s.get("flaky"): s["flaky"] -= 1; s["mode"] = "off"; keep(); end("Uploading RECOVERY\nERROR: Failed to send file part packet!", 1)
    s["did"].append("flash recovery"); s["written"] = True; keep(); end("Uploading RECOVERY\n100%\nRECOVERY upload successful\nEnding session...")
raise SystemExit("heimdall? " + " ".join(a))
'''


# "heimdall" that is the real one, with the tablet above as a pretend one on its USB
REAL = r'''#!{python}
import json, os, struct, subprocess, sys
P, D = {state!r}, {loke!r}
at = lambda n: os.path.join(D, n)
s = json.load(open(P))
def mark(n, there):
    if there: open(at(n), "a").close()
    elif os.path.exists(at(n)): os.remove(at(n))
def heard(): return open(at("heard")).read().split("\n") if os.path.exists(at("heard")) else []
if sys.argv[1] == "detect" and s.get("unseen"):
    s["unseen"] -= 1; json.dump(s, open(P, "w")); mark("there", False)
else:
    mark("there", s["mode"] == "download")
if any(s["services"].get(n) for n in ("tropo-bridge.service", "ModemManager.service")) and s["mode"] == "download": mark("nosy", True)
if s.get("flaky") and sys.argv[1] == "flash": open(at("parts"), "w").write("2")
table = struct.pack("<II", 0x12349876, len(s["table"])) + b"COM_TAR2" + b"MSM8917\0" + bytes(4)
for i, (n, c) in enumerate(s["table"].items()):
    table += struct.pack("<9I", 0, 2, i, 5, 1, 8192, c, 0, 0) + n.encode().ljust(32, b"\0") + b"x.img".ljust(32, b"\0") + bytes(32)
open(at("pit"), "wb").write(table)
before = len(heard())
code = subprocess.run([{real!r}] + sys.argv[1:], env=dict(os.environ, LD_PRELOAD={so!r}, LOKE=D)).returncode
new = heard()[max(before - 1, 0):]
if sys.argv[1] == "download-pit" and "table" in new: s["did"].append("pit")
if any(x.endswith(", the last") for x in new): s["did"].append("flash recovery"); s["written"] = True
if "gone" in new: s["flaky"] -= 1; s["mode"] = "off"
json.dump(s, open(P, "w"))
sys.exit(code)
'''


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class Installer(unittest.TestCase):
    RECOVERY = b"recovery" * 5000

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tropo-os-test-")
        self.addCleanup(self.tmp.cleanup)
        at = functools.partial(os.path.join, self.tmp.name)
        for d in ("web", "bin", "here"):
            os.mkdir(at(d))
        self.web = {"recovery.img": self.RECOVERY, ROM: b"rom" * 90000, "tropo-os.zip": b"ours" * 1000}
        for n, d in self.web.items():
            with open(at("web", n), "wb") as f:
                f.write(d)
        hub = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=at("web")))
        threading.Thread(target=hub.serve_forever, daemon=True).start()
        self.addCleanup(hub.server_close)
        self.addCleanup(hub.shutdown)
        url = "http://127.0.0.1:%d/" % hub.server_port
        base = {"page": "https://github.com/x/y/releases/tag/z", "from": url, "recovery_says": ["Version 24.0 (20261208)", "Product name - gta2swifi"],
                "files": {n: {"bytes": len(d), "sha256": hashlib.sha256(d).hexdigest()} for n, d in self.web.items() if n != "tropo-os.zip"}}
        with open(at("base.json"), "w") as f:
            json.dump(base, f)
        self.script = at("tropo-os-install.py")
        stamp.stamp(self.script, at("web", "tropo-os.zip"), url + "tropo-os.zip", at("base.json"))
        self.state = at("tablet.json")
        self.tablet(**GOOD)
        for n in ("adb", "heimdall", "systemctl"):
            with open(at("bin", n), "w") as f:
                f.write(TOOL.format(python=sys.executable, state=self.state))
            os.chmod(at("bin", n), stat.S_IRWXU)
        self.at = at

    def tablet(self, **new):
        s = {}
        if os.path.exists(self.state):
            with open(self.state) as f:
                s = json.load(f)
        s.update(json.loads(json.dumps(new)))
        with open(self.state, "w") as f:
            json.dump(s, f)
        return s

    def go(self, answers, *args):
        """The installer run to its end, whoever is at the keyboard answering by what it asks: [(what it says, what they do on the
        tablet or None, what they type)], each used once, in any order it asks. (its exit code, all it said)"""
        env = dict(os.environ, PATH=self.at("bin") + os.pathsep + os.environ["PATH"], TROPO_OS_TRY="1", PYTHONUNBUFFERED="1")
        p = subprocess.Popen([sys.executable, self.script, *args], cwd=self.at("here"), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, bufsize=0)
        out, seen, left = b"", 0, list(answers)
        killer = threading.Timer(60, p.kill)
        killer.start()
        while True:
            b = p.stdout.read(4096)
            if not b:
                break
            out += b
            new = out[seen:].decode("utf-8", "replace")
            if re.search(r'(or "stop":|The number:|begin at:) $', new):
                seen = len(out)
                for i, (said, does, types) in enumerate(left):
                    if re.search(said, new, re.S):
                        del left[i]
                        if does:
                            does()
                        p.stdin.write((types + "\n").encode())
                        break
                else:
                    p.kill()
                    self.fail("nobody knows what to answer to:\n" + out.decode()[-1500:])
        killer.cancel()
        text = out.decode("utf-8", "replace")
        self.assertEqual([a[0] for a in left], [], text[-2500:])
        p.stdin.close()
        p.stdout.close()
        return p.wait(), text

    def sideloads(self):
        self.tablet(mode="sideload")

    # What somebody who does as it says answers, in this order
    def all_well(self):
        unlocked = dict(GOOD["props"], **{"sys.oem_unlock_allowed": "1"})
        return [("tablet erased", None, "erase"),
                ("Both of them", lambda: self.tablet(accounts=[]), "done"),                      # ... but OEM unlocking forgotten
                ("still off", lambda: self.tablet(props=unlocked), "done"),
                ("What does it say", None, "1"),
                ("Write the new recovery", None, "write"),
                ("What came", lambda: self.tablet(mode="recovery"), "1"),
                ("What did it say", self.sideloads, "1"),
                ("Wait until the tablet is done", self.sideloads, "1"),
                ("What does the tablet say", None, "1")]

    def test_from_the_first_question_to_the_last(self):
        code, said = self.go(self.all_well())
        self.assertEqual(code, 0, said[-2000:])
        self.assertEqual(self.tablet()["did"], ["download", "pit", "flash recovery", "sideload " + ROM, "sideload tropo-os.zip"])
        self.assertIn("Allow USB debugging", said)
        self.assertIn("The first start takes", said)
        self.assertEqual(self.tablet()["asked"], ["stop tropo-bridge.service", "start tropo-bridge.service"])
        self.assertEqual(self.tablet()["services"], GOOD["services"])
        with open(self.at("here", "tropo-os", "state.json")) as f:
            self.assertEqual(json.load(f)["step"], 1)

    def test_a_tablet_it_isnt_for(self):
        for change, why in (({"props": dict(GOOD["props"], **{"ro.product.model": "SM-T385"})}, "It is a SM-T385"),
                            ({"props": dict(GOOD["props"], **{"ro.bootloader": "T380DXU2BSC1"})}, "Its bootloader is T380DXU2BSC1"),
                            ({"props": dict(GOOD["props"], **{"ro.boot.revision": "3"})}, "revision 3"),
                            ({"props": dict(GOOD["props"], **{"ro.build.version.release": "7.1.1"})}, "Android 7.1.1"),
                            ({"battery": 31}, "31 %"), ({"data": "6291456:4096"}, "24.0 GB")):
            self.tablet(**dict(GOOD, **change))
            code, said = self.go([("tablet erased", None, "erase")], "--step", "1")
            self.assertEqual(code, 1)
            self.assertIn(why, said)
            self.assertIn("Nothing has been changed", said)
            self.assertEqual(self.tablet()["did"], [])

    def test_only_to_look(self):
        """--check: what it is, and no more. The installation begins at its beginning afterwards"""
        self.tablet(props=dict(GOOD["props"], **{"ro.bootloader": "T380DXU2BRK2", "ro.build.version.release": "8.1.0", "ro.csc.sales_code": "XNZ"}))
        code, said = self.go([], "--check")
        self.assertEqual(code, 1)
        for x in ("Android 8.1.0", "T380DXU2BRK2", "one after another", "XNZ", "Nothing has been changed"):
            self.assertIn(x, said)
        self.assertRegex(said, r"Board revision +5 +ok")
        self.tablet(props=GOOD["props"])
        code, said = self.go([], "--check")
        self.assertEqual(code, 0, said)
        self.assertIn("This is the tablet that Tropo OS is for.", said)
        self.assertEqual(self.tablet()["did"], [])
        self.assertEqual(os.listdir(self.at("here", "tropo-os")), [])
        self.assertEqual(self.tablet()["asked"], [])
        code, said = self.go([("tablet erased", None, "stop")])
        self.assertIn("Step 1 of 11", said)

    def test_the_newest_over_the_one_that_is_there(self):
        """--again: one file fetched, one sent, and not a word of erasing it"""
        self.tablet(mode="off")
        code, said = self.go([("What does the tablet say", None, "3"), ("Send it once more", self.sideloads, "1"), ("What does the tablet say", None, "1")], "--again") \
            if self.later(0.5, self.sideloads) else None
        self.assertEqual(code, 0, said[-2000:])
        self.assertEqual(self.tablet()["did"], ["sideload tropo-os.zip", "sideload tropo-os.zip"])
        self.assertEqual([n for n in os.listdir(self.at("here", "tropo-os")) if not n.startswith(".")], ["tropo-os.zip"])
        self.assertIn("Nothing is erased", said)
        self.assertNotIn("Step", said)
        self.assertEqual(self.tablet()["asked"], ["stop tropo-bridge.service", "start tropo-bridge.service"])

    def later(self, s, does):
        """What they do on the tablet by themselves, a while after it began"""
        t = threading.Timer(s, does)
        t.start()
        self.addCleanup(t.join)
        return True

    def test_begun_further_on_the_files_come_first(self):
        """Never a tablet that is erased, or waits in Download Mode, and then a file that isn't here"""
        code, said = self.go(self.all_well()[1:], "--step", "3")
        self.assertEqual(code, 0, said[-2000:])
        self.assertLess(said.index("All of them are here"), said.index("Step 4 of 11"))
        self.assertEqual(said.count("All of them are here"), 1)
        os.remove(self.at("here", "tropo-os", ROM))
        self.tablet(mode="recovery", did=[])
        code, said = self.go(self.all_well()[6:], "--step", "8")
        self.assertEqual(code, 0, said[-2000:])
        self.assertLess(said.index("All of them are here"), said.index("Step 8 of 11"))

    def test_the_cable_isnt_in_yet(self):
        self.tablet(unseen=2)
        code, said = self.go(self.all_well())
        self.assertEqual(code, 0, said[-2000:])
        self.assertEqual(said.count("doesn't see the tablet yet"), 1)

    @unittest.skipUnless(hasattr(signal, "SIGHUP") and sys.platform.startswith("linux"), "Linux's")
    def test_the_window_is_closed_half_way(self):
        """What it paused on the Pi goes again, however it ends"""
        self.tablet(services={"tropo-bridge.service": True, "ModemManager.service": True},
                    props=dict(GOOD["props"], **{"sys.oem_unlock_allowed": "1"}), accounts=[])
        env = dict(os.environ, PATH=self.at("bin") + os.pathsep + os.environ["PATH"], TROPO_OS_TRY="1", PYTHONUNBUFFERED="1")
        p = subprocess.Popen([sys.executable, self.script, "--step", "4"], cwd=self.at("here"), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
        out = b""
        while b"Both of them" not in out:
            b = os.read(p.stdout.fileno(), 4096)
            self.assertTrue(b, out)
            out += b
        self.assertEqual(self.tablet()["services"], {"tropo-bridge.service": False, "ModemManager.service": False})
        p.stdout.close()                        # (nobody hears it any more, and it gets the signal more than once: sudo sends both)
        for n in (signal.SIGHUP, signal.SIGTERM, signal.SIGHUP):
            p.send_signal(n)
        p.stdin.close()
        p.wait(30)
        self.assertEqual(self.tablet()["services"], {"tropo-bridge.service": True, "ModemManager.service": True})

    def test_the_tablet_is_left_at_a_menu(self):
        """Erased, and not gone back to the first menu: adb has a tablet there that "asks", and it asks nobody"""
        way = self.all_well()
        way[6] = ("What did it say", lambda: threading.Timer(4, self.sideloads).start(), "1")
        code, said = self.go(way)
        self.assertEqual(code, 0, said[-2000:])
        after = said[said.index("Step 9 of 11"):]
        self.assertIn("the tablet is at a menu", after)
        self.assertNotIn("Allow USB debugging", after)

    @unittest.skipUnless(hasattr(signal, "SIGHUP") and sys.platform.startswith("linux"), "Linux's")
    def test_the_window_is_lost_while_it_sends(self):
        """What is being sent gets there all the same, and started again it can be gone on from the next step"""
        self.tablet(mode="sideload", slow=4, allowed=True)
        env = dict(os.environ, PATH=self.at("bin") + os.pathsep + os.environ["PATH"], TROPO_OS_TRY="1", PYTHONUNBUFFERED="1")
        p = subprocess.Popen([sys.executable, self.script, "--step", "9"], cwd=self.at("here"), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        out = b""
        while b"Sending LineageOS" not in out:
            b = os.read(p.stdout.fileno(), 4096)
            self.assertTrue(b, out)
            out += b
        time.sleep(1.5)
        os.killpg(p.pid, signal.SIGHUP)
        p.stdin.close()
        p.wait(30)
        self.assertEqual(self.tablet()["did"], [])
        for _ in range(40):
            time.sleep(0.25)
            if self.tablet()["did"]:
                break
        self.assertEqual(self.tablet()["did"], ["sideload " + ROM])
        p.stdout.close()
        self.tablet(slow=0)
        code, said = self.go([("Then type 10", self.sideloads, "10"), ("What does the tablet say", None, "1")])
        self.assertEqual(code, 0, said[-2000:])
        self.assertEqual(self.tablet()["did"], ["sideload " + ROM, "sideload tropo-os.zip"])

    def test_storage_laid_out_in_another_way(self):
        self.tablet(table=dict(GOOD["table"], SYSTEM=6000000))
        code, said = self.go(self.all_well()[:4])
        self.assertEqual(code, 1)
        self.assertIn("SYSTEM has 3072000000 bytes", said)
        self.assertEqual(self.tablet()["did"], ["download", "pit"])
        self.assertEqual(self.tablet()["services"], GOOD["services"])           # (it stopped, and the Pi goes on as before)

    def test_an_account_left_on_it(self):
        def google_only():
            self.tablet(accounts=["com.google"])
        code, said = self.go([("tablet erased", None, "erase"), ("Both of them", google_only, "done"), ("There is still an account", None, "stop")])
        self.assertEqual(code, 1)
        self.assertIn("There is still an account on it: Google.", said)
        # ... and on from there another day
        self.tablet(accounts=[], props=dict(GOOD["props"], **{"sys.oem_unlock_allowed": "1"}))
        code, said = self.go([("You were at step 4", None, ""), ("Both of them", None, "done"), ("What does it say", None, "3")])
        self.assertEqual(code, 1)
        self.assertIn("Prenormal", said)
        self.assertEqual(self.tablet()["did"], ["download"])

    def test_the_recovery_has_to_be_written_twice(self):
        """It broke off once, and once Samsung's Android came in between and put its own back"""
        def android():
            self.tablet(mode="android")

        def download():         # (with its buttons: adb has no part in it)
            self.tablet(mode="download", did=self.tablet()["did"] + ["download"])
        self.tablet(flaky=1)
        way = self.all_well()
        twice = [("What does it say", None, "1"), ("Write the new recovery", None, "write")]
        code, said = self.go(way[:5] + [("What does the tablet's screen say", None, "2"), ("in Download Mode again", download, "again")] + twice +
                             [("What came", None, "2"), ("Let Samsung's Android start", android, "again"), ("Both of them", None, "done")] + twice + way[5:])
        self.assertEqual(code, 0, said[-2000:])
        self.assertEqual(self.tablet()["did"], ["download", "pit", "download", "pit", "flash recovery", "download", "pit", "flash recovery",
                                                "sideload " + ROM, "sideload tropo-os.zip"])

    def test_samsung_refuses_the_recovery(self):
        """Still locked, whatever its settings say: back to those, with nothing written"""
        def android():
            self.tablet(mode="android")
        self.tablet(flaky=1)
        way = self.all_well()
        code, said = self.go(way[:5] + [("What does the tablet's screen say", android, "1"), ("Both of them", None, "stop")])
        self.assertEqual(code, 1)
        self.assertIn("nothing was written", said)
        self.assertEqual(self.tablet()["did"], ["download", "pit"])
        with open(self.at("here", "tropo-os", "state.json")) as f:
            self.assertEqual(json.load(f)["step"], 4)

    def test_a_file_that_isnt_what_it_should_be(self):
        with open(self.at("web", ROM), "r+b") as f:
            f.seek(1000)
            f.write(b"x")
        code, said = self.go([("tablet erased", None, "erase")])
        self.assertEqual(code, 1)
        self.assertIn("came damaged", said)
        self.assertEqual(self.tablet()["did"], [])
        self.assertFalse(os.path.exists(self.at("here", "tropo-os", ROM)))

    def test_a_download_goes_on_where_it_broke_off(self):
        os.makedirs(self.at("here", "tropo-os"))
        with open(self.at("here", "tropo-os", ROM + ".part"), "wb") as f:
            f.write(self.web[ROM][:100000])
        code, said = self.go([("tablet erased", None, "erase"), ("Both of them", None, "stop")])
        self.assertEqual(code, 1)
        with open(self.at("here", "tropo-os", ROM), "rb") as f:
            self.assertEqual(f.read(), self.web[ROM])
        # The tar that Odin takes
        import tarfile
        with tarfile.open(self.at("here", "tropo-os", "recovery.tar")) as t:
            self.assertEqual(t.getnames(), ["recovery.img"])
            self.assertEqual(t.extractfile("recovery.img").read(), self.web["recovery.img"])

    def test_lineageos_sent_again(self):
        way = self.all_well()
        code, said = self.go(way[:7] + [("Wait until the tablet is done", None, "3"), ("Send it once more", self.sideloads, "1"),
                                        ("Wait until the tablet is done", self.sideloads, "1"), way[8]])
        self.assertEqual(code, 0, said[-2000:])
        self.assertEqual(self.tablet()["did"][-3:], ["sideload " + ROM] * 2 + ["sideload tropo-os.zip"])

    def test_an_older_heimdall_is_replaced(self):
        """The one of 2017 is known for an old one. (On a Debian that has it, the workflow has the newer one made for real)"""
        import install
        t = install.Tools(self.tmp.name)
        for says, old in (("v1.4.2", True), ("v2.0.2", False), ("v2.1.0", False), ("", True)):
            with open(self.at("bin", "heimdall"), "w") as f:
                f.write("#!/bin/sh\necho '%s'\n" % says)
            t.heimdall = self.at("bin", "heimdall")
            self.assertEqual(t.version() < (2, 0), old, says)
        self.assertRegex(t.here(), r"^.+, \w+, Heimdall 0\.0$")


HEIMDALL = os.environ.get("HEIMDALL") or shutil.which("heimdall")
HAVE = HEIMDALL and shutil.which("gcc") and os.path.exists("/usr/include/libusb-1.0/libusb.h")


@unittest.skipUnless(HAVE or os.environ.get("CI"), "needs Heimdall, gcc and libusb-1.0-0-dev")
class RealHeimdall(Installer):
    """The same tablet, right or wrong, with Heimdall itself between it and the installer"""
    RECOVERY = b"recovery" * (4 << 20)          # (as big as the part of the storage it goes to, and as the real one)

    @classmethod
    def setUpClass(cls):
        cls.made = tempfile.TemporaryDirectory(prefix="loke-")
        cls.addClassCleanup(cls.made.cleanup)
        cls.so = os.path.join(cls.made.name, "loke.so")
        subprocess.run(["gcc", "-Wall", "-shared", "-fPIC", "-o", cls.so, os.path.join(HERE, "loke.c")], check=True)

    def setUp(self):
        super().setUp()
        os.mkdir(self.at("loke"))
        with open(self.at("bin", "heimdall"), "w") as f:
            f.write(REAL.format(python=sys.executable, state=self.state, loke=self.at("loke"), so=self.so, real=HEIMDALL))

    def tablet(self, **new):
        if "mode" in new and os.path.exists(os.path.join(self.tmp.name, "loke", "shaken")):
            os.remove(os.path.join(self.tmp.name, "loke", "shaken"))            # (it has been restarted)
        return super().tablet(**new)

    def test_from_the_first_question_to_the_last(self):
        super().test_from_the_first_question_to_the_last()
        with open(self.at("loke", "got-1"), "rb") as f:
            self.assertEqual(hashlib.sha256(f.read()).digest(), hashlib.sha256(self.RECOVERY).digest())
        self.assertEqual([n for n in os.listdir(self.at("loke")) if n.startswith("got-")], ["got-1"])       # (RECOVERY, and nothing else)
        with open(self.at("loke", "heard")) as f:
            heard = f.read()
        self.assertEqual(heard.count("greeting"), 1, heard)
        self.assertIn("begin 4\ntotal 33554432\n", heard)
        self.assertNotIn("restart", heard)

    def test_somebody_else_talks_to_it(self):
        """Why Tropo Pi's bridge is paused: with it going, the tablet stops answering between the table and the recovery"""
        self.tablet(props=dict(GOOD["props"], **{"sys.oem_unlock_allowed": "1"}), accounts=[])
        with open(self.script) as f:
            text = f.read()
        self.assertEqual(text.count("                self.hush()\n"), 1)
        with open(self.script, "w") as f:
            f.write(text.replace("                self.hush()\n", "                pass\n"))
        code, said = self.go([("tablet erased", None, "erase"), ("Both of them", None, "done"), ("What does it say", None, "1"),
                              ("Write the new recovery", None, "write"), ("What does the tablet's screen say", None, "2"),
                              ("in Download Mode again", None, "stop")])
        self.assertEqual(code, 1)
        self.assertEqual(self.tablet()["did"], ["download", "pit"])
        self.assertEqual([n for n in os.listdir(self.at("loke")) if n.startswith("got-")], [])


if __name__ == "__main__":
    unittest.main()
