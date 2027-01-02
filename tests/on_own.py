#!/usr/bin/env python3
# on_own.py - Tropo with the tablet to itself, on an Android emulator at the end of adb: made its owner as a computer does it, held
# there against every button, its own pages for the Wi-Fi and the rest, restarted, given back, and what happens when it can't
# start. With --os, Tropo OS: its files put in the emulator's own system (os/pack.py made them for its processor), the
# emulator started as a new tablet. With --browser, LineageOS's web browser (the file from its system) in place of the emulator's.
# With --kestrel, a Kestrel DROP that isn't there on the emulator's own air (pretend_drop.py, which says what that needs); with --tbeam, a T-Beam
# Supreme on it too, by its firmware's own code (pretend_tbeam.py). With --turn, turned on its side and back and held by the edge of its glass, by fingers on the emulator's own.
#
#   python3 tests/on_own.py APK --out OUT [--look] [--os tropo-os-emulator.zip [--browser Jelly.apk]] [--kestrel too|only] [--tbeam cable-ble-sim] [--turn too|only]

import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import on_device as o  # noqa: E402
from on_device import adb, in_front, sh  # noqa: E402

T0 = time.monotonic()
KEYS = {"home": 3, "back": 4, "recents": 187, "power": 26}


def step(what):
    print("%6.1f s  %s" % (time.monotonic() - T0, what), flush=True)


def sdk():
    return int(sh("getprop ro.build.version.sdk"))


def held():
    """Whether Android holds the screen for Tropo (its lock task)"""
    return "LOCKED" in sh("dumpsys activity activities | grep -i -m1 mLockTaskModeState", check=False)


def press(name, s=2.0):
    sh("input keyevent 224")                                    # (half a minute without a touch, and its screen is off)
    sh("input keyevent %d" % KEYS[name])
    time.sleep(s)


def its_own(w):
    return o.APP + "/" in w and "MainActivity" in w or o.APP + "/tropo.tab.Home" in w


def tropo_in_front(d, what, s=40):
    d.until(in_front, its_own, s, what)


def again(d, s=240):
    """The app's own process is there (again), and the page is let in as its window is"""
    end, why = time.monotonic() + s, "nothing written"
    while True:
        d.key = o.mine("cat files/run/pass 2>/dev/null", check=False).strip()
        at = re.findall(r"http://127\.0\.0\.1:(\d+)", o.mine("cat files/run/panel.log 2>/dev/null", check=False))
        if d.key and at:
            adb("forward", "tcp:%d" % o.PORT, "tcp:" + at[-1])
            try:
                return d.ask("/api/tab")
            except (AssertionError, OSError, ValueError, http.client.HTTPException) as e:
                why = "%s: %s" % (type(e).__name__, e)
        assert time.monotonic() < end, "it didn't start again (%s)" % why
        time.sleep(1)


def owner():
    return o.APP in sh("dumpsys device_policy | grep -A8 -i 'device owner'", check=False)


def its(d, body=None, code=200):
    return d.ask("/api/tab/own", body, code=code)


def held_there(d):
    """Every button, and other apps started from outside: Tropo stays, or comes back. (Recents: Android itself brings its list of apps over a screen that is held, once the launcher
    has made it ready, a while after the start. Tropo OS has that button do nothing, by a setting that LineageOS has and this emulator hasn't: own.sh)"""
    for k in ("home", "back", "recents", "back"):
        press(k, 4 if k == "recents" else 2)
        if k == "recents" and not its_own(in_front()):
            step("Recents got past it, as Android lets it: %s" % (in_front().strip() or "nothing in front"))
            d.shot("recents")
            press("home", 3)
        tropo_in_front(d, "after " + k)
    assert held()
    apps = sh("cmd package query-activities --brief -a android.intent.action.MAIN -c android.intent.category.LAUNCHER", check=False)
    # (what can pick a file, show a web page or take a photo is what Tropo opens itself)
    may = "".join(sh("cmd package query-activities --brief " + i, check=False) for i in (
        "-a android.intent.action.GET_CONTENT -t '*/*'", "-a android.intent.action.GET_CONTENT -t image/png", "-a android.media.action.IMAGE_CAPTURE",
        "-a android.intent.action.VIEW -d https://github.com/", "-a android.settings.SETTINGS"))
    other = [a for a in re.findall(r"^\s+(\S+/\S+)$", apps, re.M) if " %s/" % a.split("/")[0] not in may and "tropo" not in a]
    for a in other[:4]:
        sh("am start -n " + a, check=False)
        time.sleep(2.5)
        assert a.split("/")[0] + "/" not in in_front(), "%s came over it: %s" % (a, in_front())
        press("home")
    tropo_in_front(d, "after other apps")
    step("Home, Back and %s don't get past it" % (", ".join(a.split("/")[0] for a in other[:4]) or "nothing else here"))
    # What it opens itself may come, and Home is the way back
    sh("am start -a android.settings.SETTINGS")
    d.until(in_front, lambda w: "settings" in w.lower(), 20, "Android's settings")
    time.sleep(6)
    d.shot("settings")
    press("home")
    tropo_in_front(d, "back from the settings")
    assert held()
    step("Android's own settings open over it, and Home comes back")


def recents(d):
    """The Recents button once the tablet has started again: the launcher, which Android has Recents from, is there in full only then. (2 January 2027: it got past Tropo)"""
    time.sleep(8)
    look = lambda: sh("dumpsys activity activities | grep -A9 -i 'LockTaskController'; dumpsys activity activities | grep -iE '^ *(\\* )?Task\\{|topResumedActivity=' | cut -c1-230 | head -14", check=False)    # noqa: E731
    print("   Before Recents:\n" + look(), flush=True)
    sh("logcat -c", check=False)
    press("recents", 4)
    print("   After it:\n" + look(), flush=True)
    print("   " + "\n   ".join(sh("logcat -d -v time | grep -iE 'lock ?task|RecentsActivity|OverviewCommand|violation|recents' | cut -c1-260 | head -40", check=False).split("\n")), flush=True)
    past = not its_own(in_front())
    d.shot("recents")
    press("home", 3)
    tropo_in_front(d, "back from Recents")
    step("Recents after a restart %s" % ("GETS PAST IT, and Home comes back" if past else "doesn't get past it"))


BROWSERS = "cmd package query-activities --brief -a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d https://github.com/"


def browsers():
    return re.findall(r"^\s+(\S+)/\S+$", sh(BROWSERS, check=False), re.M)


def web(d):
    """The bar's Web: the tablet's own browser over Tropo, and Home the way back"""
    page = o.Page()
    has = page.run("!!document.getElementById('tab-web')")
    may = browsers()
    if d.a.browser:
        assert may == ["org.lineageos.jelly"], may
    if not may:
        assert not has, "there is no browser here, but it is on the bar"
        step("This Android has no web browser, and the bar doesn't say so")
        return
    assert has, "not on the bar, with %s here" % ", ".join(may)
    for n in (1, 2):
        page.run("document.getElementById('tab-web').click()")
        d.until(in_front, lambda w: any(" %s/" % p in w for p in may), 40, "the web browser, time %d" % n)
        time.sleep(12 if n == 1 else 4)
        d.shot("web-%d" % n)
        assert held()
        press("home")
        tropo_in_front(d, "back from the web browser")
    for n in may:
        sh("am force-stop " + n)
    step("Web on the bar opens %s over it, and Home comes back" % may[0])


