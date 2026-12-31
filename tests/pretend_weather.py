# pretend_weather.py - the services the Weather tab asks (tropotab/weather.py), pretend and on this computer: NOAA's storms, RainViewer's
# list and tiles, Rainbow Weather's prediction, Open-Meteo's wind and sea, CoastWatch's algae, NASA's times and pictures, and the DX Info Centre with maps that anybody
# can see are not William Hepburn's. The answers have the shape the real ones had in December 2026, or that their makers describe.
#
#   with pretend_weather.Sky() as sky: os.environ.update(sky.env)    then .storm, .made, .down change what it gives; .asked is what was asked

import calendar
import gzip
import io
import json
import math
import os
import random
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from PIL import Image, ImageDraw

HOURS = "006 009 012 015 018 021 024 027 030 036 039 042 048 054 060 066 072 078 084 090 096 102 108 114 120 126 132 138 144".split()
QUIET = {"Scale": "0", "Text": "none"}


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t))


def scales(g="0"):
    """noaa-scales.json: now ("0"), the last day ("-1"), and three days ahead"""
    def date(n):
        return time.strftime("%Y-%m-%d", time.gmtime(time.time() + 86400 * n))

    def ahead(n):
        return {"DateStamp": date(n), "TimeStamp": "00:00:00", "R": {"Scale": None, "Text": None, "MinorProb": "5", "MajorProb": "1"},
                "S": {"Scale": None, "Text": None, "Prob": "1"}, "G": dict(QUIET)}

    def seen(n, g="0"):
        return {"DateStamp": date(n), "TimeStamp": "02:34:00", "R": dict(QUIET, MinorProb=None, MajorProb=None),
                "S": dict(QUIET, Prob=None), "G": dict(QUIET, Scale=g)}
    return {"0": seen(0, g), "1": ahead(0), "2": ahead(1), "3": ahead(2), "-1": seen(-1)}


