# foretell.py - what the weather will do, by the Kestrel DROP alone: how the air's pressure has gone in the last hours, how warm and how damp it is, and which way those go.
# No forecast is asked, and no other place is known of: it is what a barometer and somebody who knows how to read it have to say. (The rest of the Weather tab goes by forecasts.)
#
#   Log       the readings kept, one for every five minutes, for a month
#   judge()   what they mean: a headline, what it goes by, how sure it is. All of its rules are here, and nothing else is
#
# The rules are the old ones of the sea: the speed at which the glass falls or rises tells of wind, and a long fall of rain; damp air makes it surer; a turn from falling to rising with
# colder, drier air is a front that has gone through. Two things are taken out of the pressure first. It goes up and down by a hectopascal twice a day by itself all over
# the world, highest about ten, morning and evening (Haurwitz's tide of the air), which isn't weather. And a DROP that is carried up a hill falls by one for every eight metres: a change that is
# faster than any weather makes is that, and the pressure goes on from where it was.
#
# They were held against a record of real weather, every hour of 2013 at three airports of New York (none of New Zealand was to be had): it rained within 12 hours after 14 of 100
# of all hours; after "Strong wind and rain are coming" and a storm's fall in 78, after "Rain is on its way" in 56, "may be" in 31, "Settled and dry" in 6, "Getting better" in 4.

import math
import os
import sqlite3
import threading
import time

EVERY_S, KEEP_S = 300, 31 * 86400
ABOUT_S = 3 * 3600                          # one that hasn't been heard for this long has gone elsewhere
H = 3600.0
LATITUDE, LONGITUDE = -38.0, 176.0          # (for the tide of the air alone: it is the same for the whole of the north)
NOISE, FASTEST = 0.4, 4.0                   # hPa, and hPa in an hour: what is more than these together was carried, and isn't weather
WAYS = ("storm", "wind", "rain", "maybe", "dry", "worse", "turn", "front", "fast", "better", "slowly", "damp", "fine", "same")


def tide(t):
    """How much of the pressure at that time is the air's own daily coming and going, in hPa"""
    a = math.radians(((t % 86400) / 86400 * 360 + LONGITUDE) % 360)
    k = math.cos(math.radians(LATITUDE)) ** 3
    return k * (1.16 * math.sin(2 * a + math.radians(158)) + 0.593 * math.sin(a + math.radians(12)))


def steady(rows):
    """[(t, hPa, °C, %, dew point °C)] with the pressure as it would be had the DROP stayed where it is now: (rows, the jumps taken out: [(when, hPa)])"""
    out, jumps, off = [], [], 0.0
    for r in reversed(rows):
        t, p = r[0], r[1]
        if out and p is not None and out[-1][1] is not None:
            before = out[-1]
            d, dt = before[1] - (p + off), before[0] - t
            if abs(d) > NOISE + FASTEST * dt / 3600:
                jumps.append((before[0], round(d, 1)))
                off += d
        out.append((t, None if p is None else p + off) + tuple(r[2:]))
    return out[::-1], jumps[::-1]


class Series:
    """The readings to ask of: what was measured at a time, between the two that are nearest to it"""

    def __init__(self, rows, calm=True):
        self.rows, self.jumps = steady(sorted(rows)) if rows else ([], [])
        self.calm = calm

    def at(self, k, t, near=2400):
        """k: 1 the pressure (without the air's tide), 2 the temperature, 3 the humidity, 4 the dew point. None when there is no reading that near"""
        a = b = None
        for r in self.rows:
            if r[k] is None:
                continue
            if r[0] <= t:
                a = r
            else:
                b = r
                break
        if a and t - a[0] > near:
            a = None
        if b and b[0] - t > near:
            b = None
        if a and b:
            v = a[k] + (b[k] - a[k]) * (t - a[0]) / (b[0] - a[0])
        elif a or b:
            v = (a or b)[k]
        else:
            return None
        return v - tide(t) if k == 1 and self.calm else v

    def change(self, k, now, hours):
        a, b = self.at(k, now - hours * H), self.at(k, now)
        return None if a is None or b is None else b - a