def controls(d):
    """Screen, sound, clock"""
    c = its(d)["controls"]
    step("its pages: %s" % json.dumps(c))
    assert sdk() < 28 or c["off_s"] == 30, c
    its(d, {"set": {"bright": 100}})
    assert sh("settings get system screen_brightness").strip() == "255"
    c = its(d, {"set": {"bright": 30, "off_s": 600, "media": 40, "warnings": 100}})["controls"]
    assert abs(c["bright"] - 30) <= 2 and c["off_s"] == 600 and abs(c["media"] - 40) <= 5 and c["warnings"] == 100, c
    assert sh("settings get system screen_off_timeout").strip() == "600000"
    c = its(d, {"set": {"zone": "Pacific/Chatham"}})["controls"]
    assert c["zone"] == "Pacific/Chatham" and sh("getprop persist.sys.timezone").strip() == "Pacific/Chatham", c
    c = its(d, {"set": {"zone": "Pacific/Auckland"}})["controls"]
    assert c["zone_h"] in (12, 13) and sh("date +%z").strip() in ("+1200", "+1300"), c
    now = time.time()
    its(d, {"set": {"auto_time": False}})
    its(d, {"set": {"now": int((now + 86400) * 1000)}})
    there = int(sh("date +%s"))
    assert abs(there - now - 86400) < 60, there - now
    its(d, {"set": {"now": int(time.time() * 1000)}})
    c = its(d, {"set": {"auto_time": True}})["controls"]
    assert c["auto_time"] and abs(int(sh("date +%s")) - time.time()) < 60
    if sdk() >= 31:             # (as Android gives Tropo OS from the start)
        sh("appops set %s WRITE_SETTINGS allow" % o.APP)

    def way():
        s = sh("dumpsys window displays")
        w, h = map(int, re.search(r"cur=(\d+)x(\d+)", s).groups())
        return w > h, re.search(r"mCurrentRotation=(?:ROTATION_)?(\d+)|mRotation=(\d+)", s + sh("dumpsys window")).group(0)
    seen = []
    for turn, wide in (("side", True), ("side", True), ("up", False), ("auto", None)):
        its(d, {"set": {"turn": turn}})
        time.sleep(3)
        seen.append(way())
        assert wide is None or seen[-1][0] == wide, (turn, seen)
        if turn == "side" and len(seen) == 1:
            d.shot("sideways")
    if sdk() >= 31:
        assert seen[0][1] != seen[1][1], seen          # pressed again: the other way round
    step("brightness, time-out, volumes, time zone, clock and which way up: Android took all of them")


def wifi(d):
    """The emulator's own network, left and joined"""
    def w():
        return d.ask("/api/tab/own?look=1")["wifi"]
    v = w()
    if not v["has"] or not v["on"]:
        step("no Wi-Fi here: %s" % json.dumps(v))
        return
    v = d.until(w, lambda v: v.get("now") and v["near"], 60, "the emulator's Wi-Fi")
    step("the Wi-Fi: %s" % json.dumps(v))
    name = v["now"]["name"]
    assert [n for n in v["near"] if n["name"] == name], v
    v = its(d, {"forget": name})["wifi"]
    v = d.until(w, lambda v: not v.get("now"), 30, "off it")
    v = d.until(w, lambda v: [n for n in v["near"] if n["name"] == name and not n["saved"]], 90, "seen, not kept")
    its(d, {"join": {"name": name}})
    v = d.until(w, lambda v: v.get("now") or v.get("failed"), 60, "on it again")
    assert v.get("now") and v["now"]["name"] == name, v
    assert its(d, {"wifi": False})["wifi"].get("now") is None
    d.until(w, lambda v: not v["on"], 20, "the Wi-Fi off")
    its(d, {"wifi": True})
    d.until(w, lambda v: v.get("now"), 90, "the Wi-Fi back")
    step("%s forgotten, joined again, the Wi-Fi switched off and on" % name)


def locked_wifi(d):
    """A network with a password: the emulator's own, given one (as root). A wrong one is said to be wrong"""
    conf = [f for f in ("/data/vendor/wifi/hostapd/hostapd.conf", "/data/misc/wifi/hostapd/hostapd.conf") if "ssid" in sh("cat %s 2>/dev/null" % f, check=False)]
    print("hostapd: %s; %s" % (conf, sh("ps -A | grep -i hostapd", check=False).strip()), flush=True)
    if not conf:
        return
    print(sh("cat " + conf[0]), flush=True)


def held_again(d):
    """The tablet restarted: straight into Tropo"""
    adb("reboot")
    time.sleep(15)
    booted()
    t = time.monotonic()
    tropo_in_front(d, "after a restart", 120)
    again(d)
    d.until(held, bool, 60, "held after a restart")
    step("restarted: Tropo is what is there, %.0f s after Android was up" % (time.monotonic() - t))


def booted(s=420):
    end = time.monotonic() + s
    while subprocess.run(["adb", "shell", "getprop", "sys.boot_completed"], capture_output=True, text=True).stdout.strip() != "1":
        assert time.monotonic() < end, "Android didn't come up"
        time.sleep(2)
    time.sleep(3)


def itself_updated(d, apk):
    """An update goes in without a question, and Tropo is there again by itself"""
    adb("push", apk, "/data/local/tmp/put")
    sh("chmod 644 /data/local/tmp/put")
    o.mine("mkdir -p cache/out && cp /data/local/tmp/put cache/out/tropo-tab-99.apk")
    was = sh("dumpsys package %s | grep lastUpdateTime" % o.APP)
    try:
        d.ask("/api/tab/update", {"op": "put", "file": "tropo-tab-99.apk"})
    except OSError:
        pass                                # (it may end before it has answered)
    d.until(lambda: sh("dumpsys package %s | grep lastUpdateTime" % o.APP), lambda v: v != was, 120, "the update")
    tropo_in_front(d, "after its update", 60)
    again(d)
    d.until(held, bool, 60, "held after its update")
    step("an update of its own went in without a question, and it is there again, held")


def rescued(d):
    """Three starts that come to nothing: the tablet's own home screen is there again, and Tropo has it back once it works"""
    ended, away, end = "", 0, time.time() + 90
    while time.time() < end and away < 6:
        away = 0 if held() or o.APP in in_front() else away + 1
        # (as soon as it is there: on a fast computer its page has come within four seconds, and then it is a start that worked)
        pid = (sh("pidof " + o.APP, check=False).split() or [""])[0]
        if pid and pid != ended and not away:
            ended = pid
            time.sleep(0.4)
            sh("run-as %s kill -9 %s" % (o.APP, pid), check=False)
        time.sleep(0.3)
    assert not held() and o.APP not in in_front(), in_front()
    d.shot("rescued")
    step("ended over and over as it started: the tablet's own home screen is there (%s)" % in_front().split(" u0 ")[-1].split(" ")[0])


def given_back(d):
    its(d, {"give_back": True})
    d.until(in_front, lambda w: o.APP not in w and "u0" in w, 40, "the tablet's own home screen")
    d.until(lambda: (held(), owner()), lambda v: v == (False, False), 30, "held, and its owner")
    press("home")
    assert o.APP not in in_front(), in_front()
    d.until(lambda: d.ask("/api/tab")["own"]["has"], lambda h: h is False, 20, "whether it has the tablet")
    step("given back: %s is the home screen, Tropo runs on as an app" % in_front().split(" u0 ")[-1].split(" ")[0])


def taken(d):
    """As a computer gives it the tablet"""
    for n in range(20):         # (an Android just started may not be ready to: a second go, as a person would)
        said = sh("dpm set-device-owner %s/tropo.tab.Owner 2>&1" % o.APP, check=False)
        if "Success" in said:
            break
        print("Not yet: " + said[:500], flush=True)
        time.sleep(5)
    assert "Success" in said, said
    d.until(held, bool, 60, "the screen held")
    tropo_in_front(d, "in front")
    step("adb gave it the tablet: " + said.strip().splitlines()[0])


def location(off=False):
    """Whether Android's Location is on; Android 9 keeps that as a list of what tells it where it is"""
    old = sdk() < 29
    if off:
        sh("for p in gps network; do settings put secure location_providers_allowed -$p; done" if old else "settings put secure location_mode 0")
    v = sh("settings get secure " + ("location_providers_allowed" if old else "location_mode")).strip()
    return v not in ("", "0", "null")


