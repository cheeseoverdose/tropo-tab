# cards.py - the T-Deck's maps out of its memory card: the card goes in the tablet's own slot for as long as this takes. (A card that stays there is another
# matter: shelf.py.) The
# sea floor is taken whole; of the aerial photos, which would fill the tablet, their overview, the zooms up to PHOTOS_TO (some
# 15 m to a dot), and closer in as far as there is room for: each zoom is some four times the one before. Everything goes through the Pi's own map_packs.py, so a copy is checked file by file, one that was cut
# short carries on, and a map that is here already is not copied again.

import base64
import os
import re
import shutil
import threading
import time

import numpy as np

from . import droid

PHOTOS_TO = 13
LEAVE = 2560 << 20          # so much of the tablet is left for everything else
NAME = re.compile(r"^\d+_\d+\.tdp$")
PIECE = 4 << 20


def closest(sizes, room, leave=LEAVE):
    """How close in the photos come: every zoom to PHOTOS_TO, and of those after it as many as leave enough of the tablet.
    sizes: {zoom: bytes}; room: what is free on the tablet, with the photos that are on it already"""
    far, need = PHOTOS_TO, sum(n for z, n in sizes.items() if z <= PHOTOS_TO)
    for z in sorted(z for z in sizes if z > PHOTOS_TO):
        need += sizes[z]
        if need > room - leave:
            break
        far = z
    return far


def room(pack):
    """What is free on the tablet, and what a map of this kind that is on it takes: it goes as the new one comes"""
    try:
        return shutil.disk_usage(pack.folder if os.path.isdir(pack.folder) else os.path.dirname(pack.folder)).free + ((pack._read() or {}).get("bytes") or 0)
    except OSError:
        return 0


def photos(files, room, leave=LEAVE):
    """Of the aerial photos' files ([{"name": "16/1010_622.tdp", "size": bytes, ...}]), those that come to the tablet"""
    files = [f for f in files if isinstance(f, dict)] if isinstance(files, list) else []
    zoom, sizes = lambda f: int(z) if (z := str(f.get("name")).split("/")[0]).isdigit() else 0, {}
    for f in files:
        sizes[zoom(f)] = sizes.get(zoom(f), 0) + (f.get("size") if isinstance(f.get("size"), int) else 0)
    far = closest(sizes, room, leave)
    return [f for f in files if zoom(f) <= far]


def reach(have):
    """The photos can go closer in one part than in the rest: a town's, or as much as has come so far of a zoom that is still being fetched. have: map_packs.Pack's list of
    its tiles. -> {"whole": the last zoom that goes everywhere, "gaps": it isn't all there itself, "box": where it has photos}"""
    import map_packs
    count, span = {}, {}
    for name, bits in have.items():
        z, cx, cy = (int(v) for v in re.split("[/_]", name))
        at = np.flatnonzero(np.unpackbits(np.frombuffer(base64.b64decode(bits), np.uint8), bitorder="little"))
        xs, ys, s = cx * 64 + at % 64, cy * 64 + at // 64, span.get(z, (1 << 30, 1 << 30, -1, -1))
        count[z] = count.get(z, 0) + len(at)
        span[z] = (min(s[0], int(xs.min())), min(s[1], int(ys.min())), max(s[2], int(xs.max())), max(s[3], int(ys.max())))
    whole = max(count)
    for z in range(min(count) + 1, whole + 1):      # (each zoom has nearly four times the tiles of the one before; where there are few, their overhang hides that)
        if count.get(z - 1, 0) > 40 and count.get(z, 0) < 1.6 * count[z - 1]:
            whole = z - 1
            break
    more = lambda z: count.get(z, 0) / count[z - 1] if count.get(z - 1, 0) > 40 else 0              # noqa: E731
    lon, lat, (x0, y0, x1, y1) = map_packs._lon, map_packs._lat, span[whole]
    return {"whole": whole, "gaps": more(whole) < 0.985 * more(whole - 1), "box": [lon(x0, whole), lat(y1 + 1, whole), lon(x1 + 1, whole), lat(y0, whole)]}


def on_card(root, kind):
    """The folder of that map on a card ("sea" or "aerial"), or None: maps/<kind>, as the T-Deck has it, or <kind> itself"""
    for at in (("maps", kind), (kind,), ("tropo", "maps", kind)):
        folder = os.path.join(root, *at)
        try:
            if any(d.isdigit() and any(NAME.match(n) for n in os.listdir(os.path.join(folder, d)))
                   for d in sorted(os.listdir(folder))):
                return folder
        except OSError:
            continue
    return None


