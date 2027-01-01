# ground.py - what the 3D map has on this tablet beyond the Pi's: the bare ground by laser, a height every metre, where LINZ has it and it has been put in
# (tools/ground/make.py makes it). It is a few files of squares, the same squares that the map is made of. The map's own stay as they were fetched
# (sea3d_store.py): where both have a square this one's goes out, and what the map says of itself, its places, names and sources, has this one's in it.
# What stands on that ground, buildings and trees, is in files of its own (.up), and goes out in the same picture as the square that it stands on, as a chunk of it
# that only this tablet's own reader looks at (web/sea3d-reader.js). And which of that is a building and which a tree, in files of their own once more (.is), so that either can
# be left out.
#
# ground.json, in the app, says which files there are to be: the commit that they are in and each one's length and SHA-256. They come once, by themselves, on a Wi-Fi
# that costs nothing, one after another; one that is here is not fetched again, and a file that isn't right to the byte is never kept. Until all of them are here
# the ones before go on being used.

import hashlib
import json
import os
import re
import shutil
import struct
import threading
import time
import zlib

from . import paths, update

HERE = os.path.dirname(os.path.abspath(__file__))
LIST = os.environ.get("TROPOTAB_GROUND") or os.path.join(HERE, "ground.json")
ONE = os.environ.get("TROPOTAB_GROUND_FROM", "https://raw.githubusercontent.com/%s/%s/%s/%s")
NAME = re.compile(r"^(?:[a-z0-9_-]{1,40}\.(?:sq|up|is)|ground\.json)$")
KEPT = re.compile(r"^[0-9a-f]{40}(?:\.part)?$")
MAGIC, ROW = {"sq": b"TROPOSQ1", "up": b"TROPOUP1", "is": b"TROPOIS1"}, struct.Struct("<hhhhffII")     # level, column, row, 0, lowest, highest, where it starts, how long
FILE_MAX, ALL_MAX = 64 << 20, 1 << 30
LEAVE = 300 << 20           # room left on the tablet for everything else
SQUARE = re.compile(r"^t/(-1|\d{1,2})_(-?\d{1,4})_(-?\d{1,4})\.png$")       # (level -1: a height every half metre)


