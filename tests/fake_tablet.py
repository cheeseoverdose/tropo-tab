# fake_tablet.py - a tablet for the tests: droid.py's functions on a computer (TROPOTAB_FAKE=fake_tablet). The programming
# cable is a pseudo-terminal with a simulated radio on its far end, the bridge a process of its own as on the tablet, the
# memory card a folder. What the tests change while it runs is in tablet.json in the app's folder:
#
#   {"usb": [{"name": "/dev/pts/3", "allowed": true}], "cards": [folder, ...], "jack": true, "battery": 80, ...}

import io
import json
import os
import signal
import subprocess
import sys
import termios
import threading
import time
import tty
import wave

_Popen = subprocess.Popen           # (proc.py puts its own in front of it later)
_FILES = os.environ["TROPOTAB_FILES"]
_HERE = os.path.dirname(os.path.abspath(__file__))
_programs = {}


def _given():
    try:
        with open(os.path.join(_FILES, "tablet.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _tell(name, value):
    path = os.path.join(_FILES, name)
    with open(path + ".part", "w") as f:
        json.dump(value, f)
    os.replace(path + ".part", path)


def files_dir():
    return _FILES


def out_dir():
    d = os.path.join(_FILES, "out")
    os.makedirs(d, exist_ok=True)
    return d


def native_lib():
    return os.environ.get("TROPOTAB_LIB") or os.path.join(_HERE, "..", "build", "native", "libtropotab.so")


# --- The cable -------------------------------------------------------------------------------------------------------------------

def usb_list():
    return [dict({"vid": 0x1A86, "pid": 0x7523, "chip": "Ch34x", "product": "USB Serial", "allowed": True}, **u)
            for u in _given().get("usb", [])]


def usb_others():
    return _given().get("usb_others", [])


class _Port:
    def __init__(self, name):
        self.fd = os.open(name, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        tty.setraw(self.fd)
        self.name, self.buf, self.gone = name, b"", None

    def _more(self):
        if not any(u["name"] == self.name for u in usb_list()):
            raise OSError("The cable went: unplugged")
        try:
            self.buf += os.read(self.fd, 65536)
        except BlockingIOError:
            pass

    def read(self, n, ms):
        end = time.monotonic() + ms / 1000
        while True:
            self._more()
            if len(self.buf) >= n or time.monotonic() >= end:
                out, self.buf = self.buf[:n], self.buf[n:]
                return out
            time.sleep(0.001)

    def waiting(self):
        self._more()
        return len(self.buf)

    def forget(self):
        self._more()
        self.buf = b""

    def write(self, data, ms):
        self._more()
        end = time.monotonic() + ms / 1000
        while data:
            try:
                data = data[os.write(self.fd, data):]
            except BlockingIOError:
                if time.monotonic() > end:
                    raise OSError("Error writing after %d msec" % ms)
                time.sleep(0.001)

    def drain(self):
        termios.tcdrain(self.fd)

    def unsent(self):
        return 0

    def set(self, baud, bits, stop, parity):        # (a pseudo-terminal keeps the speed: a radio that has one goes by it)
        a = termios.tcgetattr(self.fd)
        a[4] = a[5] = getattr(termios, "B%d" % baud, termios.B38400)
        termios.tcsetattr(self.fd, termios.TCSANOW, a)

    def lines(self, dtr, rts):                      # every way they have been, for the tests
        with open(os.path.join(_FILES, "lines.txt"), "a") as f:
            f.write("%s %d %d\n" % (self.name, dtr, rts))

    def close(self):
        os.close(self.fd)


class _AirPort(_Port):
    """A LilyGO radio by Bluetooth: tablet.json's "air" has those that are about, each on a pseudo-terminal"""

    def __init__(self, t):
        self.address = t["address"]
        super().__init__(t["tty"])

    def _more(self):
        if not any(t["address"] == self.address and not t.get("away") for t in _given().get("air", [])):
            raise OSError("The radio went out of range or was switched off")
        try:
            self.buf += os.read(self.fd, 65536)
        except BlockingIOError:
            pass


def _bonds(new=None):
    if new is not None:
        _tell("bonds.json", new)
    try:
        with open(os.path.join(_FILES, "bonds.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def ble_pair(address, code, ms):
    t = next((t for t in _given().get("air", []) if t["address"] == address and not t.get("away")), None)
    _bonds([a for a in _bonds() if a != address])
    time.sleep(0.5)
    if t is None:
        raise OSError("The radio didn't answer. Check that it is on and near")
    if code != t.get("code"):
        raise OSError("Wrong code. The radio shows a new one now")
    _bonds(_bonds() + [address])


def ble_paired(address):
    return address in _bonds()


def ble_unpair(address):
    _bonds([a for a in _bonds() if a != address])


def usb_open(name, baud, bits, stop, parity, dtr=True, rts=True):
    if name.startswith("ble:"):
        t = next((t for t in _given().get("air", []) if t["address"] == name[4:] and not t.get("away")), None)
        if not ble_paired(name[4:]):
            raise OSError("The radio isn't paired with the tablet any more")
        if t is None:
            time.sleep(1)
            raise OSError("The radio is out of range")
        return _AirPort(t)
    if not any(u["name"] == name and u["allowed"] for u in usb_list()):
        raise OSError("The cable isn't plugged in")
    if name.startswith("tcp:"):
        from tropotab import standin
        return standin.Port(name)
    p = _Port(name)
    p.set(baud, bits, stop, parity)
    p.lines(dtr, rts)
    return p


# --- Bluetooth: a DROP that reads 21.34 degrees, 56.78 %, 12.40 and 1013.2 hPa ---------------------------------------------------------

def ble_trouble():
    return _given().get("bluetooth")


class _Scan:
    n = 0

    def next(self, ms):
        time.sleep(min(ms / 1000, 0.3))
        about = [{"address": t["address"], "name": "", "local": t["name"], "services": ["383D0001-7CA6-4489-9EFD-34E225A795D0"], "rssi": -55}
                 for t in _given().get("air", []) if not t.get("away")]
        if _given().get("drop", True):
            about.append({"address": "AA:BB:CC:DD:EE:FF", "name": "D3 - 1234567", "local": "D3 - 1234567", "services": [], "rssi": -60})
        self.n += 1
        return about[self.n % len(about)] if about else None

    def count(self):
        return int(_given().get("ble_heard", 4)) + bool(_given().get("drop", True))

    def stop(self):
        pass


def ble_scan(service, closely):
    with open(os.path.join(_FILES, "ble_looks"), "a") as f:
        f.write("c" if closely else "-")
    return _Scan()


class _Link:
    VALUES = {"12630001": 2134, "12630002": 5678, "12630004": 1240, "12630007": 10132}

    def connected(self):
        return bool(_given().get("drop", True))

    def read(self, uuid, ms):
        return b"\x01" + self.VALUES[uuid[:8]].to_bytes(2, "little")

    def close(self):
        pass


def ble_link(address, ms):
    if _given().get("ble_refuses"):
        raise OSError(_given()["ble_refuses"])
    return _Link()


# --- Sound --------------------------------------------------------------------------------------------------------------------------------

def sound_plugged(listening):
    return {"id": 3, "name": "Headset jack", "usb": False} if _given().get("jack", True) else None


class _Play:
    def __init__(self, wav):
        with wave.open(wav) as w:
            self.seconds = w.getnframes() / w.getframerate() / float(_given().get("faster", 1))
        self.end = time.monotonic() + self.seconds
        with open(wav, "rb") as f:
            data = f.read()
        with open(os.path.join(_FILES, "played.wav"), "wb") as f:
            f.write(data)

    def ended(self, ms):
        time.sleep(max(0, min(ms / 1000, self.end - time.monotonic())))
        return time.monotonic() >= self.end

    def stop(self):
        self.end = 0

    def error(self):
        return None


def sound_play(wav):
    return _Play(wav)


class _Listen:
    """The sound in heard.wav, over and over with a second of quiet between; quiet with none"""

    def __init__(self, rate):
        self.rate, self.data, self.t = rate, b"", time.monotonic()
        try:
            with wave.open(os.path.join(_FILES, "heard.wav")) as w:
                assert w.getframerate() == rate
                self.data = w.readframes(w.getnframes())
        except OSError:
            pass
        self.at, self.off = 0, False

    def read(self, n):
        if self.off:
            return b""
        fast = float(_given().get("faster", 1))
        self.t = max(self.t + n / 2 / self.rate / fast, time.monotonic() - 1)
        time.sleep(max(0, self.t - time.monotonic()))
        out = self.data[self.at:self.at + n]
        self.at += n
        return out + bytes(n - len(out))

    def stop(self):
        self.off = True


def sound_listen(rate):
    return _Listen(rate)


def media_sound(path, most_s):
    p = _Popen(["ffmpeg", "-v", "error", "-nostdin", "-i", path, "-vn", "-ac", "1", "-ar", "44100", "-t", str(most_s), "-f",
                "s16le", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate()
    if p.returncode or not out:
        raise OSError("There's no sound in it")
    return 44100, out


# --- PDFs, the camera -------------------------------------------------------------------------------------------------------------------------

def pdf_pages(path):
    out = _Popen(["pdfinfo", path], stdout=subprocess.PIPE).communicate()[0].decode()
    n = [line.split()[-1] for line in out.splitlines() if line.startswith("Pages:")]
    if not n:
        raise OSError("not a PDF")
    return int(n[0])


def pdf_page(path, page, dpi, most, png):
    p = _Popen(["pdftoppm", "-png", "-r", str(dpi), "-f", str(page + 1), "-l", str(page + 1), "-singlefile", path, png + ".x"])
    p.wait()
    os.replace(png + ".x.png", png)


def everybody():
    return _given().get("everybody", [])


def cam_find(front):
    return {False: 0, True: 1}[front] if _given().get("camera", True) else -1


class _Cam:
    def __init__(self, number, live, still):
        self.number, self.size, self.big, self.n = number, (live, live * 3 // 4), (still * 5 // 4, still * 15 // 16), 0
        self._did("open")

    def _did(self, what):
        with open(os.path.join(_FILES, "camera_did"), "a") as f:
            f.write("%s %d\n" % (what, self.number))

    def _picture(self, size, turn=None):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", size, (30, 90, 140) if self.number == 0 else (120, 60, 90))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, size[0] // 4, size[1] // 4), fill=(250, 210, 60))     # its top left corner
        d.text((size[0] // 2, size[1] // 2), str(self.n), fill=(255, 255, 255))
        b = io.BytesIO()
        kw = {}
        if turn:
            e = Image.Exif()
            e[0x0112] = turn
            kw["exif"] = e
        im.save(b, "JPEG", quality=80, **kw)
        return b.getvalue()

    def live(self, ms, quality):
        time.sleep(0.05)
        self.n += 1
        return self._picture(self.size)

    def photo(self):
        time.sleep(0.2)
        self._did("photo")
        return self._picture(self.big, _given().get("exif"))

    def close(self):
        self._did("close")


def cam_open(number, live, still):
    if not _given().get("camera_allowed", True):
        raise OSError("Tropo Tab isn't allowed to use the camera")
    return _Cam(number, live, still)


# The camera set by hand, and the tilt chip (Stars.java), with somebody who does as the page says: "stars": {"poses": [{"felt": [x, y, z], and either
# "dots": [[x, y, light], ...] with "ms", when that was, or neither: a ceiling}, ...], "pause", "hand": seconds}. After each look the hands come: the tablet is
# moved for a moment, and lies still as the next pose has it. Opened again it begins with the first pose, or with "goes_on" where it was. What it was told is in
# stars_did
def star_cams():
    given = _given().get("stars", {})
    if not _given().get("camera", True):
        return []
    one = dict(manual=True, level=1, exp=[20000, given.get("longest", 500000000)], iso=[100, 1600], analog=1600, focal=2.3, frame=600000000)
    small = given.get("size", [2560, 1920])
    return [dict(one, id="0", front=False, w=small[0], h=small[1], turn=90, wide=small[0] * 1.12e-3, focal=3.0, near=10.0),
            dict(one, id="1", front=True, w=small[0], h=small[1], turn=270, wide=small[0] * 1.12e-3)]


class _Stars:
    def __init__(self, which):
        self.which, self.looks, self.since, self.closed = which, 0, time.monotonic(), False
        self.size = _given().get("stars", {}).get("size", [2560, 1920])
        self.how, self.step = (0, 0), 0
        if _given().get("stars", {}).get("goes_on") and os.path.exists(os.path.join(_FILES, "stars_did")):
            with open(os.path.join(_FILES, "stars_did")) as f:
                self.looks = sum(line.startswith("look ") and not line.endswith(" of 1\n") for line in f)
        self._did("open " + which)

    def _did(self, what):
        with open(os.path.join(_FILES, "stars_did"), "a") as f:
            f.write(what + "\n")

    def _pose(self, k):
        p = _given().get("stars", {}).get("poses") or [{"felt": [0.1, -0.1, 9.8 if self.which == "1" else -9.8]}]
        return p[min(k, len(p) - 1)]

    def set(self, ns, iso, near):
        self.how = (int(ns), int(iso))
        self._did("set %d %d %g" % (ns, iso, near))

    def rows(self, n):
        self.step = n
        if n:
            self._did("rows %d" % n)

    def now(self, ms):
        g = _given().get("stars", {})
        pause, hand, t = g.get("pause", 0.3), g.get("hand", 0.6), time.monotonic() - self.since
        waiting = self.looks and t < pause
        moving = self.looks and pause <= t < pause + hand
        felt = self._pose(self.looks - 1 if waiting else self.looks)["felt"]
        jump = 0.6 if moving else g.get("rough", 0.004)
        return json.dumps({"n": ms // 5, "felt": [v + (0.2 if moving else 0) for v in felt], "jump": jump, "exp": self.how[0], "iso": self.how[1], "got": 0, "wanted": 0})

    def look(self, path, frames, most):
        import numpy as np
        if self.closed:
            raise OSError("The camera was closed")
        g, p, (w, h) = _given().get("stars", {}), self._pose(self.looks), self.size
        n = min(int(frames), 40)
        if self.how[0] > g.get("really", 1e18):             # (it said it could look for so long, and gives nothing)
            time.sleep(1)
            raise OSError("The camera gave no picture for %d s" % (most // 1000))
        time.sleep(g.get("takes", 0.5))
        rng = np.random.default_rng(self.looks)
        level = p.get("level", 18 if "dots" in p else 200)
        a = rng.normal(level * n, 2.2 * np.sqrt(n), (h, w)).astype(np.float32)
        for x, y, light in p.get("dots", []):
            x0, y0 = int(x) - 6, int(y) - 6
            if x0 < 0 or y0 < 0 or x0 + 13 > w or y0 + 13 > h:
                continue
            yy, xx = np.mgrid[y0:y0 + 13, x0:x0 + 13]
            a[y0:y0 + 13, x0:x0 + 13] += min(210, light * 40) * n * np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / 2.4)
        if "dots" not in p:                                 # a ceiling, with a lamp: as bright as it is set to be
            level = min(255.0, 90 * self.how[0] / 1e9 * self.how[1] * g.get("lamp", 0.25)) if self.how[0] else 110.0
            yy, xx = np.mgrid[0:h, 0:w]
            a = np.minimum(255, level * (0.75 + 0.35 * np.sin(xx / 37.0) + 0.25 * np.cos(yy / 53.0)) + rng.normal(0, 1.5, (h, w))).astype(np.float32) * n
        lean = g.get("written", w) - (self.step or w)       # (Android says a row is w long; the camera wrote them so)
        if lean:
            for y in range(h):
                a[y] = np.roll(a[y], y * lean % w)
        for x, y in g.get("faults", []):                    # what is wrong with its chip stays where it is
            a[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2] += 190 * n * np.array([[.3, .6, .3], [.6, 1, .6], [.3, .6, .3]])
        np.clip(a, 0, 255 * n).astype("<u2").tofile(path)
        self._did("look %d of %d" % (self.looks, frames))
        if frames > 1:                                      # (one picture alone is only to see how light it is: the tablet stays where it lies)
            self.looks += 1
            self.since = time.monotonic()
        up = time.clock_gettime(time.CLOCK_BOOTTIME) * 1000 - 250
        return json.dumps({"n": 1600, "felt": p["felt"], "jump": p.get("jump", 0.005), "w": w, "h": h, "frames": n, "stride": w, "rows": self.step or w, "exp": self.how[0], "iso": self.how[1], "mean": level,
                           "ms": p.get("ms", time.time() * 1000 - 250), "up": up, "took": 8000, "late": 560.0, "ends": False})

    def close(self):
        if not self.closed:
            self.closed = True
            self._did("close")


def star_open(which):
    if not _given().get("camera_allowed", True):
        raise OSError("Tropo Tab isn't allowed to use the camera")
    return _Stars(which)


# --- The tablet itself -------------------------------------------------------------------------------------------------------------------------------

def now():
    g = _given()
    may = dict({"microphone": True, "camera": True, "files": True, "location": True}, **g.get("may", {}))
    return {"uptime": time.monotonic(), "battery": g.get("battery", 80), "charging": g.get("charging", False), "battery_c": 27.5,
            "free_mb": g.get("free_mb", 5200), "addresses": g.get("addresses", ["127.0.0.1"]), "may": may,
            "bluetooth": g.get("bluetooth")}


def about():
    return {"model": "samsung SM-T380", "android": "9", "sdk": 28, "abi": "armeabi-v7a", "version": "0.1", "code": 1,
            "has_camera": True, "has_usb_host": True, "total_mb": 11000, "debug": True}


def network():
    g = _given()
    return {"online": g.get("online", False), "free": g.get("free", True), "wifi": None, "gateway": g.get("gateway")}


# Its own satellite receiver: "gps": {"has", "may", "on", "seen", "used", "fix": {"lat", ...}, "stars", "mode", ...}. On for as long as it is asked for
_gps = {"until": 0.0, "began": None}


def gps_want(ms):
    now = time.monotonic()
    if _gps["until"] < now:
        _gps["began"] = now
    _gps["until"] = now + ms / 1000


def gps_state():
    g, now = _given().get("gps", {"has": False}), time.monotonic()
    on = bool(g.get("has") and g.get("may", True) and g.get("on", True) and now < _gps["until"])
    s = {"has": g.get("has", False), "may": g.get("may", True), "on": g.get("on", True), "running": on,
         "ran_s": g.get("ran_s", int(now - _gps["began"])) if on else 0, "seen": g.get("seen", 0) if on else 0,
         "used": g.get("used", 0) if on else 0, "chip": None, "fix": None}
    if on and g.get("fix"):
        s.update(fix=dict({"alt": None, "time": int(time.time()), "kmh": 0.0, "course": None, "acc": 5.0, "hdop": 0.9}, **g["fix"]), age_ms=200)
    s.update({k: g[k] for k in ("stars", "mode", "vdop", "pdop", "first_s", "held_s") if on and k in g})
    return s


def cards():
    return [{"path": p, "name": "SD card", "usb": False, "own": os.path.join(p, "Android", "data", "tropo.tab", "files")} for p in _given().get("cards", []) if os.path.isdir(p)]


def program_start(name):
    if name in _programs and _programs[name].poll() is None:
        return True
    _programs[name] = _Popen([sys.executable, "-c", "from tropotab import worker; worker.main(%r)" % name],
                             start_new_session=True)
    return True


def program_stop(name):
    p = _programs.pop(name, None)
    if p is not None and p.poll() is None:
        os.killpg(p.pid, signal.SIGKILL)
        p.wait(10)
    return True


def program_wanted(name):
    return name in _programs


def panel_ready(address, key):
    _tell("ready.json", {"address": address, "key": key})


def panel_doing(text):
    _tell("doing.json", text)


def panel_state(text, busy, stay, lily=False, drop=False, by_air=False):
    _tell("state.json", {"text": text, "busy": busy, "stay": stay, "lily": lily, "drop": drop, "air": by_air})


def at_boot(yes=None):
    if yes is not None:
        _tell("boot.json", bool(yes))
    try:
        with open(os.path.join(_FILES, "boot.json")) as f:
            return json.load(f)
    except OSError:
        return False


# --- The whole tablet, Tropo's own (tablet.json: "own": true, and "os": true for Tropo OS). What it was told is in own.json -------

_ZONE = {"Pacific/Auckland": ("New Zealand Daylight Time", 13.0), "Etc/UTC": ("Coordinated Universal Time", 0.0)}
_NEAR = [("Home Wi-Fi", 4, "wpa"), ("Barn", 2, "wpa"), ("Cafe", 3, "open"), ("New one", 1, "sae"), ("eduroam", 2, "other")]
_own = {"bright": 60, "off_s": 300, "turn": "auto", "media": 50, "warnings": 70, "auto_time": True, "zone": "Pacific/Auckland",
        "bluetooth": True}
_net = {"on": True, "now": None, "saved": {"Boat": "whatever1"}, "joining": None, "until": 0, "failed": None}
_did = []


def _done(*what):
    _did.append(list(what))
    _tell("own.json", _did)


def owner():
    return bool(_given().get("own"))


def give_back():
    _done("give_back")


def install(name):
    if not owner():
        raise OSError("Android asks before it installs something here")
    _done("install", name)


def controls():
    name, h = _ZONE.get(_own["zone"], (_own["zone"], 0.0))
    has = _given().get("os")            # (true, or "old": one that doesn't start the touch screen's chip again)
    os_ = {"version": "1.16", "base": "24.0-20261208-UNOFFICIAL-gta2swifi", "glass": has != "old"} if has else None
    return dict(_own, now=int(time.time() * 1000), zone_name=name, zone_h=h, owner=owner(), os=os_)


def control(what, value):
    if not owner():
        raise OSError("Android keeps this to itself here")
    if what not in dict(_own, now=0):
        raise OSError("No such setting: " + what)
    if what != "now":
        _own[what] = (value == "true") if type(_own[what]) is bool else type(_own[what])(value)
    _done("set", what, value)


def clock_from_radio(t):
    if not owner() or _given().get("online"):
        return False
    _tell("clock.json", t)
    return True


def power(what):
    _done("power", what)


def wifi(look):
    if _net["joining"] and time.monotonic() > _net["until"]:
        name, password = _net["joining"]
        _net["joining"] = None
        if password == "wrong password":
            _net["failed"] = {"name": name, "why": "It didn't let the tablet on: is the password right?"}
        else:
            _net["saved"][name], _net["now"] = password, name
    near = [{"name": n, "level": lv, "wants": w, "saved": n in _net["saved"]} for n, lv, w in _NEAR] if _net["on"] else []
    out = {"has": True, "on": _net["on"], "near": near, "saved": sorted(set(_net["saved"]) - {n for n, _, _ in _NEAR})}
    if _net["on"] and _net["now"]:
        out["now"] = {"name": _net["now"], "level": 4, "address": "192.168.1.40", "mbps": 72, "ghz": "2.4"}
    if _net["joining"]:
        out["joining"] = _net["joining"][0]
    if _net["failed"]:
        out["failed"] = _net["failed"]
    return out


def wifi_power(on):
    _net.update(on=on, joining=None, failed=None)
    if not on:
        _net["now"] = None


def wifi_join(name, password):
    wants = {n: w for n, _, w in _NEAR}.get(name)
    if wants == "other":
        raise OSError("This one wants more than a password: join it in Android's settings")
    if name not in _net["saved"] and wants != "open" and not 8 <= len(password or "") <= 63:
        raise OSError("A Wi-Fi password has 8 to 63 characters")
    _net.update(joining=(name, password), until=time.monotonic() + 1.0, failed=None)


def wifi_forget(name):
    _net["saved"].pop(name, None)
    if _net["now"] == name:
        _net["now"] = None


def quit():
    for n in list(_programs):
        program_stop(n)
    threading.Timer(0.3, os._exit, (0,)).start()


def screen(most):
    """"screen": false in what it has: something else than Tropo is in front"""
    if _given().get("screen") is False:
        raise OSError("Tropo isn't in front on the tablet")
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (int(most * 0.625), most), (11, 16, 20))
    ImageDraw.Draw(im).rectangle((20, 20, 300, 120), fill=(79, 215, 157))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()
