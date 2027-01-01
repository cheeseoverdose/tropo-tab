# boards.py - Tropo put on a LilyGO radio from the tablet: a T-Beam, a T-Deck, a T-Display P4 or a T3-S3 on the cable gets the newest firmware, or its first; and a T-Beam
# Supreme or a T-Deck that has Tropo already, and is connected by Bluetooth, gets it that way (renew.py, in the bridge, sends it).
# The images are the releases of tropo-deck on GitHub (the P4's has one of its own), one file for each board, checked against the SHA-256 that the
# release gives. All of them are fetched as soon as there are newer ones and the tablet is on a Wi-Fi that costs nothing (settings: fw_keep), or when that is asked for,
# and kept: where there is no internet, what is here goes onto the radio. esp32.py writes them. What is on the page is web/tab-boards.js's.
#
# The radio's settings, tracks and messages are in other parts of its flash than the firmware, and stay, also when a newer Tropo lays out the rest of it in another way.
# When what is on it isn't Tropo (its table of those parts is none of Tropo's), they are emptied: what another firmware left there would be taken for them.

import errno
import hashlib
import http.client
import json
import os
import re
import struct
import threading
import time
import zlib

from . import air, droid, esp32, paths, serialport, settings, update

REPO = "cheeseoverdose/tropo-deck"
# Where a board's firmware is: the newest release has the T-Beams', the T-Deck's and the T3-S3's; the T-Display P4's, built from a branch of its own, is always under one name
AT = {"main": os.environ.get("TROPOTAB_BOARDS", "https://api.github.com/repos/%s/releases/latest" % REPO),
      "p4": os.environ.get("TROPOTAB_BOARDS_P4", "https://api.github.com/repos/%s/releases/tags/p4" % REPO)}
# What each has on the tablet's end of its cable: the ESP32-S3 itself, or the CH343P in a T-Display P4
PORTS = {esp32.S3: lambda c: c.get("vid") == 0x303A, esp32.P4: lambda c: (c.get("vid"), c.get("pid")) == serialport.BARE}
# "inside": how many MB of flash and of PSRAM are inside the chip itself, which tells a Supreme and a T3-S3 from the others (None: it isn't known)
BOARDS = {"T-BEAM-SUPREME": {"name": "T-Beam Supreme", "file": "tropo-supreme.bin", "at": "main", "chip": esp32.S3, "inside": (8, 0)},
          "T-BEAM-1W": {"name": "T-Beam 1W", "file": "tropo-beam.bin", "at": "main", "chip": esp32.S3, "inside": None},
          "T-DECK": {"name": "T-Deck", "file": "tropo-deck.bin", "at": "main", "chip": esp32.S3, "inside": None},
          "T-DISPLAY-P4": {"name": "T-Display P4", "file": "tropo-p4.bin", "at": "p4", "chip": esp32.P4, "inside": None},
          "T3-S3": {"name": "T3-S3 relay", "file": "tropo-relay.bin", "at": "main", "chip": esp32.S3, "inside": (4, 2)}}
MOST, PIECE = 16 << 20, 1 << 19
EVERY_S = 3000              # how often GitHub is asked for newer ones, by the hourly timer (panel.py)
AWAY_S = 120                # a radio that is updated by Bluetooth may be out of reach for so long, and takes less to start again
BAUD = 3000000              # (an ESP32-S3's USB port has no speed: this only keeps the tablet from waiting for one that it reckons with)
# How each is put in update mode by hand: a T-Deck by its power switch, as its reset button is a small one and hard to find (Meshtastic's guide has it so, too)
HAND = {"T-DECK": "Unplug the cable and switch the T-Deck off. Hold the trackball pressed in, switch it on, plug the cable in and let go. Then install again.",
        "T-DISPLAY-P4": "On the side with the Ethernet socket, use the lower pair of buttons: hold BOOT, press Reset, let go of BOOT, then install again."}
BUTTON = "Hold BOOT, press RST, let go of BOOT, then install again."
FOLDER = os.path.join(paths.DATA, "boards")


class Damaged(update.UpdateError):
    pass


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