def allowed(d):
    """It may use all it needs, though nobody was asked and this test allowed nothing"""
    d.until(lambda: d.ask("/api/tab")["now"]["may"], lambda m: all(m.values()), 40, "what Android lets it use")
    has = {p: g == "true" for p, g in re.findall(r"android\.permission\.(\w+): granted=(true|false)", sh("dumpsys package " + o.APP))}
    want = set(o.USES) - ({"WRITE_EXTERNAL_STORAGE"} if sdk() > 28 else set())
    want |= {"BLUETOOTH_SCAN", "BLUETOOTH_CONNECT"} if sdk() >= 31 else set()
    want |= {"POST_NOTIFICATIONS"} if sdk() >= 33 else set()
    assert all(has.get(p) for p in want), {p: has.get(p) for p in want}
    d.until(location, bool, 20, "Android's Location")
    said = d.until(lambda: d.ask("/api/tab")["now"]["bluetooth"], lambda b: "allowed" not in (b or "") and "Location" not in (b or ""),
                   40, "Bluetooth")
    step("Android lets it use everything it needs (%s); Bluetooth: %s" % (", ".join(sorted(want)), said or "ready"))


def kestrel(d):
    """A Kestrel DROP by Android's own Bluetooth: found, connected to, read; gone, and found again; the same with the screen off"""
    at = os.path.join(d.a.out, "drop.log")
    there = []

    def drop(*more):
        with open(at, "ab") as f:
            there.append(subprocess.Popen([sys.executable, os.path.join(HERE, "pretend_drop.py"), *more], stdout=f, stderr=subprocess.STDOUT))

    def gone():
        p = there.pop()
        p.kill()
        p.wait()

    def bridge():
        return d.ask("/api/status")["bridge"]

    def reads(temp, s):
        t = time.monotonic()
        d.until(bridge, lambda b: b.get("state") == "connected" and (b.get("reading") or {}).get("temp_c") == temp, s, "the Kestrel read")
        return time.monotonic() - t

    print("Bluetooth: %s" % sh("settings get global bluetooth_on; cmd bluetooth_manager enable; cmd bluetooth_manager wait-for-state:STATE_ON; "
                              "dumpsys bluetooth_manager | head -12", check=False).strip(), flush=True)
    try:
        drop("--others", "2")
        s = reads(21.34, 150)
        b = bridge()
        r = b["reading"]
        assert b["drop"] == "D3 - 1234567" and (r["rh"], r["dew_c"], round(r["press_hpa"], 1)) == (56.78, 12.40, 1013.2), b
        step("a pretend Kestrel DROP found and read %.0f s after it was there: %s" % (s, r))
        gone()
        d.until(bridge, lambda b: b.get("state") == "looking", 60, "that it has gone")
        drop("--temp", "-3.45")
        step("gone, and found and read again in %.0f s" % reads(-3.45, 150))
        gone()
        d.until(bridge, lambda b: b.get("state") == "looking", 60, "that it has gone again")
        press("power")
        drop("--public", "--temp", "9.87")
        step("found and read with the screen off, in %.0f s" % reads(9.87, 240))
        # (the tablet sleeps between two readings then, and wakes for the next: what the weather will do is told from hours of them)
        d.until(lambda: sh("dumpsys alarm | grep -m1 tropo.tab.WAKE", check=False).strip(), bool, 60, "that it is to wake for the next reading")
        k = d.ask("/api/tab/weather/kestrel")
        assert k["rows"] and k["rows"][-1][1] > 1000 and k["judge"]["head"] in ("Listening", "No reading from the Kestrel"), k
        step("it wakes for the next one; %d of them kept, and it says: %s" % (len(k["rows"]), k["judge"]["head"]))
        press("power")
    finally:
        while there:
            gone()
        with open(at) as f:
            print("The pretend DROP: " + " / ".join(f.read().split("\n")[-60:]), flush=True)
        print(o.mine("tail -30 files/run/bridge.log", check=False), flush=True)


