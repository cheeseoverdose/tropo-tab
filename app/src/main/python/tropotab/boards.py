# boards.py - Tropo put on a LilyGO radio from the tablet: a T-Beam or a T-Deck on the cable gets the newest firmware, or its first. The images are
# the releases of tropo-deck on GitHub, one file for each board, checked against the SHA-256 that the release gives, and kept, so that one is here
# when there is no internet. esp32.py writes them. What is on the page is web/tab-boards.js's.
#
# The radio's settings, tracks and messages are in other parts of its flash than the firmware, and stay. When what is on it isn't Tropo (its table
# of those parts is another one), they are emptied: what another firmware left there would be taken for them.

import hashlib
import json
import os
import re
import struct
import threading
import time

from . import droid, esp32, paths, update

REPO = "cheeseoverdose/tropo-deck"
LATEST = os.environ.get("TROPOTAB_BOARDS", "https://api.github.com/repos/%s/releases/latest" % REPO)
ESPRESSIF = 0x303A
# name, file, and how many MB of flash and of PSRAM are inside the chip itself: what tells a Supreme from the others (None: it isn't known)
BOARDS = {"T-BEAM-SUPREME": ("T-Beam Supreme", "tropo-supreme.bin", (8, 0)), "T-BEAM-1W": ("T-Beam 1W", "tropo-beam.bin", None), "T-DECK": ("T-Deck", "tropo-deck.bin", None)}
MOST = 16 << 20
BAUD = 3000000              # (its USB port has no speed: this only keeps the tablet from waiting for one that it reckons with)
BUTTON = "Hold its BOOT button down (on a T-Deck: the trackball), press RST, let go of BOOT, and press Install again."
FOLDER = os.path.join(paths.DATA, "boards")


def newest():
    """{"sha", "name", "date", "subject", "files": {file: {"url", "bytes", "sha256"}}} of the newest release"""
    with update._open(LATEST, "application/vnd.github+json", "the T-Beam's firmware") as r:
        try:
            j = json.loads(r.read(2 << 20).decode("utf-8"))
            files = {a["name"]: {"url": a["browser_download_url"], "bytes": int(a["size"]), "sha256": str(a.get("digest") or "")[7:]}
                     for a in j["assets"] if a["name"] in [b[1] for b in BOARDS.values()]}
            sums = {a["name"]: a for a in j["assets"]}.get("SHA256SUMS")
            got = {"sha": str(j.get("target_commitish") or ""), "name": str(j.get("name") or j["tag_name"])[:60], "date": j.get("published_at"),
                   "subject": str(j.get("body") or "").strip().split("\n", 1)[0][:200], "files": files}
        except (ValueError, KeyError, TypeError, AttributeError):
            raise update.UpdateError("GitHub's answer wasn't a release of the T-Beam's firmware")
    if sums and any(len(f["sha256"]) != 64 for f in files.values()):
        with update._open(sums["browser_download_url"], "application/octet-stream") as r:
            for h, n in re.findall(r"^([0-9a-f]{64}) [ *](\S+)$", r.read(1 << 16).decode("utf-8", "replace"), re.M):
                if n in files:
                    files[n]["sha256"] = h
    got["files"] = {n: f for n, f in files.items() if re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and 0 < f["bytes"] <= MOST}
    if not got["files"]:
        raise update.UpdateError("The release has no firmware for these radios in it")
    return got


def is_it(firmware, sha):
    """Whether what a radio says it runs is that release's: it goes by the commit it was built from"""
    m = re.search(r"([0-9a-f]{7,40})(-dirty)?$", str(firmware or ""))
    return bool(m and sha and sha.startswith(m[1]) and not m[2])


def table(image):
    """The parts of the flash that an image lays out: [(name, whether it is a program's, where, how much)]"""
    out = []
    for at in range(0x8000, 0x8C00, 32):
        magic, kind, _, where, n = struct.unpack_from("<HBBII", image, at)
        if magic != 0x50AA:
            break
        out.append((image[at + 12:at + 28].split(b"\0")[0].decode("ascii", "replace"), kind == 0, where, n))
    return out


