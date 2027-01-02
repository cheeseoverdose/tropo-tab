#!/usr/bin/env python3
# on_device.py - the app itself, on an Android emulator (or a tablet) at the end of adb: a debug build installed and started,
# with the simulated radio (stand_in_radio.py) on this computer in place of a cable, and asked over adb what its own window
# asks. Screenshots of the window go to OUT.
#
#   python3 tests/on_device.py APK --out OUT [--firmware ../tropo] [--look [--sea3d SECONDS]]
#
# --look: start it and photograph the window's pages, each of them asked for through Android's browser part (one that is new
# enough to draw them; needs websocket-client)

import argparse
import base64
import hashlib
import http.client
import io
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
APP = "io.github.cheeseoverdose.tropotab.debug"
PORT = 18088
# What it asks for as it needs it; on an Android older than WRITE_EXTERNAL_STORAGE's end, that too
USES = ("ACCESS_FINE_LOCATION", "RECORD_AUDIO", "CAMERA", "READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE")


def adb(*a, check=True, timeout=180, raw=False):
    p = subprocess.run(["adb", *a], capture_output=True, timeout=timeout)
    if check and p.returncode:
        said = (p.stdout + p.stderr).decode("utf-8", "replace")
        raise RuntimeError("adb %s: %s" % (" ".join(a[:3]), said if len(said) < 1300 else said[:700] + " [...] " + said[-500:]))
    return p.stdout if raw else p.stdout.decode("utf-8", "replace")


def sh(cmd, **kw):
    return adb("shell", cmd, **kw)


def mine(cmd, **kw):
    """In the app's own folder, as the app"""
    return sh("run-as %s sh -c '%s'" % (APP, cmd), **kw)