def tbeam(d, sim):
    """A T-Beam Supreme with no cable, by Android's own Bluetooth: looked for, a code that is wrong, the right one; its settings read and changed; its Bluetooth off and on, its power gone
    and back, both also with the screen off; GitHub's newest firmware sent to it, with its Bluetooth gone for a while in the middle; forgotten. Nobody touches the tablet: Android's own
    question for the code never shows"""
    said = []
    p = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "pretend_tbeam.py"), sim], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)

    def hears():
        for line in p.stdout:
            said.append("%6.1f %s" % (time.monotonic() - T0, line.rstrip("\n")))
    threading.Thread(target=hears, daemon=True).start()

    def word(w):
        p.stdin.write(w + "\n")
        p.stdin.flush()

    def view(w="view", s=15):
        n, end = len(said), time.monotonic() + s
        word(w)
        while time.monotonic() < end:
            v = [x.split(" view ", 1)[1] for x in said[n:] if " view " in x]
            if v:
                return dict(x.split("=", 1) for x in re.split(r" (?=\w+=)", v[-1]))
            time.sleep(0.05)
        raise AssertionError("the pretend T-Beam doesn't answer: %s" % said[-20:])

    def is_(s, **want):
        return d.until(view, lambda v: all(v[k] == x for k, x in want.items()), s, "the T-Beam to be %s" % want)

    def air():
        return d.ask("/api/tab/air")

    def do(**k):
        d.ask("/api/tab/air", k)
        return d.until(air, lambda a: not a["doing"], 80, "what was asked of it: %s" % k)

    def there(yes, s):
        t = time.monotonic()
        d.until(air, lambda a: a["there"] == yes, s, "the T-Beam %s" % ("there" if yes else "gone"))
        return time.monotonic() - t

    def board():
        return d.ask("/api/board")["board"] or {}

    try:
        end = time.monotonic() + 60
        while not any("ready" in x for x in said):
            assert time.monotonic() < end and p.poll() is None, said[-20:]
            time.sleep(0.2)
        v = is_(30, up="1")
        a = do(op="look")
        assert [h["name"] for h in a["heard"] if h["address"] == v["addr"]] == [v["name"]], (a, v)
        step("a pretend T-Beam heard: %s, %s" % (v["name"], v["addr"]))
        # A code that isn't the T-Beam's, and the one that it shows then
        code = view("open")["code"]
        a = do(op="pair", address=v["addr"], code="%06d" % ((int(code) + 1) % 1000000))
        assert a["error"] and "Wrong code" in a["error"] and not a["address"], a
        w = view("open")
        assert w["code"] != code and w["paired"] == "0", w
        t = time.monotonic()
        a = do(op="pair", address=v["addr"], code=w["code"])
        assert not a["error"] and a["address"] == v["addr"], a
        took = time.monotonic() - t
        s = there(True, 90)
        w = in_front()
        assert "airing" not in w and "BluetoothP" not in w, w
        step("a wrong code refused; paired in %.0f s with the right one, and connected %.0f s after" % (took, s))
        is_(10, there="1", paired="1", open="0")
        # What it is asked for comes, and a change goes there
        b = d.until(board, lambda b: b.get("on") and b.get("settings"), 60, "its settings")
        assert b["name"] == "T-BEAM-SUPREME" and b["settings"]["call"] == "ZL0TST" and b["settings"]["bt"]["there"], b
        d.ask("/api/board", {"settings": {"beacon_text": "On the hill"}})
        d.until(board, lambda b: (b.get("settings") or {}).get("beacon_text") == "On the hill", 30, "the change on it")
        st = d.until(lambda: d.ask("/api/status")["bridge"]["gps"], lambda g: g["state"] == "up to date", 60, "its track")
        step("its settings read, one changed, and its track copied: %s" % {k: st.get(k) for k in ("port", "state")})
        # Its newest firmware, from GitHub onto the tablet. (From its next start on the pretend one has its flash laid out as that has it)
        boards = lambda: d.ask("/api/tab/boards")                                                                               # noqa: E731
        d.ask("/api/tab/boards", {"fetch": True})
        b = d.until(boards, lambda b: not b["get"]["running"] and (b["boards"][0]["here"] or "busy" in (b["boards"][0]["error"] or "")), 300, "the firmware from GitHub")
        here = b["boards"][0]["here"]
        if here:
            sha = json.loads(o.mine("cat files/data/boards/here.json"))["T-BEAM-SUPREME"]["sha256"][:16]
            table = adb("exec-out", "run-as %s dd if=files/data/boards/%s.bin bs=4096 skip=8 count=1 2>/dev/null" % (o.APP, sha), raw=True)
            assert len(table) == 4096 and table[:2] == b"\xaa\x50", (len(table), table[:16])
            word("layout %08x" % zlib.crc32(table))
        else:                                   # (it answers so many questions an hour from one address, and all of its own computers share a few)
            step("GitHub is too busy to say what the newest firmware is: no update by Bluetooth this time")
        # Gone and back, each way that it goes
        view("off")
        s = there(False, 30)
        view("on")
        step("its Bluetooth off: known in %.0f s; on: connected again in %.0f s" % (s, there(True, 60)))
        word("stop")
        s = there(False, 60)
        time.sleep(3)
        n = len(said)
        word("start")
        d.until(lambda: any("ready" in x for x in said[n:]), bool, 30, "the T-Beam to start again")
        w = is_(30, up="1")
        assert w["addr"] == v["addr"] and w["paired"] == "1", (w, v)
        step("its power gone: known in %.0f s; back: connected again in %.0f s" % (s, there(True, 90)))
        is_(10, paired="1", there="1")
        if here:
            # That firmware by Bluetooth: in the middle of it the two lose each other, and the rest goes with the screen off. Then it is away to start with it, and there again
            b = d.until(boards, lambda b: b["radio"] and b["radio"]["air"] and b["radio"]["takes"], 30, "the T-Beam to take new firmware")
            assert b["radio"]["firmware"] == "sim", b["radio"]
            t = time.monotonic()
            j = d.ask("/api/tab/boards", {"install": "T-BEAM-SUPREME"})["job"]
            assert j["title"] == "Updating the T-Beam Supreme by Bluetooth", j
            d.until(boards, lambda b: (b["job"]["progress"] or 0) > 0.3 or not b["job"]["running"], 600, "a third of it")
            took = time.monotonic() - t
            view("off")
            there(False, 30)
            view("on")
            there(True, 60)
            press("power")
            j = d.until(boards, lambda b: not b["job"]["running"], 900, "the update by Bluetooth")["job"]
            assert not j["error"] and j["result"]["runs"], j
            b = d.until(boards, lambda b: (b["radio"] or {}).get("firmware") == j["result"]["version"], 60, "the T-Beam to run it")
            n = [x for x in said if "restarting as" in x]
            assert len(n) == 1 and "restarting as %s," % j["result"]["version"] in n[0], (n, j)
            step("new firmware by Bluetooth: a third of it in %.0f s; all of it, with a break and the start, in %.0f s: %s" % (took, time.monotonic() - t, n[0].split("restarting ")[1]))
            is_(30, paired="1", there="1")
        else:
            press("power")
        view("off")
        there(False, 30)
        time.sleep(20)
        view("on")
        step("the same with the screen off: connected again in %.0f s" % there(True, 90))
        press("power")
        # Forgotten
        a = do(op="forget")
        assert not a["address"], a
        is_(30, there="0")
        bonded = sh("dumpsys bluetooth_manager | grep -iA6 'Bonded devices'", check=False)
        print(bonded, flush=True)
        assert v["addr"].lower()[-5:] not in bonded.lower(), bonded
        step("forgotten")
    except BaseException:
        print(sh("logcat -b main,system -d -v time | grep -iE 'TropoTab|BondState|bta_|btm_|smp|BtGatt|BluetoothGatt|le_impl|pairing' | tail -160", check=False), flush=True)
        raise
    finally:
        p.kill()
        print("The pretend T-Beam: " + " / ".join([x for i, x in enumerate(said) if not i or x[7:] != said[i - 1][7:]][-60:]), flush=True)
        print(o.mine("tail -40 files/run/bridge.log", check=False), flush=True)


def sleeps(d):
    """Untouched for half a minute the screen goes off, but not on the GPS page and the 3D map; a key brings it back"""
    if sdk() < 28:
        return
    on = lambda: "Awake" in sh("dumpsys power | grep -m1 mWakefulness=")                # noqa: E731
    stay = sh("settings get global stay_on_while_plugged_in").strip()
    sh("settings put global stay_on_while_plugged_in 0")        # (an emulator is on a charger, and may keep its screen on for that)
    its(d, {"set": {"off_s": 30}})
    at = "/"
    for name, stays in (("s-sum", False), ("s-gps", True), ("/3d", True), ("s-wx", False)):
        sh("input keyevent 224")
        g = o.Page(at)
        want = name if name[0] == "/" else "/"
        if at != want:
            g.run("location.href = '%s'" % want)
            d.until(lambda: g.run("location.pathname + document.readyState"), lambda c: c == want + "complete", 60, want)
            at = want
        if want == "/":
            d.until(lambda: g.run("typeof tropoTab"), lambda c: c == "object", 60, "its page")
            g.run("go('%s')" % name)
        time.sleep(3)                                           # (the page says each second or two whether it wants the screen kept on)
        o.Page.let_go()                                         # (Android's browser part keeps it on for as long as anybody looks at a page from outside, as this does)
        sh("input tap 400 4")                                   # (a finger, where there is nothing to press)
        end, t = time.monotonic() + 50, time.monotonic()
        while on() and time.monotonic() < end:
            time.sleep(1)
        step("on %s: %s" % (name, "the screen is still on after %d s" % (time.monotonic() - t) if on() else "it went off after %d s" % (time.monotonic() - t)))
        if on() != stays or not stays and time.monotonic() - t < 20:
            print(sh("dumpsys power | grep -iE 'wakefulness|screenoff|stayon|wake_lock|useractivity' | head -40; dumpsys window | grep -i 'keep_screen_on' | head", check=False), flush=True)
            raise AssertionError(name)
    sh("input keyevent 224")
    d.until(on, bool, 10, "the screen, by a key")
    its(d, {"set": {"off_s": 600}})
    sh("settings put global stay_on_while_plugged_in " + (stay if stay.isdigit() else "0"))
    g = o.Page(at)
    g.run("go('s-sum')")
    o.Page.let_go()


class Hand:
    """Fingers on the emulator's glass itself, as its kernel tells Android of them: they are turned with the screen then, which those of `input tap` aren't. Two can be down at once"""
    def __init__(self):
        if "uid=0" not in sh("id"):
            adb("root")
            time.sleep(3)
            adb("wait-for-device")
        self.at, self.n, self.where = None, 100, {}
        for part in sh("getevent -pl").split("add device")[1:]:
            x, y = [re.search(r"ABS_MT_POSITION_%s\s*:.*?max (\d+)" % a, part) for a in "XY"]
            name = re.search(r'name:\s*"([^"]*)"', part)
            if x and y and (not self.at or name[1].endswith("multi_touch_1")):          # (the others are for more screens)
                self.at, self.most, self.name = re.search(r"/dev/input/event\d+", part)[0], (int(x[1]), int(y[1])), name[1]
        assert self.at, "this emulator has no touch screen"

    def _put(self, *events):
        sh("; ".join("sendevent %s %d %d %d" % ((self.at,) + e) for e in events + ((0, 0, 0),)))

    def down(self, x, y, finger=0):
        """(x, y: on the tablet held upright, whichever way it is turned)"""
        self.n += 1
        self.where[finger] = [x, y]
        self._put((3, 47, finger), (3, 57, self.n), (3, 53, round(x / 799 * self.most[0])), (3, 54, round(y / 1279 * self.most[1])), (3, 58, 80), (1, 330, 1))

    def up(self, finger=0, last=True):
        self._put((3, 47, finger), (3, 57, 4294967295), *([(1, 330, 0)] if last else []))

    def move(self, x, y, finger=0):
        self._put((3, 47, finger), (3, 53, round(x / 799 * self.most[0])), (3, 54, round(y / 1279 * self.most[1])))

    def stir(self, finger=0):
        """One that rests there, as skin does it: never quite still. (Android takes them all away as it turns the screen, and has one again with the next that it hears of it)"""
        x, y = self.where[finger]
        for k in (1, 0):
            self.move(x, y + k, finger)

    def tap(self, x, y, finger=0):
        """(finger 1: another one is down already, and stays)"""
        self.down(x, y, finger)
        self.up(finger, not finger)


