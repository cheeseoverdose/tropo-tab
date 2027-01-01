# still.py - whether what gives the position goes anywhere. A satellite receiver that sits still wanders: by some metres outdoors, by
# tens of them in a room and at a walking pace, and a track of that is kilometres of a day on a table. This is what the T-Beam's
# firmware does about it (tropo-deck's main/still.c, which says why in full), without its motion sensor: every fix goes through
# fix(), and while it stays all of them come out as one place. What tells a way from wandering: how far off the receiver says that it
# may be, and its speed, which it has from the satellites' Doppler and not from its places.

import math

SMOOTH_S, SMOOTH_V_S = 3.0, 4.0         # the place and the speed, smoothed over so long
BACK, BACK_S = 30, 5.0                  # so many places back it looks, one of every so long
GAP_S = 10.0                            # so long without a fix, and it may have gone somewhere meanwhile
FAR, FAR_MOST, WITH, SURE_S, PACE = 2.4, 4.5, 0.65, 8.0, 3.5
REST_S, ROUND, NONE_V, NONE_RUN = 10.0, 1.6, 2.0, 2.2


def _len(v):
    return math.hypot(v[0], v[1])


def _toward(a, b, k):
    """From a to b, so much of the way"""
    return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k


class Still:
    """fix() for each fix, one a second or so; .stays: it goes nowhere. rests: it is taken to until it is seen to go"""

    def __init__(self, rests=False):
        self.rests = rests
        self.o = None                   # where metres are counted from
        self.at_t = None                # the last fix's time
        self.stays = False

    def fix(self, t, lat, lon, acc=None, kmh=None, course=None, hdop=None):
        """t: seconds, of a clock that only goes on. (lat, lon): where it is to be taken to be"""
        acc = min(max(acc or (hdop or 2) * 4.0, 2.0), 200.0)
        if self.o is None:
            self.o = lat, lon, 111319.5, 111319.5 * math.cos(math.radians(lat))
        o = self.o
        p = (lon - o[1]) * o[3], (lat - o[0]) * o[2]
        knows = kmh is not None and (course is not None or kmh < 1)
        s = (kmh or 0) / 3.6
        v = (s * math.sin(math.radians(course)), s * math.cos(math.radians(course))) if knows and course is not None else (0.0, 0.0)
        v_acc = 0.1 + 0.03 * acc
        if self.at_t is None:
            self.near, self.given, self.v, self.knows, self.at_t = p, p, v, float(knows), t
            self._go(p, t)
            if self.rests:
                self._stay(p, t)
        since, self.at_t = t - self.at_t, t
        dt = min(max(since, 0.0), 5.0)
        if since > GAP_S:
            self.near, self.v = p, v
            if self.stays:
                self.blind, self.blind_t, self.back = True, t, []
            else:
                self._go(p, t)
        self.near = _toward(self.near, p, min(1.0, dt / SMOOTH_S))
        self.v = _toward(self.v, v, min(1.0, dt / SMOOTH_V_S))
        self.knows += (float(knows) - self.knows) * min(1.0, dt / 30.0)
        if self.stays:
            self.run = self.run[0] + v[0] * dt, self.run[1] + v[1] * dt
            if self._leaves(t, acc, v, v_acc, dt):
                self._go(p, t)
            else:
                self._settle(t, p, acc)
        if not self.stays:
            self._goes_on(t, acc, v, v_acc, dt)
        if self.stays:
            self.given = self.at
        elif acc <= 8 or _len((p[0] - self.given[0], p[1] - self.given[1])) >= 0.5 * acc:
            self.given = p              # (where it hardly knows its place, less than half of what it may be off isn't a way)
        return o[0] + self.given[1] / o[2], o[1] + self.given[0] / o[3]

    def _go(self, p, t):
        self.stays = False
        self.base, self.base_t, self.base_run = p, t, (0.0, 0.0)

    def _stay(self, at, t):
        self.stays, self.at, self.mean, self.lately = True, at, at, at
        self.run, self.back, self.spread2, self.n, self.looked, self.moved, self.blind = (0.0, 0.0), [], 0.0, 0, t, 0, False
        self.walk_s = self.slow_s = self.fast_s = self.glide_s = self.gone_s = 0.0

    def _settle(self, t, p, acc):
        """Its place, better the longer it stays"""
        if not self.back or t - self.back[-1][0] >= BACK_S:
            self.back = self.back[-(BACK - 1):] + [(t, self.near, self.run)]
        self.n += 1
        d = p[0] - self.mean[0], p[1] - self.mean[1]
        self.mean = _toward(self.mean, p, 1.0 / min(self.n, 600))
        self.lately = _toward(self.lately, p, 1.0 / min(self.n, 60))
        self.spread2 += (d[0] ** 2 + d[1] ** 2 - self.spread2) / min(self.n, 300)
        if self.n <= 30:
            self.at = self.mean
        elif t - self.looked >= 30:     # it wasn't settled yet when it came to stay: put right, each time for a bigger mistake
            self.looked = t
            off = max(30.0, 2.5 * acc) * (1 << self.moved)
            if _len((self.lately[0] - self.at[0], self.lately[1] - self.at[1])) > off and \
               _len((self.mean[0] - self.at[0], self.mean[1] - self.at[1])) > 0.4 * off:
                self.at = self.mean = self.lately
                self.n, self.moved = 60, min(self.moved + 1, 6)

    def _leaves(self, t, acc, v, v_acc, dt):
        """It stays: does this look like leaving?"""
        speed, smooth = _len(v), _len(self.v)
        after, mute = self.blind and t - self.blind_t < 60, self.knows < 0.5
        r = max(10.0, min(max(FAR * acc, 3 * math.sqrt(self.spread2)), FAR_MOST * acc))
        walk = slow = glide = False
        for _, near, run in self.back:  # its places of the last minutes, each with this one: a way is one that its speed has gone too
            d, w = (self.near[0] - near[0], self.near[1] - near[1]), (self.run[0] - run[0], self.run[1] - run[1])
            far = _len(d)
            along = far if mute else (w[0] * d[0] + w[1] * d[1]) / far if far > 0.5 else 0.0
            if along < 0.6 * far or _len(w) > 2.5 * far:
                continue
            glide = glide or along >= 0.7 * far and far >= max(30.0, 6 * acc)
            walk = walk or far >= max(5.0, 0.8 * acc)
            slow = slow or far >= (1.6 * r if mute else r) and along >= WITH * far
        gone = _len((self.near[0] - self.at[0], self.near[1] - self.at[1]))
        for name, yes in (("walk_s", walk and smooth >= max(0.6, PACE * v_acc)), ("slow_s", slow), ("glide_s", glide),
                          ("fast_s", speed >= 2.5 and v_acc <= speed / 4 and smooth >= 0.7 * speed),
                          ("gone_s", gone >= (20 + 3 * acc if after else max(100.0, 8 * acc)))):
            setattr(self, name, getattr(self, name) + dt if yes else 0.0)
        return self.glide_s >= 30 or self.gone_s >= (10 if after else 60) or self.walk_s >= 3 or self.slow_s >= (20 if mute else SURE_S) or self.fast_s >= 3

    def _goes_on(self, t, acc, v, v_acc, dt):
        """It goes: does it still? It stays once it has been near one spot for long enough, with a speed that is none"""
        r = min(max(ROUND * acc, 6.0), 30.0)
        if _len((self.near[0] - self.base[0], self.near[1] - self.base[1])) > r:
            self.base, self.base_t, self.base_run = self.near, t, (0.0, 0.0)
        self.base_run = self.base_run[0] + v[0] * dt, self.base_run[1] + v[1] * dt
        for_s = t - self.base_t
        if for_s >= (REST_S if self.knows >= 0.5 else 3 * REST_S) and _len(self.base_run) < max(2.0, NONE_RUN * v_acc * math.sqrt(6 * for_s)) and \
           _len(self.v) < max(0.35, min(NONE_V * v_acc, 1.0)):
            self._stay(self.near, t)
