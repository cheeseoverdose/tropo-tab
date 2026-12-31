# fields.py - the wind and the sea, forecast: what the Weather tab's maps and its Today page have from the internet, asked for by the tablet
#
#   the maps     of the wind and of the sea (swell, chop, the current, how warm the water is): Open-Meteo (open-meteo.com, CC BY 4.0; free, with
#                no key, for what earns no money), hour by hour for five days, at so many places across and down each of the page's three
#                maps. The wind is the European weather centre's; the sea's the weather services' that Open-Meteo holds for the best
#   a place      the same of one place, with rain, cloud and air pressure: three days back, for what has stirred the water up and which way the
#                pressure goes, and seven ahead
#   aloft        the wind at the height of the clouds, which carries the rain: web/rain-worker.js moves the radar's pictures with it
#   algae        how much of it there is in the water, as satellites see its green: NOAA CoastWatch's daily map, the clouds' gaps in it filled
#                from the days about it (public). How clear the water is follows from that (web/tab-sea.js)
#
# Asked while somebody looks: the map in sight first, the others after it, a minute apart; and kept, so that all of it is there away from the
# internet. Open-Meteo gives nobody more than 600 places in a minute and 10,000 in a day. The near map's wind and sea go into one minute together, so
# that neither waits for the other; and the maps leave the last few of a minute's to the spots that somebody picks.

import calendar
import json
import math
import os
import threading
import time
import traceback
import urllib.parse

from . import droid, paths, weather
from .weather import WeatherError

FORECAST = os.environ.get("TROPOTAB_WIND", "https://api.open-meteo.com/v1/forecast")
MARINE = os.environ.get("TROPOTAB_SEA", "https://marine-api.open-meteo.com/v1/marine")
ALGAE = os.environ.get("TROPOTAB_ALGAE", "https://coastwatch.noaa.gov/erddap/griddap/noaacwNPPN20VIIRSDINEOFDaily "
                       "https://coastwatch.pfeg.noaa.gov/erddap/griddap/nesdisVHNnoaaSNPPnoaa20NRTchlaGapfilledDaily").split()

# The maps (web/tab-weather.js has the same three): west, south, east, north; and how many places across and down
MAPS = {"n": ((174.4, -38.65, 178.8, -35.95), 22, 14), "i": ((171.9, -41.85, 179.1, -34.25), 17, 22), "z": ((160.2, -47.9, 179.9, -30.5), 18, 20)}
HOURS, AT_ONCE, APART_S, SEEN_S = 121, 150, 65, 900         # how far ahead; so many places in one question; from one map to the next
MINUTE = 540 if "open-meteo.com" in FORECAST else 1 << 30   # so many places all the maps together ask for in a minute (a test's own service has no such limit)
OF_WIND = (("wind_speed_10m", "speed", "km/h"), ("wind_direction_10m", "way", "°"), ("wind_gusts_10m", "gust", "km/h"))
OF_SEA = (("swell_wave_height", "swell", "m"), ("swell_wave_direction", "swell_way", "°"), ("swell_wave_period", "every", "s"),
          ("wind_wave_height", "chop", "m"), ("wind_wave_direction", "chop_way", "°"), ("wind_wave_period", "chop_every", "s"),
          ("ocean_current_velocity", "current", "km/h"), ("ocean_current_direction", "current_way", "°"), ("sea_surface_temperature", "warm", "°C"))