def turned(d, all_=True):
    """On its side and upright again, by the tilt chip, and a thumb that rests on the edge of the glass the while, as it does on a tablet that is held there: each time a finger on
    every button of the bar opens its page. (To Android it is a second finger then, and the screen isn't turned. On the real tablet, 2 January 2027, it stayed sideways, and the
    bar was dead.) all_: also with the screen going off at every moment of a turn, turned while it is off, with the keyboard up, and with a page as slow as the tablet's own"""
    if sdk() < 28:
        return
    hand = Hand()
    again(d)                                                    # (adb begins anew for the fingers)
    its(d, {"set": {"turn": "auto"}})
    sh("settings put secure show_ime_with_hard_keyboard 1; input keyevent 224")         # (the emulator has a keyboard of its own)
    g = o.Page("/")
    print("The glass: %s, %s, up to %s; %s" % (hand.name, hand.at, hand.most, sh("dumpsys window | grep -iE 'hasNavigationBar|type=navigationBars' | sort -u | head -4; getprop qemu.hw.mainkeys", check=False).split()), flush=True)
    d.until(lambda: g.run("typeof tropoTab + (typeof S === 'undefined' || !S)"), lambda c: c == "objectfalse", 60, "its page")
    g.run("window.__f = []; for (const k of ['pointerdown', 'pointerup', 'pointercancel', 'click']) addEventListener(k, e => { __f.push(k.replace('pointer', '') + ' ' + Math.round(e.clientX) + ',' "
          "+ Math.round(e.clientY) + (e.isPrimary === false ? ' 2nd' : '')); if (__f.length > 12) __f.shift(); }, true); 1")
    lean = lambda side: adb("emu", "sensor", "set", "acceleration", "9.81:0:0" if side else "0:9.81:0")                                     # noqa: E731
    wide = lambda: g.run("innerWidth > innerHeight")                                                                                        # noqa: E731
    slow = lambda much: g.call("Emulation.setCPUThrottlingRate", rate=much)                                                                 # noqa: E731
    dead, n = [], 0
    facts = ("[innerWidth, innerHeight, screen.width, screen.height, visualViewport.scale.toFixed(3), document.querySelector('meta[name=viewport]').content, document.visibilityState, "
             "document.hasFocus(), cur, __f.join(' | ')].join('; ')")

    def turns(side, s=20):
        """Waits until the page is so, and goes on without it: fingers() says it"""
        end = time.monotonic() + s
        while wide() != side and time.monotonic() < end:
            time.sleep(0.3)

    def press(what, finger=0):
        """A finger on a thing of the page's, where it is seen: where on the screen"""
        high = re.search(r"type=statusBars frame=\[0,0\]\[\d+,(\d+)\] visible=true", sh("dumpsys window", check=False))
        way = int(re.search(r"mCurrentRotation=ROTATION_(\d+)", sh("dumpsys window displays", check=False) + " mCurrentRotation=ROTATION_0")[1])
        x, y, w = g.run("(r => [r.x + r.width / 2, r.y + r.height / 2, innerWidth])((%s).getBoundingClientRect())" % what)
        k = (1280 if way in (90, 270) else 800) / w
        x, y = x * k, y * k + (int(high[1]) if high else 0)
        hand.tap(*{0: (x, y), 90: (799 - y, x), 180: (799 - x, 1279 - y), 270: (y, 1279 - x)}[way], finger=finger)
        return x, y

    def fingers(what, side, second=0):
        """Each button on the bar pressed where it is seen"""
        nonlocal n
        turns(side)
        if wide() != side:
            dead.append("%s: the page is still %s" % (what, "sideways" if wide() else "upright"))
            step(dead[-1])
            print(sh("dumpsys window displays | grep -iE 'rotation|deferr|frozen|transit' | head -30", check=False), flush=True)
            return
        if second:
            hand.stir()
            time.sleep(0.3)
        time.sleep(0.5)
        gone = []
        for to in ("s-more", "s-gps", "s-wx", "s-msg", "s-sum"):
            g.run("__f.length = 0; 1")
            x, y = press("document.querySelector('nav button[data-s=\"%s\"]')" % to, second)
            n += 1
            end = time.monotonic() + 7
            while g.run("cur") != to and time.monotonic() < end:
                time.sleep(0.2)
            if g.run("cur") != to:
                gone.append("%s at %d,%d (%s)" % (to, x, y, g.run(facts)))
        step("%s: %s" % (what, "every button answers" if not gone else "DEAD:\n     " + "\n     ".join(gone)))
        if gone:
            dead.append("%s: %d of 5" % (what, len(gone)))
            d.shot("dead-%d" % len(dead))
        if gone and len(dead) < 4 or n == 5:
            print("\n".join(s[:900] for s in re.findall(r"\n(\s+\d+: name=[^\n]*frame=\[[^\n]*)", sh("dumpsys input", check=False))[:14]), flush=True)

    lean(False)
    fingers("upright", False)
    for much in (1, 6) if all_ else (1,):
        slow(much)
        how = ", slow as the tablet" if much > 1 else ""
        for k in range(2 if all_ else 1):
            lean(True)
            fingers("on its side" + how, True)
            lean(False)
            fingers("upright again" + how, False)
        for name, x, y in (("the right edge", 795, 760), ("the left edge", 5, 500), ("the bar itself", 60, 1274)):          # a thumb there, for as long as it takes
            hand.down(x, y)
            time.sleep(0.8)
            fingers("a thumb resting on %s%s" % (name, how), False, 1)
            lean(True)
            fingers("turned on its side with that thumb there" + how, True, 1)
            lean(False)
            fingers("and upright again" + how, False, 1)
            hand.up()
            d.until(lambda: sh("settings get system accelerometer_rotation").strip(), lambda v: v == "1", 8, "Android turning it by itself again")
            fingers("and with the thumb away" + how, False)
            if not all_:
                break
        lean(True)
        fingers("on its side after that" + how, True)
        lean(False)
        fingers("and upright" + how, False)
        for wait in (0, 0.5, 1.2, 2) if all_ else ():       # the screen goes off so long after it was turned back
            lean(True)
            turns(True)
            lean(False)
            time.sleep(wait)
            sh("input keyevent 26")
            time.sleep(2)
            sh("input keyevent 224")
            fingers("turned back, and the screen off %.1f s after%s" % (wait, how), False)
        for wait in (0, 0.5, 1.2, 2) if all_ else ():       # ... or so long after it was put on its side, and it is turned back while that is off
            lean(True)
            time.sleep(wait)
            sh("input keyevent 26")
            time.sleep(1.5)
            lean(False)
            time.sleep(1.5)
            sh("input keyevent 224")
            fingers("the screen off %.1f s after it was put on its side, turned back in the dark%s" % (wait, how), False)
        if not all_:
            break
        for k in range(7):                                  # not held still
            lean(k % 2 == 0)
            time.sleep(0.4)
        lean(False)
        fingers("turned to and fro" + how, False)
        hand.down(795, 760)
        sh("input keyevent 26")
        time.sleep(1.5)
        sh("input keyevent 224")
        time.sleep(1.5)
        fingers("a thumb on the glass while the screen went off and on, and still there" + how, False, 1)
        hand.up()
        fingers("and away" + how, False)
        for side in (True, False):                          # the keyboard up while it is turned, both ways
            at = g.run("(() => { for (const s of ['s-msg', 's-chat', 's-aprs', 's-claude', 's-wifi', 's-star']) { if (!document.getElementById(s)) continue; go(s); window.__i = [...document.querySelectorAll('#' + s"
                       " + ' input, #' + s + ' textarea')].find(e => e.offsetParent && !e.disabled && /^(text|search|textarea|number)$/.test(e.type)); if (window.__i) { __i.scrollIntoView({ block: 'center' }); return s; } } })()")
            if not at:
                print("     no page here has anything to type into", flush=True)
                break
            time.sleep(0.5)
            press("__i")
            time.sleep(2)
            print("     the keyboard, on %s: %s" % (at, sh("dumpsys input_method | grep -oE 'mInputShown=[a-z]+|mIsInputViewShown=[a-z]+|mWindowVisible=[a-z]+' | sort -u | tr '\\n' ' '", check=False)), flush=True)
            lean(side)
            turns(side)
            g.run("go('s-sum')")
            fingers("turned with the keyboard up, and then the Summary" + how, side)
        g.run("go('s-sum')")
    slow(1)
    # Two fingers that both do something are still two: a pinch on the map. One that only holds it isn't part of that: the map is dragged, and no nearer or farther
    g.run("go('s-gps')")
    d.until(lambda: g.run("typeof gmap !== 'undefined' && !!gmap && gmap.view.r > 0"), bool, 20, "the map")
    time.sleep(1.5)
    x0, y0, w, h = (v * 800 / g.run("innerWidth") for v in g.run("(r => [r.x, r.y, r.width, r.height])(gmap.cv.getBoundingClientRect())"))
    x, y, view = x0 + w / 2, y0 + 32 + h / 2, lambda: g.run("[gmap.view.r, gmap.view.x, gmap.view.y]")                                   # noqa: E731
    was = view()
    hand.down(x - 60, y)
    hand.down(x + 60, y, 1)
    for k in range(1, 7):
        hand.move(x - 60 - 12 * k, y, 0)
        hand.move(x + 60 + 12 * k, y, 1)
    hand.up(1, False)
    hand.up(0)
    now = d.until(view, lambda v: v[0] < 0.8 * was[0], 5, "the map nearer by two fingers, from %s" % was)
    step("two fingers on the map, and it is nearer: %s, and then %s" % (was, now))
    time.sleep(1)
    was = view()
    hand.down(5, y)
    time.sleep(0.8)
    hand.down(x + 60, y, 1)
    for k in range(1, 7):
        hand.move(x + 60 - 20 * k, y, 1)
    hand.up(1, False)
    now = d.until(view, lambda v: v[1:] != was[1:], 5, "the map dragged by one finger with a thumb at the edge, from %s" % was)
    time.sleep(1)
    now = view()
    hand.up(0)
    assert abs(now[0] / was[0] - 1) < 0.01, "with a thumb at the edge a drag made it nearer or farther: %s, and then %s" % (was, now)
    step("a thumb at the edge and one finger on the map: dragged, and as near as it was: %s, and then %s" % (was, now))
    print("   What the tablet wrote down:\n      " + "\n      ".join(d.ask("/api/tab/touch")["lines"][-(40 if all_ else 12):]), flush=True)
    g.run("go('s-sum')")
    o.Page.let_go()
    print("   %d fingers, and what went wrong: %s" % (n, "\n   ".join([""] + dead) if dead else "nothing"), flush=True)
    assert not dead, dead


