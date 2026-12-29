# weather.py - what the Weather tab has from the internet, asked for by the tablet itself:
#
#   the sun      NOAA's Space Weather Prediction Center (public domain): how stormy it is now, and for three days the forecast of
#                the Kp index, which says how much the Earth's field is shaken. GPS begins to feel a storm of grade 3 of 5. Asked
#                every 3 hours, every 10 minutes while its page is looked at, and kept: away from the internet the last one stands
#   ducting      William R. Hepburn's maps of tropospheric ducting for Australia and New Zealand (dxinfocentre.com). They are for
#                personal hobby use, and his licence wants them reposted nowhere: so it is off until whoever has the tablet
#                switches it on, they are fetched straight from his site, twice a day, and shown in the app's own window alone,
#                with his name and a way to his page. What is kept is what his page shows now: the forecast and the past week
#   the radar,   which pictures there are to be had (RainViewer; NASA's GIBS, of Japan's Himawari). The page fetches those by
#   the satellite   itself; the radar's come through here where RainViewer's own aren't for a page to look into
#   the rain      ahead: Rainbow Weather's prediction (rainbow.ai), with a key that whoever has the tablet got from them. It stays
#                here: the page gets the prediction's tiles through the tablet, and is never told the key
#   the wind     Open-Meteo (open-meteo.com, CC BY 4.0; free, with no key, for what earns no money): the European weather centre's
#                forecast, hour by hour for five days, at so many places across and down each of the page's three maps. Asked while its
#                page is looked at, the map in sight first and the others after it, a minute apart; and kept, so that all three are
#                there away from the internet
#
# The tides need no internet: web/tides.js.

import calendar
import json
import os
import random
import re
import shutil
import threading
import time
import traceback
import urllib.error
import urllib.request
import zlib

from . import droid, paths, settings

SWPC = os.environ.get("TROPOTAB_SWPC", "https://services.swpc.noaa.gov/products")
RADAR = os.environ.get("TROPOTAB_RADAR", "https://api.rainviewer.com/public/weather-maps.json")
GIBS = os.environ.get("TROPOTAB_GIBS", "https://gibs.earthdata.nasa.gov")
DUCTING = os.environ.get("TROPOTAB_DUCTING", "https://www.dxinfocentre.com")
RAINBOW = os.environ.get("TROPOTAB_RAINBOW", "https://api.rainbow.ai/tiles/v1")
WIND = os.environ.get("TROPOTAB_WIND", "https://api.open-meteo.com/v1/forecast")
AGENT = "tropo-tab (+https://github.com/cheeseoverdose/tropo-tab)"
FOLDER = os.path.join(paths.DATA, "weather")

SUN_S, SUN_SEEN_S, SUN_AGAIN_S = 3 * 3600, 600, 900         # asked so often; while it is looked at; after it went wrong
SUN_KEEPS_S = 3 * 86400                                     # a forecast is for three days
RADAR_S, SATELLITE_S = 90, 240
LAYERS = {"ir": ("Himawari_AHI_Band13_Clean_Infrared", "2km"), "day": ("Himawari_AHI_Band3_Red_Visible_1km", "1km")}
BEHIND_S = 50 * 60                      # how old NASA's newest picture is taken to be when it doesn't say

HOURS = ("006 009 012 015 018 021 024 027 030 036 039 042 048 054 060 066 072 078 084 090 096 102 108 114 120 126 132 138 "
         "144").split()
WEEK = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
LOOKS = (6 * 3600 + 3000, 18 * 3600 + 3000)                 # his maps are new at about 18:00 UTC: looked for after that, and 12 h on
AGAIN_S = 1800
MAP_MOST = 4 << 20

AHEAD = (0, 1800, 3600, 7200, 10800, 14400)                 # which times of Rainbow Weather's prediction, seconds on from its newest
AHEAD_S = 1500                                              # one serves for so long: a tile is two calls, and 10,000 a month are free
RAINBOW_FREE, TILE_CALLS = 10000, 2

