# cards.py - the T-Deck's maps out of its memory card: the card goes in the tablet's own slot for as long as this takes. The
# sea floor is taken whole; of the aerial photos, which would fill the tablet, only their overview: the zooms up to PHOTOS_TO,
# some 15 m to a dot. Everything goes through the Pi's own map_packs.py, so a copy is checked file by file, one that was cut
# short carries on, and a map that is here already is not copied again.

import os
import re
import threading
import time

from . import droid

PHOTOS_TO = 13
NAME = re.compile(r"^\d+_\d+\.tdp$")
PIECE = 4 << 20


def overview(files):
    """Of the aerial photos' files ([{"name": "16/1010_622.tdp", ...}]), those that come to the tablet"""
    out = []
    for f in files if isinstance(files, list) else []:
        z = str((f or {}).get("name")).split("/")[0]
        if not (z.isdigit() and int(z) > PHOTOS_TO):
            out.append(f)
    return out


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


def _files(folder, kind):
    """[(name, path, size)] of the map's files that are wanted"""
    out = []
    for z in sorted((d for d in os.listdir(folder) if d.isdigit()), key=int):
        if kind == "aerial" and int(z) > PHOTOS_TO:
            continue
        for n in sorted(os.listdir(os.path.join(folder, z))):
            path = os.path.join(folder, z, n)
            if NAME.match(n) and os.path.isfile(path):
                out.append((z + "/" + n, path, os.path.getsize(path)))
    return out


class Loader:
    """One map at a time from a card into its pack"""

    def __init__(self, packs):
        self.packs = packs                  # {"sea": the Pi's Pack, "aerial": ...}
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
        folder = next((c[kind] for c in self.cards(again=True) if c[kind]), None)
        if folder is None:
            raise ValueError("There's no %s on a card in the tablet: put the T-Deck's card in its slot" %
                             ("sea floor map" if kind == "sea" else "aerial photos"))
        with self.lock:
            if self.now["running"]:
                raise ValueError("A map is loading already")
            self._stop = False
            self.now = {"running": True, "kind": kind, "done": 0, "total": 0, "error": None, "started": time.time()}
        threading.Thread(target=self._go, args=(kind, folder), daemon=True, name="card").start()

    def stop(self):
        self._stop = True

    def _go(self, kind, folder):
        try:
            self._load(kind, folder)
            self.now = dict(self.now, running=False, finished=time.time())
        except (OSError, ValueError) as e:
            text = "The card went: put it back and press Load again, it carries on" if isinstance(e, OSError) else str(e)
            print("Maps from the card:", repr(e), flush=True)
            self.now = dict(self.now, running=False, error=text, finished=time.time())
        except Exception as e:
            print("Maps from the card:", repr(e), flush=True)
            self.now = dict(self.now, running=False, error=repr(e), finished=time.time())

    def _load(self, kind, folder):
        pack, files, at = self.packs[kind], [], {}
        for name, path, size in _files(folder, kind):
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
