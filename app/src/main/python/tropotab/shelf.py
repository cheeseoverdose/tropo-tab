# shelf.py - where the biggest maps are kept. They fill the tablet's 16 GB, so they can have a memory card of the tablet's own, one that stays in its slot: the 3D
# map with the ground by laser in it, the sea-floor map, the aerial photos and a town's from close by (closer.py). They are used straight from there, and nothing of them is on
# the tablet itself.
#
# On the card they are in the folder that Android gives the app there (Android/data/<the app>/files/maps), which it may write in without asking. tropo-tab.json
# beside them says that the card is this tablet's, and which maps are on it; the setting "card" says the same on the tablet, so that it knows of a card that is out
# just now: its maps are gone then, and nothing fetches them a second time. Whatever is loaded or fetched from then on goes to the card as well.
#
# And a card that was written on a computer (the T-Deck's map builder with --out on the card: maps/aerial and maps/sea, at the top of it) is used as it is, for
# as long as it is in, where it has more than the tablet: so photos far too big for the tablet need no copying at all.

import hashlib
import json
import os
import shutil
import threading
import time
import uuid

from . import cards, droid, paths, settings

KINDS = ("3d", "ground", "sea", "aerial", "closer")
WORDS = {"3d": "3D map", "ground": "Laser-measured ground", "sea": "Sea floor map", "aerial": "Aerial photos", "closer": "Hamilton close up"}
MARK = "tropo-tab.json"
LEAVE = 64 << 20            # room left on the card
AWAY = "not-here"           # the folder of a map whose card is out: there is none
SKIP = (".part", ".lock")
OFTEN = 4                   # seconds between two looks at which cards are in


def _json(path):
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, v):
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(v, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".part", path)


def files(folder):
    """{name: how long it is} of all in a folder that is to be kept"""
    out = {}
    for at, _, names in os.walk(folder):
        for n in names:
            if not n.endswith(SKIP):
                path = os.path.join(at, n)
                out[os.path.relpath(path, folder)] = os.path.getsize(path)
    return out


def mark(folder):
    """What a map's folder looks like without asking about each of its files, which are hundreds, and a card is slow to answer: the same for as long as the map is. (By how
    many there are, not by the folder's own time alone: a computer leaves that as it was. What the map builder has finished it signs in info.txt, with a time of its own)"""
    out = []
    for d in os.scandir(folder):
        st = d.stat()
        out.append((d.name, len(os.listdir(d.path)) if d.is_dir() else st.st_size, st.st_mtime_ns))
    return tuple(sorted(out))