class Boards:
    def __init__(self, panel):
        self.panel = panel              # radio_panel: its jobs, and the cable between them and the bridge
        self.lock = threading.Lock()
        self.error, self.checked, self.looking = None, None, False
        self.new = self._kept()

    # --- The images ---

    @staticmethod
    def _kept():
        try:
            with open(os.path.join(FOLDER, "newest.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def look(self):
        """GitHub asked now"""
        with self.lock:
            if self.looking:
                return
            self.looking = True
        try:
            n = newest()
            os.makedirs(FOLDER, exist_ok=True)
            with open(os.path.join(FOLDER, "newest.json.part"), "w") as f:
                json.dump(n, f)
            os.replace(os.path.join(FOLDER, "newest.json.part"), os.path.join(FOLDER, "newest.json"))
            self.new, self.error = n, None
        except (update.UpdateError, OSError) as e:
            self.error = str(e)
        finally:
            self.checked, self.looking = time.time(), False

    def due(self):
        return self.checked is None or time.time() - self.checked > update.EVERY_S

    @staticmethod
    def here(f):
        """An image that is on the tablet, or None"""
        try:
            with open(os.path.join(FOLDER, f["sha256"][:16] + ".bin"), "rb") as g:
                b = g.read()
        except OSError:
            return None
        return b if hashlib.sha256(b).hexdigest() == f["sha256"] else None

    def image(self, board, job):
        """The newest there is for a board, fetched when it isn't here yet"""
        name = BOARDS[board][1]
        if droid.network()["online"]:
            job.step = "Looking for the newest firmware"
            self.look()
        f = ((self.new or {}).get("files") or {}).get(name)
        if f is None:
            raise self.panel.JobError(self.error or "There is no firmware here yet: connect the tablet to the internet once")
        b = self.here(f)
        if b is None:
            job.step = "Fetching it (%.1f MB)" % (f["bytes"] / 1e6)
            job.log("Fetching %s, %s" % (name, self.new["name"]))
            got = bytearray()
            with update._open(f["url"], "application/octet-stream") as r:
                while True:
                    k = r.read(1 << 16)
                    if not k:
                        break
                    got += k
                    if len(got) > MOST:
                        break
                    job.progress = min(1, len(got) / f["bytes"])
            b, job.progress = bytes(got), None
            if hashlib.sha256(b).hexdigest() != f["sha256"]:
                raise self.panel.JobError("The download came damaged: try again")
            keep = {x["sha256"][:16] + ".bin" for x in self.new["files"].values()}
            for old in os.listdir(FOLDER):
                if old.endswith((".bin", ".part")) and old not in keep:
                    os.remove(os.path.join(FOLDER, old))
            path = os.path.join(FOLDER, f["sha256"][:16] + ".bin")
            with open(path + ".part", "wb") as g:
                g.write(b)
            os.replace(path + ".part", path)
        return b

    # --- What is on the cable ---

    @staticmethod
    def cables():
        return [c for c in droid.usb_list() if c.get("vid") == ESPRESSIF]

    def view(self):
        gps, c = self.panel.bridge_status().get("gps") or {}, self.cables()
        r = gps.get("radio") if gps.get("state") in ("connected", "copying", "up to date") else None
        r = r if r and r.get("lily") and r.get("board") in BOARDS else None
        n, job = self.new, self.panel.jobs.job
        return {"boards": [{"id": k, "name": b[0], "bytes": ((n or {}).get("files") or {}).get(b[1], {}).get("bytes"),
                            "here": bool(n and b[1] in n["files"] and os.path.exists(os.path.join(FOLDER, n["files"][b[1]]["sha256"][:16] + ".bin")))} for k, b in BOARDS.items()],
                "cable": {"in": bool(c), "allowed": any(x["allowed"] for x in c)}, "online": bool(droid.network()["online"]),
                "radio": {"board": r["board"], "firmware": r.get("firmware"), "newest": is_it(r.get("firmware"), n["sha"])} if r and n else {"board": r["board"], "firmware": r.get("firmware"), "newest": None} if r else None,
                "new": {k: n[k] for k in ("name", "date", "subject", "sha")} if n else None, "error": self.error, "checked": self.checked, "looking": self.looking,
                "job": job.as_dict() if job is not None and job.kind == "board" else None}

    # --- Onto it ---

    def install(self, board, anyway=False):
        if board not in BOARDS:
            raise ValueError("Which radio is it?")
        try:
            self.panel.jobs.start("board", "Putting Tropo on the " + BOARDS[board][0], lambda job: self._work(job, board, anyway))
        except self.panel.Busy as e:
            raise ValueError(str(e))

    def _work(self, job, board, anyway):
        name = BOARDS[board][0]
        if not self.cables():
            raise self.panel.JobError("The %s isn't on the cable: plug it into the tablet with a USB-C cable that carries data" % name)
        try:
            image = self.image(board, job)
            what = esp32.about(image)
        except (update.UpdateError, ValueError) as e:
            raise self.panel.JobError(str(e))
        self.panel.cable.take_all("job")
        ser = None
        try:
            job.step = "Reaching the chip"
            rom, ser = self._reach(job)
            self._put(job, rom, board, image, what, anyway)
            job.step, job.progress = "Starting it", None
            by_itself = rom.restart()
        except esp32.FlashError as e:
            raise self.panel.JobError("%s. %s" % (e, "Nothing is broken: this can be done again"))
        except OSError as e:
            raise self.panel.JobError("%s. Plug it in again, and press Install once more" % e)
        finally:
            if ser is not None:
                ser.close()
            self.panel.cable.give_back()
        end = time.monotonic() + 30
        while time.monotonic() < end:                       # (the bridge asks who is there, once it runs again)
            r = (self.panel.bridge_status().get("gps") or {})
            if r.get("state") in ("connected", "copying", "up to date") and (r.get("radio") or {}).get("firmware") == what["version"]:
                return {"version": what["version"], "runs": True}
            time.sleep(0.5)
        return {"version": what["version"], "runs": False, "answers": board == "T-BEAM-SUPREME", "button": not by_itself}

    def _open(self, name):
        import serial
        s = serial.Serial(None, BAUD, timeout=0.1, write_timeout=5)
        s.port = name
        s.open()
        return s

    def _reach(self, job):
        """The chip in its ROM's program: (it, the port). It may leave the cable and come back for that, as another device to Android"""
        end, knocks, why, allow = time.monotonic() + 25, 0, None, False
        while time.monotonic() < end:
            for c in self.cables():
                if not c["allowed"]:
                    if not allow:
                        job.step, allow, end = "Android asks whether Tropo Tab may use the cable: tap OK", True, time.monotonic() + 60
                    continue
                try:
                    ser = self._open(c["name"])
                except OSError as e:
                    why = e
                    continue
                try:
                    rom = esp32.Rom(ser, job.log)
                    # (it is there already when BOOT was held as it started)
                    if rom.hello(0.4) or rom.hello(0.4):
                        return rom, ser
                    if knocks < 3:
                        knocks += 1
                        rom.knock()
                        for _ in range(4):
                            if rom.hello(0.5):
                                return rom, ser
                except OSError as e:                        # (it went: it starts again)
                    why = e
                ser.close()
            time.sleep(0.4)
        if why is not None and not knocks:
            raise self.panel.JobError("The cable can't be opened: %s" % why)
        raise self.panel.JobError("The chip didn't go into its loader by itself. " + BUTTON, code="button")

    def _put(self, job, rom, board, image, what, anyway):
        c, (name, _, inside) = rom.chip(), BOARDS[board]
        job.log("An ESP32-S3, %s, with %s MB of flash and %s MB of PSRAM in it" % (c["mac"], c["flash"], c["psram"]))
        supreme = (c["flash"], c["psram"]) == BOARDS["T-BEAM-SUPREME"][2]
        if not anyway and (inside == BOARDS["T-BEAM-SUPREME"][2]) != supreme:
            raise self.panel.JobError("This looks like a T-Beam Supreme, not a %s" % name if supreme else "This doesn't look like a T-Beam Supreme: its chip is another kind", code="other")
        rom.attach(what["flash"])
        parts, layout = esp32.parts_of(image), image[0x8000:0x9000].ljust(0x1000, b"\xff")
        last = max(at + len(b) for at, b in parts)
        if last > what["flash"] << 20:
            raise self.panel.JobError("The image is larger than the flash")
        if not rom.same(0x8000, layout):
            # Another firmware's flash, or an empty one: what it kept isn't Tropo's
            old = [(n, at, size) for n, program, at, size in table(image) if not program]
            whole, done = sum(size for _, _, size in old), 0
            job.log("It had other firmware on it, or none: its storage is emptied")
            job.step = "Emptying what was on it"
            for n, at, size in old:
                for k in range(0, size, 1 << 19):
                    piece = min(1 << 19, size - k)
                    rom.erase(at + k, piece)
                    done += piece
                    job.progress = done / whole
        else:
            job.log("It had Tropo on it: its settings, tracks and messages stay")
        # The program first, what starts it last: a cable that is pulled out in between leaves a chip that says so, not one that runs half of it
        job.step, job.progress = "Writing " + what["version"], 0
        whole, done = sum(len(b) for _, b in parts), 0
        for at, b in sorted(parts, key=lambda p: -p[0]):
            if not rom.same(at, b):
                rom.write(at, b, lambda n, had=done: setattr(job, "progress", (had + n) / whole))
                if not rom.same(at, b):
                    raise esp32.FlashError("What is in the flash isn't what was sent")
            done += len(b)
            job.progress = done / whole
        job.log("Written, and read back: %d KB" % (whole // 1024))