def judge(rows, now):
    """{"way": one of WAYS, "head", "more", "rain", "wind": in a word or two, for the next 12 hours, "why": [...], "also": [...], "sure": 1 to 3, "hours": how long it has been listening, "d1", "d3", "d6", "d12", "d24", "spread", "jumps"},
    or {"way": None, "head", "more", "hours"} while there is too little to go by"""
    s = Series([r for r in rows if now - 49 * H <= r[0] <= now + EVERY_S])      # (the five minutes that it is in go by their middle)
    if not s.rows or now - s.rows[-1][0] > 1800 or s.at(1, now) is None:
        return {"way": None, "hours": 0, "head": "No reading from the Kestrel", "more": "It has to be on and near the tablet. The judgment starts an hour after its first reading."}
    first = s.rows[0][0]
    for a, b in zip(s.rows, s.rows[1:]):                                # (since the last long gap)
        if b[0] - a[0] > 3 * H:
            first = b[0]
    hours = max(0, now - first) / H
    d = {n: s.change(1, now, n) for n in (1, 3, 6, 12, 24)}
    temp, dew, rh = s.at(2, now), s.at(4, now), s.at(3, now)
    spread = None if temp is None or dew is None else temp - dew
    dd6, dt3, dd3 = s.change(4, now, 6), s.change(2, now, 3), s.change(4, now, 3)
    if d[3] is None and (d[1] is None or hours < 1):
        return {"way": None, "hours": hours, "head": "Listening", "more": "It takes an hour of readings to see which way the pressure goes, and three to be of use. There are %d minutes of them." % (hours * 60)}
    d3 = d[3] if d[3] is not None else d[1] * 3 * 0.7                   # (one hour stands for three, and for less than three times as much)
    d6 = d[6] if d[6] is not None else d3
    d12 = d[12] if d[12] is not None else d6
    damp = spread is not None and spread < 4
    damper = dd6 is not None and dd6 >= 1.5
    dry = spread is not None and spread > 7 and not damper

    # Where the lowest was in the last 9 hours: a turn from falling to rising
    low = min(((s.at(1, now - k * H / 2), k / 2) for k in range(0, 19) if s.at(1, now - k * H / 2) is not None), default=(None, 0))
    before = s.at(1, now - (low[1] + 5) * H) if low[0] is not None else None
    turned = low[0] is not None and 0.5 <= low[1] <= 8 and before is not None and before - low[0] >= 2.0 and s.at(1, now) - low[0] >= 1.0
    colder = turned and ((s.change(4, now, min(6, low[1] + 1)) or 0) <= -1.5 or (dt3 is not None and dt3 <= -2.5))

    why, also = [], []
    fell = lambda v: "hardly moved" if abs(v) < 0.3 else ("fallen" if v < 0 else "risen") + " %.1f hPa" % abs(v)                 # noqa: E731
    why.append("The pressure has %s in 3 hours" % fell(d[3]) if d[3] is not None else "The pressure has %s in an hour" % fell(d[1]))
    then = [("%.1f hPa %s than " % (abs(d[n]), "lower" if d[n] < 0 else "higher") if abs(d[n]) >= 0.3 else "the same as ") + when
            for n, when in ((12, "12 hours ago"), (24, "yesterday at this time")) if d[n] is not None]
    if then:
        why.append("It is " + ", and ".join(then))

    if d3 <= -6:
        way, head, more = "storm", "A gale is likely", "The pressure is falling as fast as it does ahead of a storm: strong wind within hours, and rain with it. Get off the water, and tie things down."
    elif d3 <= -3.5:
        way, head, more = "wind", "Strong wind and rain are coming", "The pressure is falling fast. Expect wind of 20 knots and more within 12 hours, and rain."
    elif turned and colder:
        way, head, more = "front", "A front has gone through", "The pressure has turned, and colder or drier air has come in. A few showers and a gusty wind yet, then clearing over the next 6 to 12 hours."
    elif d3 >= 3.5:
        way, head, more = "fast", "Clearing, but windy", "The pressure is rising fast. That brings strong, gusty wind at first, and good weather that has come so quickly may not last much longer than a day."
    elif turned and d3 > 0:
        way, head, more = "turn", "The worst is over", "The pressure was falling and has turned. It should ease off and clear over the next 12 hours."
    elif d3 <= -1.6 or d12 <= -5:
        if damp:
            way, head, more = "rain", "Rain is on its way", "The pressure is falling and the air is damp: rain is %slikely within 12 hours." % ("very " if d3 <= -2.5 else "")
        elif dry:
            way, head, more = "dry", "Turning, but the air is dry", "The pressure is falling: more cloud and wind over the next 12 hours. Rain only if the air gets damper, which shows here first."
        else:
            way, head, more = "maybe", "Rain may be on its way", "The pressure is falling, and the air is%s damp: rain is possible within 12 hours, and more so by this time tomorrow." % (" getting" if damper else " half-way")
    elif d3 <= -0.7 and d12 <= -1.5 or d12 <= -3:
        way, head, more = "worse", "Slowly getting worse", "A slow fall over many hours: more cloud, and rain is %s within a day." % ("likely" if damp else "possible" if not dry else "possible, though the air is dry yet,")
    elif d3 >= 1.6 or d12 >= 4:
        way, head, more = "better", "Getting better", "The pressure is rising steadily: drier and clearer over the next 12 to 24 hours."
    elif d3 >= 0.7 and d12 >= 1.5:
        way, head, more = "slowly", "Slowly getting better", "A slow rise is the kind that lasts: settled weather for a day or more."
    elif spread is not None and spread < 2 and rh is not None and rh >= 90:
        way, head, more = "damp", "Staying damp", "The pressure is steady and the air is as good as full of water: low cloud, fog or drizzle, and little change for 12 hours."
    elif d[24] is not None and d[24] >= 2 and (spread is None or spread > 4):
        way, head, more = "fine", "Settled and dry", "The pressure is up on yesterday and steady: fine for the next 12 to 24 hours."
    else:
        way, head, more = "same", "No change in sight", "The pressure is steady: more of the weather that there is now, for the next 12 hours."

    if turned:
        why.append("It was at its lowest %s ago" % ("an hour" if 0.75 <= low[1] < 1.5 else "half an hour" if low[1] < 0.75 else "%d hours" % round(low[1])))
    if spread is not None:
        why.append("The air is %s: %.0f °C, and it would be full of water at %.0f °C (its dew point)" % ("very damp" if spread < 2 else "damp" if spread < 4 else "dry" if spread > 7 else "neither damp nor dry", temp, dew))
    if dd6 is not None and abs(dd6) >= 1.5:
        why.append("It has got %s: the dew point is %.1f °C %s than 6 hours ago" % ("damper" if dd6 > 0 else "drier", abs(dd6), "higher" if dd6 > 0 else "lower"))
    if s.jumps and s.jumps[-1][0] > now - 24 * H:
        n = sum(v for t, v in s.jumps if t > now - 24 * H) * 8.3
        why.append("The DROP was carried up and down again, which is left out" if abs(n) < 8 else "The DROP was carried some %d m %s, which is left out" % (10 * round(abs(n) / 10), "down" if n > 0 else "up"))

    # What the night, or a hot afternoon, makes of such air
    hour = time.localtime(now).tm_hour
    if spread is not None and way in ("fine", "same", "slowly", "better", "damp", "turn"):
        if (hour >= 16 or hour < 5) and dew <= 1.5 and temp <= 9:
            also.append("Frost is likely by morning: the air can cool to %.0f °C before anything holds it" % dew)
        elif (hour >= 16 or hour < 7) and spread < 4 and way != "damp":
            also.append("Fog or a heavy dew is likely by morning")
    if spread is not None and 11 <= hour <= 20 and dew >= 16 and temp >= 25 and d3 <= -0.7:
        also.append("Warm, damp air under a falling pressure: a thunderstorm is possible")

    rain = {"storm": "very likely", "wind": "very likely", "rain": "very likely" if d3 <= -2.5 else "likely", "maybe": "possible", "dry": "not likely yet", "worse": "possible" if not dry else "not likely yet",
            "front": "showers at first", "turn": "easing off", "damp": "drizzle"}.get(way) or ("possible" if damp else "not likely")
    wind = {"storm": "gale likely", "wind": "strong", "front": "gusty", "fast": "strong and gusty at first", "rain": "picking up", "maybe": "picking up", "dry": "picking up"}.get(way) or "no sign of more"
    strong = abs(d3) >= 2.5 or abs(d12) >= 5
    sure = 1 if hours < 3 or d[3] is None else 3 if hours >= 12 and (strong or way in ("front", "damp")) else 2
    return dict({"way": way, "head": head, "more": more, "rain": rain, "wind": wind, "why": why, "also": also, "sure": sure, "hours": hours, "spread": spread, "jumps": len(s.jumps)}, **{"d%d" % n: v for n, v in d.items()})