class Shelf:
    def __init__(self, tp, ground, busy=lambda: False, closer=None):
        import sea3d_store
        self.tp, self.ground, self.sea3d, self.others, self.closer = tp, ground, sea3d_store, busy, closer
        self.inside = {k: os.path.join(paths.DATA, "maps", k) for k in KINDS}
        self.lock = threading.RLock()
        self.job = {"running": False, "done": 0, "total": 0, "error": None, "doing": None}
        self.found, self.mine, self.at, self.held = [], None, {}, {}
        self._when, self._stop, self._sizes = 0.0, False, {}
        self.look(True)
        for k, pack in (("sea", tp.SEA), ("aerial", tp.AERIAL)):
            pack._files = self._watched(k, pack, pack._files)

    def _watched(self, k, pack, every):
        """A pack looks at each of its files, every two seconds while a map is dragged. On a card that a computer has written they are hundreds, and nothing here changes
        them: it is enough to see that they are the same ones"""
        was = [None, {}]

        def now():
            if not self.by_computer(k):
                return every()
            try:
                m = pack.folder, mark(pack.folder)
                if was[0] != m:
                    was[:] = m, every()
                return was[1]
            except OSError:                         # (it is on its way out of the slot)
                return {}
        return now

    # --- Which cards are in, and so where each map is ---
    def look(self, again=False):
        with self.lock:
            if not again and time.monotonic() - self._when < OFTEN:
                return
            try:
                found = [c for c in droid.cards() if not c.get("usb")]
            except Exception as e:                  # (whatever Android has to say: as with none in)
                print("The memory cards:", repr(e), flush=True)
                found = []
            self._when = time.monotonic()
            want, mine = settings.get("card"), None
            for c in found:
                m = _json(os.path.join(c["own"], MARK)) if c.get("own") else {}
                if m.get("id") and m["id"] == (want.get("id") or m["id"]):
                    mine = dict(c, id=m["id"], kinds=[k for k in m.get("kinds") or [] if k in KINDS])
                    break
            if mine and not want.get("id"):         # (the tablet was set up afresh, or had done without it: it is taken up again)
                want = {"id": mine["id"], "name": mine["name"], "kinds": mine["kinds"]}
                settings.put(card=want)
            if mine and not self.mine and not self.job["running"]:
                self.job["error"] = None            # (it is back in, or another is)
            self.found, self.mine = found, mine
            at = {k: self.held.get(k) or self._folder(k, want) for k in KINDS}
            if at != self.at:
                self.at = at
                self.sea3d.ROOT, self.ground.folder = at["3d"], at["ground"]
                if self.closer:
                    self.closer.folder = at["closer"]
                self.tp.SEA.folder, self.tp.AERIAL.folder = at["sea"], at["aerial"]
        if self.mine and not self.job["running"] and self.job["error"] is None and any(k not in want["kinds"] for k in KINDS):
            self.start()                            # (it was cut short: the tablet was off, or the card out)

    def _kept(self, k, want):
        """Where the tablet itself keeps that map"""
        if k in (want.get("kinds") or []):
            return self.own(k) if self.mine else os.path.join(paths.DATA, "maps", AWAY)
        return self.inside[k]

    def _folder(self, k, want):
        base = self._kept(k, want)
        if k in ("sea", "aerial"):
            for c in self.found:
                there = cards.on_card(c["path"], k)
                if there and self.size(there) > 1.02 * self.size(base):
                    base = there
        return base

    def own(self, k):
        return os.path.join(self.mine["own"], "maps", k)

    def size(self, folder):
        """What a map takes. (Counted again only when it has changed)"""
        try:
            m = mark(folder)
            if self._sizes.get(folder, (None,))[0] != m:
                self._sizes[folder] = (m, sum(files(folder).values()))
            return self._sizes[folder][1]
        except OSError:
            return 0

    def away(self, k):
        """That map's card is out: its name, or None"""
        return (settings.get("card").get("name") or "memory card") if os.path.basename(self.at[k]) == AWAY else None

    def hold(self, k):
        """One is about to be loaded: it goes where the tablet keeps it, whatever a card in the slot has; until release()"""
        with self.lock:
            self.look(True)
            there = self._kept(k, settings.get("card"))
            if os.path.basename(there) == AWAY:
                raise ValueError("The big maps are on the tablet's memory card, and that isn't in its slot. Put it back in first")
            if self.job["running"]:
                raise ValueError("The maps are moving to the memory card just now. Try again when that is done")
            self.held[k] = there
            self.look(True)

    def release(self, k):
        with self.lock:
            self.held.pop(k, None)
            self.look(True)

    def remove(self, k, how):
        """One taken off the tablet, or off its card"""
        self.look(True)
        if self.away(k):
            raise ValueError("It is on the tablet's memory card, and that isn't in its slot")
        if self.by_computer(k):
            raise ValueError("It is on the memory card as a computer wrote it there. Take it off with a computer, or take the card out")
        how()

    def by_computer(self, k):
        """The map in use is one that a computer has written on the card: the tablet can't change it"""
        return any(self.at[k] == cards.on_card(c["path"], k) for c in self.found)

    def leave(self, k):
        """How much room is to be left where that map goes"""
        return cards.LEAVE if self.at[k] == self.inside[k] else LEAVE

    def view(self):
        self.look()
        want, c = settings.get("card"), self.mine or next(iter(self.found), None)
        space = None
        if c:
            try:
                u = shutil.disk_usage(c["own"] if os.path.isdir(c.get("own") or "") else c["path"])
                space = {"free": u.free, "total": u.total}
            except OSError:
                pass
        maps = [{"kind": k, "name": WORDS[k], "bytes": self.size(self.at[k]), "where": "away" if self.away(k) else "tablet" if self.at[k] == self.inside[k] else
                 "computer" if self.by_computer(k) else "card"} for k in KINDS]
        return {"card": dict(name=c["name"], deck=os.path.isdir(os.path.join(c["path"], "maps", "topo")), **(space or {})) if c else None,
                "set": {"name": want.get("name")} if want.get("id") else None, "here": bool(self.mine), "maps": maps, "job": dict(self.job)}

    # --- Moving them there ---
    def use(self):
        """The card in the slot becomes the tablet's own"""
        self.look(True)
        if settings.get("card").get("id") and not self.mine:
            raise ValueError("The big maps are on another card. Put that one in, or stop using it first")
        c = self.mine or next((c for c in self.found if c.get("own")), None)
        if c is None:
            raise ValueError("Put a memory card in the tablet's slot first, under the flap on its side")
        if self.others():
            raise ValueError("A map is coming in just now. Try again when it is here")
        try:
            os.makedirs(c["own"], exist_ok=True)
            m = _json(os.path.join(c["own"], MARK))
            one = {"id": m.get("id") or uuid.uuid4().hex, "kinds": [k for k in m.get("kinds") or [] if k in KINDS]}
            _write(os.path.join(c["own"], MARK), one)
        except OSError as e:
            raise ValueError("That card can't be written on (%s). Is its lock on, or does Android ask to set it up?" % (e.strerror or e))
        settings.put(card=dict(one, name=c["name"]))
        self.job.update(error=None)
        self.look(True)
        return self.start()

    def start(self):
        with self.lock:
            if self.job["running"] or not self.mine:
                return
            self._stop = False
            self.job = {"running": True, "done": 0, "total": 0, "error": None, "doing": None}
        threading.Thread(target=self._go, daemon=True, name="shelf").start()

    def stop(self):
        """Done without the card: what is on it stays there, and the tablet keeps its own from now on"""
        self._stop = True
        end = time.monotonic() + 15
        while self.job["running"] and time.monotonic() < end:
            time.sleep(0.05)
        with self.lock:
            if self.mine:
                try:
                    os.remove(os.path.join(self.mine["own"], MARK))
                except OSError:
                    pass
            settings.put(card={})
            self.job.update(error=None)
            self.look(True)

    def _go(self):
        error = None
        try:
            self._move()
        except (OSError, ValueError) as e:
            self._when = 0
            here = self.mine and os.path.isdir(self.mine["own"])
            error = str(e) if isinstance(e, ValueError) else "The card was taken out before all of it was there. Put it back in, and it carries on" if not here else \
                "The card is full" if e.errno == 28 else "The card can't be written on (%s)" % (e.strerror or e)
            print("Maps to the card:", repr(e), flush=True)
        self.job = dict(self.job, running=False, doing=None, error=error)
        self.look(True)

    def _list(self, k):
        """What of a map moves: of the 3D map only the version that is in use"""
        src = self.inside[k]
        if k != "3d":
            return files(src)
        m = self.sea3d.current() if self.at[k] == src else None
        return {os.path.join(m["v"], n): size for n, size in files(os.path.join(src, m["v"])).items()} if m else {}

    def _move(self):
        want = settings.get("card")
        todo = {}
        for k in KINDS:
            if k not in want["kinds"]:
                # (photos that a computer has put on this very card already, as many or more: the tablet's own only go)
                there = k in ("sea", "aerial") and cards.on_card(self.mine["path"], k)
                todo[k] = {} if there and self.size(there) >= self.size(self.inside[k]) else self._list(k)
        need = sum(sum(q.values()) for q in todo.values())
        has = sum(size for k, q in todo.items() for n, size in q.items() if self._there(k, n, size))
        free = shutil.disk_usage(self.mine["own"]).free
        if need - has > free - LEAVE:
            raise ValueError("Not enough room on the card: the maps take %d MB, and there is %d MB to spare" % (need / 1e6 + 1, max(0, free - LEAVE) / 1e6))
        self.job.update(total=2 * need)             # (each is written, and then read back)
        for k, q in todo.items():
            self.job["doing"] = WORDS[k]
            dst = self.own(k)
            os.makedirs(dst, exist_ok=True)
            marks = {n: self._copy(os.path.join(self.inside[k], n), os.path.join(dst, n), size) for n, size in q.items()}
            for n, (size, sha) in marks.items():    # (a bad card, or one that is smaller than it says, is found out here and not on the water)
                if self._read(os.path.join(dst, n), size) != sha:
                    os.remove(os.path.join(dst, n))
                    raise ValueError("The card didn't keep what was written on it. Try another card: this one can't be trusted")
            for n in set(files(dst)) - set(marks) if marks and k in ("sea", "aerial") else ():
                os.remove(os.path.join(dst, n))     # (of another map of that kind, from before)
            with self.lock:
                want = dict(want, kinds=want["kinds"] + [k])
                _write(os.path.join(self.mine["own"], MARK), {"id": want["id"], "kinds": want["kinds"]})
                settings.put(card=want)
                self.look(True)
            shutil.rmtree(self.inside[k], ignore_errors=True)
        print("The big maps are on the memory card: %.0f MB" % (need / 1e6), flush=True)

    def _there(self, k, n, size):
        try:
            return os.path.getsize(os.path.join(self.own(k), n)) == size
        except OSError:
            return False

    def _copy(self, src, dst, size):
        h = hashlib.sha256()
        same = os.path.exists(dst) and os.path.getsize(dst) == size
        if same:                                    # (what each is made of is in the first bytes of a map's file)
            with open(src, "rb") as f, open(dst, "rb") as g:
                same = f.read(64) == g.read(64)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(src, "rb") as f, open(os.devnull if same else dst + ".part", "wb") as g:
            while True:
                if self._stop:
                    raise ValueError("Stopped")
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
                g.write(b)
                self.job["done"] += len(b)
            if not same:
                g.flush()
                os.fsync(g.fileno())
        if not same:
            os.replace(dst + ".part", dst)
        return size, h.hexdigest()

    def _read(self, path, size):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            try:                                    # (from the card, and not what Android still has in its memory of it)
                os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            except (AttributeError, OSError):
                pass
            while True:
                if self._stop:
                    raise ValueError("Stopped")
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
                self.job["done"] += len(b)
        return h.hexdigest()
