# boards.py - Tropo put on a LilyGO radio from the tablet: a T-Beam, a T-Deck or a T-Display P4 on the cable gets the newest firmware, or its first.
# The images are the releases of tropo-deck on GitHub (the P4's has one of its own), one file for each board, checked against the SHA-256 that the
# release gives, and kept, so that one is here when there is no internet. esp32.py writes them. What is on the page is web/tab-boards.js's.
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

from . import air, droid, esp32, paths, serialport, update

REPO = "cheeseoverdose/tropo-deck"
# Where a board's firmware is: the newest release has the T-Beams' and the T-Deck's; the T-Display P4's, built from a branch of its own, is always under one name
AT = {"main": os.environ.get("TROPOTAB_BOARDS", "https://api.github.com/repos/%s/releases/latest" % REPO),
      "p4": os.environ.get("TROPOTAB_BOARDS_P4", "https://api.github.com/repos/%s/releases/tags/p4" % REPO)}
# What each has on the tablet's end of its cable: the ESP32-S3 itself, or the CH343P in a T-Display P4
PORTS = {esp32.S3: lambda c: c.get("vid") == 0x303A, esp32.P4: lambda c: (c.get("vid"), c.get("pid")) == serialport.BARE}
# "inside": how many MB of flash and of PSRAM are inside the chip itself, which tells a Supreme from the others (None: it isn't known)
BOARDS = {"T-BEAM-SUPREME": {"name": "T-Beam Supreme", "file": "tropo-supreme.bin", "at": "main", "chip": esp32.S3, "inside": (8, 0)},
          "T-BEAM-1W": {"name": "T-Beam 1W", "file": "tropo-beam.bin", "at": "main", "chip": esp32.S3, "inside": None},
          "T-DECK": {"name": "T-Deck", "file": "tropo-deck.bin", "at": "main", "chip": esp32.S3, "inside": None},
          "T-DISPLAY-P4": {"name": "T-Display P4", "file": "tropo-p4.bin", "at": "p4", "chip": esp32.P4, "inside": None}}
SUPREME = (8, 0)
MOST, PIECE = 16 << 20, 1 << 19
BAUD = 3000000              # (an ESP32-S3's USB port has no speed: this only keeps the tablet from waiting for one that it reckons with)
# How each is put in update mode by hand: a T-Deck by its power switch, as its reset button is a small one and hard to find (Meshtastic's guide has it so, too)
HAND = {"T-DECK": "Unplug the cable and switch the T-Deck off. Hold the trackball pressed in, switch it on, plug the cable in and let go. Then install again.",
        "T-DISPLAY-P4": "On the side with the Ethernet socket, use the lower pair of buttons: hold BOOT, press Reset, let go of BOOT, then install again."}
BUTTON = "Hold BOOT, press RST, let go of BOOT, then install again."
FOLDER = os.path.join(paths.DATA, "boards")


