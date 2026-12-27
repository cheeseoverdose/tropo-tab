#!/usr/bin/env python3
# on_device.py - the app itself, on an Android emulator (or a tablet) at the end of adb: a debug build installed and started,
# with the simulated radio (stand_in_radio.py) on this computer in place of a cable, and asked over adb what its own window
# asks. Screenshots of the window go to OUT.
#
#   python3 tests/on_device.py APK --out OUT [--firmware ../tropo] [--look] [--files]
#
# --look: only start it and photograph the window's pages (an Android whose browser part is new enough to draw them)

import argparse
import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
APP = "io.github.cheeseoverdose.tropotab.debug"
PORT = 18088


def adb(*a, check=True, timeout=180, raw=False):
    p = subprocess.run(["adb", *a], capture_output=True, timeout=timeout)
    if check and p.returncode:
        raise RuntimeError("adb %s: %s" % (" ".join(a[:3]), (p.stdout + p.stderr).decode("utf-8", "replace")[-600:]))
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
        with open(os.path.join(self.a.out, "%02d-%s.png" % (self.n, name)), "wb") as f:
            f.write(adb("exec-out", "screencap", "-p", raw=True))

    def install(self):
        adb("uninstall", APP, check=False)
        adb("install", "-r", "-t", self.a.apk, timeout=600)
        for p in ("ACCESS_FINE_LOCATION", "RECORD_AUDIO", "CAMERA", "READ_EXTERNAL_STORAGE", "WRITE_EXTERNAL_STORAGE"):
            sh("pm grant %s android.permission.%s" % (APP, p), check=False)
        sh("settings put global window_animation_scale 0; settings put global transition_animation_scale 0", check=False)

    def start(self):
        sh("logcat -c", check=False)
        t = time.monotonic()
        sh("am start -W -n %s/tropo.tab.MainActivity" % APP)
        while True:
            self.key = mine("cat files/run/pass 2>/dev/null", check=False).strip()
            if self.key:
                break
            if time.monotonic() - t > 240:
                self.shot("never-started")
                raise RuntimeError("it didn't start:\n" + self.log(200))
            time.sleep(1)
        said = mine("cat files/run/panel.log").strip().splitlines()
        at = next(re.search(r"http://127\.0\.0\.1:(\d+)", s).group(1) for s in said if "http://" in s)
        adb("forward", "tcp:%d" % PORT, "tcp:" + at)
        print("Started: %s (%.0f s from the tap)" % (next(s for s in said if "http://" in s), time.monotonic() - t), flush=True)

    @staticmethod
    def log(n=120):
        return sh("logcat -d -v time | grep -E 'TropoTab|python|AndroidRuntime|DEBUG|chromium|ActivityManager.*tropotab' | tail -%d" % n,
                  check=False)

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
    for path in ("/tab.js", "/tab.css", "/map.js", "/3d", "/3d/app.js", "/icon.png", "/maps/north-island.topo"):
        assert len(d.ask(path, raw=True)) > 100, path
    v = d.ask("/api/tab")
    step("the page; %s, Android %s, %s" % (v["about"]["model"], v["about"]["android"], v["about"]["abi"]))
    d.ask("/api/status", headers={"Cookie": "tab=nobody"}, code=403, raw=True)

    if radio:
        up = d.until(lambda: d.ask("/api/status"), lambda s: (s["bridge"].get("gps") or {}).get("state") == "up to date", 120, "the radio")
        g = up["bridge"]["gps"]
        step("the bridge, in a process of its own, has the radio: %s, %d points" % (g["radio"]["board"], g["summary"]["points"]))
        now = d.until(lambda: d.ask("/api/gps/now"), lambda n: n["live"], 30, "where the radio is")
        step("where the radio is: %.5f, %.5f" % (now["fix"]["lat"], now["fix"]["lon"]))
        d.ask("/api/bridge/stop", {})
        assert d.ask("/api/status")["bridge"] == {"service": "inactive"}
        assert ":radio" not in sh("ps -A | grep tropotab", check=False)
        d.ask("/api/bridge/start", {})
        d.until(lambda: d.ask("/api/status"), lambda s: (s["bridge"].get("gps") or {}).get("state") == "up to date", 120, "the radio again")
        step("the bridge stopped, its process gone, and started again")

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

    # The camera: the emulator has a pretend one
    cam = d.ask("/api/camera?again=1")["camera"]
    if cam["kind"]:
        cid = d.ask("/api/camera/take", {})["id"]
        im = Image.open(io.BytesIO(d.ask("/camera/%s.jpg" % cid, raw=True)))

        def live():
            q = urllib.request.Request("http://127.0.0.1:%d/camera/live.jpg?after=0" % PORT, headers={"X-Tropo": "1", "Cookie": "tab=" + d.key})
            with urllib.request.urlopen(q, timeout=60) as r:
                return [r.status, r.headers.get("X-Live"), len(r.read())]
        got = d.until(live, lambda r: r[0] == 200, 30, "the live view")
        step("%s: a photo of %d x %d, and the live view (%d KB a picture)" % (cam["name"], *im.size, got[2] // 1024))
        d.until(live, lambda r: True, 1)
    else:
        step("no camera here: " + cam["why"])

    # A PDF's pages by Android's own renderer
    pdf = io.BytesIO()
    Image.new("RGB", (400, 560), (255, 255, 255)).save(pdf, "PDF", save_all=True, append_images=[Image.new("RGB", (400, 560), (0, 0, 200))])
    adb_put(pdf.getvalue(), "files/data/nzart/files/Plan-2026.pdf")
    assert d.ask("/tab/pdf/Plan-2026.pdf", raw=True).count(b"<img") == 2
    im = Image.open(io.BytesIO(d.ask("/tab/pdf/Plan-2026.pdf/2.png", raw=True))).convert("RGB")
    assert im.getpixel((im.width // 2, im.height // 2))[2] > 150, im.getpixel((im.width // 2, im.height // 2))
    step("a PDF's page, %d x %d" % im.size)

    # Listening: another process, with the tablet's microphone when a headset is in (an emulator has none: it says so)
    d.ask("/api/rx/start", {})
    rx = d.until(lambda: d.ask("/api/status")["rx"], lambda r: r["service"] == "active" and r.get("state") in ("listening", "no sound card"), 60, "listening")
    d.ask("/api/rx/stop", {})
    step("the SSTV receiver in its own process: " + rx["state"])

    # Other devices
    v = d.ask("/api/tab/set", {"others": True})
    assert v["others"]["on"] and len(v["others"]["code"]) == 6
    d.ask("/api/tab/set", {"others": False})
    step("open to other devices at %s, and closed again" % " ".join(v["others"]["addresses"]))
    mem = sh("dumpsys meminfo -s %s 2>/dev/null | head -3; dumpsys meminfo | grep tropotab | head -8" % APP, check=False)
    print(mem, flush=True)


def adb_put(data, where):
    """A file into the app's own folder"""
    folder = os.path.dirname(where)
    with open("/tmp/put", "wb") as f:
        f.write(data)
    adb("push", "/tmp/put", "/data/local/tmp/put")
    sh("chmod 644 /data/local/tmp/put")
    mine("mkdir -p %s && cp /data/local/tmp/put %s" % (folder, where))


def looks(d):
    """The window, photographed on each page. Its script is run through the page's own address: go() by the hash"""
    time.sleep(8)
    d.shot("summary")
    size = [int(x) for x in re.search(r"(\d+)x(\d+)", sh("wm size")).groups()]
    names = ("summary", "messages", "pictures", "gps", "more")
    for i, name in enumerate(names):
        if i == 0:
            continue
        sh("input tap %d %d" % (size[0] * (2 * i + 1) // 10, size[1] - int(d.a.bar)))
        time.sleep(5)
        d.shot(name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--out", default="shots")
    ap.add_argument("--firmware", default=os.environ.get("RFOUNDRY_CHECKOUT", ""))
    ap.add_argument("--look", action="store_true")
    ap.add_argument("--bar", default="70", help="how far from the bottom of the screen the page's tabs are, in its pixels")
    ap.add_argument("--m4a", help="a recording of 2 s for Android's decoder")
    d = Device(ap.parse_args())
    a = d.a
    os.makedirs(a.out, exist_ok=True)
    radio = None
    if a.firmware and os.path.exists(os.path.join(a.firmware, "tests", "host", "navSim")):
        radio = subprocess.Popen([sys.executable, os.path.join(HERE, "stand_in_radio.py"), "--firmware", a.firmware, "--port", "5555"])
        time.sleep(1)
    bad = None
    try:
        d.install()
        mine("mkdir -p files && echo 10.0.2.2:5555 > files/stand-in.txt" if radio else "true")
        d.start()
        if a.look:
            looks(d)
        else:
            time.sleep(3)
            d.shot("window")
            works(d, radio)
            d.shot("after")
    except Exception as e:
        bad = e
        d.shot("wrong")
    finally:
        with open(os.path.join(a.out, "log.txt"), "w") as f:
            f.write(d.log(1500))
            for n in ("panel", "bridge", "sstv"):
                f.write("\n===== %s\n" % n + mine("cat files/run/%s.log 2>/dev/null" % n, check=False))
        if radio:
            radio.kill()
    if bad:
        print(open(os.path.join(a.out, "log.txt")).read()[-6000:])
        raise bad
    print("All of it works")


assert base64
if __name__ == "__main__":
    main()