def glass(d):
    """Tropo OS starts the touch screen's chip again, each time the screen goes off and after each fault that its driver tells of (os/files/product/etc/tropo/touch.sh). The emulator
    has another touch screen, and its driver stands in for the SM-T380's here: Tropo stays as it was, and feels the next finger"""
    root, again_ = "/data/local/tmp/glass", "ROOT=/data/local/tmp/glass sh /product/etc/tropo/touch.sh"
    hand = Hand()
    again(d)
    g = o.Page("/")
    d.until(lambda: g.run("typeof tropoTab + (typeof S === 'undefined' || !S)"), lambda c: c == "objectfalse", 60, "its page")
    says = lambda n="": sh("getprop debug.tropo.touch" + n).strip()                                                                         # noqa: E731
    lines = lambda: d.ask("/api/tab/touch")["lines"]                                                                                        # noqa: E731
    assert (says(), sh("getprop init.svc.tropo_touch").strip()) == ("no such driver", "stopped"), (says(), sh("getprop init.svc.tropo_touch"))
    sh("input keyevent 224; setprop debug.tropo.touch ''; sleep 2; input keyevent 26")
    d.until(says, lambda s: s == "no such driver", 20, "the script, by Android's start-up program, as the screen goes off")
    print("   " + sh("getprop debug.tracing.screen_state; dmesg | grep -a 'touch.sh' | tail -2", check=False).replace("\n", "\n   "), flush=True)
    sh("input keyevent 224; sleep 2")
    step("Android's start-up program starts the script as the screen goes off; this emulator's driver is another, and is left alone")

    chip, driver = [sh("readlink -f /sys/class/input/%s/device/device%s" % (os.path.basename(hand.at), x)).strip() for x in ("", "/driver")]
    chip = os.path.basename(chip)
    sh("rm -rf {r}; mkdir -p {r}/sys/bus/i2c/drivers {r}/sys/bus/i2c/devices/{c} {r}/dev; ln -s {d} {r}/sys/bus/i2c/drivers/t380_fts8; ln -s /sys/power {r}/sys/power; ln -s /dev/kmsg {r}/dev/kmsg; "
       "echo t380-fts8 > {r}/sys/bus/i2c/devices/{c}/name; ls -d {d}/{c} {d}/bind {d}/unbind".format(r=root, c=chip, d=driver))
    g.run("go('s-sum'); window.still = 1")

    def feels(what, said):
        assert re.search(said, says()), says()
        hand = Hand()                                           # (it may have another number now)
        for to in ("s-more", "s-gps", "s-sum"):
            high = re.search(r"type=statusBars frame=\[0,0\]\[\d+,(\d+)\] visible=true", sh("dumpsys window", check=False))
            x, y, w = g.run("(r => [r.x + r.width / 2, r.y + r.height / 2, innerWidth])(document.querySelector('nav button[data-s=\"%s\"]').getBoundingClientRect())" % to)
            hand.tap(x * 800 / w, y * 800 / w + (int(high[1]) if high else 0))
            d.until(lambda: g.run("cur"), lambda c: c == to, 8, "%s: a finger on %s" % (what, to))
        assert g.run("window.still") == 1, what + ": the page began anew"
        step("%s: %s; Tropo is as it was, and feels the finger on %s" % (what, says(), hand.at))

    sh(again_)
    feels("the chip taken from its driver and given back", r"started again \(screen off\), try \d+; 1 times")
    hand.down(400, 400)
    sh(again_)
    feels("with a finger on the glass meanwhile", "; 2 times")
    sh(again_ + " watch > /dev/null 2>&1 & echo $!")
    time.sleep(3)
    for n in (1, 2):
        sh("echo 't380_fts8 3-0049: touch IRQ stopped after controller/transfer error: -5' > /dev/kmsg")
        t = time.monotonic()
        d.until(says, lambda s: "(fault %d)" % n in s, 20, "the chip started again after a fault")
        print("   after %.1f s" % (time.monotonic() - t), flush=True)
        feels("after a fault", r"\(fault %d\)" % n)
    sh("pkill -f 'touch.sh watch'; pkill -x dmesg", check=False)
    n = len(lines())
    sh("input keyevent 26; sleep 3; input keyevent 224")
    print("   " + "\n   ".join(d.until(lambda: lines()[n:], lambda l: any("faults: 2, the last at" in x for x in l), 20, "the faults, written down")), flush=True)
    d.shot("glass")
    o.Page.let_go()