def table(image, begins=0x8000):
    """The parts of the flash that an image lays out: [(name, whether it is a program's, where, how much)]"""
    out = []
    for at in range(begins, begins + 0xC00, 32):
        magic, kind, _, where, n = struct.unpack_from("<HBBII", image, at)
        if magic != 0x50AA:
            break
        out.append((image[at + 12:at + 28].split(b"\0")[0].decode("ascii", "replace"), kind == 0, where, n))
    return out


def layout(*rows):
    """That table as ESP-IDF writes it, the whole sector: (name, type, subtype, where, how much) each"""
    b = b"".join(struct.pack("<HBBII16sI", 0x50AA, t, s, at, n, name.encode(), 0) for name, t, s, at, n in rows)
    return (b + b"\xeb\xeb" + b"\xff" * 14 + hashlib.md5(b).digest()).ljust(0x1000, b"\xff")


def _tropo(nav, store, end):
    """Tropo's own tables for a board whose tracks begin at nav: one program before them, and room for two, which an update by Bluetooth takes turns with"""
    first, half = (("nvs", 1, 2, 0x9000, 0x6000), ("phy_init", 1, 1, 0xF000, 0x1000)), (nav - 0x10000) // 2
    kept = (("nav", 1, 0x40, nav, 0x200000), ("store", 1, 0x81, store, end - store))
    return [layout(*first, ("factory", 0, 0, 0x10000, 2 * half), *kept),
            layout(*first, ("ota_0", 0, 0x10, 0x10000, half - 0x2000), ("otadata", 1, 0, 0x10000 + half - 0x2000, 0x2000), ("ota_1", 0, 0x11, 0x10000 + half, half), *kept)]


LAYOUTS = _tropo(0x310000, 0x510000, 0x800000) + _tropo(0x410000, 0x610000, 0x1000000)        # the T-Beams', the T-Deck's