def _files(folder):
    """[(name, path, size)] of the map's files"""
    out = []
    for z in sorted((d for d in os.listdir(folder) if d.isdigit()), key=int):
        for n in sorted(os.listdir(os.path.join(folder, z))):
            path = os.path.join(folder, z, n)
            if NAME.match(n) and os.path.isfile(path):
                out.append((z + "/" + n, path, os.path.getsize(path)))
    return out


class Loader:
    """One map at a time from a card into its pack"""

    def __init__(self, packs, shelf=None):
        self.packs = packs                  # {"sea": the Pi's Pack, "aerial": ...}
        self.shelf = shelf                  # where the tablet keeps them (shelf.py)
        self.lock = threading.Lock()
        self.now = {"running": False}
        self._stop = False
        self._seen = (0.0, None)

    def cards(self, again=False):
        """The cards in the tablet and which maps are on them: [{"name", "sea", "aerial"}] (looked at every 5 s at most)"""
        if again or self._seen[1] is None or time.monotonic() - self._seen[0] > 5:
            found = []
            try:
                for c in droid.cards():
                    found.append(dict(c, **{k: on_card(c["path"], k) for k in self.packs}))
            except OSError:
                pass
            self._seen = (time.monotonic(), found)
        return self._seen[1]

    def view(self):
        return {"cards": [{"name": c["name"], "sea": bool(c["sea"]), "aerial": bool(c["aerial"])} for c in self.cards()],
                "load": dict(self.now)}

    def busy(self):
        return bool(self.now["running"])

    def start(self, kind):
        if kind not in self.packs:
            raise ValueError("sea or aerial")
        own = (self.shelf.mine or {}).get("path") if self.shelf else None
        folder = next((c[kind] for c in self.cards(again=True) if c[kind] and c["path"] != own), None)
        if folder is None:
            raise ValueError("No %s found. Put the T-Deck's card in the tablet's slot" %
                             ("sea floor map" if kind == "sea" else "aerial photos"))
        with self.lock:
            if self.now["running"]:
                raise ValueError("A map is loading already")
            if self.shelf:
                self.shelf.hold(kind)
            self._stop = False
            self.now = {"running": True, "kind": kind, "done": 0, "total": 0, "error": None, "started": time.time()}
        threading.Thread(target=self._go, args=(kind, folder), daemon=True, name="card").start()

    def stop(self):
        self._stop = True

    def _go(self, kind, folder):
        try:
            try:
                self._load(kind, folder)
            finally:
                if self.shelf:
                    self.shelf.release(kind)
            self.now = dict(self.now, running=False, finished=time.time())
        except (OSError, ValueError) as e:
            text = "The card was taken out. Put it back and tap Load to carry on" if isinstance(e, OSError) else str(e)
            print("Maps from the card:", repr(e), flush=True)
            self.now = dict(self.now, running=False, error=text, finished=time.time())
        except Exception as e:
            print("Maps from the card:", repr(e), flush=True)
            self.now = dict(self.now, running=False, error=repr(e), finished=time.time())

    def _load(self, kind, folder):
        pack, files, at, there = self.packs[kind], [], {}, _files(folder)
        if kind == "aerial":                # (from a computer's browser panel.py has them go through photos() too)
            keep = {f["name"] for f in photos([{"name": n, "size": s} for n, _, s in there], room(pack), self.shelf.leave(kind) if self.shelf else LEAVE)}
            there = [f for f in there if f[0] in keep]
        for name, path, size in there:
            with open(path, "rb") as f:
                files.append({"name": name, "size": size, "head": f.read(32).hex()})
            at[name] = path
        j = pack.start(files)
        self.now.update(total=j["bytes"])
        for name in j["send"]:
            here = 0
            with open(at[name], "rb") as f:
                while True:
                    if self._stop:
                        raise ValueError("Stopped. Load it again to carry on")
                    f.seek(here)
                    data = f.read(PIECE)
                    if not data:
                        break
                    r = pack.put(j["id"], name, here, data)
                    self.now["done"] += max(0, r["at"] - here)
                    here = r["at"]
                    if r["done"]:
                        break
        text = {}
        for n in ("info", "names", "colours"):
            try:
                with open(os.path.join(folder, n + ".txt"), encoding="utf-8", errors="replace") as f:
                    text[n] = f.read(1 << 20)
            except OSError:
                text[n] = ""
        pack.finish(j["id"], text["info"], text["names"], text["colours"])