OF_AIR = OF_WIND + (("precipitation", "rain", "mm"), ("cloud_cover", "cloud", "%"), ("pressure_msl", "press", "hPa"), ("temperature_2m", "temp", "°C"))
# Whole numbers are kept: so many of them in one; and one for every so many hours, as often as it is worth it (the tides turn the current)
FINE = {"speed": 10, "gust": 10, "swell": 100, "chop": 100, "every": 10, "chop_every": 10, "current": 100, "warm": 10}
STEP = {"swell": 3, "swell_way": 3, "every": 3, "chop": 3, "chop_way": 3, "chop_every": 3, "warm": 6}
# what: (whose; what of; what it can't do without; which model; how long one serves in sight, and out of it)
KINDS = {"wind": (FORECAST, OF_WIND, "speed way", "ecmwf_ifs", 3 * 3600, 6 * 3600), "sea": (MARINE, OF_SEA, "", "", 6 * 3600, 12 * 3600)}
PLACES = {"air": (FORECAST, OF_AIR, "ecmwf_ifs"), "sea": (MARINE, OF_SEA, "")}
BEFORE, AHEAD, PLACE_S, PLACES_KEPT = 72, 169, 3600, 60     # hours of a place back and ahead; how long that serves; how many are kept
GRID = 0.05                                                 # one place's serves for so many degrees round it
# The wind aloft: a coarse net over all of New Zealand's map, for up there it changes little from one place to the next; the mean of these two heights
# (850 hPa is some 1.5 km up, 700 some 3), hour by hour from so many ago to so many ahead, and how long that serves
ALOFT, LEVELS, ALOFT_BEFORE, ALOFT_AHEAD, ALOFT_S = (MAPS["z"][0], 7, 7), (850, 700), 6, 12, 3 * 3600
OF_ALOFT = tuple(("wind_%s_%dhPa" % (what, l), "%s%d" % (name, l), unit) for l in LEVELS for what, name, unit in (("speed", "speed", "km/h"), ("direction", "way", "°")))
ALGAE_S = 12 * 3600
COARSE = {"n": 1, "i": 1, "z": 3}                           # of the satellite's squares of 9 km every so many


# --- What Open-Meteo says -------------------------------------------------------------------------------------------------------------

