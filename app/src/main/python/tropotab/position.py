# position.py - where you are. The radio on the cable says it, as on the Pi; and when none does, one of these stands in for it, for
# everything on the page that goes by a position (the maps, the 3D map, the tides, distances, the satellites' passes):
#
#   the tablet   its own satellite receiver, if there is one in it (Gps.java). On only while Tropo is looked at or keeps a track,
#                and nothing better says where you are
#   a phone      or anything else on the same Wi-Fi that sends NMEA 0183, the sentences every GPS and chartplotter speaks: sent here
#                (UDP or TCP, port 10110), or fetched from there (TCP), as the phone's app does it. Only once it is switched on
#
# It is put into what the bridge says of the radio's GPS, so the Pi's programs and pages need to know nothing of it: "from" says
# whose it is. A track is kept of it only when that is switched on: a radio keeps its own. What sits still leaves none (still.py).

import calendar
import re
import select
import socket
import threading
import time
import traceback

from . import droid, settings, still, tracks

LIVE_S = 15.0               # a position older than this isn't where you are now
RADIO_LIVE_S = 25.0         # the radio on the cable is asked every ten seconds
LOOKED_S = 6.0              # the page asks how things are every second while it shows
WANT_MS = 8000
PORT = 10110                # NMEA 0183 over a network
PHONE_PORTS = (11123, 50000)            # GPS2IP's on an iPhone, and Share GPS's on an Android phone, as they come
AGAIN_S = 8.0
STEP_M, STEP_S, GAP_S = 12.0, 4.0, 180.0       # a track's points: so far apart, no oftener; a new stretch after a gap
KEEP_S = 30.0
ORDER = {"radio": ("radio", "tablet", "phone"), "tablet": ("tablet", "radio", "phone"), "phone": ("phone", "radio", "tablet")}
KNOT = 1.852


# --- NMEA ----------------------------------------------------------------------------------------------------------------------------

def sentence(line):
    """An NMEA sentence's fields, or None when it isn't one or came wrong: ["GPRMC", ...]"""
    m = re.match(r"^\$([A-Z]{2}[A-Z]{3},[^*$\r\n]*)(?:\*([0-9A-Fa-f]{2}))?\s*$", line)
    if not m:
        return None
    if m.group(2):
        x = 0
        for c in m.group(1).encode("latin-1", "replace"):
            x ^= c
        if x != int(m.group(2), 16):
            return None
    return m.group(1).split(",")


