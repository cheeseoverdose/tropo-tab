# lean.py - how much a plumb line leans, and which way, for Star fix (web/starfix.js has what for). The app has two maps of it: New Zealand's, and the whole world's, which has a point
# only every 9 km (assets/*.lean; tools/plumb.py makes them, and says how they are laid out). They are too much for a page to hold, so they stay where they are in the app, and the page is
# given a small piece round the place it asks for: in the same form, a map of its own.

import os
import struct
import threading

from . import detail

MAPS = ("new-zealand", "world")         # the finest first
HEAD = struct.Struct("<8sIIiiII")
ROUND = 0.12                            # degrees every way: what leans the most, under the Himalaya, puts a place out by 0.025
_lock = threading.Lock()
_open = {}


class Lean:
    def __init__(self, path, at=0, size=None):
        """path: the file, or one that it is a part of, from at"""
        self.f, self.start = open(path, "rb"), at + HEAD.size
        magic, self.rows, self.cols, south, west, step, self.unit = HEAD.unpack(os.pread(self.f.fileno(), HEAD.size, at))
        if magic != b"LEANMAP1" or not step or (size is not None and size != HEAD.size + 2 * self.rows * self.cols):
            self.f.close()
            raise ValueError("not a map of plumb lines")
        self.south, self.west, self.step = south, west, step            # seconds of arc

    def piece(self, lat, lon):
        """The part of it round there, or None: that isn't on it"""
        r, c = (lat * 3600 - self.south) / self.step, (lon * 3600 - self.west) % 1296000 / self.step
        if not (0 <= r <= self.rows - 1 and 0 <= c <= self.cols - 1):
            return None
        n = int(ROUND * 3600 / self.step) + 2
        r0, r1 = max(0, int(r) - n), min(self.rows - 1, int(r) + n + 1)
        whole = (self.cols - 1) * self.step == 1296000                  # (it goes right round the world, and so does a piece of it)
        c0, c1 = int(c) - n, int(c) + n + 1
        if not whole:
            c0, c1 = max(0, c0), min(self.cols - 1, c1)
        out = [HEAD.pack(b"LEANMAP1", r1 - r0 + 1, c1 - c0 + 1, self.south + r0 * self.step, self.west + c0 * self.step, self.step, self.unit)]
        for i in range(r0, r1 + 1):
            at, k = self.start + 2 * i * self.cols, c0
            while k <= c1:                                              # (over the date line: in two)
                j = k % (self.cols - 1) if whole else k
                m = min(c1 - k + 1, self.cols - j)
                b = os.pread(self.f.fileno(), 2 * m, at + 2 * j)
                if len(b) != 2 * m:
                    raise ValueError("cut short")
                out.append(b)
                k += m
        return b"".join(out)


def piece(lat, lon):
    """The finest there is round a place, or None"""
    with _lock:
        for name in MAPS:
            if name not in _open:
                try:
                    _open[name] = Lean(*detail.lies("assets/%s.lean" % name, os.environ.get("TROPOTAB_LEAN_" + name.upper().replace("-", "_"))))
                except Exception as e:                                  # noqa: BLE001 (whatever it is: the next one, or a fix without it)
                    print("Star fix is without its map of plumb lines (%s): %s" % (name, str(e) or type(e).__name__))
                    _open[name] = None
            if _open[name]:
                p = _open[name].piece(lat, lon)
                if p:
                    return p
    return None