def newest(at="main"):
    """{"sha", "name", "date", "subject", "files": {file: {"url", "bytes", "sha256"}}} of the newest release there"""
    with update._open(AT[at], "application/vnd.github+json", "the T-Display P4's firmware" if at == "p4" else "the T-Beam's firmware") as r:
        try:
            j = json.loads(r.read(2 << 20).decode("utf-8"))
            files = {a["name"]: {"url": a["browser_download_url"], "bytes": int(a["size"]), "sha256": str(a.get("digest") or "")[7:]}
                     for a in j["assets"] if a["name"] in [b["file"] for b in BOARDS.values() if b["at"] == at]}
            sums = {a["name"]: a for a in j["assets"]}.get("SHA256SUMS")
            got = {"sha": str(j.get("target_commitish") or ""), "name": str(j.get("name") or j["tag_name"])[:60], "date": j.get("published_at"),
                   "subject": str(j.get("body") or "").strip().split("\n", 1)[0][:200], "files": files}
        except (ValueError, KeyError, TypeError, AttributeError):
            raise update.UpdateError("GitHub's answer made no sense")
    if sums and any(len(f["sha256"]) != 64 for f in files.values()):
        with update._open(sums["browser_download_url"], "application/octet-stream") as r:
            for h, n in re.findall(r"^([0-9a-f]{64}) [ *](\S+)$", r.read(1 << 16).decode("utf-8", "replace"), re.M):
                if n in files:
                    files[n]["sha256"] = h
    got["files"] = {n: f for n, f in files.items() if re.fullmatch(r"[0-9a-f]{64}", f["sha256"]) and 0 < f["bytes"] <= MOST}
    if not got["files"]:
        raise update.UpdateError("The newest release has no firmware for this radio" if at == "p4" else "The newest release has no firmware for these radios")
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
        self.error, self.checked, self.looking = {}, None, False
        self.new = self._kept()         # {where: newest()}

    # --- The images ---

    @staticmethod
    def _kept():
        try:
            with open(os.path.join(FOLDER, "newest.json")) as f:
                j = json.load(f)
            return {"main": j} if "files" in j else j               # (before there was the P4's)
        except (OSError, ValueError, TypeError):
            return {}

    def look(self):
        """GitHub asked now"""
        with self.lock:
            if self.looking:
                return
            self.looking = True
        try:
            for at in AT:                       # (one that doesn't come leaves the other)
                try:
                    n, self.error[at] = dict(self.new, **{at: newest(at)}), None
                    os.makedirs(FOLDER, exist_ok=True)
                    with open(os.path.join(FOLDER, "newest.json.part"), "w") as f:
                        json.dump(n, f)
                    os.replace(os.path.join(FOLDER, "newest.json.part"), os.path.join(FOLDER, "newest.json"))
                    self.new = n
                except (update.UpdateError, OSError) as e:
                    self.error[at] = str(e)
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

    def of(self, board):
        """What the newest release has for a board: {"url", "bytes", "sha256"}, or None"""
        return ((self.new.get(BOARDS[board]["at"]) or {}).get("files") or {}).get(BOARDS[board]["file"])

    def image(self, board, job):
        """The newest there is for a board, fetched when it isn't here yet"""
        name, at = BOARDS[board]["file"], BOARDS[board]["at"]
        if droid.network()["online"]:
            job.step = "Checking for the newest version"
            self.look()
        f = self.of(board)
        if f is None:
            raise self.panel.JobError(self.error.get(at) or "No firmware is downloaded yet. Connect to the internet once")
        b = self.here(f)
        if b is None:
            job.step = "Downloading (%.1f MB)" % (f["bytes"] / 1e6)
            job.log("Fetching %s, %s" % (name, self.new[at]["name"]))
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
                raise self.panel.JobError("The download was damaged. Try again")
            keep = {x["sha256"][:16] + ".bin" for n in self.new.values() for x in n["files"].values()}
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
    def cables(chip):
        return [c for c in droid.usb_list() if PORTS[chip](c)]

    def view(self):
        says, job = self.panel.bridge_status(), self.panel.jobs.job
        gps = says.get("gps") or {}
        r = gps.get("radio") if gps.get("state") in ("connected", "copying", "up to date") else None
        other = bool(r) and not r.get("lily")           # (a DM-32UV's programming cable can have the P4's chip in it)
        r = r if r and r.get("lily") and r.get("board") in BOARDS else None
        apart = [{"vid": c.get("vid"), "pid": c.get("pid"), "product": "a DM-32UV programming cable"} for c in droid.usb_list() if other or not any(f(c) for f in PORTS.values())]
        out = []
        for k, b in BOARDS.items():
            c, f, n = [] if other else self.cables(b["chip"]), self.of(k), self.new.get(b["at"])
            out.append({"id": k, "name": b["name"], "cable": {"in": bool(c), "allowed": any(x["allowed"] for x in c)}, "bytes": f and f["bytes"],
                        "here": bool(f and os.path.exists(os.path.join(FOLDER, f["sha256"][:16] + ".bin"))),
                        "new": {x: n[x] for x in ("name", "date", "subject", "sha")} if n else None, "error": self.error.get(b["at"])})
        n = r and self.new.get(BOARDS[r["board"]]["at"])
        # ("air": it is there by Bluetooth, and firmware goes by the cable. "others": what is on the USB port and is no radio)
        return {"boards": out, "online": bool(droid.network()["online"]), "checked": self.checked, "looking": self.looking, "others": apart + droid.usb_others(),
                "radio": {"board": r["board"], "firmware": r.get("firmware"), "newest": is_it(r.get("firmware"), n["sha"]) if n else None, "air": air.is_air(says.get("cable"))} if r else None,
                "job": job.as_dict() if job is not None and job.kind == "board" else None}

    # --- Onto it ---

    def install(self, board, anyway=False):
        if board not in BOARDS:
            raise ValueError("Choose which radio it is")
        try:
            self.panel.jobs.start("board", "Installing Tropo on the " + BOARDS[board]["name"], lambda job: self._work(job, board, anyway))
        except self.panel.Busy as e:
            raise ValueError(str(e))

    def _work(self, job, board, anyway):
        b = BOARDS[board]
        if not self.cables(b["chip"]):
            raise self.panel.JobError("The %s isn't connected. Plug it in with a USB-C cable that carries data%s" % (
                b["name"], ", by the socket farther from the headphone socket" if b["chip"] == esp32.P4 else ""))
        try:
            image = self.image(board, job)
            what = esp32.about(image)
            if what["chip"] != b["chip"]:
                raise ValueError("That is firmware for another chip")
        except (update.UpdateError, ValueError) as e:
            raise self.panel.JobError(str(e))
        self._allowed(job, b)
        self.panel.cable.take_all("job")
        ser = None
        try:
            job.step = "Connecting to the radio"
            rom, ser = self._reach(job, b["chip"], HAND.get(board, BUTTON))
            try:
                self._fits(job, rom, b, what, anyway)
            except self.panel.JobError:
                if rom.knocked:
                    rom.restart()               # (as it was: nothing has been changed on it)
                raise
            self._put(job, rom, image, what)
            job.step, job.progress = "Restarting the radio", None
            by_itself = rom.restart()
        except esp32.FlashError as e:
            raise self.panel.JobError("%s. %s" % (e, "Nothing is broken. You can try again"))
        except OSError as e:
            raise self.panel.JobError("%s. Plug it back in and install again" % e)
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
        return {"version": what["version"], "runs": False, "answers": board != "T-BEAM-1W", "button": not by_itself, "p4": b["chip"] == esp32.P4}

    def _allowed(self, job, b):
        """Not before Android lets the app use the cable: its question is on the screen now (the page has it asked again when Install is pressed)"""
        end = time.monotonic() + 60
        while True:
            there = self.cables(b["chip"])
            if any(c["allowed"] for c in there):
                return
            if time.monotonic() > end:
                raise self.panel.JobError("The %s isn't connected any more. Plug it in and install again" % b["name"] if not there else
                                          "Android didn't get an answer. Install again, and tap OK when it asks whether Tropo Tab may use the cable")
            job.step = "Android asks whether Tropo Tab may use the cable. Tap OK"
            time.sleep(0.3)

    @staticmethod
    def _open(name, chip):
        import serial
        p4 = chip == esp32.P4
        s = serial.Serial(None, esp32.SLOW if p4 else BAUD, timeout=0.1, write_timeout=5)
        if p4:
            s.dtr = s.rts = False       # (its reset and its BOOT button: they are put on when they are meant)
            s.drives = True
        s.port = name
        s.open()
        return s

    def _reach(self, job, chip, hand=BUTTON):
        """The chip in its ROM's program: (it, the port). An ESP32-S3 may leave the cable and come back for that, as another device to Android"""
        end, knocks, why, allow, fast = time.monotonic() + 25, 0, None, False, True
        while time.monotonic() < end:
            for c in self.cables(chip):
                if not c["allowed"]:
                    if not allow:
                        job.step, allow, end = "Android asks whether Tropo Tab may use the cable. Tap OK", True, time.monotonic() + 60
                    continue
                job.step = "Connecting to the radio"
                try:
                    ser = self._open(c["name"], chip)
                except OSError as e:
                    why = e
                    continue
                try:
                    rom = (esp32.RomP4 if chip == esp32.P4 else esp32.Rom)(ser, job.log)
                    # (it is there already when BOOT was held as it started)
                    there = rom.hello(0.4) or rom.hello(0.4)
                    if not there and knocks < 3:
                        knocks += 1
                        rom.knock()
                        there = rom.knocked = any(rom.hello(0.5) for _ in range(4))
                    if there:
                        if fast:
                            rom.faster()
                        return rom, ser
                except OSError as e:                        # (it went: it starts again)
                    why = e
                except esp32.NoAnswer as e:                 # (the higher speed isn't for this cable: once more without it)
                    job.log(str(e))
                    fast = False
                ser.close()
            time.sleep(0.4)
        if why is not None and not knocks:
            raise self.panel.JobError("The cable can't be opened: %s" % why)
        raise self.panel.JobError("The radio didn't go into update mode by itself. " + hand, code="button")

    def _fits(self, job, rom, b, what, anyway):
        """Whether that firmware is for the chip that is there: JobError if not"""
        c = rom.chip()
        if b["chip"] == esp32.P4:
            rev, oldest, newest = ("%d.%d" % divmod(r, 100) for r in (c["rev"], *what["revs"]))
            job.log("An ESP32-P4, revision %s, %s" % (rev, c["mac"]))
            if not what["revs"][0] <= c["rev"] <= what["revs"][1]:          # (a program for the one side of revision 3 doesn't start on the other)
                raise self.panel.JobError("This P4 has a chip of revision %s, and the firmware is for %s to %s. Nothing was changed on it" % (rev, oldest, newest))
        else:
            job.log("An ESP32-S3, %s, with %s MB of flash and %s MB of PSRAM in it" % (c["mac"], c["flash"], c["psram"]))
            supreme = (c["flash"], c["psram"]) == SUPREME
            if not anyway and (b["inside"] == SUPREME) != supreme:
                raise self.panel.JobError("This looks like a T-Beam Supreme, not a %s" % b["name"] if supreme else "This doesn't look like a T-Beam Supreme. It has a different chip", code="other")

    def _put(self, job, rom, image, what):
        rom.attach(what["flash"])
        parts, layout = esp32.parts_of(image), image[0x8000:0x9000].ljust(0x1000, b"\xff")
        last = max(at + len(b) for at, b in parts)
        if last > what["flash"] << 20:
            raise self.panel.JobError("The image is larger than the flash")
        if not rom.same(0x8000, layout):
            # Another firmware's flash, or an empty one: what it kept isn't Tropo's
            old = [(n, at, size) for n, program, at, size in table(image) if not program and not any(at <= p < at + size for p, _ in parts)]     # (nor what is written over)
            whole, done = sum(size for _, _, size in old), 0
            job.log("It had other firmware on it, or none: its storage is emptied")
            job.step = "Erasing what was on it"
            for n, at, size in old:
                for k in range(0, size, 1 << 19):
                    piece = min(1 << 19, size - k)
                    rom.erase(at + k, piece)
                    done += piece
                    job.progress = done / whole
        else:
            job.log("It had Tropo on it: its settings, tracks and messages stay")
        # From the end on, what starts it last: a cable that is pulled out in between leaves a chip that says so, not one that runs half of it. In pieces, as each is
        # erased whole before it is written: so there is something to see of a long one, and what is the same already is left
        job.step, job.progress = "Writing " + what["version"], 0
        whole, done = sum(len(b) for _, b in parts), 0
        for at, b in sorted(((at + k, b[k:k + PIECE]) for at, b in parts for k in range(0, len(b), PIECE)), key=lambda p: -p[0]):
            if not rom.same(at, b):
                rom.write(at, b, lambda n, had=done: setattr(job, "progress", (had + n) / whole))
                if not rom.same(at, b):
                    raise esp32.FlashError("The firmware didn't copy correctly")
            done += len(b)
            job.progress = done / whole
        job.log("Written, and read back: %d KB" % (whole // 1024))
