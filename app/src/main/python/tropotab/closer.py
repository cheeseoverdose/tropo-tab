# closer.py - a town from close by: the aerial photos of Hamilton down to 6 cm to a dot, and its ground, buildings and trees by laser every half metre. Some 6 GB, so it
# comes when it is asked for (GPS > Hamilton close up), on a Wi-Fi that costs nothing, and is kept where the tablet keeps its big maps, on its memory card (shelf.py).
#
# closer.json, in the app, says which files there are, each one's length and SHA-256, and where they are: the photos in a release of their own of this repository
# (.github/workflows/photos.yml makes them, out of LINZ's open photos), the laser's squares on tropo-pi's branch map-3d (tools/ground/points.py and finer.py). A file that isn't right
# to the byte is never kept, one that is here is never fetched again, and it goes on by itself where it was: after the Wi-Fi was gone, the tablet off, or the card out. The
# laser's squares come first, then the photos, from further off to close by and from the middle of the town outwards, and each is on the maps as soon as it is here.
#
# The photos are files of tiles like those the tablet has already (map_packs.py), a WebP in each place of a JPEG, and both maps take them where they have one: before
# the ones that are on the tablet, which are older and not as sharp.

import base64
import copy
import hashlib
import json
import os
import re
import shutil
import struct
import threading
import time
import zlib

from . import droid, ground, paths, settings, update

HERE = os.path.dirname(os.path.abspath(__file__))
LIST = os.environ.get("TROPOTAB_CLOSER") or os.path.join(HERE, "closer.json")
PHOTO, SQUARES = re.compile(r"^z(\d{2})_(\d{1,7})_(\d{1,7})\.tdp$"), re.compile(r"^[a-z0-9_-]{1,40}\.(?:sq|up|is)$")
FILE_MAX, ALL_MAX = 256 << 20, 24 << 30
LEAVE = 64 << 20
AGAIN = (20, 60, 180, 600)  # seconds until it tries again, when GitHub can't be reached


def checked(j):
    """The list as it should be: {"name", "photos", "ground": each {"at", "files", ...}}, or None"""
    try:
        for part, name in (("photos", PHOTO), ("ground", SQUARES)):
            p = j.get(part)
            if p is None:
                continue
            if not re.match(r"^https?://", p["at"]) or p["at"].count("%s") != 1 or not 0 < len(p["files"]) <= 2000:
                return None
            for n, (size, sha) in p["files"].items():
                if not name.match(n) or not isinstance(size, int) or not 0 < size <= FILE_MAX or not re.fullmatch(r"[0-9a-f]{64}", sha):
                    return None
        if not str(j["name"]) or not (j.get("photos") or j.get("ground")) or sum(s for p in ("photos", "ground") if j.get(p) for s, _ in j[p]["files"].values()) > ALL_MAX:
            return None
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    return j