class Device:
    def __init__(self, a):
        self.a, self.key, self.n = a, None, 0

    def shot(self, name):
        self.n += 1
        png = adb("exec-out", "screencap", "-p", raw=True)
        with open(os.path.join(self.a.out, "%02d-%s.png" % (self.n, name)), "wb") as f:
            f.write(png)
        if self.a.print:
            self.said(name, png)

    def said(self, name, data):
        """A picture in what this prints, for who has only that"""
        from PIL import Image
        b = io.BytesIO()
        Image.open(io.BytesIO(data)).convert("RGB").save(b, "JPEG", quality=72)
        s = base64.b64encode(b.getvalue()).decode()
        for i in range(0, len(s), 4000):
            print("PICTURE %02d-%s %s" % (self.n, name, s[i:i + 4000]))
        sys.stdout.flush()

    def install(self, allow=True):
        adb("uninstall", APP, check=False)
        adb("install", "-r", "-t", self.a.apk, timeout=600)
        for p in USES if allow else ():
            sh("pm grant %s android.permission.%s" % (APP, p), check=False)
        sh("settings put global window_animation_scale 0; settings put global transition_animation_scale 0", check=False)

    def start(self):
        sh("logcat -G 16M; logcat -c", check=False)
        t = time.monotonic()
        sh("am start -W -n %s/tropo.tab.MainActivity" % APP)
        while True:
            self.key = mine("cat files/run/pass 2>/dev/null", check=False).strip()
            if self.key:
                break
            if time.monotonic() - t > 240 or "The panel ended" in sh("logcat -d -s TropoTab", check=False):
                time.sleep(1)
                raise RuntimeError("it didn't start")
            time.sleep(1)
        said = mine("cat files/run/panel.log").strip().splitlines()
        at = [s for s in said if "http://" in s][-1]
        adb("forward", "tcp:%d" % PORT, "tcp:" + re.search(r"http://127\.0\.0\.1:(\d+)", at).group(1))
        print("Started: %s (%.0f s from the tap)" % (at, time.monotonic() - t), flush=True)

    @staticmethod
    def log(n=120):
        how = sh("dumpsys activity exit-info %s 2>/dev/null | grep -E 'timestamp|reason|description'" % APP, check=False)
        return sh("logcat -b main,system,crash,events -d -v time | grep -E 'TropoTab|python|AndroidRuntime|DEBUG  |chromium|ANR|am_anr|"
                  "am_crash|(ActivityManager|am_(kill|proc_died|proc_start)).*tropotab|lowmemorykiller' | grep -v 'avc: ' | tail -%d" % n,
                  check=False) + how

    def ask(self, path, body=None, data=None, headers=None, raw=False, code=200, method=None):
        h = {"X-Tropo": "1", "Cookie": "tab=" + self.key, "Host": "127.0.0.1"}
        if body is not None:
            data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
        h.update(headers or {})
        q = urllib.request.Request("http://127.0.0.1:%d%s" % (PORT, path), data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(q, timeout=120) as r:
                got, out = r.status, r.read()
        except urllib.error.HTTPError as e:
            got, out = e.code, e.read()
        if got != code:
            raise AssertionError("%s: %d, %s" % (path, got, out[:400]))
        return out if raw else json.loads(out)

    def until(self, get, ok, s=60, what=""):
        end = time.monotonic() + s
        while True:
            v = get()
            if ok(v):
                return v
            if time.monotonic() > end:
                raise AssertionError("%s: still %s" % (what, json.dumps(v)[:900]))
            time.sleep(0.5)


def works(d, radio):
    """What the app does, asked as its window asks"""
    import test_tab as t
    from PIL import Image

    def step(name):
        print("%6.1f s  %s" % (time.monotonic() - t0, name), flush=True)
    t0 = time.monotonic()
    assert "<title>Tropo Tab</title>" in d.ask("/", raw=True).decode()
    for path in ("/tab.js", "/tab.css", "/map.js", "/3d", "/3d/app.js", "/sea3d.css", "/icon.png", "/fish.json", "/fish/snapper.webp", "/maps/north-island.topo"):
        assert len(d.ask(path, raw=True)) > 100, path
    v = d.ask("/api/tab")
    step("the page; %s, Android %s, %s" % (v["about"]["model"], v["about"]["android"], v["about"]["abi"]))
    # The topo map's detail, read where it lies in the app's own file: the land's, the sea's and DOC's tracks; and the heights, which are the tablet's own and not the Pi's
    for of in ("land", "sea", "tracks"):
        m, b = d.ask("/tab/detail/%s.json" % of), d.ask("/tab/detail/%s?c=places" % of, raw=True)
        assert len(m["levels"]) > 2 and len(b) == m["places"]["bytes"] + 4, (of, m["places"], len(b))
    assert len(d.ask("/maps/north-island.topo", raw=True)) > 7000000
    step("the topo map's detail out of the app: the land's, the sea's, DOC's tracks and the heights, made on %s" % m["made"])
    # How gravity leans, for Star fix, the same way: New Zealand's own map in Hamilton, the world's in Kathmandu
    for lat, lon, step_ in ((-37.787, 175.283, 60), (27.71, 85.32, 300)):
        b = d.ask("/star/lean?lat=%s&lon=%s" % (lat, lon), raw=True)
        assert b[:8] == b"LEANMAP1" and int.from_bytes(b[24:28], "little") == step_ and len(b) == 32 + 2 * int.from_bytes(b[8:12], "little") * int.from_bytes(b[12:16], "little"), (lat, lon, b[:32])
    step("how gravity leans, out of the app: New Zealand's map and the world's")
    # What the page of LilyGO's radios says of the USB port, asked of Android itself: none of those, and nothing else but the pretend cable
    v = d.ask("/api/tab/boards")
    assert {o["product"] for o in v["others"]} <= {"a DM-32UV programming cable"} and len(v["boards"]) == 5 and not any(b["cable"]["in"] for b in v["boards"]) and v["job"] is None, v
    d.ask("/api/status", headers={"Cookie": "tab=nobody"}, code=403, raw=True)

    if radio:
        up = d.until(lambda: d.ask("/api/status"), lambda s: (s["bridge"].get("gps") or {}).get("state") == "up to date", 120, "the radio")
        g = up["bridge"]["gps"]
        step("the bridge, in a process of its own, has the radio: %s, %d points" % (g["radio"]["board"], g["summary"]["points"]))
        now = d.until(lambda: d.ask("/api/gps/now"), lambda n: n["live"], 30, "where the radio is")
        step("where the radio is: %.5f, %.5f" % (now["fix"]["lat"], now["fix"]["lon"]))
        d.ask("/api/bridge/stop", {})
        b = d.ask("/api/status")["bridge"]
        assert b.pop("service") == "inactive" and not set(b) - {"gps"} and "radio" not in b.get("gps", {}), b       # (gps: the tablet's own)
        assert ":radio" not in sh("ps -A | grep tropotab", check=False)
        d.ask("/api/bridge/start", {})
        up = lambda: d.until(lambda: d.ask("/api/status"), lambda s: (s["bridge"].get("gps") or {}).get("state") == "up to date", 120, "the radio again")
        up()
        step("the bridge stopped, its process gone, and started again")
    own_gps(d, radio)
    step("where the tablet's own GPS says it is, put before the radio's and after it again")
    if radio:
        # Tropo's newest build, which the app fetched from GitHub by itself, and that onto the (simulated) radio: its codeplug
        # backed up first, the loader into its memory, every sector of the flash that differs
        d.ask("/api/firmware/check", {})
        fw = d.until(lambda: d.ask("/api/firmware"), lambda f: not f["check"]["running"] and (f["builds"] or f["state"]["error"]), 240,
                     "a build of the firmware")
        if fw["builds"]:
            b = fw["builds"][0]
            step("the radio's newest firmware fetched from GitHub: %s" % b["tag"])
            image = d.ask("/firmware/%s/%s" % (b["tag"], b["file"]), raw=True)
            radio.builds[hashlib.sha256(image).hexdigest()] = (len(image), b["git"])
            d.ask("/api/firmware/install", {"tag": b["tag"]})
            j = d.until(lambda: d.ask("/api/radio/job")["job"], lambda j: j["kind"] == "update" and not j["running"], 600, "the install")
            assert j["error"] is None and j["result"]["git"] == b["git"], j
            assert radio.flash["progmem"][0xC000:0xC000 + len(image)] == image and radio.restarts == 1
            step("and installed on the simulated radio: %d KB, checked, and it restarted with it" % (len(image) // 1024))
            time.sleep(1)
            up()
            assert d.ask("/api/codeplug")["backups"], "no backup before it"
            first = d.ask("/api/cpedit")["model"]["channels"][0]
            d.ask("/api/cpedit/channel", dict(first, name="Tab test"))
            d.ask("/api/cpedit/write", {})
            j = d.until(lambda: d.ask("/api/radio/job")["job"], lambda j: j["kind"] == "cpwrite" and not j["running"], 120, "the codeplug")
            assert j["error"] is None, j
            time.sleep(1)
            up()
            assert d.ask("/api/cpedit")["model"]["channels"][0]["name"] == "Tab test"
            step("a channel renamed in the codeplug, and that written to the radio")
        else:
            step("no build of the firmware from GitHub here: " + fw["state"]["error"])

    # The C library: Codec2, WebP, the filters; Android's own decoder
    rec = d.ask("/api/memos", **t.form("audio", "a.wav", t.tone(), "audio/wav"))["recording"]
    d.ask("/api/memos/rec/%s/packet" % rec["id"], {"to": "", "mode": "1300"})
    if d.a.m4a:
        with open(d.a.m4a, "rb") as f:
            r = d.ask("/api/memos", **t.form("audio", "a.m4a", f.read(), "audio/mp4"))["recording"]
        assert abs(r["ms"] - 2000) < 300, r
        step("an .m4a read by Android, %d ms" % r["ms"])
    step("a memo, to Codec2")

    pid = d.ask("/api/photos", **t.form("photo", "a.jpg", t.photo(), "image/jpeg"))["id"]
    im = Image.open(io.BytesIO(d.ask("/photos/%s/sstv.png?mode=robot36" % pid, raw=True)))
    assert im.size == (320, 240), im.size
    d.ask("/api/settings", {"callsign": "ZL1ABC", "send_via": "card", "countdown": 0})
    d.ask("/api/tone", {})
    s = d.until(lambda: d.ask("/api/status")["sender"], lambda s: s["state"] in ("done", "error"), 40, "the tone")
    assert s["state"] == "done", s
    step("a picture drawn; a test tone out of the tablet (%s)" % s.get("card"))

    # A PDF's pages by Android's own renderer
    adb_put(pdf(), "files/data/nzart/files/Plan-2026.pdf")
    assert d.ask("/tab/pdf/Plan-2026.pdf", raw=True).count(b"<img") == 2
    im = Image.open(io.BytesIO(d.ask("/tab/pdf/Plan-2026.pdf/2.png", raw=True))).convert("RGB")
    assert im.getpixel((im.width // 2, im.height // 2))[2] > 150, im.getpixel((im.width // 2, im.height // 2))
    step("a PDF's page, %d x %d" % im.size)

    # Listening: another process, with the tablet's microphone when a headset is in (an emulator has none: it says so)
    d.ask("/api/rx/start", {})
    rx = d.until(lambda: d.ask("/api/status")["rx"], lambda r: r["service"] == "active" and r.get("state") in ("listening", "no sound card"), 60, "listening")
    d.ask("/api/rx/stop", {})
    step("the SSTV receiver in its own process: " + rx["state"])

    # The T-Deck's card in the tablet's slot (a small one, made here): the sea floor, and the aerial photos as close in as this one has room for
    slot = [v for v in sh("ls /storage").split() if re.match(r"^[0-9A-F]{4}-[0-9A-F]{4}$", v)]
    if slot:
        with tempfile.TemporaryDirectory() as tmp:
            t.card(tmp)
            adb("push", os.path.join(tmp, "maps"), "/storage/%s/" % slot[0])
        d.until(lambda: d.ask("/api/tab")["maps"]["cards"], lambda c: c and c[0]["sea"] and c[0]["aerial"], 30, "the card")
        for kind in ("sea", "aerial"):
            d.ask("/api/tab/load", {"kind": kind})
            v = d.until(lambda: d.ask("/api/tab")["maps"]["load"], lambda v: not v["running"], 60, "the map from the card")
            assert v["error"] is None and v["done"] == v["total"], v
        m = d.ask("/api/maps")
        assert m["sea"]["zmax"] == 12 and (m["aerial"]["zmax"], m["aerial"]["files"]) in ((13, 2), (16, 4)), m
        assert d.ask("/maps/aerial/%s/12/4042/2487" % m["aerial"]["v"], raw=True)[:2] == b"\xff\xd8"
        step("the T-Deck's card read in the slot: the sea floor, and the photos up to zoom %d" % m["aerial"]["zmax"])
    else:
        step("no memory card here")

    # Other devices
    v = d.ask("/api/tab/set", {"others": True})
    assert v["others"]["on"] and len(v["others"]["code"]) == 6
    d.ask("/api/tab/set", {"others": False})
    step("open to other devices at %s, and closed again" % " ".join(v["others"]["addresses"]))
    print(sh("dumpsys meminfo | grep -m4 tropotab", check=False), flush=True)
    # Killed by Android, or stopped, and opened again: sooner than the first time, with all it had
    sh("am force-stop " + APP)
    mine("rm -f files/run/pass")
    t = time.monotonic()
    d.start()
    assert d.ask("/api/memos")["recordings"] and d.ask("/api/status")["settings"]["callsign"] == "ZL1ABC"
    if radio:
        up()
    step("closed and opened again: the page was there after %.0f s, and all as it was" % (time.monotonic() - t))

    # Tropo Chat: Android lets it have its port, and says where a packet for everybody goes. (Nobody else is on an emulator's network)
    d.ask("/api/chat", {"text": "Kia ora \u2615", "who": "Kim"})
    j = d.ask("/api/chat")
    assert j["why"] is None and [(p["who"], p["what"], p["text"], p["mine"]) for p in j["posts"]] == [("Kim", "tablet", "Kia ora \u2615", True)], j
    locks = re.findall(r"tropotab:chat", sh("dumpsys wifi", check=False, timeout=120))
    step("Tropo Chat: written and read%s" % (", and Android lets in what is sent to everybody" if locks else ""))

    # The camera, last: the emulator's pretend one has been seen to take the whole emulator with it
    for side in ("back", "front") if d.ask("/api/camera?again=1")["camera"]["kind"] else ():
        step(camera(d, side))
    if not d.ask("/api/camera")["camera"]["kind"]:
        step("no camera here: " + d.ask("/api/camera")["camera"]["why"])
    cams = list(d.ask("/api/tab/star")["cams"])
    under_the_sky(d, [lambda side=side: stars(d, side) for side in cams], step)


def under_the_sky(d, tries, step):
    """What Star fix does with a camera, last of all: the emulator's pretend one has been seen to take the whole emulator with it"""
    sh("pm grant %s android.permission.CAMERA" % APP, check=False)
    for what in tries:
        try:
            step(what())
        except Exception:
            try:
                alive = sh("getprop sys.boot_completed", timeout=30).strip() == "1"
            except Exception:
                alive = False
            if alive:
                raise
            print("The emulator went, as it has before with its pretend camera: Star fix's looks weren't tried to the end", flush=True)
            return False
    return True


def own_gps(d, radio):
    """The tablet's own satellite receiver, which on an emulator is told where it is: off the Mercury Islands"""
    sh("cmd location set-location-enabled true; settings put secure location_mode 3", check=False)
    d.ask("/api/tab/position", {"first": "tablet"})

    def look():
        d.ask("/api/status")                    # (it is on while somebody looks)
        return d.ask("/api/tab/position")
    v = d.until(look, lambda v: v["uses"] == "tablet", 90, "the tablet's own position")
    assert v["uses"] == "tablet" and v["tablet"]["has"] and v["tablet"]["on"], v

    # (it begins somewhere of the emulator's own; told to be elsewhere it goes there, if the emulator does)
    def moved():
        adb("emu", "geo", "fix", "175.9021", "-36.7712", "5", "9")
        d.ask("/api/status")
        return d.ask("/api/gps/now")
    try:
        f = d.until(moved, lambda f: f["live"] and abs(f["fix"]["lat"] + 36.7712) < 1e-3 and abs(f["fix"]["lon"] - 175.9021) < 1e-3, 40, "")
    except AssertionError:
        print("The emulator stays where it was, wherever it is told to be", flush=True)
        f = moved()
    v = d.ask("/api/tab/position")
    assert f["live"] and v["uses"] == "tablet", (f, v)
    print("The tablet's own GPS: %s, at %.4f, %.4f" % ({k: v["tablet"][k] for k in ("chip", "seen", "used", "acc", "ran_s")}, f["fix"]["lat"], f["fix"]["lon"]), flush=True)
    # What the GPS status page has of it: a fix, how long it took, and each satellite that the emulator has in its sky
    own = lambda: next(r for r in d.ask("/api/gps/status?who=tablet")["receivers"] if r["who"] == "tablet")                       # noqa: E731
    r = d.until(own, lambda r: r["fix"] and r["stars"] and "held_s" in r, 30, "its satellites")
    assert r["fix"] and r["word"].endswith("ix") and r["where"]["lat"] and "held_s" in r and r["off_m"] > 0, r
    assert all(len(s) == 6 and s[0] in "GRECJS" and -1 <= s[2] <= 90 and -1 <= s[3] < 360 and s[5] in (0, 1) for s in r["stars"]), r["stars"]
    print("Its status: %s, %d used of %d, %d told of: %s" % (r["word"], r["used"], r["heard"], len(r["stars"]), {k: r[k] for k in ("off_m", "hdop", "vdop", "first_s", "held_s", "name") if k in r}), flush=True)
    print("   ", r["stars"][:6], flush=True)
    d.ask("/api/tab/position", {"first": "radio"})
    if radio:
        v = d.until(lambda: d.ask("/api/tab/position"), lambda v: v["uses"] == "radio", 40, "the radio's again")
        assert v["uses"] == "radio", v
        t0 = time.monotonic()                   # and nobody needs it now, nor looks at it: it goes off by itself
        d.until(lambda: d.ask("/api/tab/position"), lambda v: not v["tablet"]["running"], 40, "the tablet's own, which nobody needs")
        print("It went off by itself after %.0f s" % (time.monotonic() - t0), flush=True)


def stars(d, side):
    """Star fix's own way with a camera (Stars.java): set by hand, some pictures laid on top of one another, what the tilt chip felt meanwhile, and when that was"""
    from PIL import Image
    cam, t0 = d.ask("/api/tab/star")["cams"][side], time.monotonic()
    d.ask("/api/tab/star", {"op": "open", "side": side})
    opened = time.monotonic() - t0
    try:
        said = []
        for ns, frames in ((2e7, 3), (1.2e8, 4)):
            d.ask("/api/tab/star", {"op": "set", "ns": min(ns, cam["exp"][1]) if cam["manual"] else 0, "iso": max(cam["iso"][0], min(cam["iso"][1], 200)) if cam["manual"] else 0, "near": 0})
            before = float(sh("date +%s"))
            r = d.ask("/api/tab/star", {"op": "look", "frames": frames, "most": 25000, "lit": True, "id": "practice", "n": 0})
            assert (r["w"], r["h"]) == (cam["w"], cam["h"]) and r["frames"] == frames, r
            assert r["n"] >= 3 and 9 < sum(v * v for v in r["felt"]) ** 0.5 < 10.7, r              # (an emulator's tilt chip feels as much as a real one)
            assert abs(r["ms"] / 1000 - before) < 60 and 0 < r["mean"] < 256, (r, before)
            raw = d.ask("/star/%d.raw" % r["turn"], raw=True)
            assert len(raw) == 2 * r["w"] * r["h"], len(raw)
            said.append("%d looks of %.0f ms at ISO %s in %.0f ms, the tilt chip read %d times (%s, %.3f apart), grey %.0f, rows of %d for %d, lean %s, here %.0f ms after its time%s" % (
                r["frames"], r["exp"] / 1e6, r["iso"], r["took"], r["n"], " ".join("%.2f" % v for v in r["felt"]), r["jump"], r["mean"], r["stride"], r["w"], r["lean"], r["late"], ", which is when it ended" * r["ends"]))
        photo = Image.open(io.BytesIO(d.ask("/star/practice/0.jpg", raw=True)))
        assert sorted(photo.size) == sorted((r["w"], r["h"])), photo.size
        now = d.ask("/api/tab/star", {"op": "now", "ms": 500})
        assert now["felt"], now
    finally:
        d.ask("/api/tab/star", {"op": "close"})
    return "for the stars, the %s camera (%s, up to %s s, ISO to %s): open in %.1f s; %s" % (side, "set by hand" if cam["manual"] else "sets itself", cam.get("exp") and cam["exp"][1] / 1e9, cam.get("iso") and cam["iso"][1], opened, "; ".join(said))


def practice(d):
    """Star fix's practice from end to end, in Android's own browser part: the emulator's tilt chip is told that the tablet lies on its back, is turned and is lifted, as the page asks"""
    def felt(x, y, z=9.78):
        adb("emu", "sensor", "set", "acceleration", "%.3f:%.3f:%.3f" % (x, y, z))

    d.ask("/api/tab/star", {"op": "open", "side": "front"})
    felt(0.1, -0.05)
    try:
        d.until(lambda: d.ask("/api/tab/star", {"op": "now", "ms": 200}), lambda v: v.get("felt") and v["felt"][2] > 9, 15, "the tilt chip as it was told")
    except AssertionError as e:
        return "the practice of a star fix wasn't tried: this emulator's tilt chip can't be told how it lies (%s)" % str(e)[:120]
    finally:
        d.ask("/api/tab/star", {"op": "close"})
    p, t0, last, said = Page("/"), time.monotonic(), "", []
    p.run("go('s-star'); new Promise(r => setTimeout(r, 2500))")
    p.run("(() => { const o = document.getElementById('sf-o-long'); o.value = '4'; o.onchange({ target: o }); for (const q of ['#sf-level [data-v=high]', '#sf-side [data-v=front]', '#sf-try']) document.querySelector(q).click(); })()")
    p.run("new Promise(r => setTimeout(r, 1000))")
    while True:
        busy, say, n, dots = p.run("[tropoStar.busy, ...['sr-say', 'sr-n', 'sr-dots'].map(i => document.getElementById(i).textContent)]")
        if not busy:
            break
        assert not say.startswith("No fix") and time.monotonic() - t0 < 300, (p.run("document.getElementById('star-run').innerText"), said, p.said[-5:])
        if n != last and re.match("Turn it|Put the book|Take the book", say):
            last = n
            said.append(say)
            felt(1.3, -0.9, 9.4)                    # hands
            time.sleep(0.8)
            felt(0.1 + 0.85 * ("long side" in say), -0.05 + 0.85 * ("camera end" in say))
        time.sleep(0.4)
    r = json.loads(p.run("JSON.stringify(tropoStar.state().shown.f)"))
    km = p.run("StarFix.kmBetween(tropoStar.state().shown.f.result, { lat: -36.8333, lon: 175.7 })")
    text = p.run("document.getElementById('sf-card').innerText")
    d.shot("star")
    p.run("go('s-sum')")
    assert km < 4 and r["result"]["photos"] >= 6 and "Practice done" in text, (km, text)
    assert not [x for x in p.said if re.search(r"starfix|tab-star", x)], p.said
    return "a star fix practised in %.0f s, turned and lifted as it asked: %.1f km from where the made-up sky was, within %.1f; the stars of a photo named in %s ms; %s" % (
        time.monotonic() - t0, km, r["result"]["within"], "/".join(str(x["worked"]) for x in r["shots"]), re.search(r"The camera took .*? a second", text).group())


def way_round(live, photo):
    """Which of the eight ways round the live picture is likest the photo: (how far it is to be turned to the right, whether it
    is left for right), and how like that is, 1 at most"""
    import numpy as np

    def small(im):
        v = np.asarray(im.convert("L").resize((40, 40)), float)
        return (v - v.mean()) / (v.std() + 1e-6)
    a, b = small(photo), small(live)
    like = {(90 * k, m): float((np.rot90(b[:, ::-1] if m else b, -k) * a).mean()) for k in range(4) for m in (False, True)}
    best = max(like, key=like.get)
    return best, like[best]


def camera(d, side):
    """What one of the cameras sees, picture after picture, and a photo with the live view on: both the same way up"""
    from PIL import Image
    d.ask("/api/tab/set", {"camera": side})
    cam = d.ask("/api/camera")["camera"]
    at = ["0"]

    def live():
        q = urllib.request.Request("http://127.0.0.1:%d/camera/live.jpg?after=%s" % (PORT, at[0]), headers={"X-Tropo": "1", "Cookie": "tab=" + d.key})
        try:
            with urllib.request.urlopen(q, timeout=60) as r:
                data = r.read()
                at[0] = r.headers.get("X-Live") if r.status == 200 else at[0]
                return data if r.status == 200 else None
        except urllib.error.HTTPError as e:
            raise AssertionError("the live view: %s" % e.read()[:400])
    t = time.monotonic()
    first = d.until(live, bool, 30, "the live view of " + cam["name"])
    opened, t, n = time.monotonic() - t, time.monotonic(), 0
    while n < 20 and time.monotonic() - t < 20:
        first = live() or first
        n += 1
    each = (time.monotonic() - t) / n
    seen = Image.open(io.BytesIO(first))
    t = time.monotonic()
    cid = d.ask("/api/camera/take", {})["id"]
    took = time.monotonic() - t
    data = d.ask("/camera/%s.jpg" % cid, raw=True)
    photo = Image.open(io.BytesIO(data))
    d.until(live, bool, 20, "the live view after a photo")
    way, like = way_round(seen, photo)
    if d.a.print:
        d.said(side + "-live", first)
        d.said(side + "-photo", data)
    # (the front one's as one sees oneself in a mirror; its photo isn't. A scene that says too little of its way up proves nothing)
    assert like < 0.6 or way == (0, side == "front"), (side, way, like)
    assert (seen.width > seen.height) == (photo.width > photo.height), (seen.size, photo.size)
    return "%s: open in %.1f s, a picture of %d x %d each %.0f ms (%d KB), a photo of %d x %d in %.1f s; the live view to it: %s, like %.2f" % (
        cam["name"], opened, *seen.size, each * 1000, len(first) // 1024, *photo.size, took, way, like)


def pdf():
    """Two pages: one white with a red square on it, one blue"""
    from PIL import Image
    b, one = io.BytesIO(), Image.new("RGB", (400, 560), (255, 255, 255))
    one.paste((200, 0, 0), (100, 100, 300, 300))
    one.save(b, "PDF", save_all=True, append_images=[Image.new("RGB", (400, 560), (0, 0, 200))])
    return b.getvalue()


def adb_put(data, where):
    """A file into the app's own folder"""
    folder = os.path.dirname(where)
    with open("/tmp/put", "wb") as f:
        f.write(data)
    adb("push", "/tmp/put", "/data/local/tmp/put")
    sh("chmod 644 /data/local/tmp/put")
    mine("mkdir -p %s && cp /data/local/tmp/put %s" % (folder, where))


class Page:
    """The window's page through Android's own browser part (Chrome's DevTools over adb: a debug build lets it): says run(),
    and what the page complained of"""
    open = []                   # every connection there is: one that is only dropped stays until Python next tidies up

    @classmethod
    def let_go(cls):
        """Nobody looks at the window from outside any more: for as long as anybody does, Android's browser part keeps the screen on"""
        while cls.open:
            cls.open.pop().close()

    def __init__(self, path="/"):
        import websocket
        name = re.findall(r"@(webview_devtools_remote_\d+)", sh("cat /proc/net/unix"))[-1]
        adb("forward", "tcp:19222", "localabstract:" + name)
        self.make, self.n, self.said = websocket.create_connection, 0, []
        self.to(path)

    def to(self, path):
        """The window whose page is there, once it has come (the hidden one that Android hands a new window's address to is in
        its list for a moment too)"""
        end, seen = time.monotonic() + 60, None
        while True:
            try:
                with urllib.request.urlopen("http://127.0.0.1:19222/json", timeout=20) as r:
                    seen = json.load(r)
                for t in seen:
                    if t["type"] == "page" and re.sub(r"[#?].*", "", re.sub(r"^\w+://[^/]+", "", t["url"])) == path:
                        self.ws = self.make(t["webSocketDebuggerUrl"], suppress_origin=True, timeout=90)
                        self.open.append(self.ws)
                        self.call("Runtime.enable")
                        self.call("Log.enable")
                        if self.run("location.pathname + ' ' + document.readyState") == path + " complete":
                            return
            except Exception as e:                      # gone again already, or not there yet
                seen = "%s (%s)" % (seen, e)
            if time.monotonic() > end:
                raise AssertionError("no window with %s: %s" % (path, seen))
            time.sleep(1)

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise AssertionError("%s: %s" % (method, m["error"]))
                return m["result"]
            if m.get("method") == "Runtime.exceptionThrown":
                e = m["params"]["exceptionDetails"]
                self.said.append("%s %s" % (e.get("text"), (e.get("exception") or {}).get("description", ""))[:500])
            elif m.get("method") == "Log.entryAdded" and m["params"]["entry"]["level"] == "error":
                self.said.append("%s %s" % (m["params"]["entry"]["text"], m["params"]["entry"].get("url", ""))[:300])

    def run(self, js):
        r = self.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True, userGesture=True)
        if "exceptionDetails" in r:
            raise AssertionError("%s: %s" % (js[:80], (r["exceptionDetails"].get("exception") or {}).get("description")))
        return r["result"].get("value")


def tap(text):
    """A button of Android's, or of the app's own (not the page's), by what is on it"""
    sh("uiautomator dump /sdcard/u.xml", check=False)
    m = re.search(r'text="%s"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"' % re.escape(text), sh("cat /sdcard/u.xml", check=False), re.I)
    assert m, "no button says " + text
    x0, y0, x1, y1 = map(int, m.groups())
    sh("input tap %d %d" % ((x0 + x1) // 2, (y0 + y1) // 2))


def yes_to_android(s=30):
    """Android's own question answered with yes: the button that says so, by what Android calls it, or by its words (they are other ones in each Android)"""
    end, seen = time.monotonic() + s, ""
    while time.monotonic() < end:
        sh("uiautomator dump /sdcard/u.xml", check=False)
        seen = sh("cat /sdcard/u.xml", check=False)
        nodes = re.findall(r"<node [^>]*>", seen)
        for want in (r'resource-id="android:id/button1"', r'text="(Start now|Start recording|Share screen|Share entire screen|Start|Next|Continue)"'):
            for n in nodes:
                m = re.search(want, n, re.I) and re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
                if m and 'enabled="false"' not in n:
                    x0, y0, x1, y1 = map(int, m.groups())
                    said = re.search(r'text="([^"]*)"', n).group(1)
                    sh("input tap %d %d" % ((x0 + x1) // 2, (y0 + y1) // 2))
                    return said
        time.sleep(1)
    raise AssertionError("no such question: " + " | ".join(re.findall(r'text="([^"]+)"', seen))[:600])


def film(d):
    """The screen recorded with the button at the top: Android asks, over the page; it goes on over another page, and is a film that can be asked for in parts"""
    p = Page("/")
    p.run("document.getElementById('cap-b').click()")
    time.sleep(1)
    p.run("document.getElementById('cap-film').click()")
    said = yes_to_android()
    d.until(lambda: json.loads(p.run("TropoTab.recording()")), lambda v: v.get("on"), 30, "the recording")
    p.run("go('s-more')")
    time.sleep(3)
    p.run("go('s-sum')")
    time.sleep(3)
    assert "Stop" in p.run("document.getElementById('cap-b').innerText"), p.run("document.getElementById('cap-b').innerText")
    d.shot("recording")
    p.run("document.getElementById('cap-b').click()")
    v = d.until(lambda: json.loads(p.run("TropoTab.recording()")), lambda v: not v.get("on"), 20, "the recording's end")
    assert v.get("last"), v
    at = "/screen/" + v["last"].replace(" ", "%20")
    data = d.ask(at, raw=True)
    assert data[4:8] == b"ftyp" and b"moov" in data and b"avc1" in data and len(data) > 20000, (len(data), data[:40])
    assert len(d.ask(at, headers={"Range": "bytes=100-199"}, raw=True, code=206)) == 100
    time.sleep(2)
    wide = p.run("(v => v && [v.videoWidth, v.videoHeight, v.duration])(document.querySelector('#cap-view video'))")
    d.shot("recorded")
    d.ask("/api/tab/screen", {"delete": v["last"]})
    p.run("document.getElementById('cv-x').click()")
    # And a picture of it
    p.run("window.took = null; (f => { tropoTab.pictured = (n, e) => { took = [n, e]; }; })()")
    p.run("TropoTab.screenshot()")
    n, e = d.until(lambda: p.run("took"), bool, 20, "the screenshot")
    assert n, e
    from PIL import Image
    im = Image.open(io.BytesIO(d.ask("/screen/" + n.replace(" ", "%20"), raw=True)))
    assert im.width > 500 and len(im.convert("RGB").resize((60, 60)).getcolors(3600)) > 20, im.size
    d.ask("/api/tab/screen", {"delete": n})
    assert d.ask("/api/tab/screen")["files"] == []
    p.run("location.reload()")
    time.sleep(3)
    return 'the screen recorded, with "%s" to Android\'s question: %d KB, %s as the page plays it; and a screenshot of %d x %d' % (said, len(data) // 1024, wide, *im.size)


def in_front():
    """The window that has the screen: "ActivityRecord{... u0 app/.Window t12}" """
    return sh("dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity'", check=False).strip()


def heard(d, g):
    """Tropo's own sounds (Sfx.java), each by its own way: a tap and a message at once, a warning once Android has said that it goes to the tablet's own speaker"""
    def last(name, went):
        v = d.until(lambda: json.loads(g.run("TropoTab.sounded()")), lambda v: v.get("name") == name, 20, "the sound " + name)
        assert v["went"] == went, v
    g.run("go('s-fw'); TropoTab.sounds(true, true, true, 70)")
    time.sleep(3)
    for name, kind, went in (("tab", 0, "pool"), ("mail", 1, "pool"), ("storm", 2, "speaker")):
        g.run("TropoTab.sound('%s', %d, 1, false)" % (name, kind))
        last(name, went)
    g.run("TropoTab.sounds(false, true, true, 70); TropoTab.sound('deny', 0, 1, false)")
    last("deny", "switched off")
    g.run("TropoTab.sounds(true, true, true, 70)")
    print("Its sounds: a tap, a message and a warning, each by its own way", flush=True)


def hands(d, g):
    """What passes between the page and Android around it: files saved, a window over the page, the microphone, the picker of
    files, Android's back and home buttons"""
    heard(d, g)
    def saved():
        return sh("ls /sdcard/Download", check=False).split()

    # A track, saved as a browser downloads one
    g.run("go('s-gps')")
    g.run("document.querySelector('a[href=\"/gps/all.gpx\"]').click()")
    got = d.until(saved, lambda n: any(x.endswith(".gpx") for x in n), 30, "the GPX in Downloads")
    print("Saved in Downloads: %s" % " ".join(got), flush=True)
    # A PDF: its pages in a window over the page, and its file kept by that window's Save. (NZART's own files first: when the
    # last of them has come, what isn't on its list goes from that folder, and this test's PDF isn't)
    d.until(lambda: d.ask("/api/nzart"), lambda v: v["fetched"] or v["error"], 240, "NZART's files")
    adb_put(pdf(), "files/data/nzart/files/Plan-2026.pdf")
    g.run("void window.open('/tab/pdf/Plan-2026.pdf', '_blank')")
    p = Page("/tab/pdf/Plan-2026.pdf")
    d.until(lambda: p.run("document.images.length && document.images[0].naturalWidth"), bool, 30, "the PDF's first page")
    time.sleep(3)
    d.shot("pdf")
    tap("Save")
    d.until(saved, lambda n: "Plan-2026.pdf" in n, 20, "the PDF in Downloads")
    assert sh("head -c 4 /sdcard/Download/Plan-2026.pdf") == "%PDF"
    sh("input keyevent 4")
    d.until(in_front, lambda w: "MainActivity" in w, 20, "back from the PDF")
    # RadioFoundry's editor opens in one too, and gives the cable back when it is closed
    d.ask("/api/firmware/check", {})
    if d.until(lambda: d.ask("/api/firmware"), lambda f: not f["check"]["running"] and (f["editor"] or f["state"]["error"]), 240, "the editor")["editor"]:
        g.run("void window.open('/editor/codeplug/', '_blank')")
        e = Page("/editor/codeplug/")
        time.sleep(8)
        d.shot("editor")
        said = [x for x in e.said if "Error" in x]
        assert not said, said
        sh("input keyevent 4")
        d.until(in_front, lambda w: "MainActivity" in w, 20, "back from the editor")
        print("RadioFoundry's editor opened in its own window, and closed", flush=True)
    # A memo spoken into the tablet. (An emulator without a sound card hears nothing at all: then the panel says so of it)
    g.run("go('s-msg'); mSeg('voice'); window.said = []; { const was = toast; window.toast = t => { said.push(t); was(t); }; } 0")
    n = len(d.ask("/api/memos")["recordings"])
    g.run("document.getElementById('tab-rec').click()")
    d.until(lambda: g.run("document.getElementById('tab-rec').textContent"), lambda t: re.match(r"Stop: [3-9]", t), 40, "recording")
    d.shot("recording")
    g.run("document.getElementById('tab-rec').click()")
    r = d.until(lambda: [d.ask("/api/memos")["recordings"], g.run("said")], lambda r: len(r[0]) > n or r[1], 30, "the recording kept")
    assert len(r[0]) > n or r[1] == ["That recording is silent"], r[1]
    print("Recorded by the page: %s" % ("%s, %d ms" % (r[0][0]["name"], r[0][0]["ms"]) if len(r[0]) > n else "three seconds of silence"), flush=True)
    # A photo picked: Android's own picker comes, and going back from it leaves the page as it was
    g.run("go('s-send'); document.getElementById('file').click()")
    print("The picker: %s" % d.until(in_front, lambda w: "MainActivity" not in w and "u0" in w, 20, "Android's picker"), flush=True)
    time.sleep(2)
    d.shot("picker")
    sh("input keyevent 4")
    d.until(in_front, lambda w: "MainActivity" in w, 20, "back from the picker")
    # Android's back button: a page under another goes to that, that to the Summary, and from there the app goes to the back,
    # running on; opened again it is where it was
    g.run("go('s-plan')")
    for want in ("s-more", "s-sum"):
        sh("input keyevent 4")
        d.until(lambda: g.run("cur"), lambda c: c == want, 10, "back to " + want)
    sh("input keyevent 4")
    d.until(in_front, lambda w: "tropotab" not in w, 20, "out of the way")
    time.sleep(5)
    assert d.ask("/api/status")["bridge"]["service"] == "active"
    assert "isForeground=true" in sh("dumpsys activity services " + APP)
    sh("am start -W -n %s/tropo.tab.MainActivity" % APP)
    d.until(in_front, lambda w: "MainActivity" in w, 20, "in front again")
    assert g.run("cur") == "s-sum"
    print("Back, away and here again: the bridge ran on", flush=True)


def claude_in(d, g):
    """Claude let in (claude.py): by a door of its own on the tablet's Wi-Fi, with the code; what it asks for waits for a finger on the tablet; and it sees Tropo's own window, but
    nothing while another app is in front"""
    from PIL import Image
    assert g.run("typeof TropoTab.claude") == "function"
    v = d.ask("/api/tab/claude", {"on": 30, "sees": {"screen": True}})
    assert re.fullmatch(r"\d{6}", v["code"]) and v["addresses"], v
    adb("forward", "tcp:18081", "tcp:8081")

    def door(path, body=None, form=None, cookie=None):
        c = http.client.HTTPConnection("127.0.0.1", 18081, timeout=100)
        h = {"X-Tropo": "1", "Content-Type": "application/x-www-form-urlencoded" if form else "application/json"}
        if cookie:
            h["Cookie"] = "claude=" + cookie
        c.request("POST" if form or body is not None else "GET", path, form or (None if body is None else json.dumps(body)), h)
        r = c.getresponse()
        out = r.status, r.read(), r.headers
        c.close()
        return out
    assert door("/api/status")[0] == 401
    s, _, h = door("/tab/door", form="code=" + v["code"])
    me = re.search(r"claude=([^;]+)", h["Set-Cookie"]).group(1)
    assert s == 303 and door("/api/status", cookie=me)[0] == 200
    s, data, _ = door("/tab/claude/screen.jpg", cookie=me)
    assert s == 200, (s, data[:300])
    im = Image.open(io.BytesIO(data))
    assert max(im.size) <= 1280 and min(im.size) > 250 and len(im.convert("RGB").resize((60, 60)).getcolors(3600)) > 10, im.size
    # A message to everybody: not before somebody has said yes to it, in the box that comes up over the page
    got = {}
    t = threading.Thread(target=lambda: got.update(r=door("/api/chat", {"text": "From Claude", "who": "Claude"}, cookie=me)))
    t.start()
    d.until(lambda: g.run("!document.getElementById('cw-ask').hidden && !document.getElementById('cw-yes').disabled && document.getElementById('cw-what').innerText"), bool, 30, "its question")
    d.shot("claude")
    assert "From Claude" not in json.dumps(d.ask("/api/chat")["posts"])
    g.run("document.getElementById('cw-yes').click()")
    t.join(90)
    assert got["r"][0] == 200 and "From Claude" in json.dumps(d.ask("/api/chat")["posts"]), got
    # Android's settings over it
    sh("am start -a android.settings.SETTINGS")
    d.until(in_front, lambda w: "tropotab" not in w and "u0" in w, 20, "Android's settings")
    s, data, _ = d.until(lambda: door("/tab/claude/screen.jpg", cookie=me), lambda r: r[0] != 200, 20, "no picture of another app's")
    assert s == 409 and b"in front" in data, (s, data[:300])
    sh("am start -W -n %s/tropo.tab.MainActivity" % APP)
    d.until(in_front, lambda w: "MainActivity" in w, 20, "in front again")
    d.ask("/api/tab/claude", {"on": 0, "sees": {"screen": False}})
    try:
        out = door("/api/status", cookie=me)[0]
    except (OSError, http.client.HTTPException):
        out = 0
    assert out in (0, 403), out
    print("Claude let in with its code: its question in a box on the page, a yes to it, a picture of Tropo's window of %d x %d, none of Android's settings; and out" % im.size, flush=True)


def looks(d, radio):
    """The window on each of its pages, both ways up, as Android draws it; the 3D map, fetched for it"""
    time.sleep(6)
    g = Page()
    print("The page: %s" % g.run("[navigator.userAgent.replace(/.*Chrome/, 'Chrome'), innerWidth, innerHeight, devicePixelRatio].join('  ')"))
    if radio:
        d.until(lambda: d.ask("/api/status"), lambda s: (s["bridge"].get("gps") or {}).get("state") == "up to date", 120, "the radio")
    turn = "settings put system accelerometer_rotation 0; settings put system user_rotation %d"
    for way in (0, 1):
        sh(turn % way)
        time.sleep(4)
        for name in ("sum", "msg", "pics", "gps", "gpsnow", "more", "pi", "cam", "wx") if way == 0 else ("sum", "gps", "gpsnow", "pi"):
            g.run("go('s-%s')" % name)
            time.sleep(12 if name == "gps" else 4)
            wide = g.run("document.documentElement.scrollWidth - innerWidth")
            assert wide <= 0, "%s is %d px wider than the window" % (name, wide)
            if name == "gps":
                print("The map: %s" % g.run("JSON.stringify(mapFast.state())"), flush=True)
            d.shot(name + ("-sideways" if way else ""))
    sh(turn % 0)
    time.sleep(3)
    hands(d, g)
    claude_in(d, g)
    if d.a.sea3d:
        t = time.monotonic()
        d.ask("/api/maps/3d/fetch", {})
        v = d.until(lambda: d.ask("/api/maps/3d"), lambda v: v["map"] or (v["fetch"]["error"] and not v["fetch"]["running"]), 900, "the 3D map")
        assert v["map"], v
        print("The 3D map: here in %.0f s" % (time.monotonic() - t), flush=True)
        g.run("location.href = '/3d'")
        time.sleep(3)
        g.to("/3d")
        time.sleep(d.a.sea3d)
        d.shot("sea3d")
        sh(turn % 1)
        time.sleep(d.a.sea3d)
        d.shot("sea3d-sideways")
        sh(turn % 0)
        # The ground by laser, which comes after it: Hamilton, by how high it is (there are no photos on this tablet)
        v = d.until(lambda: d.ask("/api/maps/3d"), lambda v: v["ground"]["here"] or (v["ground"]["fetch"]["error"] and not v["ground"]["fetch"]["running"]), 600, "the laser's ground")
        assert v["ground"]["here"], v["ground"]
        g.run("location.reload()")
        time.sleep(3)
        g.to("/3d")
        time.sleep(8)
        g.run("[...document.querySelectorAll('#golist .line')].find(b => b.textContent.startsWith('Hamilton')).click()")
        time.sleep(d.a.sea3d)
        d.shot("sea3d-hamilton")
        look = "JSON.stringify([sea3d.view.land.laser, sea3d.view.land.tiles.filter(t => t.laser && t.on).length, sea3d.view.gl.getError(), (document.getElementById('speed') || {}).textContent])"
        print("Hamilton: %s" % g.run(look), flush=True)
        shelf(d)
        g.run("location.reload()")
        time.sleep(3)
        g.to("/3d")
        time.sleep(d.a.sea3d)
        d.shot("sea3d-from-the-card")
        print("... and from the card: %s" % g.run(look), flush=True)
    bad = [s for s in g.said if "favicon" not in s]
    print("The page's complaints: %s" % ("\n  ".join([""] + bad) if bad else "none"))
    assert not any("Error" in s and "Failed to load" not in s for s in bad)


def photos(folder):
    """Aerial photos as the T-Deck's map builder writes them on a card for the whole North Island to zoom 16: as many files, with a few photos in each. -> how many files, and
    eight photos of one of them"""
    from PIL import Image
    b, n, some = io.BytesIO(), 0, []
    Image.new("RGB", (256, 256), (40, 110, 60)).save(b, "JPEG", quality=75)
    for z in range(8, 17):
        def at(lat, lon):
            return int((lon + 180) / 360 * 2 ** z) // 64, int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * 2 ** z) // 64
        (x0, y0), (x1, y1) = at(-34.4, 172.7), at(-41.6, 178.5)
        os.makedirs(os.path.join(folder, "maps", "aerial", str(z)))
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                if z > 13 and (cx + cy) % 2:                # (sea)
                    continue
                index, body = bytearray(4096 * 8), b.getvalue()
                for i in range(16):
                    struct.pack_into("<II", index, (i * 64 + i) * 8, 32 + len(index), len(body))
                rest = bytes(index) + body
                with open(os.path.join(folder, "maps", "aerial", str(z), "%d_%d.tdp" % (cx, cy)), "wb") as f:
                    f.write(b"TDPK" + struct.pack("<HBBII", 1, z, 1, cx, cy) + b"builder." + struct.pack("<II", zlib.crc32(rest), 16) + rest)
                n, some = n + 1, ["%d/%d/%d" % (z, cx * 64 + i, cy * 64 + i) for i in range(8)]
    return n, some


def shelf(d):
    """A memory card of the tablet's own: the one in the emulator's slot, 800 MB (tools/emulator.sh). Photos that a computer has written on it are used as they are; the biggest
    maps go there, and are used from it; and it comes out and goes in again"""
    disk = re.search(r"disk:\S+", sh("sm list-disks", check=False))
    if not disk:
        print("There is no memory card in this emulator", flush=True)
        return
    sh("sm partition %s public" % disk[0])                  # (new, as from the shop)
    card = lambda: d.ask("/api/tab/card")["card"]                                                   # noqa: E731
    v = d.until(card, lambda v: v["card"], 90, "the memory card")
    print("The card: %s" % json.dumps(v["card"]), flush=True)
    volume, name = d.until(lambda: re.findall(r"(public:\S+) mounted (\S+)", sh("sm list-volumes public", check=False)), bool, 30, "its volume")[0]
    with tempfile.TemporaryDirectory() as tmp:
        n, some = photos(tmp)
        adb("push", os.path.join(tmp, "maps"), "/storage/%s/" % name, timeout=300)
    t = time.monotonic()
    a = d.until(lambda: d.ask("/api/maps")["aerial"], lambda a: a and a["files"] == n, 60, "the photos that a computer wrote")
    print("%d files of photos (to zoom %d) read from the card in %.1f s" % (n, a["zmax"], time.monotonic() - t), flush=True)
    took = []
    for i in range(12):
        if i % 3 == 0:
            time.sleep(2.2)                                 # (it looks whether they are the same files still)
        t = time.monotonic()
        got = d.ask("/tab/tiles/aerial?t=" + ",".join(some), raw=True)
        took.append(round((time.monotonic() - t) * 1000))
        assert len(got) > 8 * 300, len(got)
    print("Eight photos at a time from it, in ms: %s" % took, flush=True)
    t = time.monotonic()
    d.ask("/api/tab/card", {"op": "use"})
    v = d.until(card, lambda v: not v["job"]["running"], 900, "the maps on the card")
    where = {m["kind"]: m["where"] for m in v["maps"]}
    assert v["job"]["error"] is None and (where["3d"], where["ground"], where["aerial"]) == ("card", "card", "computer"), v
    print("The big maps are on the card in %.0f s: %s" % (time.monotonic() - t, ", ".join("%s %.0f MB" % (m["name"], m["bytes"] / 1e6) for m in v["maps"])), flush=True)
    assert d.ask("/api/maps/3d")["map"], "the 3D map isn't there from the card"
    sh("sm unmount %s" % volume)
    v = d.until(card, lambda v: not v["here"], 60, "the card out")
    assert {m["where"] for m in v["maps"]} == {"away"} and d.ask("/api/maps/3d")["away"] and not d.ask("/api/maps")["aerial"], v
    sh("sm mount %s" % volume)
    d.until(card, lambda v: v["here"], 90, "the card in again")
    assert d.ask("/api/maps/3d")["map"] and d.ask("/api/maps")["aerial"]["files"] == n
    print("Out of its slot and in again", flush=True)


def released(d, apk):
    """The app as it goes to the tablet, for its processor (which this Android can translate): that it installs and starts"""
    name = APP[:-len(".debug")]
    sh("am force-stop " + APP)
    adb("uninstall", name, check=False)
    adb("install", "-r", apk, timeout=600)
    sh("logcat -c", check=False)
    t = time.monotonic()
    sh("am start -W -n %s/tropo.tab.MainActivity" % name)
    said = d.until(lambda: sh("logcat -d -s python.stdout TropoTab AndroidRuntime"), lambda s: " at http://" in s or "The panel ended" in s
                   or "FATAL" in s, 300, "the released app")
    assert " at http://" in said, said[-3000:]
    time.sleep(5)
    d.shot("release")
    assert name in in_front(), in_front()
    print("The app as it is released: %s (%.0f s from the tap)" % (re.search(r"Tropo Tab .*", said).group(0), time.monotonic() - t))
    sh("am force-stop " + name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--out", default="shots")
    ap.add_argument("--firmware", default=os.environ.get("RFOUNDRY_CHECKOUT", ""))
    ap.add_argument("--look", action="store_true")
    ap.add_argument("--sea3d", type=float, help="with --look: the 3D map too, given so many seconds to draw itself")
    ap.add_argument("--release", help="the released app too, tried afterwards: only that it starts")
    ap.add_argument("--m4a", help="a recording of 2 s for Android's decoder")
    ap.add_argument("--print", action="store_true", help="the screenshots in what it prints too, for where only that can be read")
    d = Device(ap.parse_args())
    a = d.a
    os.makedirs(a.out, exist_ok=True)
    radio = None
    if a.firmware and os.path.exists(os.path.join(a.firmware, "tests", "host", "navSim")):
        import stand_in_radio
        radio = stand_in_radio.Loads(a.firmware)
        threading.Thread(target=stand_in_radio.serve, args=(radio, stand_in_radio.listen(stand_in_radio.PORT)), daemon=True).start()
    bad = None
    try:
        d.install()
        mine("mkdir -p files && echo 10.0.2.2:%d > files/stand-in.txt" % stand_in_radio.PORT if radio else "true")
        d.start()
        if a.look:
            looks(d, radio)
        else:
            time.sleep(3)
            d.shot("window")
            works(d, radio)
            d.shot("after")
        if a.release:
            released(d, a.release)
    except Exception as e:
        bad = e
        try:
            d.shot("wrong")
        except Exception as e2:
            print("No screenshot: %s" % e2)
    finally:
        with open(os.path.join(a.out, "log.txt"), "w") as f:
            f.write(d.log(1500))
            for n in ("panel", "bridge", "sstv"):
                f.write("\n===== %s\n" % n + mine("cat files/run/%s.log 2>/dev/null" % n, check=False))
        if radio:
            radio.close()
    if bad:
        print(open(os.path.join(a.out, "log.txt")).read()[-24000:])
        raise bad
    print("All of it works")


if __name__ == "__main__":
    main()
