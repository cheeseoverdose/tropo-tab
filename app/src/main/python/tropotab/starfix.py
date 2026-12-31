# starfix.py - More > Star fix: where you are, by the stars alone. The tablet's camera looks up (Stars.java), its tilt chip says which way is down, and the
# page (web/tab-star.js) leads whoever holds it through the photos, finds the stars in them and works out the place (web/starfix.js). Here is what the page
# can't do by itself: the camera and the chip, what is kept of each fix (data/stars/<when>/: its photos and fix.json, all that the page knows of it), and the
# time, which the place hangs on: each second it is out is 370 m. The tablet's own clock may be two seconds out before Android puts it right, so it is
# compared with the internet's (NTP) whenever there is one, and carried on from there by the clock that never jumps. No satellite is asked, nor the network's
# idea of where the tablet is: the time is all that ever comes from elsewhere.

import json
import os
import re
import shutil
import socket
import struct
import threading
import time

from . import droid, lean, paths

FOLDER = os.path.join(paths.DATA, "stars")
FILE = os.path.join(FOLDER, "star.json")
CACHE = os.path.join(paths.RUN, "stars")
SERVERS = [s for s in os.environ.get("TROPOTAB_NTP", "nz.pool.ntp.org,pool.ntp.org,time.google.com").split(",") if s]
IDLE_S = 30                 # the page asks at least each second: so long without, and the camera is let go
CLOCK_S = 1800              # the clock compared again so long after the last time, while the page is looked at
SIDES = ("front", "back")
LEVELS = ("low", "medium", "high", "super")
WHEN = re.compile(r"\d{8}-\d{6}")
SMALL = 480                 # a small photo's width, as good as


def askew(a):
    """By how many dots each row of a picture begins later than the one before it: 0 when all is well, and how many when Android said its rows are longer or
    shorter than the camera wrote them, which makes a picture lean over. None: there is too little in it to tell"""
    import numpy as np
    h, w = a.shape
    y = np.linspace(0, h - 2, 240).astype(int)
    one, two = a[y].astype(np.float32), a[y + 1].astype(np.float32)
    by = list(range(-256, 257, 16))
    far = [float(np.abs(one[:, 256:w - 256] - two[:, 256 + d:w - 256 + d]).mean()) for d in by]
    best, usual, even = min(range(len(by)), key=far.__getitem__), sorted(far)[len(far) // 2], far[by.index(0)]
    if usual < 2.5 * max(far[best], 0.4):
        return None
    # (an edge that runs nearly along the rows fits a little better shifted too: but then hardly shifted at all fits as well)
    return by[best] if even > 0.6 * usual and even > 2 * far[best] else 0


def lengths(w):
    """How long a camera or Android may make the rows of a picture w dots wide"""
    return {w} | {(w + n - 1) // n * n for n in (16, 32, 64, 128, 256)}


def boot_ms():
    """Milliseconds since the tablet started, asleep or not: Android's elapsedRealtime"""
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC)) * 1000


def ntp(server, timeout=2.0):
    """(how far the server's clock is ahead of this one's milliseconds since it started, within how many): one question"""
    host, _, port = server.partition(":")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        s.connect((host, int(port or 123)))
        t0 = boot_ms()
        s.send(b"\x23" + bytes(47))
        d = s.recv(256)
        t3 = boot_ms()
    if len(d) < 48 or d[0] & 7 != 4 or not 0 < d[1] < 16:
        raise OSError("no time from " + host)
    t1, t2 = ((a - 2208988800 + b / 4294967296) * 1000 for a, b in (struct.unpack("!II", d[32:40]), struct.unpack("!II", d[40:48])))
    return (t1 + t2) / 2 - (t0 + t3) / 2, max(1.0, (t3 - t0 - (t2 - t1)) / 2)