class Closer:
    def __init__(self, folder=None):
        self.folder = folder or os.path.join(paths.DATA, "maps", "closer")      # (shelf.py says where, once it has looked)
        self.now = {"running": False, "done": 0, "total": 0, "error": None, "doing": None}
        self.lock, self._stop = threading.Lock(), False
        self.away = lambda: False                       # its memory card is out of the slot (panel.py puts these two in)
        self.moving = lambda: False
        self._want, self._bits, self._photos, self._both, self._set, self._sum = (None, None), {}, (None, None), (None, None), (None, None), (0, 0)

    # --- What there is to be, and what is here ---
    def wanted(self):
        try:
            mark = os.stat(LIST).st_mtime_ns
            if self._want[0] != mark:
                with open(LIST, encoding="utf-8") as f:
                    self._want = (mark, checked(json.load(f)))
        except (OSError, ValueError):
            self._want = (None, None)
        return self._want[1]

    def files(self):
        """[(where it goes, in this one's folder, how long, SHA-256, where it is fetched from, what it is)], in the order that they come in"""
        j, out = self.wanted(), []
        if not j:
            return out
        g, p = j.get("ground"), j.get("photos")
        if g:
            out += [("ground/" + n, size, sha, g["at"] % n, "the ground, buildings and trees by laser") for n, (size, sha) in sorted(g["files"].items())]
        if p:
            tiles = [(int(z), int(x), int(y), n) for n in p["files"] for z, x, y in [PHOTO.match(n).groups()]]
            mid = {z: [sum(q[i] for q in tiles if q[0] == z) / sum(q[0] == z for q in tiles) for i in (1, 2)] for z in {q[0] for q in tiles}}
            for z, x, y, n in sorted(tiles, key=lambda q: (q[0], (q[1] - mid[q[0]][0]) ** 2 + (q[2] - mid[q[0]][1]) ** 2)):
                cm = 156543.03 * 0.79 / 2 ** z * 100
                out.append(("%d/%d_%d.tdp" % (z, x, y), *p["files"][n], p["at"] % n, "photos at %s to a dot" % ("%d cm" % round(cm) if cm < 100 else "%.1f m" % (cm / 100))))
        return out

    def _has(self, name, size):
        try:
            return os.path.getsize(os.path.join(self.folder, *name.split("/"))) == size
        except OSError:
            return False

    def here(self):
        """How many bytes of it are here (looked at again every few seconds)"""
        if time.monotonic() - self._sum[0] > 4 or self._sum[0] == 0:
            self._sum = (time.monotonic(), sum(q[1] for q in self.files() if self._has(q[0], q[1])))
        return self._sum[1]

    def view(self):
        j = self.wanted()
        if not j:
            return None
        total, got = sum(q[1] for q in self.files()), self.here()
        try:
            at = self.folder
            while not os.path.isdir(at):
                at = os.path.dirname(at)
            free = max(0, shutil.disk_usage(at).free - LEAVE)
        except OSError:
            free = 0
        return {"name": j["name"], "bytes": total, "here": got, "free": free, "wanted": bool(settings.get("closer")), "fetch": dict(self.now), "away": bool(self.away()),
                "credits": [q for q in ((j.get(p) or {}).get("credit") for p in ("photos", "ground")) if q]}

    # --- Its photos, for both maps ---
    def photos(self):
        """{"have": {"z/cx_cy": which of its tiles there are, a bit each}, "zmin", "zmax", "tiles", "v"}, or None"""
        import map_packs as mp
        names = []
        try:
            for d in os.scandir(self.folder):
                if d.is_dir() and d.name.isdigit():
                    for f in os.scandir(d.path):
                        if re.match(r"^\d+_\d+\.tdp$", f.name):
                            names.append((d.name + "/" + f.name[:-4], f.path, f.stat().st_size))
        except OSError:
            names = []
        mark = tuple(sorted((n, s) for n, _, s in names))
        if self._photos[0] == mark:
            return self._photos[1]
        have, tiles = {}, 0
        for n, path, size in names:
            if (n, size) not in self._bits:
                try:
                    with open(path, "rb") as f:
                        b = f.read(mp.HDR + mp.INDEX)
                    mp.head(b)
                    self._bits[n, size] = sum(1 << i for i in range(mp.BLOCK * mp.BLOCK) if b[mp.HDR + 8 * i + 4:mp.HDR + 8 * i + 8] != b"\0\0\0\0")
                except (OSError, ValueError):
                    continue
            have[n] = self._bits[n, size]
            tiles += bin(have[n]).count("1")
        zooms = [int(n.split("/")[0]) for n in have]
        got = {"have": have, "zmin": min(zooms), "zmax": max(zooms), "tiles": tiles, "v": "%08x" % zlib.crc32(repr(mark).encode())} if have else None
        self._photos = (mark, got)
        return got

    def over(self, got):
        """What a pack of photos says of itself (map_packs.Pack._read), with these in it"""
        mine = self.photos()
        if not mine:
            return got
        mark = (got and got["v"], mine["v"])
        if self._both[0] == mark:
            return self._both[1]
        have = dict(got["have"]) if got else {}
        for n, bits in mine["have"].items():
            if n in have:
                bits |= int.from_bytes(base64.b64decode(have[n]), "little")
            have[n] = base64.b64encode(bits.to_bytes(512, "little")).decode()
        base = dict(got) if got else {"dark": None, "files": 0, "bytes": 0, "tiles": 0, "names": 0, "zmin": mine["zmin"], "zmax": 0, "v": "0", "box": [-180, -85, 180, 85]}
        base.pop("whole", None)                         # (how far they go everywhere is worked out from these: cards.reach())
        out = dict(base, have=have, zmin=min(base["zmin"], mine["zmin"]), zmax=max(base["zmax"], mine["zmax"]), tiles=base["tiles"] + mine["tiles"],
                   v="%08x" % zlib.crc32((base["v"] + mine["v"]).encode()))
        self._both = (mark, out)
        return out

    # --- Its squares, for the 3D map ---
    def finer(self, s):
        """The laser's ground (ground.Set) with these squares in it, once all of them are here"""
        j = self.wanted()
        g = j and j.get("ground")
        if not s or not g or self.away():
            return s
        folder = os.path.join(self.folder, "ground")
        mark = (s, folder, tuple(sorted(sha for _, sha in g["files"].values())))
        if self._set[0] == mark:
            return self._set[1]
        if not all(self._has("ground/" + n, size) for n, (size, _) in g["files"].items()):
            return s
        try:
            t = copy.copy(s)
            t.squares, t.tops, t.kinds, t.ready = dict(s.squares), dict(s.tops), dict(s.kinds), {}
            for n in g["files"]:
                t.pack(n, os.path.join(folder, n))
            t.v = s.v + "." + hashlib.sha256("".join(mark[2]).encode()).hexdigest()[:6]
            if g.get("source"):
                t.more = [[g["source"][0], "%s %s." % (g["source"][1], g["credit"])]]
        except (OSError, ValueError, struct.error) as e:
            print("The finer ground:", repr(e), flush=True)
            return s
        self._set = (mark, t)
        return t

    # --- Fetching it ---
    def start(self):
        """It is wanted from now on: it comes, and goes on by itself until all of it is here"""
        if self.away():
            raise ValueError("It goes on the tablet's memory card, and that isn't in its slot. Put it back in first")
        if self.moving():
            raise ValueError("The maps are moving to the memory card just now. Try again when that is done")
        v = self.view()
        if not v:
            raise ValueError("This version of Tropo Tab doesn't come with it")
        if v["bytes"] - v["here"] > v["free"]:
            raise ValueError("Not enough room: it takes %.1f GB more, and there is %.1f GB to spare. A memory card in the slot can hold it: put one in, and press Keep the big maps on it, under "
                             "Memory card" % ((v["bytes"] - v["here"]) / 1e9, v["free"] / 1e9))
        settings.put(closer=True)
        self.go()

    def go(self):
        with self.lock:
            if self.now["running"] or not settings.get("closer") or self.away() or self.moving() or not self.wanted():
                return
            self._stop = False
            self.now = {"running": True, "done": 0, "total": 0, "error": None, "doing": None}
        threading.Thread(target=self._go, daemon=True, name="closer").start()

    def stop(self):
        """Not for now: what is here stays"""
        settings.put(closer=False)
        self._stop = True

    def remove(self):
        if self.away():
            raise ValueError("It is on the tablet's memory card, and that isn't in its slot")
        self.stop()
        end = time.monotonic() + 10
        while self.now["running"] and time.monotonic() < end:
            time.sleep(0.05)
        shutil.rmtree(self.folder, ignore_errors=True)
        self._sum = (0, 0)

    def busy(self):
        return self.now["running"] and not self.now.get("waits")

    def whole(self):
        return bool(self.wanted()) and all(self._has(q[0], q[1]) for q in self.files())

    def _go(self):
        tries, error = 0, None
        try:
            folder, left = self.folder, [q for q in self.files() if not self._has(q[0], q[1])]
            total, done = sum(q[1] for q in self.files()), sum(q[1] for q in self.files()) - sum(q[1] for q in left)
            self.now.update(done=done, total=total)
            if left:
                print("Fetching %s close up: %d files, %.0f MB" % (self.wanted()["name"], len(left), sum(q[1] for q in left) / 1e6), flush=True)
            while left and not self._stop and self.folder == folder and not self.away():
                name, size, sha, url, what = left[0]
                if not droid.network()["free"]:
                    self.now.update(waits="Waiting for Wi-Fi", error=None)
                    self._rest(10)
                    continue
                self.now.update(doing=what, waits=None)
                try:
                    self._one(folder, name, size, sha, url, done)
                    left.pop(0)
                    done += size
                    tries, self.now["error"] = 0, None
                    self.now["done"] = done
                    self._sum = (time.monotonic(), done)
                except update.UpdateError as e:
                    self.now.update(error=str(e), done=done)
                    print("Close up:", name, e, flush=True)
                    self._rest(AGAIN[min(tries, len(AGAIN) - 1)])
                    tries += 1
            if not left:
                settings.put(closer=False)
                print("All of it is here: %.0f MB" % (total / 1e6), flush=True)
        except OSError as e:
            gone = not os.path.isdir(os.path.dirname(self.folder))
            error = "The memory card was taken out. Put it back in, and it carries on" if gone else "There is no room left for it" if e.errno == 28 else "It can't be written there (%s)" % (e.strerror or e)
            print("Close up:", repr(e), flush=True)
        finally:
            self.now = dict(self.now, running=False, doing=None, waits=None, error=error)
            self._sum = (0, 0)

    def _rest(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not self._stop:
            time.sleep(0.2)

    def _one(self, folder, name, size, sha, url, done):
        path, h, n = os.path.join(folder, *name.split("/")), hashlib.sha256(), 0
        os.makedirs(os.path.dirname(path), exist_ok=True)
        part = path + ".part"
        try:
            with open(part, "rb") as f:             # (as much of it as came before it was broken off)
                while b := f.read(1 << 20):
                    h.update(b)
                    n += len(b)
        except OSError:
            n = 0
        if n >= size:
            n, h = 0, hashlib.sha256()
        with update._open(url, "application/octet-stream", "it", {"Range": "bytes=%d-" % n} if n else None) as r, open(part, "ab" if n and r.status == 206 else "wb") as f:
            if n and r.status != 206:
                n, h = 0, hashlib.sha256()
            while not self._stop:
                try:
                    b = r.read(1 << 18)
                except OSError as e:                # (the line, not the card)
                    raise update.UpdateError("Can't reach GitHub (%s)" % update.why(e))
                if not b:
                    break
                n += len(b)
                if n > size:
                    break
                h.update(b)
                f.write(b)
                self.now["done"] = done + n
            if self._stop:
                raise update.UpdateError("Stopped")
            f.flush()
            os.fsync(f.fileno())
        if n < size:
            raise update.UpdateError("GitHub broke off. It carries on from there")
        if n != size or h.hexdigest() != sha:
            os.remove(part)
            raise update.UpdateError("A file came damaged: it is fetched again")
        os.replace(part, path)