# The wind's maps (web/tab-weather.js has the same three): west, south, east, north; and how many places across and down. Open-Meteo gives
# nobody more than 600 places in a minute and 10,000 in a day: these are 1176, asked anew every 3 hours in sight, every 6 out of it
WIND_MAPS = {"n": ((174.4, -38.65, 178.8, -35.95), 26, 17), "i": ((171.9, -41.85, 179.1, -34.25), 17, 22), "z": ((160.2, -47.9, 179.9, -30.5), 18, 20)}
WIND_S, WIND_OTHERS_S, WIND_SEEN_S = 3 * 3600, 6 * 3600, 900
WIND_APART_S = 65                                           # from one map to the next
WIND_HOURS, WIND_AT_ONCE = 121, 150                         # how far ahead; so many places in one question
WIND_MODEL = "ecmwf_ifs"                                    # the European centre's, 9 km fine


class WeatherError(Exception):
    def __init__(self, text, code=0, said=""):
        super().__init__(text)
        self.code = code                                    # what HTTP said, when it said anything
        self.said = said                                    # and the first of what came with it


def fetch(url, who, most, marks=None, timeout=25, headers=None):
    """What is there: (its bytes, or None when it is what marks are of; its marks: {"etag", "modified"})"""
    q = urllib.request.Request(url, headers=dict({"User-Agent": AGENT}, **(headers or {})))
    for name, k in (("If-None-Match", "etag"), ("If-Modified-Since", "modified")):
        if marks and marks.get(k):
            q.add_header(name, marks[k])
    try:
        with urllib.request.urlopen(q, timeout=timeout) as r:
            data = r.read(most + 1)
            if r.headers.get("Content-Encoding") == "gzip":         # (only when it was asked for)
                data = zlib.decompressobj(31).decompress(data, most + 1)
            if len(data) > most:
                raise WeatherError("%s sent more than it should" % who)
            return data, {"etag": r.headers.get("ETag"), "modified": r.headers.get("Last-Modified")}
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, marks
        try:
            said = e.read(300).decode("utf-8", "replace")
        except OSError:
            said = ""
        raise WeatherError("%s doesn't give it now (HTTP %d)" % (who, e.code), e.code, said)
    except zlib.error:
        raise WeatherError("What %s sent came broken" % who)
    except (urllib.error.URLError, OSError) as e:
        raise WeatherError("Can't reach %s: is the tablet on the internet? (%s)" % (who, getattr(e, "reason", None) or e))


PNG = b"\x89PNG\r\n\x1a\n"


def _month(days=0):
    return time.strftime("%Y-%m", time.gmtime(time.time() + 86400 * days))