def rows_of(places, of, needs=""):
    """Its answers about places, one after another (None: it has nothing of that place), as {name: [a list of all the places' numbers for each
    hour]}, and the first hour. In it are the hours from the first to the last that every place has of what needs names; a number that is missing
    elsewhere is None. KeyError, TypeError or ValueError when the answers aren't what they were"""
    there = [p for p in places if p is not None]
    if not there:
        raise ValueError("nothing in it")
    first = max(int(p["hourly"]["time"][0]) for p in there)         # (the hour may have changed from one question to the next)
    most = None
    for p in there:
        t = p["hourly"]["time"]
        late = first - int(t[0])
        if late % 3600 or int(t[-1]) - int(t[0]) != 3600 * (len(t) - 1):
            raise ValueError("other hours")
        most = min(most or 1 << 30, len(t) - late // 3600)

    def all_of(what, unit):
        out = []
        for p in places:
            if p is None:
                out.append([None] * most)
                continue
            k = next((k for k in p["hourly"] if k.startswith(what)), None)      # (with the model's name after it, when several are asked)
            if k is None:
                raise KeyError(what)
            if unit not in ("°", "°C") and p["hourly_units"][k] != unit:
                raise ValueError("another unit: %s" % p["hourly_units"][k])
            late = (first - int(p["hourly"]["time"][0])) // 3600
            v = p["hourly"][k][late:late + most]
            if any(x is not None and not isinstance(x, (int, float)) for x in v):
                raise ValueError("not a number")
            out.append(v)
        return out
    got = {name: all_of(what, unit) for what, name, unit in of}
    must = [got[k] for k in needs.split()]
    whole = [all(v[h] is not None for g in must for v in g) for h in range(most)]
    a = next((h for h, w in enumerate(whole) if w), most)
    n = next((h for h in range(a, most) if not whole[h]), most) - a
    if n < 12:
        raise ValueError("nothing in it")
    return first + 3600 * a, {k: [[v[h] for v in g] for h in range(a, a + n)] for k, g in got.items()}


def patched(rows, instead=None):
    """rows with what is missing in them taken from the hour beside it, or of the other rows; None when too much is missing"""
    n = len(rows)
    if sum(v is None for r in rows for v in r) * 4 > n * len(rows[0]):
        return None
    return [[next((x for x in (v, rows[h - 1][i] if h else None, rows[h + 1][i] if h + 1 < n else None, instead[h][i] if instead else 0) if x is not None), 0) for i, v in enumerate(r)]
            for h, r in enumerate(rows)]


def _whole(name, rows):
    f = FINE.get(name, 1)
    turn = name.endswith("way")
    return [[None if v is None else int(round(v * f)) % 360 if turn else int(round(v * f)) for v in r] for r in rows[::STEP.get(name, 1)]]


# --- Where the sea is -------------------------------------------------------------------------------------------------------------------

def _rings():
    if not _rings.have:
        with open(os.path.join(paths.WEB, "wx-coast.json"), encoding="utf-8") as f:
            land = json.load(f)["land"]
        for r in land:
            x = y = 0
            ring = []
            for i in range(0, len(r), 2):
                x, y = x + r[i], y + r[i + 1]
                ring.append((x / 1000, y / 1000))
            xs, ys = [p[0] for p in ring], [p[1] for p in ring]
            _rings.have.append((min(xs), min(ys), max(xs), max(ys), ring))
    return _rings.have


_rings.have = []


def on_land(la, lo):
    for w, s, e, n, ring in _rings():
        if w <= lo <= e and s <= la <= n:
            inside, (x0, y0) = False, ring[-1]
            for x1, y1 in ring:
                if (y1 > la) != (y0 > la) and lo < (x0 - x1) * (la - y1) / (y0 - y1) + x1:
                    inside = not inside
                x0, y0 = x1, y1
            if inside:
                return True
    return False


def places_of(name, wet=False):
    """[(latitude, longitude)] of a map's places: row by row from its north, each from its west. wet: None for those that are more than some
    10 km inland, where no sea's forecast reaches"""
    (w, s, e, n), nx, ny = MAPS[name]
    all_ = [(n - (n - s) * j / (ny - 1), w + (e - w) * i / (nx - 1)) for j in range(ny) for i in range(nx)]
    if not wet:
        return all_
    near = [(0, 0)] + [(0.09 * a, 0.115 * b) for a, b in ((0, 1), (1, 0), (0, -1), (-1, 0), (0.7, 0.7), (0.7, -0.7), (-0.7, 0.7), (-0.7, -0.7))]
    return [p if any(not on_land(p[0] + a, p[1] + b) for a, b in near) else None for p in all_]


# --- The green of the algae -------------------------------------------------------------------------------------------------------------

def algae_of(j, at):
    """CoastWatch's answer (ERDDAP's table) as {"day", "box", "nx", "ny", "green": [mg of chlorophyll in a cubic metre, or None]}: row by row from
    the north, each from the west"""
    names, rows = j["table"]["columnNames"], j["table"]["rows"]
    t, la, lo, v = (names.index(k) for k in ("time", "latitude", "longitude", "chlor_a"))
    # (a day of the world's clock, called by its noon; the satellites come over here at its beginning, about half past two in the afternoon)
    day = calendar.timegm(time.strptime(rows[0][t], "%Y-%m-%dT%H:%M:%SZ")) // 86400 * 86400 + 5400
    ys, xs = sorted({round(float(r[la]), 4) for r in rows}, reverse=True), sorted({round(float(r[lo]), 4) for r in rows})
    if len(rows) != len(xs) * len(ys) or len(xs) < 3 or len(ys) < 3 or not at - 200 * 86400 < day < at + 86400:
        raise ValueError("%d squares of %d by %d, of %s" % (len(rows), len(xs), len(ys), rows[0][t]))
    green, col, row = [None] * len(rows), {x: i for i, x in enumerate(xs)}, {y: i for i, y in enumerate(ys)}
    for r in rows:
        if r[v] is not None and 0 < float(r[v]) < 1000:
            green[row[round(float(r[la]), 4)] * len(xs) + col[round(float(r[lo]), 4)]] = float("%.3g" % float(r[v]))
    if not any(green):
        raise ValueError("nothing in it")
    return {"at": int(at), "day": day, "box": [xs[0], ys[-1], xs[-1], ys[0]], "nx": len(xs), "ny": len(ys), "green": green}


class Fields:
    def __init__(self):
        self.lock = threading.Lock()
        self.index = weather._kept(os.path.join(weather.FOLDER, "fields.json"), {})     # {"wind-n": when it was fetched, ...}; "model wind": ...
        self.on, self.seen = {}, {}             # which map of each kind is looked at, and when it last was
        self.asked, self.rest, self.error = -1e9, {}, {}
        self.going, self.wet, self.lately = set(), {}, []       # what is being fetched; ...; [when, how many places] were asked for in the last minute
        self.up, self.upping = weather._kept(os.path.join(weather.FOLDER, "aloft.json"), {}), threading.Lock()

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
        threading.Thread(target=does, daemon=True, name="fields " + name).start()

    def run(self):
        """The maps that are out of sight, a minute apart, for some while after somebody has looked at one"""
        while True:
            try:
                self.due()
            except Exception:
                traceback.print_exc()
            time.sleep(20)

    def due(self):
        if weather.Weather.online():
            for kind in KINDS:
                if time.monotonic() - self.seen.get(kind, -1e9) < SEEN_S:
                    self.look(kind)

    def _index(self):
        weather._keep(os.path.join(weather.FOLDER, "fields.json"), json.dumps(self.index).encode())

    # --- Asking Open-Meteo ---

    def _ask(self, whose, of, places, more, key):
        """What it says of each of the places; None for one that it has nothing of"""
        def ask(model):
            q = dict({"latitude": ",".join("%.3f" % la for la, _ in places), "longitude": ",".join("%.3f" % lo for _, lo in places),
                      "hourly": ",".join(k for k, _, _ in of), "models": model, "timeformat": "unixtime"}, **more)
            url = whose + "?" + "&".join("%s=%s" % kv for kv in q.items() if kv[1])
            with self.lock:
                self.lately.append((time.monotonic(), len(places)))
            j = json.loads(weather.fetch(url, "Open-Meteo", 16 << 20, timeout=40, headers={"Accept-Encoding": "gzip"})[0])
            return j if isinstance(j, list) else [j]
        model = self.index.get("model " + key, KINDS["wind"][3] if key == "wind" else "")
        try:
            return ask(model)
        except WeatherError as e:
            if e.code == 400 and "o data" in e.said:            # ("No data is available for this location": one of them)
                if len(places) == 1:
                    return [None]
                k = len(places) // 2
                return self._ask(whose, of, places[:k], more, key) + self._ask(whose, of, places[k:], more, key)
            if e.code != 400 or not model:
                raise
            # (it has no model of that name any more, say: then whichever it holds for the best there)
            print("Open-Meteo: %s" % e.said, flush=True)
            got = ask("")
            self.index["model " + key] = ""
            return got

    def _room(self, n):
        """Waits until a map may ask for n places more"""
        while True:
            now = time.monotonic()
            with self.lock:
                self.lately = [(t, k) for t, k in self.lately if now - t < APART_S]
                had = self.lately[:]
            if not had or sum(k for _, k in had) + n <= MINUTE:
                return
            time.sleep(max(0.02, had[0][0] + APART_S - now))

    def _wrong(self, key, e):
        """Why it didn't come, for the page; and it isn't asked again for a while"""
        say, rest = str(e), APART_S
        if not isinstance(e, WeatherError):
            say, rest = ("NOAA's CoastWatch" if key == "algae" else "Open-Meteo") + " has changed how it answers, so Tropo needs an update", 1800
            print("%s: %r" % (key, e), flush=True)
        elif e.code == 429:                     # (it says which: so many in a minute, in an hour, in a day)
            rest = 6 * 3600 if "aily" in e.said else 1800 if "ourly" in e.said else APART_S
            say = "Open-Meteo has given as much as it does in " + ("a day" if "aily" in e.said else "an hour" if "ourly" in e.said else "a minute")
        self.error[key], self.rest[key] = say, time.monotonic() + rest

    # --- The maps ---

    @staticmethod
    def file(kind, name):
        return os.path.join(weather.FOLDER, "maps", "%s-%s.json" % (kind, name))

    def fresh(self, key, s):
        return 0 <= time.time() - self.index.get(key, 0) < s and os.path.exists(os.path.join(weather.FOLDER, "maps", key + ".json"))

    def look(self, kind):
        """The map in sight is fetched when it is due; after it, when nothing has been asked for a minute, one of the others"""
        on, t = self.on.get(kind, "n"), time.monotonic()
        if kind == "algae":
            if t > self.rest.get(kind, 0) and any(not self.fresh("algae-" + k, ALGAE_S) for k in MAPS):
                self._go(kind, self.algae_get)
            return
        for name in sorted(MAPS, key=lambda k: k != on):
            if self.fresh("%s-%s" % (kind, name), KINDS[kind][4 if name == on else 5]):
                continue
            if t > self.rest.get(kind, 0) and (name == on or t - self.asked > APART_S):
                self._go(kind, lambda: self.map_get(kind, name))
            return

    def map_get(self, kind, name):
        """One map's forecast, fetched and kept"""
        whose, of, needs = KINDS[kind][:3]
        self.asked = time.monotonic()
        if name not in self.wet and kind == "sea":
            self.wet[name] = places_of(name, wet=True)
        places = self.wet[name] if kind == "sea" else places_of(name)
        wanted = [p for p in places if p]
        more = {"forecast_hours": str(HOURS)}
        more.update({"wind_speed_unit": "kmh", "cell_selection": "nearest"} if kind == "wind" else {"cell_selection": "sea"})
        try:
            got = []
            for k in range(0, len(wanted), AT_ONCE):
                for last in (False, True):
                    self._room(len(wanted[k:k + AT_ONCE]))
                    try:
                        got += self._ask(whose, of, wanted[k:k + AT_ONCE], more, kind)
                        break
                    except WeatherError as e:
                        if last or e.code != 429 or "inutely" not in e.said:
                            raise
                    time.sleep(APART_S)         # (more than its minute's, as it counts them, all the same: the rest in the next)
            if len(got) != len(wanted):
                raise ValueError("%d places of %d" % (len(got), len(wanted)))
            each = iter(got)
            t, rows = rows_of([next(each) if p else None for p in places], of, needs)
            if kind == "wind":
                rows["gust"] = patched(rows["gust"], rows["speed"])
            what = {k: {"by": FINE.get(k, 1), "step": STEP.get(k, 1), "rows": _whole(k, v)} for k, v in rows.items() if v and any(x is not None for r in v for x in r)}
            if kind == "sea" and "swell" not in what and "current" not in what:
                raise ValueError("no sea in it")
        except (WeatherError, KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            self._wrong(kind, e)
            return
        box, nx, ny = MAPS[name]
        now = int(time.time())
        weather._keep(self.file(kind, name), json.dumps({"at": now, "from": t, "box": box, "nx": nx, "ny": ny, "what": what}, separators=(",", ":")).encode())
        self.index["%s-%s" % (kind, name)] = now
        self.error.pop(kind, None)
        self._index()

    def view(self, kind, name):
        """{"maps": {map: when the one that is here was fetched}, "busy", "error", "best"}; name: the one that is looked at"""
        self.on[kind], self.seen[kind] = name, time.monotonic()
        if weather.Weather.online():
            self.look(kind)
        return {"maps": {k: self.index["%s-%s" % (kind, k)] for k in MAPS if self.index.get("%s-%s" % (kind, k)) and os.path.exists(self.file(kind, k))},
                "busy": kind in self.going, "error": self.error.get(kind), "best": self.index.get("model " + kind) == ""}

    # --- The wind aloft ---

    def aloft(self):
        """{"from": its first hour, "box", "nx", "ny", "u" and "v": [[km/h to the east, and to the north, at each place] for each hour]}, row by row from the
        north, each from the west. The one that is here as long as it serves; else it is asked for now, and whoever asks waits. {"error"} where there is none for this hour"""
        with self.upping:
            now = time.time()
            if weather.Weather.online() and not 0 <= now - self.up.get("at", 0) < ALOFT_S and time.monotonic() > self.rest.get("aloft", 0):
                (w, s, e, n), nx, ny = ALOFT
                places = [(n - (n - s) * j / (ny - 1), w + (e - w) * i / (nx - 1)) for j in range(ny) for i in range(nx)]
                try:
                    more = {"past_hours": str(ALOFT_BEFORE), "forecast_hours": str(ALOFT_AHEAD), "wind_speed_unit": "kmh"}
                    t, rows = rows_of(self._ask(KINDS["wind"][0], OF_ALOFT, places, more, "aloft"), OF_ALOFT, " ".join(k for _, k, _ in OF_ALOFT))

                    def part(f):                # (a wind is called by where it comes from)
                        return [[round(-sum(rows["speed%d" % l][h][i] * f(math.radians(rows["way%d" % l][h][i])) for l in LEVELS) / len(LEVELS), 1) for i in range(len(places))]
                                for h in range(len(rows["way%d" % LEVELS[0]]))]
                    self.up = {"at": int(now), "from": t, "box": ALOFT[0], "nx": nx, "ny": ny, "u": part(math.sin), "v": part(math.cos)}
                    weather._keep(os.path.join(weather.FOLDER, "aloft.json"), json.dumps(self.up, separators=(",", ":")).encode())
                    self.error.pop("aloft", None)
                except (WeatherError, KeyError, TypeError, ValueError, AttributeError, IndexError) as e_:
                    self._wrong("aloft", e_)
            if self.up and self.up["from"] - 3600 <= now <= self.up["from"] + 3600 * len(self.up["u"]):
                return {k: self.up[k] for k in ("from", "box", "nx", "ny", "u", "v")}
            return {"error": self.error.get("aloft") or "no wind yet"}

    # --- One place ---

    @staticmethod
    def place_name(kind, lat, lon):
        return "%s_%.2f_%.2f" % (kind, round(lat / GRID) * GRID, round(lon / GRID) * GRID)

    def place_get(self, kind, lat, lon):
        whose, of, model = PLACES[kind]
        key = self.place_name(kind, lat, lon)
        more = {"past_hours": str(BEFORE), "forecast_hours": str(AHEAD)}
        if kind == "air":
            more["wind_speed_unit"] = "kmh"
        try:
            got = self._ask(whose, of, [(lat, lon)], more, "wind" if model else "place")
            t, rows = rows_of(got, of) if got != [None] else (0, {})
            out = {"at": int(time.time()), "from": t, "lat": lat, "lon": lon}
            out.update({k: [r[0] for r in v] for k, v in rows.items() if any(r[0] is not None for r in v)})
            if "press" not in out and "swell" not in out and "current" not in out:
                raise WeatherError("There is no %s forecast for that place" % ("sea" if kind == "sea" else "weather"))
        except (WeatherError, KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            self._wrong(key, e)
            return
        folder = os.path.join(weather.FOLDER, "places")
        weather._keep(os.path.join(folder, key + ".json"), json.dumps(out, separators=(",", ":")).encode())
        self.error.pop(key, None)

        def when(path):                 # (a place's air and its sea come at once: the other one may be changing its file just now)
            try:
                return os.path.getmtime(path)
            except OSError:
                return time.time()
        for old in sorted((os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".json")), key=when)[:-PLACES_KEPT]:
            try:
                os.unlink(old)
            except OSError:
                pass

    def place(self, kind, lat, lon):
        """{"data": what is known of the place, or None, "busy", "error"}: hour by hour from three days ago to seven ahead"""
        key = self.place_name(kind, lat, lon)
        path = os.path.join(weather.FOLDER, "places", key + ".json")
        data = weather._kept(path, {}) or None
        ask = weather.Weather.online() and not (data and 0 <= time.time() - data["at"] < PLACE_S) and time.monotonic() > self.rest.get(key, 0)
        if ask:
            self._go(key, lambda: self.place_get(kind, lat, lon))
        busy = key in self.going
        if ask and not busy:                    # (it has come already)
            data = weather._kept(path, {}) or data
        return {"data": data, "busy": busy, "error": self.error.get(key)}

    # --- The algae ---

    def _algae(self, name):
        """The newest day's, for that map"""
        w, s, e, n = MAPS[name][0]
        first = None
        for whose in ALGAE:
            for a, b in ((n, s), (s, n)):                                       # (from the north down, as the first server has them; or the other way up)
                q = urllib.parse.quote("chlor_a[(last)][(0.0)][(%s):%d:(%s)][(%s):%d:(%s)]" % (a, COARSE[name], b, w, COARSE[name], e), safe="():.,-")
                try:
                    return algae_of(json.loads(weather.fetch(whose + ".json?" + q, "NOAA's CoastWatch", 16 << 20, timeout=60, headers={"Accept-Encoding": "gzip"})[0]), time.time())
                except (WeatherError, KeyError, TypeError, ValueError, IndexError) as e_:
                    print("The algae: %r" % e_, flush=True)
                    first = first or e_
                    if isinstance(e_, WeatherError) and not e_.code:            # (it can't be reached at all)
                        break
        raise first

    def algae_get(self):
        """All three maps of them, of the newest day there is"""
        try:
            for name in sorted(MAPS, key=lambda k: k != self.on.get("algae", "n")):
                if not self.fresh("algae-" + name, ALGAE_S):
                    got = self._algae(name)
                    weather._keep(self.file("algae", name), json.dumps(got, separators=(",", ":")).encode())
                    self.index["algae-" + name] = got["at"]
                    self._index()
            self.error.pop("algae", None)
        except (WeatherError, KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            self._wrong("algae", e)
            self.rest["algae"] = time.monotonic() + 1800


assert droid