def numb(d, os_=False):
    """A glass that feels nothing, as the real one did once its driver had given up: what to do is said after the power button, twice, with no finger in between (where Tropo OS starts
    the chip again by itself: the second time over); and Home four times over starts the tablet again, unless a finger comes after all"""
    lines = lambda: d.ask("/api/tab/touch")["lines"]                                                                                        # noqa: E731
    boot = lambda: sh("cat /proc/sys/kernel/random/boot_id").strip()                                                                        # noqa: E731
    was, n = boot(), len(lines())
    sh("input keyevent 224; sleep 1; input tap 400 20; sleep 1; input keyevent 26; sleep 2; input keyevent 224" + "; sleep 4; input keyevent 26; sleep 2; input keyevent 224" * (2 if os_ else 1))
    said = d.until(lambda: lines()[n:], lambda l: any("Press Home four times" in x for x in l), 15, "what to do, on the screen")
    print("   " + "\n   ".join(said), flush=True)
    time.sleep(1)
    d.shot("numb-1")
    sh("input tap 400 640")
    n = len(lines())
    sh("input keyevent 3 3 3 3")
    d.until(lambda: lines()[n:], lambda l: any("restarts in 20 seconds" in x for x in l), 15, "that it restarts")
    time.sleep(2)
    d.shot("numb-2")
    sh("input tap 400 640")                                     # a finger after all
    time.sleep(24)
    assert boot() == was and not any("Restarted by Home" in x for x in lines()[n:]), lines()[n:]
    step("Home four times over, and a finger after all: nothing came of it")
    sh("input keyevent 3 3 3 3")
    t = time.monotonic()
    while True:
        assert time.monotonic() < t + 90, "it didn't restart: %s" % lines()[n:]
        time.sleep(1)
        if (sh("cat /proc/sys/kernel/random/boot_id", check=False).strip() or "gone") != was:
            break
    took = time.monotonic() - t
    subprocess.run(["adb", "wait-for-device"], timeout=300)
    booted()
    again(d)
    d.until(held, bool, 120, "the tablet its own again")
    assert any("Restarted by Home" in x for x in lines()), lines()[-5:]
    step("... and without one: off after %.0f s, and Tropo is there again" % took)


def page(d, radio=None):
    """The window's page, with the tablet its own"""
    time.sleep(4)
    g = o.Page()
    d.until(lambda: g.run("document.documentElement.classList.contains('tab-own')"), bool, 30, "its own pages")
    for name in ("more", "wifi", "disp", "clk", "pi"):
        g.run("go('s-%s')" % name)
        time.sleep(4)
        if name == "more":
            g.run("window.scrollTo(0, 9999)")
            time.sleep(1)
        assert g.run("document.documentElement.scrollWidth - innerWidth") <= 0, name
        d.shot("own-" + name)
    g.run("go('s-pi'); window.scrollTo(0, 9999)")
    time.sleep(1)
    d.shot("own-pi-end")
    # Android's picker of files, and its settings, come over it as Tropo opens them
    g.run("go('s-send'); document.getElementById('file').click()")
    print("The picker: %s" % d.until(in_front, lambda w: "MainActivity" not in w and "u0" in w, 20, "Android's picker"), flush=True)
    time.sleep(2)
    d.shot("own-picker")
    press("back")
    d.until(in_front, lambda w: "MainActivity" in w or "tropo.tab.Home" in w, 20, "back from the picker")
    g.run("TropoTab.settings('wifi')")
    d.until(in_front, lambda w: "settings" in w.lower(), 20, "Android's Wi-Fi settings")
    time.sleep(3)                       # (they are said to be in front while they still open: nobody is that quick)
    press("home")
    tropo_in_front(d, "back from them")
    # The Home button, with Tropo in front: the Summary, from any of its pages and from the 3D map, which is a page of its own, and nothing to go back to then
    was = g.run("cur")
    assert was != "s-sum", "Home from Android's settings leaves Tropo as it was"
    g.run("go('s-gps')")
    press("home")
    d.until(lambda: g.run("cur"), lambda c: c == "s-sum", 15, "the Summary, by Home from the GPS page")
    g.run("location.href = '/3d'")
    d.until(lambda: g.run("location.pathname + document.readyState"), lambda c: c == "/3dcomplete", 60, "the 3D map")
    press("home", 4)
    d.until(lambda: g.run("location.pathname + (typeof cur === 'undefined' ? '' : cur)"), lambda c: c == "/s-sum", 60, "the Summary, by Home from the 3D map")
    tropo_in_front(d, "still in front")
    press("back", 2)
    assert g.run("location.pathname + cur") == "/s-sum", "back from there"
    g.run("go('s-plan')")
    for want in ("s-more", "s-sum", "s-sum"):
        press("back", 1)
        d.until(lambda: g.run("cur"), lambda c: c == want, 10, "back to " + want)
    tropo_in_front(d, "nothing behind it")
    bad = [s for s in g.said if "favicon" not in s]
    assert not any("Error" in s and "Failed to load" not in s for s in bad), bad
    step("its pages, Android's picker and settings from them, and Back that ends at the Summary")


# --- Tropo OS: in the emulator's own system ------------------------------------------------------------------------------------------

def ended(s=120):
    end = time.monotonic() + s
    while subprocess.run(["pgrep", "-f", "qemu-system.*-avd tab"], capture_output=True).stdout.strip():
        assert time.monotonic() < end, "the emulator is still there"
        time.sleep(1)