def forecast(storm=()):
    """noaa-planetary-k-index-forecast.json: a week that was and three days ahead; storm: Kps from a day on"""
    now = time.time()
    out = []
    for i in range(-56, 24):
        t = (now // 10800 + i) * 10800
        k = storm[i - 8] if 8 <= i < 8 + len(storm) else 1.33 + (i * 7 % 5) * 0.33
        g = 5 if k >= 8.9 else max(0, min(4, int(k + 0.34) - 4))
        out.append({"time_tag": iso(t), "kp": round(k, 2), "observed": "observed" if i < 0 else "estimated" if i == 0 else "predicted",
                    "noaa_scale": "G%d" % g if g else None})
    return out


def _place(z, x, y, la, lo, s=512):
    n = 2 ** z
    return ((lo + 180) / 360 * n - x) * s, ((1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n - y) * s


# The rain: showers that all go the same way, one of them over WHERE at the time WHEN, each in rings from light to heavy
SHADE = {8: (0xb6, 0xa9, 0x7e, 0x82), 15: (0x88, 0xdd, 0xee, 255), 22: (0, 0x91, 0xca, 255), 30: (0, 0x55, 0x88, 255), 38: (0xff, 0xc5, 0, 255), 46: (0xf2, 0x36, 0, 255)}
RINGS = ((1.0, 8), (0.9, 15), (0.76, 22), (0.6, 30), (0.42, 38), (0.2, 46))
WHERE, GOES = (-36.87, 175.63), (0.06, 0.55)                     # beside Whitianga; degrees north and east an hour


def showers(when, seed=7):
    """[(latitude, longitude, how wide, how long, how strong at most)] at that time, in degrees of latitude; when: hours from WHEN"""
    dice, out = random.Random(seed), [(WHERE[0], WHERE[1], 0.17, 0.12, 99)]
    for _ in range(150):
        out.append((dice.uniform(-49, -29), dice.uniform(156, 184), dice.uniform(0.04, 0.3), dice.uniform(0.04, 0.2), dice.choice((22, 30, 38, 46))))
    far = [o for o in out[1:] if math.hypot(o[0] - WHERE[0], (o[1] - WHERE[1]) * 0.8) > 0.75]
    return [(la + GOES[0] * when, lo + GOES[1] * when, a, b, k) for la, lo, a, b, k in out[:1] + far]


def rain(when, z, x, y, size, shade):
    """The rain in a tile at that time; shade(dBZ) is a colour"""
    im = Image.new("RGBA", (size, size), shade(0))
    d, all_ = ImageDraw.Draw(im), [(*_place(z, x, y, la, lo, size), a, b, most) for la, lo, a, b, most in showers(when)]
    for r, dbz in RINGS:
        for px, py, a, b, most in all_:
            u, v = (r * q * size * 2 ** z / 360 / math.cos(math.radians(37)) for q in (a, b))
            if dbz <= most and -u < px < size + u and -v < py < size + v:
                d.ellipse((px - u, py - v, px + u, py + v), fill=shade(dbz))
    return im


# The wind: a west wind, and a low that comes in from the Tasman and turns as they do down here, with the clock
def wind(when, la, lo):
    """(km/h, the degrees it comes from, in gusts) there at that time; when: hours from now"""
    x, y = (lo - (168.0 + 0.3 * when)) * 0.8, la + 38.6          # from the low's middle, in degrees of latitude: east and north
    r = math.hypot(x, y) or 1e-9
    v = 78 * r / 2.6 * math.exp((1 - (r / 2.6) ** 2) / 2)
    u, w = 14 + v * y / r, 3 - v * x / r                        # to the east, to the north
    s = math.hypot(u, w)
    return s, (math.degrees(math.atan2(u, w)) + 180) % 360, s * 1.4 + 3


def sea(when, la, lo):
    """What Open-Meteo's marine forecast says there: a swell from the north-east, a chop as the wind makes it, and a current that the tide turns"""
    s, d, _ = wind(when, la, lo)
    tide = math.sin(2 * math.pi * when / 12.42)
    return {"swell_wave_height": 1.5 + 0.6 * math.sin((lo - 170) / 2.5 + when / 20) + 0.4 * math.cos(la * 1.3), "swell_wave_direction": (48 + 7 * (la + 38)) % 360, "swell_wave_period": 10.5 + 2 * math.sin(when / 36),
            "wind_wave_height": 0.022 * s, "wind_wave_direction": d, "wind_wave_period": 2 + 0.05 * s,
            "ocean_current_velocity": 0.4 + 1.6 * abs(tide), "ocean_current_direction": (125 + 9 * (la + 37) + (180 if tide < 0 else 0)) % 360, "sea_surface_temperature": 19.5 + 1.2 * (la + 37.5) + 0.2 * (lo - 176)}


def aloft(when, la, lo):
    """... and of the wind at the height of the clouds, which carries the showers: as they go, with one half of it slower and the other faster"""
    u, v = GOES[1] * 111.32 * math.cos(math.radians(la)), GOES[0] * 110.95
    way = (math.degrees(math.atan2(u, v)) + 180) % 360
    return {"wind_%s_%dhPa" % (what, l): math.hypot(u, v) * k if what == "speed" else way for l, k in ((850, 0.8), (700, 1.2)) for what in ("speed", "direction")}


def air(when, la, lo):
    """... and its forecast of the air"""
    s, d, g = wind(when, la, lo)
    return {"wind_speed_10m": s, "wind_direction_10m": d, "wind_gusts_10m": g, "precipitation": max(0.0, 2.6 * math.sin(when / 9 + 0.6) - 1.3), "cloud_cover": 52 + 44 * math.sin(when / 9 + 0.2),
            "pressure_msl": 1012.5 + 9 * math.cos((when + 14) / 26), "temperature_2m": 19 + 4 * math.sin(2 * math.pi * (when - 4) / 24)}


UNITS = {**{"wind_%s_%dhPa" % (what, l): unit for what, unit in (("speed", "km/h"), ("direction", "°")) for l in (850, 700)}, "wind_speed_10m": "km/h", "wind_direction_10m": "°", "wind_gusts_10m": "km/h", "precipitation": "mm", "cloud_cover": "%", "pressure_msl": "hPa", "temperature_2m": "°C",
         "swell_wave_height": "m", "swell_wave_direction": "°", "swell_wave_period": "s", "wind_wave_height": "m", "wind_wave_direction": "°", "wind_wave_period": "s",
         "ocean_current_velocity": "km/h", "ocean_current_direction": "°", "sea_surface_temperature": "°C"}


def green(la, lo):
    """The chlorophyll there, mg in a cubic metre: a bloom off Whitianga, and less the further out"""
    return 0.15 + 6.5 * math.exp(-((la + 36.6) / 0.35) ** 2 - ((lo - 176.2) / 0.4) ** 2) + 0.5 * math.exp(-((lo - 175.6) / 1.5) ** 2)


class Sky:
    def __init__(self):
        self.storm, self.now_g, self.made, self.down = (), "0", "v20261228", set()
        self.changed = None                     # which maps are others than the day before's: None, all of them
        self.blank = 0                          # so many of the satellite's newest pictures are black
        self.every, self.new = 3600, 1200       # so many seconds between the radars' pictures, and since the newest of them came
        self.old = 900                          # how old a picture is when it comes, where it is one an hour
        self.gone = ()                          # so many times before the newest one the country is missing from
        self.key, self.used = "a-key-of-mine-123", 0            # Rainbow Weather's; what was asked with it
        self.free = 10000                       # and how much it gives for nothing
        self.foreign = True                     # RainViewer's tiles may be looked into by a page from elsewhere
        self.places, self.enough = 0, None      # what was asked of Open-Meteo; and that it has had enough: "Minutely", "Hourly" or "Daily"
        self.lately, self.minute = [], (600, 0.0)               # [(when, how many)]; no more than so many places in so many seconds (0: any)
        self.models, self.gusts = ("ecmwf_ifs", ""), True
        self.inland = None                      # what is said of a place with no sea near: None, nothing in every hour; or an error for all that were asked
        self.green_day, self.upside = 2, False  # how old the satellites' newest day is; and whether their rows go from the south up
        self.asked = []
        self.late = 0                           # so many seconds before RainViewer answers anything: a slow line
        sky = self

        class Answers(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def say(self, data, kind, code=200, **more):
                self.send_response(code)
                for k, v in dict({"Content-Type": kind, "Content-Length": str(len(data)), "Access-Control-Allow-Origin": "*"}, **more).items():
                    self.send_header(k.replace("_", "-"), v)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                sky.asked.append(self.path)
                if sky.late and (self.path.startswith("/v2/") or self.path == "/rain.json"):
                    time.sleep(sky.late)
                sky.answer(self)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Answers)
        self.at = "http://127.0.0.1:%d" % self.server.server_port
        self.env = {"TROPOTAB_SWPC": self.at + "/swpc", "TROPOTAB_RADAR": self.at + "/rain.json", "TROPOTAB_GIBS": self.at + "/gibs",
                    "TROPOTAB_DUCTING": self.at + "/dx", "TROPOTAB_RAINBOW": self.at + "/bow", "TROPOTAB_WIND": self.at + "/wind",
                    "TROPOTAB_SEA": self.at + "/sea", "TROPOTAB_ALGAE": self.at + "/algae/one " + self.at + "/green/two"}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()

    @staticmethod
    def file(im, kind="PNG"):
        b = io.BytesIO()
        im.save(b, kind)
        return b.getvalue()

    def answer(self, r):
        u = urlparse(r.path)
        q, p = {k: v[0] for k, v in parse_qs(u.query).items()}, u.path
        what = p.split("/")[1].split(".")[0]
        if what in self.down:
            return r.say(b"not now", "text/plain", 503)
        if p == "/swpc/noaa-scales.json":
            return r.say(json.dumps(scales(self.now_g)).encode(), "application/json")
        if p == "/swpc/noaa-planetary-k-index-forecast.json":
            return r.say(json.dumps(forecast(self.storm)).encode(), "application/json")
        if p == "/rain.json":
            t = int(time.time() // 600 * 600)
            past = [{"time": t - 600 * k, "path": "/v2/radar/%x" % (t - 600 * k)} for k in range(12, -1, -1)]
            return r.say(json.dumps({"version": "2.0", "generated": t, "host": self.at, "radar": {"past": past}}).encode(), "application/json")
        m = re.fullmatch(r"/v2/radar/(\w+)/512/(\d+)/(\d+)/(\d+)/2/(0_0|1_1)\.png", p)
        if m:                                   # WHEN is now; and New Zealand's rain is the same until the radars' next picture comes
            t, now = int(m[1], 16), time.time() // 600 * 600
            made = now - self.new
            made -= max(0, -(-(made - t) // self.every)) * self.every
            im = rain((made - (self.old if self.every >= 3000 else 0) - now) / 3600, int(m[2]), int(m[3]), int(m[4]), 512, lambda k: SHADE.get(k, (0, 0, 0, 0)))
            if (now - t) // 600 in self.gone:
                im = Image.new("RGBA", (512, 512))
            return r.say(self.file(im), "image/png", **({} if self.foreign else {"Access_Control_Allow_Origin": "https://elsewhere.example"}))
        if p in ("/wind", "/sea"):
            return self.blows(r, q, p == "/sea")
        if p in ("/algae/one.json", "/green/two.json"):
            m = re.fullmatch(r"chlor_a\[\(last\)\]\[\(0\.0\)\]\[\((-[\d.]+)\):(\d):\((-[\d.]+)\)\]\[\(([\d.]+)\):(\d):\(([\d.]+)\)\]", unquote(u.query))
            if not m or (float(m[1]) < float(m[3])) != self.upside:
                return r.say(b"Error { code=404; message=\"Your query produced no matching results\"; }", "text/plain", 404)
            n, s, w, e = (float(m[k]) for k in ((3, 1, 4, 6) if self.upside else (1, 3, 4, 6)))
            near = lambda v, a: round((v - a) / 0.0833333) * 0.0833333 + a                                                # noqa: E731
            y0, x0, k = near(n, 89.95834), near(w, -179.9583), int(m[2])
            day = time.strftime("%Y-%m-%dT12:00:00Z", time.gmtime(time.time() - 86400 * self.green_day))
            rows = []
            for i in range(0, int(round((y0 - near(s, 89.95834)) / 0.0833333)) + 1, k):
                for j in range(0, int(round((near(e, -179.9583) - x0) / 0.0833333)) + 1, k):
                    la, lo = y0 - 0.0833333 * i, x0 + 0.0833333 * j
                    rows.append([day, 0.0, round(la, 5), round(lo, 5), None if self.land(la, lo) else round(green(la, lo), 7)])
            if self.upside:
                rows.sort(key=lambda v: (v[2], v[3]))
            return r.say(json.dumps({"table": {"columnNames": ["time", "altitude", "latitude", "longitude", "chlor_a"], "columnTypes": ["String", "double", "float", "float", "float"],
                                               "columnUnits": ["UTC", "m", "degrees_north", "degrees_east", "mg m^-3"], "rows": rows}}).encode(), "application/json")
        if p.startswith("/bow/"):
            if r.headers.get("Ocp-Apim-Subscription-Key") != self.key:
                return r.say(b'{ "statusCode": 401, "message": "Access denied" }', "application/json", 401)
            now = int(time.time() // 600 * 600)
            if p == "/bow/snapshot" and q == {"layer": "precip-global"}:
                return r.say(json.dumps({"snapshot": now}).encode(), "application/json")
            m = re.fullmatch(r"/bow/precip-global/(\d+)/(\d+)/(\d+)/(\d+)/(\d+)", p)
            if m and q == {"color": "dbz_u8"} and int(m[2]) in range(0, 14401, 600):
                if self.used + 2 > self.free:
                    return r.say(b'{ "statusCode": 429, "message": "Quota exceeded" }', "application/json", 429)
                self.used += 2
                im = rain((int(m[1]) + int(m[2]) - now) / 3600, int(m[3]), int(m[4]), int(m[5]), 256, lambda k: (k + 32, 0, 0, 255))
                return r.say(self.file(im), "image/png")
        m = re.fullmatch(r"/v2/coverage/0/512/(\d+)/(\d+)/(\d+)/0/0_0\.png", p)
        if m:
            z, x, y = map(int, m.groups())
            im = Image.new("RGBA", (512, 512), (0, 0, 0, 255))
            px, py = _place(z, x, y, -37.5, 176)
            k = 3 / 360 * 2 ** z * 512
            ImageDraw.Draw(im).ellipse((px - k, py - k, px + k, py + k), fill=(0, 0, 0, 0))
            return r.say(self.file(im), "image/png")
        if re.fullmatch(r"/gibs/wmts/epsg4326/best/1\.0\.0/Himawari_AHI_Band(13_Clean_Infrared/default/2km|3_Red_Visible_1km/default/1km)/all/[\dT:Z-]+\.xml", p):
            e = self.newest()
            return r.say(('<?xml version="1.0"?><Domains xmlns="http://www.opengis.net/wmts/1.0" xmlns:ows="http://www.opengis.net/ows/1.1">'
                          '<DimensionDomain><ows:Identifier>time</ows:Identifier><Domain>%sZ/%sZ/PT10M,%sZ/%sZ/PT10M</Domain><Size>2</Size>'
                          '</DimensionDomain></Domains>' % (iso(e - 40000), iso(e - 20000), iso(e - 18000), iso(e))).encode(), "text/xml")
        if p == "/gibs/wms/epsg4326/best/wms.cgi":
            w, h, b = int(q["width"]), int(q["height"]), [float(v) for v in q["bbox"].split(",")]
            old = (self.newest() - calendar.timegm(time.strptime(q["time"], "%Y-%m-%dT%H:%M:%SZ"))) / 60
            im = Image.new("RGB", (w, h), (0, 0, 0))
            if old >= 30 * self.blank:          # a bank of cloud over East Cape
                d = ImageDraw.Draw(im)
                d.rectangle((0, 0, w, h), fill=(48, 48, 52))
                x, y, k = (178.2 - b[0]) / (b[2] - b[0]) * w, (b[3] + 37.7) / (b[3] - b[1]) * h, 0.5 / (b[2] - b[0]) * w
                d.ellipse((x - k, y - k, x + k, y + k), fill=(230, 230, 230))
            return r.say(self.file(im, "JPEG"), "image/jpeg")
        if p == "/dx/tropo_aus.html":
            maps = "".join('<img src="/tr_map/fcst/aus%s.png?%s">' % (h, self.made) for h in HOURS)
            return r.say(("<html><body>%s</body></html>" % maps).encode(), "text/html")
        m = re.fullmatch(r"/dx/tr_map/(fcst/aus(\d{3})|archive/([1-7])aus)\.png", p)
        if m and (m[3] or m[2] in HOURS):
            name = "p" + m[3] if m[3] else "f" + m[2]
            made = self.made if self.changed is None or name in self.changed else "v20261228"
            tag = '"%s-%s"' % (name, made)
            if r.headers.get("If-None-Match") == tag:
                return r.say(b"", "image/png", 304, ETag=tag)
            im = Image.new("RGB", (466, 360), (255, 255, 255))
            d, dice = ImageDraw.Draw(im), random.Random(tag)
            d.rectangle((30, 30, 435, 330), outline=(0, 0, 0))
            d.text((120, 10), "A PRETEND MAP  %s  %s" % (name, made), fill=(0, 0, 0))
            for _ in range(5):
                x, y, k = dice.uniform(60, 400), dice.uniform(60, 300), dice.uniform(10, 40)
                d.ellipse((x - k, y - k, x + k, y + k), fill=dice.choice([(255, 255, 120), (120, 255, 120), (255, 160, 60)]))
            more = {"ETag": tag}
            if m[3]:
                back = ((time.gmtime().tm_wday + 1) % 7 - (int(m[3]) - 1)) % 7 or 7
                more["Last_Modified"] = time.strftime("%a, %d %b %Y 18:05:00 GMT", time.gmtime(time.time() - back * 86400))
            return r.say(self.file(im), "image/png", **more)
        return r.say(b"no such page", "text/plain", 404)

    @staticmethod
    def land(la, lo):
        """Whether that is on land: of a picture of it, a hundredth of a degree to a dot"""
        if not Sky.ground:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "main", "python", "tropotab", "web", "wx-coast.json"), encoding="utf-8") as f:
                rings = json.load(f)["land"]
            im = Image.new("1", (2000, 1800))
            d = ImageDraw.Draw(im)
            for r in rings:
                x = y = 0
                ring = []
                for i in range(0, len(r), 2):
                    x, y = x + r[i], y + r[i + 1]
                    ring.append(((x / 1000 - 160) * 100, (-30 - y / 1000) * 100))
                d.polygon(ring, fill=1)
            Sky.ground = [im.load()]
        x, y = int((lo - 160) * 100), int((-30 - la) * 100)
        return bool(0 <= x < 2000 and 0 <= y < 1800 and Sky.ground[0][x, y])
    ground = []

    def blows(self, r, q, wet):
        """Open-Meteo's answer: a place's, or a list of them, each with its hours: so many back, and so many from this one on"""
        def no(why, code=400):
            return r.say(json.dumps({"error": True, "reason": why}).encode(), "application/json", code)
        la, lo = [float(v) for v in q["latitude"].split(",")], [float(v) for v in q["longitude"].split(",")]
        what, back, n = q["hourly"].split(","), int(q.get("past_hours", 0)), int(q["forecast_hours"])
        if len(r.path) > 8000 or not 0 < len(la) == len(lo) <= 1000:
            return no("Parameter 'latitude' and 'longitude' must have the same number of elements")
        if q.get("models", "") not in (("",) if wet else self.models):
            return no("Data corrupted at path ''. Cannot initialize MultiDomains from invalid String value %s." % q["models"])
        of = sea if wet else aloft if all(w.endswith("hPa") for w in what) else air
        if set(what) - set(of(0, -37, 177)) or q["timeformat"] != "unixtime" or q.get("cell_selection", "sea") not in ("sea", "nearest"):
            return no("Data corrupted at path ''. Cannot initialize ForecastVariable from invalid String value.")
        now = time.monotonic()
        self.lately = [(t, n_) for t, n_ in self.lately if now - t < self.minute[1]]
        enough = self.enough or sum(n_ for _, n_ in self.lately) >= self.minute[0] and "Minutely"
        if enough:
            return no("%s API request limit exceeded. Please try again %s." % (enough, {"Minutely": "in one minute", "Hourly": "in the next hour", "Daily": "tomorrow"}[enough]), 429)
        dry = [wet and all(self.land(a + 0.2 * i, o + 0.25 * j) for i, j in ((0, 0), (0, 1), (1, 0), (0, -1), (-1, 0))) for a, o in zip(la, lo)]
        if self.inland and any(dry):
            return no(self.inland)
        self.places += len(la)
        self.lately.append((now, len(la)))
        t0, out = int(time.time() // 3600 * 3600) - 3600 * back, []
        for i, (a, o) in enumerate(zip(la, lo)):
            rows = [of((t0 + 3600 * h - time.time()) / 3600, a, o) for h in range(back + n)]
            hours = {k: [None if dry[i] or k == "wind_gusts_10m" and not self.gusts else round(v[k], 0 if k.endswith("direction") or "direction" in k else 2 if "height" in k else 1) for v in rows] for k in what}
            out.append(dict({"location_id": i} if i else {}, latitude=round(a, 2), longitude=round(o, 2), generationtime_ms=0.1, utc_offset_seconds=0, timezone="GMT",
                            timezone_abbreviation="GMT", elevation=0.0, hourly_units=dict({"time": "unixtime"}, **{k: UNITS[k] for k in what}),
                            hourly=dict({"time": [t0 + 3600 * h for h in range(back + n)]}, **hours)))
        data = json.dumps(out if len(out) > 1 else out[0]).encode()
        if "gzip" in (r.headers.get("Accept-Encoding") or ""):
            return r.say(gzip.compress(data), "application/json", Content_Encoding="gzip")
        return r.say(data, "application/json")

    @staticmethod
    def newest():
        return (time.time() - 2400) // 600 * 600