def _keep(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def _kept(path, first):
    try:
        with open(path) as f:
            v = json.load(f)
        return v if isinstance(v, type(first)) else first
    except (OSError, ValueError):
        return first


# --- The sun --------------------------------------------------------------------------------------------------------------------

def grade(kp):
    """A Kp as NOAA grades storms, 0 to 5: a 5- (4.67) is a G1 already, a 9- (8.67) still a G4"""
    return 5 if kp >= 8.9 else max(0, min(4, int(kp + 0.34) - 4))


def sun_of(scales, kp, at):
    """What NOAA's two answers say. KeyError, TypeError or ValueError when they aren't what they were"""
    def n(v):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None

    def day(d):
        return {"date": str(d["DateStamp"])[:10], "g": n(d["G"]["Scale"]), "s": n(d["S"]["Scale"]), "r": n(d["R"]["Scale"]),
                "blackout": n(d["R"].get("MinorProb")), "blackout3": n(d["R"].get("MajorProb")), "particles": n(d["S"].get("Prob"))}
    rows, head = [], None
    for r in kp:
        if isinstance(r, list):                 # (as it was until March 2026: the names first, then rows of them)
            if head is None:
                head = [str(x) for x in r]
                continue
            r = dict(zip(head, r))
        t = calendar.timegm(time.strptime(str(r["time_tag"])[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S"))
        k, g = float(r["kp"]), re.match(r"G([1-5])", str(r.get("noaa_scale") or ""))
        rows.append([t, round(k, 2), int(g.group(1)) if g else grade(k), str(r.get("observed") or "p")[:1]])
    if not rows:
        raise ValueError("no forecast")
    return {"at": int(at), "now": day(scales["0"]), "last": day(scales["-1"]), "ahead": [day(scales[k]) for k in "123" if k in scales],
            "kp": [r for r in sorted(rows) if r[0] > at - 86400]}


def warning(sun, now):
    """A storm that GPS may feel, here or forecast: {"level", "from", "to", "now"}. None when none is to be seen"""
    if not sun or not -3600 < now - sun["at"] < SUN_KEEPS_S:
        return None
    ahead = [(t, g) for t, _, g, _ in sun["kp"] if g >= 3 and t + 10800 > now]
    here = 0
    if now - sun["at"] < 3 * 3600:              # (NOAA gives navigation as troubled from S3 on, and by flares from R4 on)
        n = sun["now"]
        here = max([v for v, least in ((n["g"], 3), (n["s"], 3), (n["r"], 4)) if v and v >= least] or [0])
    if not ahead and not here:
        return None
    return {"level": max([here] + [g for _, g in ahead]), "from": ahead[0][0] if ahead else None,
            "to": ahead[-1][0] + 10800 if ahead else None, "now": bool(here or ahead[0][0] <= now)}


# --- The satellite: when its newest picture is from -------------------------------------------------------------------------------

def _iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def newest_of(text, now):
    """The end of the last stretch in GIBS's answer on which times a layer has, or None"""
    m = re.search(r"<(?:\w+:)?Domain>(.*?)</(?:\w+:)?Domain>", text, re.S)
    ts = [calendar.timegm(time.strptime(t, "%Y-%m-%dT%H:%M:%SZ")) for t in
          re.findall(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", m.group(1) if m else "")]
    ts = [t for t in ts if now - 86400 < t < now + 600]
    return max(ts) if ts else None


# --- The wind -------------------------------------------------------------------------------------------------------------------------

def wind_places(name):
    """[(latitude, longitude)] of a map's places: row by row from its north, each from its west"""
    (w, s, e, n), nx, ny = WIND_MAPS[name]
    return [(n - (n - s) * j / (ny - 1), w + (e - w) * i / (nx - 1)) for j in range(ny) for i in range(nx)]


def wind_of(places):
    """Open-Meteo's answers about places, one after another, as rows of whole numbers, an hour each: (the first hour, tenths of km/h, degrees
    that the wind comes from, tenths of km/h in gusts or None). KeyError, TypeError or ValueError when they aren't what they were"""
    if not places:
        raise ValueError("nothing in it")
    first = max(int(p["hourly"]["time"][0]) for p in places)        # (the hour may have changed from one question to the next)

    def of(p, what):
        t = p["hourly"]["time"]
        late = first - int(t[0])
        if late % 3600 or int(t[-1]) - int(t[0]) != 3600 * (len(t) - 1):
            raise ValueError("other hours")
        for k, v in p["hourly"].items():
            if k.startswith(what):              # (with the model's name after it, when several are asked)
                if what != "wind_direction" and p["hourly_units"][k] != "km/h":
                    raise ValueError("another unit")
                return v[late // 3600:]
        raise KeyError(what)
    speed, way = [of(p, "wind_speed") for p in places], [of(p, "wind_direction") for p in places]
    a, n, most = 0, 0, min(map(len, speed + way))       # from the first hour that every place has, for as long as they do
    whole = [all(s[h] is not None and d[h] is not None for s, d in zip(speed, way)) for h in range(most)]
    while a < most and not whole[a]:
        a += 1
    while a + n < most and whole[a + n]:
        n += 1
    if n < 12:
        raise ValueError("nothing in it")
    try:                                        # (where one gust is missing, the hour's beside it, or the wind itself)
        gust = [of(p, "wind_gusts") for p in places]
        if sum(g[h] is None for g in gust for h in range(a, a + n)) > n * len(places) // 4:
            raise KeyError("wind_gusts")
        gust = [[int(round(next(v for v in (g[h], *g[max(a, h - 1):h], *g[h + 1:a + n][:1], s[h]) if v is not None) * 10)) for g, s in zip(gust, speed)] for h in range(a, a + n)]
    except (KeyError, IndexError, TypeError):
        gust = None
    return first + 3600 * a, [[int(round(s[h] * 10)) for s in speed] for h in range(a, a + n)], [[int(round(d[h])) % 360 for d in way] for h in range(a, a + n)], gust


class Weather:
    def __init__(self):
        self.lock = threading.Lock()
        self.sun = _kept(os.path.join(FOLDER, "sun.json"), {}) or None
        self.sun_error, self.sun_tried, self.sun_seen = None, 0.0, -1e9
        self.duct = _kept(os.path.join(FOLDER, "ducting.json"), {})
        self.duct_busy, self.duct_tried = None, -1e9
        self.bow = _kept(os.path.join(FOLDER, "rainbow.json"), {})     # {"key", "used": {month: calls}, "at", "say", "rest"}
        self.bow_asked, self.bow_lock = -1e9, threading.Lock()
        self.winds = _kept(os.path.join(FOLDER, "wind.json"), {})      # {map: when it was fetched}
        self.wind_on, self.wind_seen, self.wind_asked, self.wind_rest, self.wind_error = "n", -1e9, -1e9, 0.0, None
        self.going = set()                      # what is being fetched now
        self.have = {}                          # {what: (when, answer)}: the radar's and the satellite's, for a minute or so

    # --- One thing at a time, each in a thread of its own ---

    def _go(self, name, f):
        with self.lock:
            if name in self.going:
                return
            self.going.add(name)

        def does():
            try:
                f()
            except Exception:
                traceback.print_exc()
            finally:
                with self.lock:
                    self.going.discard(name)
        threading.Thread(target=does, daemon=True, name="weather " + name).start()

    @staticmethod
    def online():
        return bool(droid.network()["online"])

    def run(self):
        """What is due is fetched, for as long as the program runs"""
        while True:
            try:
                if self.online():
                    self.due()
            except Exception:
                traceback.print_exc()
            time.sleep(30)

    def due(self):
        now, since = time.time(), time.monotonic() - self.sun_tried
        old = now - self.sun["at"] if self.sun else 1e9
        every = SUN_SEEN_S if time.monotonic() - self.sun_seen < 120 else SUN_S
        if not self.sun_tried or since > (SUN_AGAIN_S if self.sun_error else 60) and not 0 <= old < every:
            self._go("sun", self.sun_look)
        if settings.get("ducting") and self.duct_due(now) and time.monotonic() - self.duct_tried > AGAIN_S:
            self._go("ducting", self.duct_look)
        if time.monotonic() - self.wind_seen < WIND_SEEN_S:
            self.wind_go()

    # --- The sun ---

    def sun_look(self):
        self.sun_tried = time.monotonic()
        try:
            got = [json.loads(fetch(SWPC + "/" + n, "NOAA", 1 << 20)[0]) for n in
                   ("noaa-scales.json", "noaa-planetary-k-index-forecast.json")]
            sun = sun_of(got[0], got[1], time.time())
        except WeatherError as e:
            self.sun_error = str(e)
            return
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            self.sun_error = "NOAA's answer has changed: Tropo has to learn to read it again"
            print("The sun: %r" % e, flush=True)
            return
        self.sun, self.sun_error = sun, None
        _keep(os.path.join(FOLDER, "sun.json"), json.dumps(sun).encode())

    def sun_view(self):
        self.sun_seen = time.monotonic()
        if self.online():
            self.due()
        return {"sun": self.sun, "warning": self.warning(), "error": self.sun_error, "busy": "sun" in self.going}

    def warning(self):
        try:
            return warning(self.sun, time.time())
        except (KeyError, TypeError, IndexError):
            return None

    # --- The radar and the satellite: which pictures there are ---

    def _for(self, name, s, get):
        """What get() gave less than s seconds ago, or gives now; what went wrong isn't asked again for a while either"""
        with self.lock:
            lock = self.have.setdefault(name, [threading.Lock(), -1e9, None])
        with lock[0]:
            if time.monotonic() - lock[1] > s:
                try:
                    lock[2] = get()
                except WeatherError as e:
                    lock[2] = {"error": str(e)}
                lock[1] = time.monotonic() - (0 if "error" not in lock[2] else max(0, s - 15))
            return lock[2]

    def radar(self):
        """{"host", "frames": [[time, path], ...]}: the last two hours, a time every ten minutes, oldest first. New Zealand's rain is often the
        same in six of them, one after another: MetService lets others have a picture an hour (web/rain-worker.js tells which are new)"""
        def get():
            data = fetch(RADAR, "RainViewer", 1 << 20)[0]
            try:
                j = json.loads(data)
                host, frames = str(j["host"]), sorted([int(f["time"]), str(f["path"])] for f in j["radar"]["past"])
            except (KeyError, TypeError, ValueError):
                raise WeatherError("RainViewer's answer has changed: Tropo has to learn to read it again")
            # (the page loads pictures from there: only from RainViewer's own, and only by a plain path)
            if not re.fullmatch(r"https://([\w-]+\.)*rainviewer\.com", host) and "TROPOTAB_RADAR" not in os.environ or \
                    any(not re.fullmatch(r"(/[\w.-]+)+", p) for _, p in frames):
                raise WeatherError("RainViewer's answer isn't one of its own")
            return {"host": host, "frames": frames[-13:]}
        return self._for("radar", RADAR_S, get)

    def rain_tile(self, t, z, x, y):
        """RainViewer's tile of the time t, one of radar()'s, plain: the PNG, or None when there is no such time"""
        j = self.radar()
        path = dict(j.get("frames") or []).get(t)
        return path and fetch("%s%s/512/%d/%d/%d/2/0_0.png" % (j["host"], path, z, x, y), "RainViewer", 1 << 20)[0]

    # --- Rainbow Weather's prediction ---

    def bow_view(self, own):
        """own: asked by the app's own window, which alone may set the key"""
        b = self.bow
        return {"can": own, "on": bool(b.get("key")), "used": b.get("used", {}).get(_month(), 0), "most": RAINBOW_FREE, "say": b.get("say") or ""}

    def _bow_keep(self):
        _keep(os.path.join(FOLDER, "rainbow.json"), json.dumps(self.bow).encode())

    def bow_set(self, key):
        """Another key, or none (""). One that Rainbow Weather doesn't take isn't kept"""
        key = "".join(str(key).split())
        if key:
            if not re.fullmatch(r"[\w.+/=-]{8,200}", key):
                raise WeatherError("That doesn't look like a key: it is one long word of letters and figures")
            try:
                self._bow("/snapshot?layer=precip-global", 1 << 16, key)
            except WeatherError as e:
                if e.code in (401, 403):
                    raise WeatherError("Rainbow Weather doesn't take that key. Is all of it there?")
                raise
        with self.bow_lock:
            self.bow = {"key": key, "used": self.bow.get("used", {})}
            self.bow_asked = -1e9
            self._bow_keep()
        shutil.rmtree(os.path.join(FOLDER, "rainbow"), ignore_errors=True)

    def _bow(self, path, most, key):
        return fetch(RAINBOW + path, "Rainbow Weather", most, headers={"Ocp-Apim-Subscription-Key": key})[0]

    def _bow_fault(self, e):
        """What it means that Rainbow Weather said no; and it isn't asked again for a while"""
        say, rest = str(e), 60
        if e.code in (401, 403):
            say, rest = "Rainbow Weather doesn't take the key any more", 6 * 3600
        elif e.code == 429:
            say, rest = "This month's free calls of Rainbow Weather are used up, or it has had enough for now", 3600
        self.bow.update(say=say, rest=time.time() + rest)
        self._bow_keep()

    def rain_ahead(self):
        """{"at", "steps"}: the prediction there is, or None"""
        b, now = self.bow, time.time()
        if not b.get("key") or now < b.get("rest", 0):
            return None
        with self.bow_lock:
            if not 0 <= now - b.get("at", 0) < AHEAD_S and time.monotonic() - self.bow_asked > 60:
                self.bow_asked = time.monotonic()
                try:
                    at = int(json.loads(self._bow("/snapshot?layer=precip-global", 1 << 16, b["key"]))["snapshot"])
                except WeatherError as e:
                    self._bow_fault(e)
                    return None
                except (KeyError, TypeError, ValueError):
                    self._bow_fault(WeatherError("Rainbow Weather's answer has changed: Tropo has to learn to read it again"))
                    return None
                b.update(at=at, say="")
                b.pop("rest", None)
                b["used"] = {k: n for k, n in b.get("used", {}).items() if k >= _month(-62)}
                self._bow_keep()
                folder = os.path.join(FOLDER, "rainbow")
                for name in os.listdir(folder) if os.path.isdir(folder) else ():
                    if int(name.split("_")[0]) < at - 7200:
                        os.unlink(os.path.join(folder, name))
        return {"at": b["at"], "steps": list(AHEAD)} if now - b.get("at", 0) < 3 * 3600 else None

    def bow_tile(self, at, step, z, x, y):
        """A tile of that prediction, its colours the strength of the echo as it is (dbz_u8): the PNG, or None when it isn't of this one"""
        b = self.bow
        if not b.get("key") or at != b.get("at") or step not in AHEAD or not (3 <= z <= 7 and 0 <= x < 2 ** z and 0 <= y < 2 ** z):
            return None
        path = os.path.join(FOLDER, "rainbow", "%d_%d_%d_%d_%d.png" % (at, step, z, x, y))
        if os.path.exists(path):
            with open(path, "rb") as f:
                return f.read()
        try:
            data = self._bow("/precip-global/%d/%d/%d/%d/%d?color=dbz_u8" % (at, step, z, x, y), 1 << 20, b["key"])
        except WeatherError as e:
            with self.bow_lock:
                self._bow_fault(e)
            raise WeatherError(self.bow["say"], e.code)
        if data[:8] != PNG:
            raise WeatherError("What Rainbow Weather sent isn't a picture")
        with self.bow_lock:
            b["used"] = dict(b.get("used", {}), **{_month(): b.get("used", {}).get(_month(), 0) + TILE_CALLS})
            self._bow_keep()
        _keep(path, data)
        return data

    def satellite(self, kind):
        """{"wms", "layer", "newest", "guess"}: where the pictures of that kind are asked for, and when the newest is from"""
        layer, grid = LAYERS[kind]

        def get():
            now = time.time()
            newest = None
            try:
                url = "%s/wmts/epsg4326/best/1.0.0/%s/default/%s/all/%s--%s.xml" % (GIBS, layer, grid, _iso(now - 43200), _iso(now + 3600))
                newest = newest_of(fetch(url, "NASA", 1 << 20)[0].decode("utf-8", "replace"), now)
            except WeatherError as e:
                if "HTTP" not in str(e):        # (not there at all; an answer that isn't one leaves the guess)
                    raise
            return {"wms": GIBS + "/wms/epsg4326/best/wms.cgi", "layer": layer, "guess": newest is None,
                    "newest": newest or int((now - BEHIND_S) // 600 * 600)}
        return self._for("satellite " + kind, SATELLITE_S, get)

    # --- The wind ---

    @staticmethod
    def wind_file(name):
        return os.path.join(FOLDER, "wind", name + ".json")

    def wind_go(self):
        """The map in sight is fetched when it is due; after it, when nothing has been asked for a minute, one of the others"""
        now, t = time.time(), time.monotonic()
        due = [k for k in sorted(WIND_MAPS, key=lambda k: k != self.wind_on)
               if not 0 <= now - self.winds.get(k, 0) < (WIND_S if k == self.wind_on else WIND_OTHERS_S) or not os.path.exists(self.wind_file(k))]
        if due and t > self.wind_rest and (due[0] == self.wind_on or t - self.wind_asked > WIND_APART_S):
            self._go("wind", lambda: self.wind_look(due[0]))

    def _wind_ask(self, places):
        def ask(model):
            q = {"latitude": ",".join("%.3f" % la for la, _ in places), "longitude": ",".join("%.3f" % lo for _, lo in places),
                 "hourly": "wind_speed_10m,wind_direction_10m,wind_gusts_10m", "models": model, "forecast_hours": str(WIND_HOURS),
                 "wind_speed_unit": "kmh", "timeformat": "unixtime", "cell_selection": "nearest"}
            url = WIND + "?" + "&".join("%s=%s" % kv for kv in q.items() if kv[1])
            j = json.loads(fetch(url, "Open-Meteo", 8 << 20, timeout=40, headers={"Accept-Encoding": "gzip"})[0])
            return j if isinstance(j, list) else [j]
        try:
            return ask(self.winds.get("model", WIND_MODEL))
        except WeatherError as e:
            if e.code != 400 or not self.winds.get("model", WIND_MODEL):
                raise
            # (it has no model of that name any more, say: then whichever it holds for the best there)
            print("The wind: %s" % e.said, flush=True)
            got = ask("")
            self.winds["model"] = ""
            return got

    def wind_look(self, name):
        """One map's forecast, fetched and kept"""
        self.wind_asked, places = time.monotonic(), wind_places(name)
        try:
            got = []
            for k in range(0, len(places), WIND_AT_ONCE):
                for last in (False, True):
                    try:
                        got += self._wind_ask(places[k:k + WIND_AT_ONCE])
                        break
                    except WeatherError as e:
                        if last or e.code != 429 or "inutely" not in e.said:
                            raise
                    time.sleep(WIND_APART_S)    # (two maps right after each other were too many places for one minute: the rest in the next)
            if len(got) != len(places):
                raise ValueError("%d places of %d" % (len(got), len(places)))
            t, speed, way, gust = wind_of(got)
        except WeatherError as e:
            self.wind_error, rest = str(e), WIND_APART_S
            if e.code == 429:                   # (it says which: so many in a minute, in an hour, in a day)
                rest = 6 * 3600 if "aily" in e.said else 1800 if "ourly" in e.said else WIND_APART_S
                self.wind_error = "Open-Meteo has given as much as it does in " + ("a day" if "aily" in e.said else "an hour" if "ourly" in e.said else "a minute")
            self.wind_rest = time.monotonic() + rest
            return
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            self.wind_error, self.wind_rest = "Open-Meteo's answer has changed: Tropo has to learn to read it again", time.monotonic() + 1800
            print("The wind: %r" % e, flush=True)
            return
        box, nx, ny = WIND_MAPS[name]
        now = int(time.time())
        _keep(self.wind_file(name), json.dumps({"at": now, "from": t, "box": box, "nx": nx, "ny": ny, "speed": speed, "way": way, "gust": gust},
                                               separators=(",", ":")).encode())
        self.winds[name], self.wind_error = now, None
        _keep(os.path.join(FOLDER, "wind.json"), json.dumps(self.winds).encode())

    def wind_view(self, name):
        """{"maps": {map: when the one that is here was fetched}, "busy", "error"}; name: the one that is looked at"""
        self.wind_on, self.wind_seen = name, time.monotonic()
        if self.online():
            self.wind_go()
        return {"maps": {k: self.winds[k] for k in WIND_MAPS if self.winds.get(k) and os.path.exists(self.wind_file(k))},
                "busy": "wind" in self.going, "error": self.wind_error, "best": self.winds.get("model") == ""}

    # --- The ducting maps ---

    @property
    def maps(self):
        return self.duct.setdefault("maps", {})

    def duct_due(self, now):
        """Whether one of the day's two looks has come round since the last that went well"""
        off = self.duct.setdefault("off", random.randrange(1200))       # (every tablet at a time of its own)
        day = now // 86400 * 86400
        last = max(t for d in (day - 86400, day) for t in (d + s + off for s in LOOKS) if t <= now)
        return not last <= self.duct.get("looked", 0) <= now + 60

    def duct_next(self, now):
        off, day = self.duct.get("off", 0), now // 86400 * 86400
        return int(min(t for d in (day, day + 86400) for t in (d + s + off for s in LOOKS) if t > now))

    @staticmethod
    def duct_file(name):
        return os.path.join(FOLDER, "ducting", name + ".png")

    def duct_look(self):
        """His page asked what is there; the maps fetched when they are others than those kept, one after another"""
        self.duct_tried = time.monotonic()
        self.duct_busy, mine = [0, 0], self.duct                # (another once it has been switched off)
        try:
            text = fetch(DUCTING + "/tropo_aus.html", "the DX Info Centre", 2 << 20)[0].decode("utf-8", "replace")
            m = re.search(r"tr_map/fcst/aus\d{3}\.png\?(\w+)", text)
            made = m.group(1) if m else ""                      # his mark for this day's
            hours = sorted(set(re.findall(r"fcst/aus(\d{3})\.png", text)))
            hours = hours if len(hours) > 5 else list(HOURS)
            want = [("f" + h, "/tr_map/fcst/aus%s.png" % h) for h in hours] + [("p%d" % n, "/tr_map/archive/%daus.png" % n) for n in range(1, 8)]
            need = [w for w in want if not made or self.maps.get(w[0], {}).get("made") != made or not os.path.exists(self.duct_file(w[0]))]
            self.duct_busy, missing = [0, len(need)], 0
            for k, (name, path) in enumerate(need):
                have = self.maps.get(name) if os.path.exists(self.duct_file(name)) else None
                try:
                    data, marks = fetch(DUCTING + path + ("?" + made if made else ""), "the DX Info Centre", MAP_MOST, have)
                except WeatherError as e:
                    if "HTTP 404" not in str(e):
                        raise
                    missing += 1
                    self.maps.pop(name, None)
                    continue
                if self.duct is not mine:
                    return
                if data is not None:
                    if data[:8] != PNG:
                        raise WeatherError("What the DX Info Centre sent isn't a map")
                    _keep(self.duct_file(name), data)
                self.maps[name] = dict(marks or {}, made=made, got=int(time.time()))
                self.duct_busy[0] = k + 1
                time.sleep(0.15)
            if missing > len(want) // 2:
                raise WeatherError("The DX Info Centre has its maps somewhere else now: Tropo has to learn where")
            for name in set(self.maps) - {w[0] for w in want}:
                del self.maps[name]
            self.duct.update(looked=int(time.time()), made=made, error=None)
        except WeatherError as e:
            mine["error"] = str(e)
        finally:
            self.duct_busy = None
            self._duct_save()

    def _duct_save(self):
        _keep(os.path.join(FOLDER, "ducting.json"), json.dumps(self.duct).encode())
        folder = os.path.join(FOLDER, "ducting")
        for n in os.listdir(folder) if os.path.isdir(folder) else ():
            if n[:-4] not in self.maps:
                os.remove(os.path.join(folder, n))

    def duct_set(self, on):
        settings.put(ducting=bool(on))
        if on:
            self.duct_tried = -1e9
            if self.online():
                self.due()
        else:                                   # nothing of his stays when it isn't wanted
            self.duct = {"off": self.duct.get("off", 0)}
            self._duct_save()

    def duct_view(self):
        on, now = settings.get("ducting"), time.time()
        if not on:
            return {"on": False}

        def when(m):
            t = None
            try:
                t = calendar.timegm(time.strptime(m.get("modified") or "", "%a, %d %b %Y %H:%M:%S %Z"))
            except ValueError:
                pass
            return t
        past = []
        made = re.search(r"(20\d\d)(\d\d)(\d\d)$", self.duct.get("made") or "")
        day = calendar.timegm((int(made.group(1)), int(made.group(2)), int(made.group(3)), 0, 0, 0)) if made else now // 86400 * 86400
        for n in range(1, 8):
            m = self.maps.get("p%d" % n)
            if m:
                t = when(m)
                # (without a date of its own: the last of that weekday before the forecast's day)
                past.append({"id": "p%d" % n, "day": WEEK[n - 1], "t": t if t and now - 9 * 86400 < t else day - 86400 * (((time.gmtime(day).tm_wday + 1) % 7 - (n - 1) - 1) % 7 + 1)})
        return {"on": True, "past": sorted(past, key=lambda p: p["t"]), "maps": [{"id": k, "h": int(k[1:])} for k in sorted(self.maps) if k[0] == "f"],
                "made": self.duct.get("made", ""), "looked": self.duct.get("looked"), "next": self.duct_next(now), "error": self.duct.get("error"),
                "busy": self.duct_busy}