def put_in(package, browser=None):
    """What os/recovery/update-binary does on the tablet"""
    def writable():
        for a in (["root"], ["wait-for-device"], ["remount"]):
            p = subprocess.run(["adb", *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
            print("adb %s: %s" % (a[0], p.stdout.decode().strip()), flush=True)
            time.sleep(3)
        return "ok" in sh("touch /product/.try && rm /product/.try && echo ok", check=False)
    if not writable():
        adb("reboot")
        time.sleep(10)
        booted()
        assert writable(), "the emulator's system can't be written to"
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(package) as z:
            z.extractall(tmp)
        for n in sorted(os.listdir(os.path.join(tmp, "system", "product"))):
            adb("push", os.path.join(tmp, "system", "product", n), "/product/", timeout=300)
    sh("chown -R 0:0 /product/app/TropoTab /product/priv-app/TropoHelper /product/etc/tropo; find /product/app/TropoTab /product/priv-app/TropoHelper /product/etc/tropo -type d -exec chmod 755 {} +")
    print(sh("restorecon -R /product; ls -lZ /product/etc/init /product/etc/tropo /product/app/TropoTab /product/overlay | head -40"), flush=True)
    sh("chmod 644 /product/etc/tropo/* /product/etc/init/tropo.rc /product/etc/sysconfig/tropo.xml /product/etc/permissions/privapp-permissions-tropo.xml")
    if browser:
        for n in browsers():
            # (Chrome is packed in the emulator's system, and unpacked into /data at its first start)
            at = re.findall(r"package:(/(?:system|product|system_ext|vendor)/\S+)/[^/]+\.apk", sh("pm path " + n, check=False))
            at += ["/product/app/Chrome", "/product/app/Chrome-Stub"] if n == "com.android.chrome" else []
            print("out: %s: %s" % (n, " ".join(at)), flush=True)
            sh("rm -rf " + " ".join(at))
        sh("mkdir -p /product/app/Jelly && chmod 755 /product/app/Jelly")
        adb("push", browser, "/product/app/Jelly/Jelly.apk", timeout=300)
        sh("chmod 644 /product/app/Jelly/Jelly.apk; restorecon -R /product/app/Jelly")
    # The emulator's own set-up, which says that it is set up before anybody has looked: a new tablet has none, once fit.sh has run
    wizard = sh("ls -d /system/*app/*Setup* /system_ext/*app/*Setup* /product/*app/*Setup* /system*/*app/*Provision /product/*app/*Provision 2>/dev/null", check=False).split()
    print("out: %s" % (" ".join(wizard) or "nothing"), flush=True)
    for w in wizard:
        if "ManagedProvisioning" not in w:
            sh("rm -rf " + w)
    # ... and nothing kept from its first start: a new tablet
    sh("stop; sleep 3; cd /; rm -rf /data/* 2> /dev/null; sync; ls -A /data", check=False)


def system(d, package, browser=None):
    """Tropo OS on a new tablet: its first start, and the ones after"""
    put_in(package, browser)
    adb("reboot")               # (not the emulator itself: what was written into its system is gone with it)
    t = time.monotonic()
    time.sleep(5)
    subprocess.run(["adb", "wait-for-device"], timeout=300)
    # What shows from the start-up picture to Tropo
    seen, last = [], None
    end = time.monotonic() + 420
    while time.monotonic() < end:
        time.sleep(2)
        sh("input keyevent 224", check=False)               # (its screen may have gone off by itself, on so slow a tablet)
        w = re.sub(r".* u0 (\S+).*", r"\1", in_front() or "nothing yet")
        if w != last:
            last = w
            seen.append(w)
            print("%6.1f s  in front: %s" % (time.monotonic() - t, w), flush=True)
            try:
                d.shot("first-%d" % len(seen))
            except RuntimeError as e:           # (its adb comes and goes at first)
                print(e)
        if o.APP in w and held():
            break
    print(sh("getprop init.svc.tropo_own; cat /data/local/tmp/tropo-os.log; settings get global device_provisioned; settings get secure user_setup_complete", check=False), flush=True)
    assert o.APP in last and held(), "Tropo doesn't have the tablet: %s" % last
    step("a new tablet: Tropo has it %.0f s after it was switched on; before it came %s" % (time.monotonic() - t, ", ".join(seen[:-1])))
    # (the first start's own page says that the tablet is set up: it looks every 0.7 s, and Tropo can be in front before that)
    said = lambda: [sh("settings get " + s).strip() for s in ("global device_provisioned", "secure user_setup_complete")]          # noqa: E731
    end = time.monotonic() + 30
    while said() != ["1", "1"] and time.monotonic() < end:
        time.sleep(1)
    assert said() == ["1", "1"], said()
    again(d)
    v = d.until(lambda: d.ask("/api/tab"), lambda v: v["own"]["has"], 60, "its own")
    assert v["own"]["os"]["version"], v["own"]
    step("Tropo OS %s" % v["own"]["os"])
    for r in ("bool/config_disableUsbPermissionDialogs", "bool/config_disableLockscreenByDefault", "string/android_start_title"):
        print("  %s: %s" % (r, sh("cmd overlay lookup android android:" + r, check=False).strip()), flush=True)
    assert sh("cmd overlay lookup android android:bool/config_disableUsbPermissionDialogs", check=False).strip() == "true"
    print(sh("dumpsys package %s | grep -E 'codePath|flags=|nativeLibrary|primaryCpuAbi' | head; ls -Z /data/user/0 | grep tropo; ps -AZ | grep tropo" % o.APP, check=False), flush=True)


def switched_off(d):
    its(d, {"power": "off"})
    ended()
    step("switched off from its page: the emulator has gone")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("--out", default="shots")
    ap.add_argument("--look", action="store_true", help="its pages too: Android's browser part has to be new enough")
    ap.add_argument("--os", help="Tropo OS's package, made for the emulator's processor: into its system")
    ap.add_argument("--browser", help="LineageOS's web browser, into the emulator's system with it")
    ap.add_argument("--kestrel", choices=("too", "only"), help="a pretend Kestrel DROP too, or nothing but that")
    ap.add_argument("--tbeam", help="a pretend T-Beam Supreme too: its program, built for this computer (pretend_tbeam.py)")
    ap.add_argument("--turn", choices=("too", "only"), help="on its side and back, and held by its edge, too; or that in every way, and nothing else")
    ap.add_argument("--print", action="store_true")
    ap.add_argument("--firmware")
    ap.add_argument("--m4a")
    d = o.Device(ap.parse_args())
    a = d.a
    os.makedirs(a.out, exist_ok=True)
    bad = None
    try:
        if a.os:
            o.APP = "io.github.cheeseoverdose.tropotab"
            system(d, a.os, a.browser)
        else:
            d.install(allow=False)
            d.start()
            assert d.ask("/api/tab")["own"] == {"has": False, "os": None}
            its(d, {"set": {"bright": 10}}, code=400)
            assert not location(off=True)       # (it has to switch this on, for the Wi-Fi's names and the Kestrel)
            taken(d)
        allowed(d)
        if a.kestrel:
            kestrel(d)
        if a.tbeam:
            tbeam(d, a.tbeam)
        if a.kestrel == "only":
            return
        if a.turn:
            turned(d, a.turn == "only")
            if a.os:
                glass(d)
            if not a.os or a.turn == "only":
                numb(d, a.os)
        if a.turn == "only":
            return
        time.sleep(5)
        sh("input keyevent 224")
        d.shot("held")
        held_there(d)
        controls(d)
        wifi(d)
        locked_wifi(d)
        if a.look:
            page(d)
            sleeps(d)
            web(d)
            step(o.film(d))
            o.heard(d, o.Page())
        was = its(d)["controls"].get("off_s")
        itself_updated(d, a.apk)
        assert its(d)["controls"].get("off_s") == was, "an update leaves the screen's time as it was set"
        held_again(d)                       # (the emulator's own program sets that time to for ever each time Android has come up)
        rescued(d)
        sh("am start -W -n %s/tropo.tab.MainActivity" % o.APP)
        again(d)
        if a.look:              # (its page has come, so it works: only then does it have the tablet again)
            d.until(held, bool, 60, "the tablet its own again")
            step("opened from there, it has the tablet again")
        given_back(d)
        d.shot("given-back")
        if a.os:
            its(d, {"power": "again"})
            time.sleep(15)
            booted()
            d.until(held, bool, 120, "the tablet its own again")
            again(d)
            step("taken again from its own page, with a restart")
            recents(d)
            if a.turn:                      # (with a restart of its own)
                numb(d, a.os)
                recents(d)
        elif a.look:
            sh("am start -W -n %s/tropo.tab.MainActivity" % o.APP)
            time.sleep(5)
        if a.look:
            cams = d.ask("/api/tab/star")["cams"]
            if "front" not in cams:
                step("no camera that looks up from the screen here, so no star fix was practised")
            elif not o.under_the_sky(d, [lambda: o.stars(d, "front"), lambda: o.practice(d)], step):
                return
        if a.os:
            switched_off(d)
    except Exception as e:
        bad = e
        try:
            d.shot("wrong")
        except Exception as e2:
            print("No screenshot: %s" % e2)
    finally:
        with open(os.path.join(a.out, "log.txt"), "w") as f:
            f.write(sh("logcat -b main,system,crash,events -d -v time | grep -iE 'tropo|AndroidRuntime|LockTask|FATAL|privapp|avc: .*(tropo|shell)' | "
                       "grep -vE 'notification_enqueue|SystemServerTiming|adbd service|WifiPermissionsUtil|WifiService|input_focus|Ime|wm_|TaskLaunchParams' | tail -700", check=False))
            for n in ("panel", "bridge"):
                f.write("\n===== %s\n" % n + o.mine("cat files/run/%s.log 2>/dev/null" % n, check=False))
    if bad:
        print(sh("getprop init.svc.tropo_own; cat /data/local/tmp/tropo-os.log; ls /product/etc/tropo /product/app", check=False))
        print(open(os.path.join(a.out, "log.txt")).read()[-24000:])
        raise bad
    print("Tropo has the tablet to itself, and gives it back")


if __name__ == "__main__":
    main()