def _degrees(v, side):
    """ddmm.mmmm and N, S, E or W in degrees"""
    x = float(v)
    d = int(x // 100)
    x = d + (x - 100 * d) / 60
    return -x if side in "SW" else x


def _n(v):
    try:
        return float(v)
    except ValueError:
        return None


class Stars:
    """The satellites that a stream of sentences tells of (GSV), and those that the fix comes from (GSA), as the radios tell theirs
    (radio_gps in tropo_pi.py): [[its system's letter, its number, how high it stands, where (-1: not known), how strong, in the fix]]"""
    SYSTEMS = {"GP": "G", "GL": "R", "GA": "E", "GB": "C", "BD": "C", "GQ": "J", "QZ": "J"}
    KEEP_S = 6.0

    def __init__(self):
        self.seen, self.used, self.mode, self.pdop, self.vdop, self.mode_at = {}, {}, 0, None, None, -1e9

    @staticmethod
    def _which(system, n):
        """One satellite by its own number: the sentences have some systems' after each other's"""
        for lo, hi, k, less in ((65, 96, "R", 64), (120, 158, "S", 0), (193, 200, "J", 192), (201, 263, "C", 200), (301, 336, "E", 300), (401, 463, "C", 400)):
            if lo <= n <= hi:
                return k, n - less
        return ("S", n + 87) if system in ("G", None) and 33 <= n <= 64 else (system or "G", n)

    def take(self, f, now):
        who, what = f[0][:2], f[0][2:]
        if what == "GSV":
            left = f[4:]
            for i in range(0, len(left) - 3, 4):
                if left[i]:
                    k, snr = self._which(self.SYSTEMS.get(who), int(left[i])), int(_n(left[i + 3]) or 0)
                    was = self.seen.get(k)
                    if was and now - was[3] < 0.7:          # (the same one on its second frequency)
                        snr = max(snr, was[2])
                    up, to = _n(left[i + 1]), _n(left[i + 2])
                    self.seen[k] = (-1 if up is None or to is None or up < 0 else int(up), -1 if up is None or to is None or up < 0 else int(to) % 360, snr, now)
        elif what == "GSA" and len(f) > 17:
            self.mode, self.pdop, self.vdop, self.mode_at = int(f[2] or 1), _n(f[15]), _n(f[17]), now
            system = {"1": "G", "2": "R", "3": "E", "4": "C", "5": "J"}.get(f[18] if len(f) > 18 else "") or self.SYSTEMS.get(who)
            self.used.update({self._which(system, int(n)): now for n in f[3:15] if n})

    def all(self, now):
        self.seen = {k: v for k, v in self.seen.items() if now - v[3] < self.KEEP_S}
        self.used = {k: t for k, t in self.used.items() if now - t < 3}
        return [[k, n, v[0], v[1], v[2], int((k, n) in self.used)] for (k, n), v in sorted(self.seen.items(), key=lambda a: ("GRECJS".index(a[0][0]), a[0][1]))]


class Nmea:
    """What a stream of sentences says: .fix, as the radio's is, and when it came; and .stars"""

    def __init__(self):
        self.fix, self.at, self.sats, self.said = None, -1e9, None, -1e9
        self.stars = Stars()
        self._gga = (-1e9, {})
        self._left = b""

    def feed(self, data, whole=False):
        """Bytes as they come, in pieces of any size; whole: a packet, which ends a sentence"""
        lines = (self._left + data).split(b"\n")
        self._left = b"" if whole else lines.pop()[-200:]
        for line in lines:
            f = sentence(line.decode("latin-1").strip())
            if f:
                try:
                    self._take(f)
                except (ValueError, IndexError):
                    pass

    def _take(self, f):
        now = time.monotonic()
        what = f[0][2:]
        if what in ("GSV", "GSA"):
            return self.stars.take(f, now)
        if what not in ("RMC", "GGA"):
            return
        self.said = now
        if what == "GGA":
            self.sats = int(_n(f[7]) or 0)
            if f[6] in ("", "0") or not f[2] or not f[4]:
                return
            self._gga = (now, {"alt": None if _n(f[9]) is None else round(_n(f[9])), "sats": self.sats or None, "hdop": _n(f[8])})
            if self.fix is None or now - self.at > 3:   # (one that sends no RMC)
                self._is(now, _degrees(f[2], f[3]), _degrees(f[4], f[5]), int(time.time()), None, None)
            return
        if f[2] != "A" or not f[3] or not f[5]:
            return
        t = None
        if len(f) > 9 and len(f[1]) >= 6 and len(f[9]) == 6:
            t = calendar.timegm((2000 + int(f[9][4:6]), int(f[9][2:4]), int(f[9][:2]), int(f[1][:2]), int(f[1][2:4]), int(f[1][4:6]), 0, 0, 0))
        kn, c = _n(f[7]), _n(f[8])
        self._is(now, _degrees(f[3], f[4]), _degrees(f[5], f[6]), t or int(time.time()), None if kn is None else round(kn * KNOT, 1),
                 None if c is None else round(c) % 360)

    def _is(self, now, lat, lon, t, kmh, course):
        if not (abs(lat) <= 90 and abs(lon) <= 180) or not (lat or lon):
            return
        more = self._gga[1] if now - self._gga[0] < 3 else {}
        self.fix = {"lat": round(lat, 7), "lon": round(lon, 7), "alt": more.get("alt"), "time": t, "speed_kmh": kmh, "course": course,
                    "sats": more.get("sats"), "hdop": more.get("hdop"), "age_ms": 0}
        self.at = now


# --- A phone, or whatever sends NMEA over the Wi-Fi ----------------------------------------------------------------------------------------

class Phone:
    def __init__(self, port=PORT, ports=PHONE_PORTS, at=""):
        self.port, self.ports, self.at = port, ports, at
        self.nmea, self.who, self.why = Nmea(), None, None
        self.on = False
        self._wake = threading.Event()

    def set(self, on):
        if on != self.on:
            self.on = on
            self.nmea, self.who = Nmea(), None
            self._wake.set()

    @property
    def live(self):
        return self.nmea.fix is not None and time.monotonic() - self.nmea.at < LIVE_S

    def _where(self):
        """The phone's own addresses to ask, each with its ports: what was typed, else who the Wi-Fi goes through"""
        typed = settings.get("phone_at").strip()
        m = re.match(r"^([\w.-]+?)(?::(\d{1,5}))?$", typed)
        host = m.group(1) if m else droid.network().get("gateway")
        if not host:
            return []
        return [(host, int(m.group(2)))] if m and m.group(2) else [(host, p) for p in self.ports]

    def run(self):
        while True:
            self._wake.wait()
            self._wake.clear()
            if not self.on:
                continue
            try:
                self._listen()
            except Exception:
                traceback.print_exc()
                time.sleep(5)
                self._wake.set()

    def _listen(self):
        """All of it in one: packets that are sent here, whoever connects here, and one connection to the phone"""
        udp = tcp = None
        into, talk, asked, turn = {}, None, -1e9, 0        # {socket: who}; the connection we made ourselves, when, and to which
        tried = -1e9
        try:
            while self.on:
                now = time.monotonic()
                if (udp is None or tcp is None) and now - tried > 3:        # (and again, while something else has the port)
                    tried = now
                    try:
                        if udp is None:
                            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                            try:
                                s.bind((self.at, self.port))
                            except OSError:
                                s.close()
                                raise
                            udp = s
                        tcp = socket.create_server((self.at, self.port), backlog=2)
                        self.why = None
                    except OSError as e:
                        self.why = "Port %d is in use: %s" % (self.port, e.strerror)
                if talk is not None and now - max(asked, self.nmea.said) > 2 * AGAIN_S:         # (it takes calls, but isn't a GPS; or has gone)
                    talk.close()
                    del into[talk]
                    talk = None
                if talk is None and now - asked > AGAIN_S and now - self.nmea.said > AGAIN_S:
                    there = self._where()
                    if there:
                        asked, (host, port) = now, there[turn % len(there)]
                        turn += 1
                        talk = self._connect(host, port)
                        if talk is not None:
                            into[talk] = host
                    else:
                        asked = now
                for s in select.select([x for x in (udp, tcp) if x] + list(into), [], [], 1.0)[0]:
                    if s is udp:
                        data, frm = s.recvfrom(4096)
                        self._heard(data, frm[0], True)
                    elif s is tcp:
                        c, frm = s.accept()
                        c.setblocking(False)
                        into[c] = frm[0]
                        for old in [x for x in into if x is not talk][:-3]:        # (a phone that came back leaves its old one behind)
                            old.close()
                            del into[old]
                    else:
                        try:
                            data = s.recv(4096)
                        except OSError:
                            data = b""
                        if data:
                            self._heard(data, into[s])
                        else:
                            s.close()
                            del into[s]
                            talk = None if s is talk else talk
        finally:
            for s in [x for x in (udp, tcp) if x] + list(into):
                s.close()

    @staticmethod
    def _connect(host, port):
        try:
            c = socket.create_connection((host, port), timeout=2.0)
            c.setblocking(False)
            return c
        except OSError:
            return None

    def _heard(self, data, who, whole=False):
        was = self.nmea.said
        self.nmea.feed(data, whole)
        if self.nmea.said != was:
            self.who = who


# --- Which of them it is ------------------------------------------------------------------------------------------------------------------

class Position:
    def __init__(self, status, store=None, phone=None):
        """status(): what the bridge says, the radio's GPS in it. store(): where the tracks are kept (gps_store.Store)"""
        self.radio_says, self.store = status, store
        self.phone = phone or Phone()
        self.lock = threading.Lock()
        self.looked = -1e9                      # when the page last asked how things are
        self.own, self.own_at, self.own_state, self.own_sky = None, -1e9, {}, {}
        self.watched = -1e9                     # when the GPS status page last looked at the tablet's own
        self.track, self.kept, self.point = [], time.monotonic(), None
        self.still, self.still_of, self.still_at = None, None, None     # whether it goes anywhere, by whose fixes, and the last one's time
        self.fixed = -1e9                       # when there was a fix for the track last
        self.rest, self.rest_of, self.rest_at = None, None, None        # the same for what the 3D map is told: stays()

    # --- The three of them ---

    def radio(self):
        """Whether the radio on the cable says where it is now"""
        g = self.radio_says().get("gps") or {}
        info, at = g.get("info") or {}, g.get("info_at")
        return bool(g.get("state") in ("connected", "copying", "up to date") and info.get("fix") and "fix" in (info.get("flags") or ())
                    and at is not None and time.monotonic() - at < RADIO_LIVE_S)

    def tablet(self):
        return self.own is not None and time.monotonic() - self.own_at < LIVE_S

    def now(self):
        """What stands in for the radio now: {"from": "tablet" or "phone", "fix", "at"}. None: the radio itself says, or nothing does"""
        for who in ORDER.get(settings.get("position"), ORDER["radio"]):
            if who == "radio" and self.radio():
                return None
            if who == "tablet" and self.tablet():
                return {"from": who, "fix": self.own, "at": self.own_at}
            if who == "phone" and self.phone.live:
                return {"from": who, "fix": self.phone.nmea.fix, "at": self.phone.nmea.at}
        return None

    def status(self):
        """tropo_pi.bridge_status(), with that in the radio's place"""
        st = self.radio_says()
        p = self.now()
        if p:
            g = dict(st.get("gps") or {"state": "no cable"})
            info = dict(g.get("info") or {})
            flags = [f for f in info.get("flags") or [] if f != "fix"] + ["fix"]
            g.update(info=dict(info, fix=dict(p["fix"]), flags=flags), info_at=p["at"])
            g["from"] = p["from"]
            st["gps"] = g
        return st

    def stays(self, who, at, f):
        """Whether that goes nowhere (still.py), for the 3D map: it draws a line behind you. Told each fix as the page asks for it: who says it, when it was true by this clock, and the fix"""
        if self.rest is None or self.rest_of != who:
            self.rest, self.rest_of, self.rest_at = still.Still(rests=True), who, None
        if self.rest_at is None or at - self.rest_at > 0.2:
            self.rest_at = at
            self.rest.fix(at, f["lat"], f["lon"], f.get("acc"), f.get("speed_kmh"), f.get("course"), f.get("hdop"))
        return self.rest.stays

    # --- Each second ---

    def _wanted(self):
        """Whether the tablet's own is to be on: not while the radio says where you are, unless it is to go before the radio's"""
        first = settings.get("position")
        if first != "tablet" and (self.radio() or first == "phone" and self.phone.live):
            return False
        return settings.get("track") or time.monotonic() - self.looked < LOOKED_S

    def _stared(self):
        return time.monotonic() - self.watched < LOOKED_S

    def step(self):
        self.phone.set(settings.get("phone"))
        if self._wanted() or self._stared():
            droid.gps_want(WANT_MS)
        s = droid.gps_state()
        f = s.pop("fix", None)
        self.own_sky = {k: s.pop(k, None) for k in ("stars", "mode", "vdop", "pdop", "first_s", "held_s")}
        self.own_state = s
        if f and s.get("age_ms", 1e9) < LIVE_S * 1000:
            self.own = {"lat": round(f["lat"], 7), "lon": round(f["lon"], 7), "alt": f.get("alt"), "time": f["time"], "speed_kmh": f.get("kmh"),
                        "course": f.get("course"), "sats": s.get("used") or None, "hdop": f.get("hdop"), "age_ms": 0, "acc": f.get("acc")}
            self.own_at = time.monotonic() - s["age_ms"] / 1000.0
        self._tracks()

    def _tracks(self):
        """A point of the track now and then, while one is kept"""
        p = self.now() if settings.get("track") else None
        now = time.monotonic()
        if p and now - p["at"] < 3 and p["at"] != self.still_at:
            f, was = p["fix"], self.point
            if self.still is None or self.still_of != p["from"]:
                self.still, self.still_of = still.Still(), p["from"]
            self.still_at = p["at"]
            lat, lon = self.still.fix(p["at"], f["lat"], f["lon"], f.get("acc"), f.get("speed_kmh"), f.get("course"), f.get("hdop"))
            import gps_store
            far = was and gps_store.distance_m(round(was["lat"] * 1e7), round(was["lon"] * 1e7), round(lat * 1e7), round(lon * 1e7))
            if (f.get("acc") or 0) < 40 and (was is None or far >= STEP_M and now - was["m"] >= STEP_S):
                self.point = {"lat": round(lat, 7), "lon": round(lon, 7), "alt": f["alt"], "time": int(time.time()), "m": now,
                              "seg": was is None or now - self.fixed > GAP_S}
                self.track.append(self.point)
            self.fixed = now
        if self.track and (now - self.kept > KEEP_S or not settings.get("track")):
            self.keep()

    def keep(self):
        """The points not yet written down: a few at a time, as each time the day is added up again"""
        self.kept = time.monotonic()
        points, self.track = self.track, []
        if points and self.store:
            db = self.store()
            try:
                db.add_points(points)
                tracks.own(db, points)
            finally:
                db.close()

    def run(self):
        while True:
            try:
                self.step()
            except Exception:
                traceback.print_exc()
                time.sleep(10)
            time.sleep(1)

    def busy(self):
        """A track being kept: the tablet isn't to sleep"""
        return bool(settings.get("track"))

    # --- For the GPS status page (radio_gps and gps_receivers in tropo_pi.py say what is in each) ---

    PLACE = ("lat", "lon", "alt", "speed_kmh", "course", "time")

    @staticmethod
    def _waits(heard):
        """What one that has no fix yet waits for, as the radios say it"""
        return ("It hears no satellites. It needs open sky above it." if not heard else "It takes 4 satellites or more. Give it more of the sky." if heard < 4 else
                "It hears enough. Hold it still in the open: the first fix takes a minute or two.")

    def _tablets(self):
        s, k = self.own_state, self.own_sky
        if not s.get("has"):
            return None
        live, stars, heard, used = self.tablet(), k.get("stars") or [], s.get("seen") or 0, s.get("used") or 0
        r = {"who": "tablet", "title": "This tablet", "fix": live, "used": used, "heard": heard, "stars": stars, "why": "", "sky": True}
        if not s.get("may", True):
            r.update(fix=False, word="Not allowed", why="Tropo needs your permission to use the tablet's GPS.", button=["Allow it", "allow"])
        elif not s.get("on", True):
            r.update(fix=False, word="Switched off", why="Location is switched off on the tablet.", button=["Switch it on", "location"])
        elif live:
            r.update(word={3: "3D fix", 2: "2D fix"}.get(k.get("mode"), "Fix"), where={a: self.own.get(a) for a in self.PLACE}, corrected=any(x[0] == "S" and x[5] for x in stars),
                     **({"off_m": self.own["acc"], "off_own": True} if self.own.get("acc") else {}), **({"hdop": self.own["hdop"]} if self.own.get("hdop") else {}))
            r.update({a: k[a] for a in ("vdop", "pdop", "held_s") if k.get(a) is not None and (a == "held_s" or self.own.get("hdop"))})
        elif not s.get("running"):
            r.update(word="Resting", why="It comes on while it is needed, or looked at here.")
        else:
            m = (s.get("ran_s") or 0) // 60
            r.update(word="Looking", why=self._waits(heard) if heard or m < 4 else "No satellites in %d minutes. If it is the same outside, this tablet has no GPS." % m)
        if s.get("running"):
            r.update({"ran_s": s.get("ran_s") or 0}, **({"first_s": k["first_s"]} if k.get("first_s") is not None else {}))
        if s.get("chip"):
            r["name"] = s["chip"]
        if not live and self.own:
            r["last"] = dict({a: self.own.get(a) for a in self.PLACE}, age=round(time.monotonic() - self.own_at))
        return r

    def _phones(self):
        ph, now = self.phone, time.monotonic()
        if not settings.get("phone"):
            return None
        n, live = ph.nmea, ph.live
        f, stars = n.fix or {}, n.stars.all(now)
        heard = sum(x[4] > 0 for x in stars)
        r = {"who": "phone", "title": "A phone", "fix": live, "used": (f.get("sats") if live else n.sats) or 0, "stars": stars, "why": "", "sky": True,
             "nostars": "The phone doesn't say which satellites it has." if live else "No satellites yet."}
        if stars:
            r["heard"] = heard
        if live:
            dims = {3: "3D fix", 2: "2D fix"}.get(n.stars.mode if now - n.stars.mode_at < 3 else 0, "Fix")
            r.update(word=dims, where={a: f.get(a) for a in self.PLACE}, **({"hdop": f["hdop"], "off_m": round(f["hdop"] * 4), "off_own": False} if f.get("hdop") else {}))
        else:
            r.update(word="Looking" if now - n.said < LIVE_S else "Waiting", why=ph.why or ("It has no position yet." if now - n.said < LIVE_S else "Nothing comes from the phone. GPS > Your position says how to set it up."))
            if f:
                r["last"] = dict({a: f.get(a) for a in self.PLACE}, age=round(now - n.at))
        if ph.who:
            r["more"] = [["From", ph.who]]
        return r

    def receivers(self, who=""):
        """tropo_pi.gps_receivers: every GPS that can be looked at from here. The tablet's own is on while it is the one that is looked at"""
        import tropo_pi
        every = {"radio": tropo_pi.radio_gps(self.radio_says()), "tablet": self._tablets(), "phone": self._phones()}
        p = self.now()
        uses = p["from"] if p else "radio" if self.radio() else None
        out = [dict(every[k], uses=k == uses) for k in ORDER.get(settings.get("position"), ORDER["radio"]) if every[k]]
        if who == "tablet" or not who and out and (next((r for r in out if r["uses"]), None) or out[0])["who"] == "tablet":
            self.watched = time.monotonic()
        return out

    # --- For its card on the page ---

    def view(self):
        ph, now = self.phone, time.monotonic()
        p = self.now()
        g = self.radio_says().get("gps") or {}
        own = dict(self.own_state, live=self.tablet(), acc=(self.own or {}).get("acc") if self.tablet() else None)
        net = droid.network()
        return {"uses": p["from"] if p else "radio" if self.radio() else None, "first": settings.get("position"), "track": settings.get("track"),
                "radio": {"live": self.radio(), "state": g.get("state") or "off", "sats": ((g.get("info") or {}).get("fix") or {}).get("sats")},
                "tablet": own,
                "phone": {"on": settings.get("phone"), "at": settings.get("phone_at"), "live": ph.live, "who": ph.who, "why": ph.why, "port": ph.port,
                          "heard": now - ph.nmea.said < LIVE_S, "sats": (ph.nmea.fix or {}).get("sats") if ph.live else ph.nmea.sats,
                          "gateway": net.get("gateway")}}