class Log:
    """The readings kept: .add(reading) of the bridge's, .rows(since), .judge(now)"""

    def __init__(self, path):
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS readings (t INTEGER PRIMARY KEY, press REAL, temp REAL, rh REAL, dew REAL)")
        self.db.commit()
        self.sum = None                     # (which five minutes, how many readings, their sums)
        self.last = 0                       # when the last reading was

    def add(self, r):
        """A reading of the DROP's: {"time", "press_hpa", "temp_c", "rh", "dew_c"}, or None, or one that is here already. The mean of each five minutes is kept"""
        t = (r or {}).get("time") or 0
        v = [(r or {}).get(k) for k in ("press_hpa", "temp_c", "rh", "dew_c")]
        if t == self.last or v[0] is None or not 500 < v[0] < 1100:
            return
        self.last = t
        k = int(t // EVERY_S)
        with self.lock:
            if self.sum is None or self.sum[0] != k:
                self.sum = (k, 0, [0.0] * 4, [0] * 4)
            _, n, sums, counts = self.sum
            for i, x in enumerate(v):
                if x is not None:
                    sums[i] += x
                    counts[i] += 1
            self.sum = (k, n + 1, sums, counts)
            self.db.execute("INSERT OR REPLACE INTO readings VALUES (?, ?, ?, ?, ?)", [k * EVERY_S + EVERY_S // 2] + [round(s / c, 2) if c else None for s, c in zip(sums, counts)])
            if n == 0:
                self.db.execute("DELETE FROM readings WHERE t < ?", (int(t) - KEEP_S,))
            self.db.commit()

    def about(self):
        """Whether the DROP is about: then the tablet wakes for a reading now and then, with its screen off (PanelService.java)"""
        return time.time() - self.last < ABOUT_S

    def rows(self, since):
        with self.lock:
            return self.db.execute("SELECT t, press, temp, rh, dew FROM readings WHERE t >= ? ORDER BY t", (int(since),)).fetchall()

    def judge(self, now=None):
        now = now or time.time()
        return judge(self.rows(now - 50 * H), now)