def _json(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def checked(m):
    """A list of files as it should be, with what they make up (v) and take (bytes); None when it isn't one"""
    files = m.get("files")
    if not isinstance(files, dict) or not 0 < len(files) <= 2000 or "ground.json" not in files:
        return None
    for name, what in files.items():
        if not NAME.match(name) or not isinstance(what, list) or len(what) != 2 or not isinstance(what[0], int) or not 0 < what[0] <= FILE_MAX or \
                not re.fullmatch(r"[0-9a-f]{64}", str(what[1])):
            return None
    total = sum(n for n, _ in files.values())
    if total > ALL_MAX:
        return None
    text = "".join("%s %d %s\n" % (n, size, sha) for n, (size, sha) in sorted(files.items()))
    return dict(m, v=hashlib.sha256(text.encode()).hexdigest()[:8], bytes=total)


class Set:
    """Those files, all of them here: .v, .squares {(level, column, row): (path, where, how long, lowest, highest)}, .tops: the same of what stands on them, .kinds: and of
    which of that is a building, .areas"""

    def __init__(self, folder, m):
        self.v = self.own = m["v"]       # (.own stays that, when closer.py puts a town's finer squares in)
        self.squares, self.tops, self.kinds, self.ready, self.more = {}, {}, {}, {}, []
        at = {n: os.path.join(folder, sha[:40]) for n, (_, sha) in m["files"].items()}
        for n, (size, _) in m["files"].items():
            if os.path.getsize(at[n]) != size:
                raise ValueError(n + " isn't whole")
        with open(at["ground.json"], encoding="utf-8") as f:
            self.areas = json.load(f)["areas"]
        for n, path in at.items():
            if n.rsplit(".", 1)[1] in MAGIC:
                self.pack(n, path)

    def pack(self, name, path):
        """A file of squares: where each of them is in it"""
        kind = name.rsplit(".", 1)[1]
        with open(path, "rb") as f:
            top = f.read(12)
            if top[:8] != MAGIC[kind]:
                raise ValueError(name + " isn't a file of squares")
            many, = struct.unpack_from("<I", top, 8)
            rows = f.read(many * ROW.size)
        for i in range(many):
            level, c, r, _, lo, hi, start, long = ROW.unpack_from(rows, i * ROW.size)
            {"sq": self.squares, "up": self.tops, "is": self.kinds}[kind][level, c, r] = (path, start, long, lo, hi)

    @staticmethod
    def _read(path, start, long, *_):
        with open(path, "rb") as f:
            f.seek(start)
            return f.read(long)

    def square(self, key):
        b = self._read(*self.squares[key])
        for name, where in ((b"abVe", self.tops), (b"whAt", self.kinds)):
            if key in where and key in self.tops:           # (before the picture's last chunk, which has nothing in it: 12 bytes)
                t = name + self._read(*where[key])
                b = b[:-12] + struct.pack(">I", len(t) - 4) + t + struct.pack(">I", zlib.crc32(t)) + b[-12:]
        return b

    # What the map says of itself, with these in it
    def tiles(self, rows):
        """(A 1 at the end: it is of the laser's; 2: and something stands on it, which its highest is with. The number before that is the map's own, 1 for one that is
        nothing but the plain map)"""
        mine = [[*k, round(q[3], 2), round(q[4] + (self.tops[k][4] if k in self.tops else 0), 2), 0, 2 if k in self.tops else 1] for k, q in sorted(self.squares.items())]
        return [r for r in rows if tuple(r[:3]) not in self.squares] + mine

    def about(self, a):
        places = [p for p in a.get("places") or [] if p[0] not in {q["name"] for q in self.areas}]
        i = next((i for i, p in enumerate(places) if len(p) > 7 or p[4] > 1e5), len(places))       # (before those that show the whole of it)
        new = [[q["name"], q.get("second", ""), *q["place"][:5], 0, 0, q["place"][5]] for q in self.areas if q.get("place")]
        return dict(a, places=places[:i] + new + places[i:], surveys=[[*q["box"], q["says"], 3] for q in self.areas] + (a.get("surveys") or []),
                    ground=[dict({k: q.get(k) for k in ("name", "box", "colours")}, above=bool(self.tops), apart=bool(self.kinds)) for q in self.areas])

    def names(self, rows):
        new = [n for q in self.areas for n in q.get("names") or []]
        return [r for r in rows if r[0] not in {n[0] for n in new}] + new

    def sources(self, rows):
        return [[q["source"][0], "%s %s" % (q["source"][1], q["credit"] + ".")] for q in self.areas] + self.more + rows

    def said(self, name, path):
        """One of the map's lists, as bytes; None for one that is as it was"""
        how = {"tiles.json": self.tiles, "about.json": self.about, "names.json": self.names, "sources.json": self.sources}.get(name)
        if how is None or path is None:
            return None
        if path not in self.ready:
            with open(path, encoding="utf-8") as f:
                self.ready[path] = json.dumps(how(json.load(f)), ensure_ascii=False, separators=(",", ":")).encode()
        return self.ready[path]


class Ground:
    def __init__(self, folder=None):
        self.folder = folder or os.path.join(paths.DATA, "maps", "ground")
        self.now = {"running": False, "done": 0, "total": 0, "error": None}
        self.lock = threading.Lock()
        self._here = (None, None)
        self.finer = lambda s: s            # (a town's squares of half a metre go in here: closer.py, which panel.py puts in)

    def wanted(self):
        m = checked(_json(LIST))
        ok = m and re.fullmatch(r"\w[\w.-]*/\w[\w.-]*", str(m.get("repo"))) and re.fullmatch(r"[0-9a-f]{40}", str(m.get("commit"))) and re.fullmatch(r"[\w-]+", str(m.get("folder")))
        return m if ok else None

    def here(self):
        """The Set that the map is shown with, or None"""
        path = os.path.join(self.folder, "now.json")
        try:
            mark = os.stat(path).st_mtime_ns
        except OSError:
            self._here = (None, None)
            return None
        if self._here[0] != mark:
            got, m = None, checked(_json(path))
            if m:
                try:
                    got = Set(self.folder, m)
                except (OSError, ValueError, KeyError, struct.error) as e:
                    print("The laser's ground:", repr(e), flush=True)
            self._here = (mark, got)
        return self.finer(self._here[1])

    def view(self):
        want, got = self.wanted(), self.here()
        return {"here": got.v if got else None, "names": [q["name"] for q in got.areas] if got else [], "size": want["bytes"] if want else 0,
                "newer": bool(want and (got is None or got.own != want["v"])), "fetch": dict(self.now)}

    def busy(self):
        return self.now["running"]

    def file(self, v, name, path):
        """What goes out in the place of one of the map's files, or None: its own does. path: where that is"""
        got = self.here()
        if got is None or got.v != v:
            return None
        m = SQUARE.match(name)
        if m:
            key = tuple(int(q) for q in m.groups())
            return got.square(key) if key in got.squares else None
        return got.said(name, path)

    # --- Fetching it ---
    def fetch(self):
        """What this version of the app has, if it isn't here. -> None, or why not"""
        want = self.wanted()
        if want is None or not self.lock.acquire(blocking=False):
            return None
        try:
            got = self.here()
            if got is not None and got.own == want["v"]:
                self._tidy(want)
                return None
            os.makedirs(self.folder, exist_ok=True)
            left = [(n, size, sha) for n, (size, sha) in sorted(want["files"].items()) if not self._has(sha, size)]
            total, done = sum(q[1] for q in left), 0
            self.now = {"running": True, "done": 0, "total": total, "error": None}
            free = shutil.disk_usage(self.folder).free - LEAVE
            if total > free:
                raise update.UpdateError("Not enough room on the tablet: it takes %d MB, and there is %d MB to spare" % (total / 1e6 + 1, max(0, free) / 1e6))
            if left:
                print("Fetching the laser's ground for the 3D map: %d files, %.1f MB" % (len(left), total / 1e6), flush=True)
            for name, size, sha in left:
                self._one(ONE % (want["repo"], want["commit"], want["folder"], name), name, size, sha, done)
                done += size
                self.now["done"] = done
            text = json.dumps({"files": want["files"]})
            with open(os.path.join(self.folder, "now.json.part"), "w", encoding="utf-8") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(os.path.join(self.folder, "now.json.part"), os.path.join(self.folder, "now.json"))
            self.now = {"running": False, "done": total, "total": total, "error": None}
            print("The laser's ground is here:", want["v"], flush=True)
            return None                 # (the files before it go at the next look: a page may be on them)
        except (update.UpdateError, OSError) as e:
            why = str(e) if isinstance(e, update.UpdateError) else update.why(e)
            self.now = dict(self.now, running=False, error=why)
            print("The laser's ground:", why, flush=True)
            return why
        finally:
            self.lock.release()

    def _has(self, sha, size):
        try:
            return os.path.getsize(os.path.join(self.folder, sha[:40])) == size
        except OSError:
            return False

    def _one(self, url, name, size, sha, done):
        path, h, n = os.path.join(self.folder, sha[:40]), hashlib.sha256(), 0
        with update._open(url, "application/octet-stream", "the 3D map") as r, open(path + ".part", "wb") as f:
            while True:
                data = r.read(1 << 17)
                if not data:
                    break
                n += len(data)
                if n > size:
                    break
                h.update(data)
                f.write(data)
                self.now["done"] = done + n
            f.flush()
            os.fsync(f.fileno())
        if n != size or h.hexdigest() != sha:
            os.remove(path + ".part")
            raise update.UpdateError("%s came damaged: it will be tried again" % name)
        os.replace(path + ".part", path)

    def _tidy(self, want):
        """Files of a set before this one, once this has been here for a while"""
        keep = {sha[:40] for _, sha in want["files"].values()}
        try:
            if time.time() - os.path.getmtime(os.path.join(self.folder, "now.json")) < 600:
                return
            for n in os.listdir(self.folder):
                if KEPT.match(n) and n not in keep:
                    os.remove(os.path.join(self.folder, n))
        except OSError:
            pass
