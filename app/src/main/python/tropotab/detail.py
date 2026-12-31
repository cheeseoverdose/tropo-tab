# detail.py - the topo map's detail: the coast, every river, stream, canal and drain, the bush and the roads of the North Island; how deep the sea is; and DOC's tracks. It comes with the
# app as three files (tools/topo/detail.py, depths.py and tracks.py make them, and say how they are laid out), which stay where they are in there: the page's workers (web/map-worker.js) are
# given the cells they ask for, as they lie in them. And the heights its contour lines are drawn from, in the radio's own kind of file: every 32 m near a track, where the radio's has that
# only near the tracks that it knows itself.

import json
import os
import re
import struct
import threading
import zipfile

from . import droid

PACKS = {"land": "assets/north-island.twd", "sea": "assets/sea-depths.twd", "tracks": "assets/tracks.twd"}
HEIGHTS = "assets/heights.topo"
MOST = 96                               # cells to a request
KEY = re.compile(r"^(\d)/(-?\d{1,4})/(-?\d{1,4})$")
_lock = threading.Lock()
_open = {}


class Detail:
    def __init__(self, path, at=0):
        """path: the file, or one that it is a part of, from at"""
        self.f, self.start = open(path, "rb"), at
        if self.read(0, 4) != b"TWD1":
            raise ValueError("not a map of this kind")
        n = struct.unpack("<I", self.read(4, 4))[0]
        self.head = json.loads(self.read(8, n))
        self.lists = []
        for l in self.head["levels"]:
            k = l["cols"] * l["rows"] + 1
            self.lists.append((struct.unpack("<%dI" % k, self.read(l["at"], 4 * k)), l["at"] + 4 * k))

    def read(self, at, n):
        b = os.pread(self.f.fileno(), n, self.start + at)
        if len(b) != n:
            raise ValueError("cut short")
        return b

    def cell(self, level, col, row):
        l, (starts, data) = self.head["levels"][level], self.lists[level]
        c, r = col - l["col"], row - l["row"]
        if not (0 <= c < l["cols"] and 0 <= r < l["rows"]):
            return b""
        i = r * l["cols"] + c
        return self.read(data + starts[i], starts[i + 1] - starts[i])

    def several(self, text):
        """"0/12/-3,0/13/-3" or "places": each one's length in four bytes, and then it"""
        keys = text.split(",")
        if len(keys) > MOST:
            raise ValueError("%d cells at the most" % MOST)
        out = []
        for k in keys:
            m = KEY.match(k)
            if k == "places":
                b = self.read(self.head["places"]["at"], self.head["places"]["bytes"])
            elif m and int(m.group(1)) < len(self.lists):
                b = self.cell(*(int(v) for v in m.groups()))
            else:
                raise ValueError("level/column/row,level/column/row…")
            out += [struct.pack("<I", len(b)), b]
        return b"".join(out)


def lies(name, instead):
    """Where a file lies that the app has in it: the file it is a part of, from where, and how long it is. instead: another one (the tests')"""
    if instead:
        return instead, 0, os.path.getsize(instead)
    path = droid.apk()
    with zipfile.ZipFile(path) as z:
        i = z.getinfo(name)
        if i.compress_type != zipfile.ZIP_STORED:
            raise ValueError("it is packed")
        z.fp.seek(i.header_offset + 26)
        return path, i.header_offset + 30 + sum(struct.unpack("<HH", z.fp.read(4))), i.file_size


def has(of):
    """That map ("land", "sea" or "tracks"), or None: this app is without it"""
    with _lock:
        if of not in _open:
            _open[of] = None
            try:
                _open[of] = Detail(*lies(PACKS[of], os.environ.get("TROPOTAB_DETAIL_" + of.upper()))[:2])
            except Exception as e:                      # noqa: BLE001 (whatever it is: the map is drawn without it)
                print("The topo map is without its detail (%s): %s" % (of, str(e) or type(e).__name__))
        return _open[of]


def heights():
    """The file of heights, and what it is known by (its own checksum); or None: this app is without it"""
    try:
        path, at, n = lies(HEIGHTS, os.environ.get("TROPOTAB_HEIGHTS"))
        with open(path, "rb") as f:
            f.seek(at)
            b = f.read(n)
        if b[:5] != b"TNTP\1" or len(b) != struct.unpack_from("<I", b, 24)[0]:
            raise ValueError("not a file of heights")
        return b, "%08x" % struct.unpack_from("<I", b, 28)
    except Exception as e:                              # noqa: BLE001 (the Pi's are here in any case)
        print("The contour lines are the Pi's: %s" % (str(e) or type(e).__name__))
        return None
