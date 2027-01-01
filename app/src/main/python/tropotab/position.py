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


class Nmea:
    """What a stream of sentences says: .fix, as the radio's is, and when it came"""

    def __init__(self):
        self.fix, self.at, self.sats, self.said = None, -1e9, None, -1e9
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
        self.own, self.own_at, self.own_state = None, -1e9, {}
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

    def step(self):
        self.phone.set(settings.get("phone"))
        if self._wanted():
            droid.gps_want(WANT_MS)
        s = droid.gps_state()
        f = s.pop("fix", None)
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