class Boards:
    def __init__(self, panel, tp=None):
        self.panel, self.tp = panel, tp         # radio_panel: its jobs, and the cable between them and the bridge; tropo_pi: what the bridge is asked
        self.lock = threading.Lock()
        self.error, self.checked, self.looking = {}, None, False
        self.new = self._kept()         # {where: newest()}, as GitHub said last
        self.have = self._here()        # {board: its image that is on the tablet, and of which release}
        self.getting = threading.Lock()
        self.get = {"running": False, "what": None, "done": 0, "size": 0, "error": None}       # what is fetched now, or why the last of it didn't come
        self.quit = False

    # --- The images ---

    @staticmethod
    def _kept():
        try:
            with open(os.path.join(FOLDER, "newest.json")) as f:
                j = json.load(f)
            return {"main": j} if "files" in j else j               # (before there was the P4's)
        except (OSError, ValueError, TypeError):
            return {}

    def _here(self):
        try:
            with open(os.path.join(FOLDER, "here.json")) as f:
                have = json.load(f)
        except (OSError, ValueError):       # (none yet, or from before they were written down)
            have = {k: self._named(k) for k in BOARDS if self.of(k)}
        return {k: h for k, h in have.items() if k in BOARDS and isinstance(h, dict) and re.fullmatch(r"[0-9a-f]{64}", str(h.get("sha256"))) and os.path.exists(self._path(h["sha256"]))}

    @staticmethod
    def _path(sha256):
        return os.path.join(FOLDER, sha256[:16] + ".bin")

    def _named(self, board):
        """The newest for a board, with the release that it is from"""
        n = self.new[BOARDS[board]["at"]]
        return dict({k: n.get(k) for k in ("sha", "name", "date", "subject")}, **self.of(board))

    @staticmethod
    def _write(name, what):
        os.makedirs(FOLDER, exist_ok=True)
        with open(os.path.join(FOLDER, name + ".part"), "w") as f:
            json.dump(what, f)
        os.replace(os.path.join(FOLDER, name + ".part"), os.path.join(FOLDER, name))

    def look(self):
        """GitHub asked now; or its answer waited for, where it has just been asked (the page opened, and Install pressed at once)"""
        with self.lock:
            mine, self.looking = not self.looking, True
        if not mine:
            while self.looking:
                time.sleep(0.05)
            return
        try:
            for at in AT:                       # (one that doesn't come leaves the other)
                try:
                    n, self.error[at] = dict(self.new, **{at: newest(at)}), None
                    self._write("newest.json", n)
                    self.new = n
                except (update.UpdateError, OSError) as e:
                    self.error[at] = str(e)
        finally:
            self.checked, self.looking = time.time(), False

    def due(self):
        return self.checked is None or time.time() - self.checked > EVERY_S

    def here(self, board):
        """The image that is on the tablet for a board, or None"""
        h = self.have.get(board)
        try:
            with open(self._path(h["sha256"]), "rb") as g:
                b = g.read()
        except (OSError, TypeError):
            return None
        return b if hashlib.sha256(b).hexdigest() == h["sha256"] else None

    def missing(self):
        """The boards whose newest firmware isn't on the tablet"""
        return [k for k in BOARDS if self.of(k) and (self.have.get(k) or {}).get("sha256") != self.of(k)["sha256"]]

    def of(self, board):
        """What the newest release has for a board: {"url", "bytes", "sha256"}, or None"""
        return ((self.new.get(BOARDS[board]["at"]) or {}).get("files") or {}).get(BOARDS[board]["file"])

    def _bring(self, board, tell):
        """The newest for a board onto the tablet (with self.getting): tell(how much of it has come)"""
        h, n, sums = self._named(board), 0, hashlib.sha256()
        os.makedirs(FOLDER, exist_ok=True)
        part = self._path(h["sha256"]) + ".part"
        try:
            with update._open(h["url"], "application/octet-stream", "the %s's firmware" % BOARDS[board]["name"]) as r, open(part, "wb") as g:
                while n <= h["bytes"] and not self.quit:
                    k = r.read(1 << 16)
                    if not k:
                        break
                    g.write(k)
                    sums.update(k)
                    n += len(k)
                    tell(n)
            if self.quit:
                return
            if sums.hexdigest() != h["sha256"]:
                raise Damaged("The download was damaged. Try again")
            os.replace(part, self._path(h["sha256"]))
        except (http.client.HTTPException, OSError) as e:
            raise update.UpdateError("The tablet is full" if getattr(e, "errno", None) == errno.ENOSPC else "The download broke off. Try again")
        finally:
            if os.path.exists(part):
                os.remove(part)
        have = dict(self.have, **{board: h})
        self._write("here.json", have)
        self.have = have
        keep = {self._path(x["sha256"]) for x in have.values()}     # (an older one goes once its board's newer one is here)
        for old in (os.path.join(FOLDER, f) for f in os.listdir(FOLDER) if f.endswith((".bin", ".part"))):
            if old not in keep:
                os.remove(old)

    def fetch(self, look=True):
        """All of them, the newest of each, onto the tablet"""
        with self.lock:
            if self.get["running"]:
                return
            self.get, self.quit = {"running": True, "what": None, "done": 0, "size": 0, "error": None}, False
        try:
            if look:
                self.look()
            with self.getting:
                want = self.missing()
                before, self.get["size"] = 0, sum(self.of(k)["bytes"] for k in want)
                for k in want:
                    self.get["what"] = BOARDS[k]["name"]
                    try:
                        self._bring(k, lambda n: self.get.update(done=before + n))
                    except (update.UpdateError, OSError) as e:
                        self.get["error"] = str(e)              # (the others may come all the same)
                    if self.quit:
                        break
                    before += self.of(k)["bytes"]
                    self.get["done"] = before
        finally:
            self.get.update(running=False, what=None)

    def stop(self):
        self.quit = True

    def timer(self, free):
        """Once an hour, with internet (panel.py). Only once one of these radios has been about: whoever has none needs none of it"""
        if self.new and self.due():
            self.look()
        self._keep(free)

    def _keep(self, free):
        if free and settings.get("fw_keep") and self.missing():
            self.fetch(look=False)

    def look_and_keep(self):
        """The page was opened"""
        self.look()
        self._keep(droid.network()["free"])

    def image(self, board, job):
        """The newest there is for a board, fetched when it isn't here yet; else the one that is here"""
        if droid.network()["online"]:
            job.step = "Checking for the newest version"
            self.look()
            try:
                if board in self.missing():
                    f = self.of(board)
                    job.step = "Downloading (%.1f MB)" % (f["bytes"] / 1e6)
                    while not self.getting.acquire(timeout=0.2):    # (all of them are being fetched just now: this one with them)
                        g = self.get
                        job.progress = min(1, g["done"] / g["size"]) if g["size"] else None
                    try:
                        if board in self.missing():
                            job.log("Fetching %s, %s" % (BOARDS[board]["file"], self.new[BOARDS[board]["at"]]["name"]))
                            self.quit = False
                            self._bring(board, lambda n: setattr(job, "progress", min(1, n / f["bytes"])))
                    finally:
                        self.getting.release()
                        job.progress = None
            except (update.UpdateError, OSError) as e:
                if board not in self.have or isinstance(e, Damaged):
                    raise self.panel.JobError(str(e))
                job.log("%s. So it is the one that is on the tablet" % e)
        b = self.here(board)
        if b is None:
            at, name = BOARDS[board]["at"], BOARDS[board]["name"]
            raise self.panel.JobError(self.error.get(at) or ("The newest release has no firmware for the %s yet" % name if self.new.get(at) and not self.of(board) else
                                                             "No firmware is downloaded yet. Connect to the internet once"))
        job.log("From the tablet: %s" % self.have[board]["name"])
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
            c, f, n, h = [] if other else self.cables(b["chip"]), self.of(k), self.new.get(b["at"]), self.have.get(k)
            # ("here": its newest is on the tablet. "have": what is, the newest or not)
            out.append({"id": k, "name": b["name"], "cable": {"in": bool(c), "allowed": any(x["allowed"] for x in c)}, "bytes": f and f["bytes"],
                        "here": bool(f and h and h["sha256"] == f["sha256"]), "have": {x: h.get(x) for x in ("name", "date", "sha", "bytes")} if h else None,
                        "new": {x: n[x] for x in ("name", "date", "subject", "sha")} if n else None, "error": self.error.get(b["at"])})
        n = r and self.new.get(BOARDS[r["board"]]["at"])
        # ("air": it is there by Bluetooth, and firmware goes by the cable. "others": what is on the USB port and is no radio)
        net = droid.network()
        return {"boards": out, "online": bool(net["online"]), "free": bool(net["free"]), "checked": self.checked, "looking": self.looking, "others": apart + droid.usb_others(),
                "get": dict(self.get), "keep": settings.get("fw_keep"),
                # ("takes": it can be updated by Bluetooth)
                "radio": {"board": r["board"], "firmware": r.get("firmware"), "newest": is_it(r.get("firmware"), n["sha"]) if n else None, "air": air.is_air(says.get("cable")),
                          "takes": bool((says.get("prog") or {}).get("takes"))} if r else None,
                "job": job.as_dict() if job is not None and job.kind == "board" else None}

    # --- Onto it ---

    def install(self, board, anyway=False):
        if board not in BOARDS:
            raise ValueError("Choose which radio it is")
        name, by_air = BOARDS[board]["name"], not self.cables(BOARDS[board]["chip"]) and (self._near() or {}).get("board") == board
        try:
            self.panel.jobs.start("board", "Updating the %s by Bluetooth" % name if by_air else "Installing Tropo on the " + name, lambda job: self._by_air(job, board) if by_air else self._work(job, board, anyway))
        except self.panel.Busy as e:
            raise ValueError(str(e))

    def _near(self):
        """The LilyGO radio that is connected by Bluetooth, as the bridge has it, or None"""
        says = self.panel.bridge_status()
        gps = says.get("gps") or {}
        r = gps.get("radio") if gps.get("state") in ("connected", "copying", "up to date") and air.is_air(says.get("cable")) else None
        return r if r and r.get("lily") else None

    def _by_air(self, job, board):
        name = BOARDS[board]["name"]
        if not (self.panel.bridge_status().get("prog") or {}).get("takes"):
            raise self.panel.JobError("This %s needs one more install by its cable first. After that it updates by Bluetooth" % name, code="cable")
        try:
            image = self.image(board, job)
            what, program = esp32.about(image), esp32.program_of(image)
            if what["chip"] != BOARDS[board]["chip"]:
                raise ValueError("That is firmware for another chip")
        except (update.UpdateError, ValueError) as e:
            raise self.panel.JobError(str(e))
        older, path = {"older": True} if board in self.missing() else {}, os.path.join(paths.RUN, "program.bin")
        with open(path, "wb") as f:
            f.write(program)
        self._ask(job={"job": job.id, "board": board, "version": what["version"], "layout": zlib.crc32(image[0x8000:0x9000].ljust(0x1000, b"\xff")), "file": path})
        job.step, done, again, since = "Sending it by Bluetooth", -1, False, time.monotonic()
        job.log("%s, %d KB by Bluetooth" % (what["version"], len(program) // 1024))
        try:
            while True:
                h = self.panel.bridge_status().get("prog") or {}
                if h.get("job") == job.id:
                    if h["state"] == "done":
                        return dict(older, version=what["version"], runs=True)
                    if h["state"] == "error":
                        raise self.panel.JobError(h["error"])
                    if h["state"] == "restarting" and not again:
                        job.step, job.progress, again, since = "Restarting the radio", None, True, time.monotonic()
                    elif h["state"] == "sending" and h["done"] > done:
                        done, job.progress, since = h["done"], h["done"] / h["size"], time.monotonic()
                away = time.monotonic() - since
                if not again and done >= 0:
                    job.step = "Sending it by Bluetooth" if away < 8 else "Bluetooth is interrupted. Keep the %s near the tablet" % name
                if away > AWAY_S:
                    raise self.panel.JobError("The %s didn't come back after it restarted. Switch it off and on: then it has the firmware it had before" % name if again else
                                              "The tablet lost the %s. Nothing was changed on it. Bring it near and install again: it goes on from there" % name)
                time.sleep(0.3)
        finally:
            self._ask(job=None)
            try:
                os.remove(path)
            except OSError:
                pass

    def _ask(self, job):
        with self.tp.pkt_lock:
            self.tp.pkt().add_cmd("board_prog", job)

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
        older = {"older": True} if board in self.missing() else {}          # (a newer one is known of, and couldn't be had)
        end = time.monotonic() + 30
        while time.monotonic() < end:                       # (the bridge asks who is there, once it runs again)
            r = (self.panel.bridge_status().get("gps") or {})
            if r.get("state") in ("connected", "copying", "up to date") and (r.get("radio") or {}).get("firmware") == what["version"]:
                return dict(older, version=what["version"], runs=True)
            time.sleep(0.5)
        return dict(older, version=what["version"], runs=False, answers=board != "T-BEAM-1W", button=not by_itself, p4=b["chip"] == esp32.P4)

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
            looks = next((x["name"] for x in BOARDS.values() if x["inside"] == (c["flash"], c["psram"])), None)
            if not anyway and looks != (b["name"] if b["inside"] else None):
                raise self.panel.JobError("This looks like a %s, not a %s" % (looks, b["name"]) if looks else "This doesn't look like a %s. It has a different chip" % b["name"], code="other")
            if 0 < c["flash"] < what["flash"]:
                raise self.panel.JobError("That firmware is for %d MB of flash, and this radio has %d MB. Nothing was changed on it" % (what["flash"], c["flash"]))

    def _put(self, job, rom, image, what):
        rom.attach(what["flash"])
        parts, sector, mine = esp32.parts_of(image), image[0x8000:0x9000].ljust(0x1000, b"\xff"), table(image)
        last = max(at + len(b) for at, b in parts)
        if last > what["flash"] << 20:
            raise self.panel.JobError("The image is larger than the flash")
        if not rom.same(0x8000, sector):
            # Another firmware's flash, or an empty one: what it kept isn't Tropo's. But a Tropo of another time may have had another table: what is where it was stays
            was = next((table(t, 0) for t in LAYOUTS if rom.same(0x8000, t)), [])
            old = [(x[0], x[2], x[3]) for x in mine if not x[1] and x not in was and not any(x[2] <= p < x[2] + x[3] for p, _ in parts)]         # (nor what is written over)
            whole, done = sum(size for _, _, size in old), 0
            job.log("It had an older Tropo on it: its settings, tracks and messages stay" if was else "It had other firmware on it, or none: its storage is emptied")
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
        # Where there is room for two programs, this is what says which of them starts: none but the one that was written now. (Until here it was the one that ran before)
        for n, _, at, size in mine:
            if n == "otadata" and not rom.same(at, b"\xff" * size):
                rom.erase(at, size)
        job.log("Written, and read back: %d KB" % (whole // 1024))