class Star:
    def __init__(self, store):
        self.store = store                      # the Camera page's (tropo_pi.CAM): one of them has the camera at a time
        self.lock = threading.RLock()
        self.eye = self.side = self.over = None
        self.asked = 0.0
        self.turn = 0
        self.asking = threading.Lock()
        self.can = None

    # --- What is kept ----------------------------------------------------------------------------------------------------------------

    def _kept(self):
        try:
            with open(FILE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _keep(self, **kw):
        with self.lock:
            k = dict(self._kept(), **kw)
            self._write(FILE, k)
            return k

    @staticmethod
    def _write(path, what):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".part", "w", encoding="utf-8") as f:
            json.dump(what, f, separators=(",", ":"))
        os.replace(path + ".part", path)

    @staticmethod
    def folder(when):
        if not WHEN.fullmatch(str(when)):
            raise ValueError("There is no such fix")
        return os.path.join(FOLDER, when)

    def fix(self, when):
        try:
            with open(os.path.join(self.folder(when), "fix.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            raise ValueError("There is no such fix")

    def fixes(self):
        """Each fix that is kept, the newest first, in short"""
        out = []
        for when in sorted(os.listdir(FOLDER) if os.path.isdir(FOLDER) else [], reverse=True):
            if not WHEN.fullmatch(when):
                continue
            try:
                f = self.fix(when)
            except ValueError:
                continue
            files = os.scandir(self.folder(when))
            out.append(dict({k: f.get(k) for k in ("id", "at", "level", "side", "result")}, photos=len(f.get("shots") or []), bytes=sum(e.stat().st_size for e in files)))
        return out

    def keep(self, fix):
        """All that the page knows of a fix, as it goes on. A practice is not kept"""
        path = self.folder(fix.get("id"))
        if fix.get("level") not in LEVELS or fix.get("side") not in SIDES or not isinstance(fix.get("shots"), list) or len(json.dumps(fix)) > 4 << 20:
            raise ValueError("That is no fix")
        with self.lock:
            self._write(os.path.join(path, "fix.json"), fix)
            has = {int(s["n"]) for s in fix["shots"]}
            for name in os.listdir(path):                   # (a photo that was no good was taken again)
                if name.endswith(".jpg") and int(re.match(r"\d*", name).group() or 0) not in has and fix.get("result"):
                    os.remove(os.path.join(path, name))

    def drop(self, when):
        shutil.rmtree(self.folder(when), ignore_errors=True)

    def learn(self, side, gain, sd, by):
        """What a fix has found out about the tilt chip, for those after it: its scale, how sure that is, and by how much the camera's picture is turned"""
        if side not in SIDES or len(gain) != 4 or len(sd) != 4:
            raise ValueError("gain and sd: four numbers each")
        g = dict(self._kept().get("gain") or {})
        g[side] = {"gain": [float(v) for v in gain], "sd": [float(v) for v in sd], "by": int(by) % 360, "at": time.time()}
        self._keep(gain=g)

    # --- The time --------------------------------------------------------------------------------------------------------------------------

    def clock(self):
        """How the tablet's clock is: {"checked": seconds ago or None, "fast_ms": how far Android's is ahead, "within_ms"}"""
        c, up = self._kept().get("clock"), boot_ms()
        if not c or up < c["up"] or abs((time.time() * 1000 - up) - c["wall"]) > 6e4:       # (started again since, or another clock altogether)
            return {"checked": None, "fast_ms": None, "within_ms": None}
        ago = (up - c["up"]) / 1000
        return {"checked": ago, "fast_ms": time.time() * 1000 - (up + c["base"]), "within_ms": c["within"] + ago * 0.03, "base": c["base"]}     # (30 ppm)

    def check(self):
        """The clock compared with the internet's: the best of a few answers"""
        with self.asking:
            best = None
            for s in SERVERS:
                for _ in range(3):
                    try:
                        a = ntp(s)
                    except (OSError, ValueError):
                        break
                    if best is None or a[1] < best[1]:
                        best = a
                if best and best[1] < 60:
                    break
            if best is None:
                raise ValueError("The internet's clock didn't answer")
            up = boot_ms()
            self._keep(clock={"base": best[0], "within": best[1], "up": up, "wall": time.time() * 1000 - up, "at": time.time()})
        return self.clock()

    def check_soon(self):
        c = self.clock()
        if (c["checked"] is None or c["checked"] > CLOCK_S) and not self.asking.locked() and droid.network().get("online"):
            threading.Thread(target=self._quietly, daemon=True).start()

    def _quietly(self):
        try:
            self.check()
        except ValueError:
            pass

    # --- The camera and the tilt chip ---------------------------------------------------------------------------------------------------------

    def cameras(self):
        """{"front": {...}, "back": {...}}, those that there are: what each can do, and how long and how sensitive to look with it"""
        if self.can is None:
            out = {}
            for c in droid.star_cams():
                side = "front" if c["front"] else "back"
                if side not in out:
                    out[side] = c
            self.can = out
        return self.can

    def view(self):
        k = self._kept()
        try:
            cams, why = self.cameras(), None
        except OSError as e:
            cams, why = {}, str(e)
        self.check_soon()
        return {"cams": cams, "why": why, "fixes": self.fixes(), "clock": self.clock(), "gain": k.get("gain") or {}, "set": k.get("set") or {}, "open": self.side, "now": time.time()}

    def open(self, side):
        """That camera, looking, and the tilt chip read, until close() or nobody asks any more"""
        cams = self.cameras()
        if side not in cams:
            raise ValueError("This tablet has no such camera")
        with self.lock:
            if self.eye is not None and self.side == side:
                self.asked = time.monotonic()
                return
            self.close()
            ready, over, got = threading.Event(), threading.Event(), {}

            def hold():
                """Has the camera to itself: the Camera page waits for as long as this lasts"""
                if not self.store.one.acquire(timeout=9):
                    got["why"] = "The Camera page has the camera: close it first"
                    return ready.set()
                eye = None
                try:
                    for left in (2, 1, 0):          # (Android takes a moment to let go of it)
                        try:
                            eye = got["eye"] = droid.star_open(cams[side]["id"])
                            break
                        except OSError as e:
                            got["why"] = str(e)
                            if left:
                                time.sleep(1)
                    ready.set()
                    while eye is not None and not over.wait(1):
                        if time.monotonic() - self.asked > IDLE_S:
                            break
                finally:
                    if eye is not None:
                        try:
                            eye.close()
                        except OSError:
                            pass
                    self.store.one.release()
                    ready.set()
                    if self.over is over:
                        self.eye = self.side = self.over = None

            self.asked = time.monotonic()
            threading.Thread(target=hold, daemon=True).start()
            ready.wait(40)
            if "eye" not in got:
                over.set()
                raise ValueError(got.get("why") or "The camera didn't answer")
            self.eye, self.side, self.over = got["eye"], side, over
            self.eye.rows(int((self._kept().get("rows") or {}).get(side) or 0))
            os.makedirs(CACHE, exist_ok=True)

    def close(self):
        with self.lock:
            if self.over is not None:
                self.over.set()
            self.eye = self.side = self.over = None

    def _eye(self):
        eye = self.eye
        if eye is None:
            raise ValueError("The camera is off")
        self.asked = time.monotonic()
        return eye

    def now(self, ms):
        """What the tilt chip felt over the last so many ms"""
        return json.loads(str(self._eye().now(max(50, min(10000, int(ms))))))

    def set(self, ns, iso, near):
        self._eye().set(float(ns), int(iso), float(near))

    def look(self, frames, most_ms, when=None, n=0, lit=False):
        """One photo: as many pictures laid on top of one another. What comes of it is at raw(turn); a photo of a fix is kept too. lit: there is light, so whether
        its rows are as long as Android says can be seen; when they aren't, that is put right for good"""
        eye = self._eye()
        with self.lock:
            self.turn = k = self.turn + 1
        path, over = self.raw(k), threading.Event()

        def stay():
            while not over.wait(2):
                self.asked = time.monotonic()
        threading.Thread(target=stay, daemon=True).start()
        try:
            r = json.loads(str(eye.look(path, int(frames), int(most_ms))))
        finally:
            over.set()
        if lit:
            import numpy as np
            lean = askew(np.fromfile(path, "<u2").reshape(r["h"], r["w"]) / np.float32(r["frames"]))
            r["lean"] = lean
            if lean and r["rows"] + lean in lengths(r["w"]):
                rows = dict(self._kept().get("rows") or {})
                rows[self.side] = r["rows"] + lean
                self._keep(rows=rows)
                eye.rows(rows[self.side])
        c = self.clock()
        r.update(turn=k, utc=r["up"] + c["base"] if c["checked"] is not None else r["ms"], checked=c["checked"])
        for old in range(k - 6, k - 2):
            if old > 0 and os.path.exists(self.raw(old)):
                os.remove(self.raw(old))
        if when is not None:
            a = path, r["w"], r["h"], r["frames"]
            if when == "practice":                              # (looked at the right way up, straight after)
                self._photo(*a, os.path.join(CACHE, when), int(n), self.cameras()[self.side]["turn"])
            else:
                threading.Thread(target=self._photo, args=a + (self.folder(when), int(n)), daemon=True).start()
        return r

    @staticmethod
    def raw(k):
        return os.path.join(CACHE, "%d.raw" % int(k))

    @staticmethod
    def _photo(path, w, h, frames, folder, n, turn=0):
        """The photo as a JPEG, so that its stars can be seen: from the sky's own grey up; and a small one, where each star stays"""
        import numpy as np
        from PIL import Image
        a = np.fromfile(path, "<u2").reshape(h, w)
        some = a[::16, ::16].astype(np.float32) / frames
        low, high = float(np.percentile(some, 10)), float(np.percentile(some, 99.8))
        tone = np.clip((np.arange(65536, dtype=np.float32) / frames - low) / max(high - low, 24.0), 0, 1) ** 0.6 * 255
        g = tone.astype(np.uint8)[a]
        os.makedirs(folder, exist_ok=True)
        s = max(1, round(w / SMALL))
        small = g[:h // s * s, :w // s * s].reshape(h // s, s, w // s, s).max(axis=(1, 3))
        for name, im in (("%d-s.jpg" % n, small), ("%d.jpg" % n, g)):
            Image.fromarray(np.ascontiguousarray(np.rot90(im, -(turn // 90)))).save(os.path.join(folder, name + ".part"), "JPEG", quality=80)
            os.replace(os.path.join(folder, name + ".part"), os.path.join(folder, name))


def routes(app, ok, door, star):
    from flask import Response, abort, request, send_file

    def mine():
        if door.known() != "app":                           # the camera and the tablet's own pages are for who holds it
            abort(403)

    @app.route("/api/tab/star", methods=["GET", "POST"])
    def api_tab_star():
        """The page's; POST {"op": open (side), close, now (ms), set (ns, iso, near), look (frames, most, id, n, lit), keep (fix), delete (id), learn (side, gain, sd), clock, choose (set)}"""
        mine()
        if request.method == "GET":
            return ok(**star.view())
        j = request.get_json(force=True) or {}
        op = j.get("op")
        try:
            if op == "open":
                star.open(j.get("side"))
                return ok(now=star.now(500))
            if op == "close":
                star.close()
            elif op == "now":
                return ok(**star.now(j.get("ms", 500)))
            elif op == "set":
                star.set(j["ns"], j["iso"], j.get("near", 0))
            elif op == "look":
                return ok(**star.look(j["frames"], j.get("most", 30000), j.get("id"), j.get("n", 0), j.get("lit") is True))
            elif op == "keep":
                star.keep(j["fix"])
            elif op == "delete":
                star.drop(j.get("id"))
            elif op == "learn":
                star.learn(j["side"], j["gain"], j["sd"], j["by"])
            elif op == "clock":
                return ok(clock=star.check())
            elif op == "choose":
                star._keep(set={k: str(v)[:12] for k, v in dict(j["set"]).items() if k in ("side", "level", "exp", "iso", "long", "ahead", "beep")})
            else:
                raise ValueError("op: open, close, now, set, look, keep, delete, learn, clock or choose")
        except (OSError, KeyError, TypeError) as e:
            raise ValueError(str(e))
        return ok()

    @app.route("/api/tab/star/fix/<when>")
    def api_tab_star_fix(when):
        mine()
        return ok(fix=star.fix(when))

    @app.route("/star/<int:k>.raw")
    def star_raw(k):
        """What a look saw: two bytes a dot, for the page to find the stars in"""
        mine()
        if not os.path.isfile(star.raw(k)):
            abort(404)
        r = Response(open(star.raw(k), "rb").read(), mimetype="application/octet-stream")
        r.headers["Cache-Control"] = "no-store"
        return r

    @app.route("/star/lean")
    def star_lean():
        """How a plumb line leans round a place, as far as it is known (lean.py)"""
        mine()
        b = lean.piece(request.args.get("lat", type=float), request.args.get("lon", type=float))
        return Response(b, mimetype="application/octet-stream", headers={"Cache-Control": "no-store"}) if b else abort(404)

    @app.route("/star/<when>/<name>.jpg")
    def star_photo(when, name):
        mine()
        if not (when == "practice" or WHEN.fullmatch(when)) or not re.fullmatch(r"\d{1,3}(-s)?", name):
            abort(404)
        path = os.path.join(CACHE if when == "practice" else FOLDER, when, name + ".jpg")
        return send_file(path, mimetype="image/jpeg", max_age=3600) if os.path.isfile(path) else abort(404)
