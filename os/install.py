#!/usr/bin/env python3
# install.py - puts Tropo OS on a Samsung Galaxy Tab A 8.0 (2017, SM-T380, 16 GB), step by step: it fetches and checks the files,
# checks the tablet before anything is written to it, does the computer's part, and says what to press on the tablet. What it
# does by hand is in README.md beside it. Python 3.8 or newer, nothing else.
#
#   On a Raspberry Pi or another Linux computer:   sudo python3 tropo-os-install.py
#   On Windows:                                    python tropo-os-install.py
#   Only to see whether the tablet is the right one, with nothing changed on it: the same, with --check at the end
#   On a tablet that has Tropo OS already, to put the newest over it, with nothing erased: the same, with --again at the end
#
# It keeps its files and where it was in a folder "tropo-os" beside you: started again, it goes on from there.

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile

# The files and their sums. (A release has them in it: os/stamp.py. In the repository they are in base.json, without Tropo OS)
WANTS = r"""@WANTS@"""
FOLDER = "tropo-os"
GUIDE = "https://github.com/cheeseoverdose/tropo-tab/tree/main/os"
# Programs that talk to every serial port they find, again and again. In Download Mode the tablet is one, and has to hear nobody
# but Heimdall
NOSY = {"tropo-bridge.service": "Tropo Pi's bridge to the radio", "kestrel-bridge.service": "the bridge to the radio of what Tropo Pi was before",
        "ModemManager.service": "ModemManager"}
# A tablet like this has been written to with Heimdall 2.1.0, Debian 13's. The one of 2017 that Debian 12 has (1.4.2) opens a session in
# an older way, which nobody has tried on it: there, 2.1.0 is made on the spot, from its source as Debian and Ubuntu keep it
HEIMDALL = (69505, "51276d09acb14cdd7cfca4547ccfa059fa7a4d43fb741afd618c495996a50bfe",
            ("http://deb.debian.org/debian/pool/main/h/heimdall-flash/heimdall-flash_2.1.0.orig.tar.gz",
             "http://archive.ubuntu.com/ubuntu/pool/universe/h/heimdall-flash/heimdall-flash_2.1.0.orig.tar.gz"))
GOOGLE = "https://dl.google.com/android/repository/platform-tools-latest-%s.zip"
MODEL, BOOTLOADER, REVISION, DEVICE = "SM-T380", "T380DXS4CUD3", "5", "gta2swifi"
# The storage of this tablet, as the LineageOS for it was made for: the fingerprint of the table that a US one has, and the sizes
# (in bytes) that matter
TABLE = ("d9b076d2482894de7413192ad05bbc483a4d87de8c02a3781954c8277bdaf38d", 7148)
SIZES = {"BOOT": 33554432, "RECOVERY": 33554432, "SYSTEM": 3674210304, "CACHE": 314572800, "HIDDEN": 83886080}
WINDOWS = os.name == "nt"


class Stop(Exception):
    """What went wrong, for the person at the keyboard"""


# --- Talking ---------------------------------------------------------------------------------------------------------------------

def say(text=""):
    print(text, flush=True)


def ask(text):
    try:
        return input(text + " ").strip()
    except EOFError:
        raise Stop("Nobody is at the keyboard. Start it again when you are: it goes on from here.")


def wait_for(word, what):
    """Until they type the word; "stop" ends it"""
    while True:
        a = ask('%s Type "%s" and Enter, or "stop":' % (what, word)).lower()
        if a == word:
            return
        if a == "stop":
            raise Stop("Stopped. Start it again to go on from this step.")
        say('  That wasn\'t "%s".' % word)


def choose(what, *options):
    say(what)
    for i, o in enumerate(options, 1):
        say("  %d  %s" % (i, o))
    while True:
        a = ask("The number:")
        if a.isdigit() and 1 <= int(a) <= len(options):
            return int(a)


# --- The computer's tools ------------------------------------------------------------------------------------------------------------

class Tools:
    def __init__(self, folder):
        self.folder, self.adb, self.heimdall = folder, None, None

    def find(self, name):
        # (Windows would take one lying about in this folder before the installed one)
        p = shutil.which(name)
        return p if p and os.path.dirname(os.path.abspath(p)) != os.getcwd() else None

    def ready(self, look=False):
        """adb, and Heimdall where something is to be written; only to look at the tablet, adb is enough"""
        self.adb = self.find("adb")
        self.heimdall = self.find("heimdall")
        need = [p for p, has in (("adb", self.adb), ("heimdall-flash", self.heimdall or look)) if not has]
        if need and self.install(*need):
            self.adb, self.heimdall = self.find("adb"), self.find("heimdall")
        if not self.adb and (WINDOWS or sys.platform == "darwin" or platform.machine() in ("x86_64", "AMD64")):
            exe = os.path.join(self.folder, "platform-tools", "adb.exe" if WINDOWS else "adb")
            if not os.path.exists(exe):
                say("  Fetching adb from Google...")
                z = os.path.join(self.folder, "platform-tools.zip")
                fetch(GOOGLE % ("windows" if WINDOWS else "darwin" if sys.platform == "darwin" else "linux"), z, None, None)
                with zipfile.ZipFile(z) as f:
                    f.extractall(self.folder)
                os.chmod(exe, 0o755)
            self.adb = exe
        if not self.adb:
            raise Stop("There's no adb here. Install it (Debian, Ubuntu, Raspberry Pi OS: apt install adb heimdall-flash) and start again.")
        if look:
            say("  This computer: %s" % self.here())
            return
        if not self.heimdall and not WINDOWS:
            raise Stop("There's no heimdall here. Install it (Debian, Ubuntu, Raspberry Pi OS: apt install heimdall-flash) and start again.")
        if self.heimdall and self.version() < (2, 0):
            self.heimdall = self.newer()
        say("  adb: %s" % self.adb)
        say("  heimdall: %s" % ("%s (%d.%d)" % (self.heimdall, *self.version()) if self.heimdall else
                                "not here. On Windows, Odin does its part: see the step where it is needed"))

    def install(self, *what):
        """From the system's own packages, where it has such and they agree to it"""
        if not sys.platform.startswith("linux") or not shutil.which("apt-get"):
            return False
        say("  This needs %s from the system's own packages." % " and ".join(what))
        wait_for("yes", "  Install %s?" % ("it" if len(what) == 1 else "them"))
        return not subprocess.run(["apt-get", "install", "-y", *what], check=False).returncode

    def version(self):
        m = re.search(r"(\d+)\.(\d+)", self.run("version", tool=self.heimdall)[1])
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

    def here(self):
        name = "%s %s" % (platform.system(), platform.release())
        try:
            with open("/etc/os-release") as f:
                name = re.search(r'(?m)^PRETTY_NAME="?([^"\n]+)', f.read()).group(1)
        except (OSError, AttributeError):
            pass
        return "%s, %s, %s" % (name, platform.machine(), "Heimdall %d.%d" % self.version() if self.heimdall else "no Heimdall yet")

    def newer(self):
        """Heimdall 2.1.0, made here"""
        d = os.path.join(self.folder, "heimdall-2.1.0")
        exe, tar = os.path.join(d, "bin", "heimdall"), os.path.join(self.folder, "heimdall-2.1.0.tar.gz")
        if os.path.exists(exe):
            return exe
        size, sha, places = HEIMDALL
        say("  The Heimdall here is an old one (%d.%d), and a tablet like this has been written to with 2.1.0. Making that one here takes a minute or two." % self.version())
        header = "/usr/include/libusb-1.0/libusb.h"
        if not (shutil.which("g++") and os.path.exists(header)) and not self.install("g++", "libusb-1.0-0-dev"):
            raise Stop("This needs Heimdall 2.0 or newer (git.sr.ht/~grimler/Heimdall). Put it here, and start again.")
        for i, url in enumerate(places, 1):
            try:
                fetch(url, tar, size, sha, patience=2 if i < len(places) else 8)
                break
            except Stop:
                if i == len(places):
                    raise
        sources = []
        with tarfile.open(tar) as t:
            for m in t:
                name = m.name.split("/", 1)[-1]
                if m.isfile() and re.fullmatch(r"LICENSE|(heimdall|libpit)/source/\w+\.(cpp|h)", name):
                    text = t.extractfile(m).read()
                    if name.endswith("/BridgeManager.cpp"):     # (as Debian's own is: it starts the tablet's side of the USB anew, always)
                        text = text.replace(b"if (IsUbuntu())", b"if (true)")
                    path = os.path.join(d, *name.split("/"))
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    with open(path, "wb") as f:
                        f.write(text)
                    if name.endswith(".cpp"):
                        sources.append(path)
        os.makedirs(os.path.dirname(exe), exist_ok=True)
        code = subprocess.run(["g++", "-O1", "-std=gnu++11", "-w", "-DOS_LINUX", "-D_FILE_OFFSET_BITS=64", "-I", os.path.join(d, "libpit", "source"),
                               "-I", os.path.dirname(header), *sorted(sources), "-lusb-1.0", "-o", exe + ".part"], check=False).returncode
        if code:
            raise Stop("Heimdall 2.1.0 couldn't be made here: see what it says above.")
        os.replace(exe + ".part", exe)
        return exe

    def run(self, *a, tool=None, timeout=60):
        try:
            p = subprocess.run([tool or self.adb, *a], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired:
            return 1, "no answer within %d s" % timeout
        return p.returncode, p.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()

    def devices(self):
        """[(serial, what it is in)]: device, unauthorized, recovery, sideload"""
        out = self.run("devices")[1]
        return [tuple(x.split("\t")[:2]) for x in out.splitlines() if "\t" in x]

    def prop(self, name):
        return self.run("-d", "shell", "getprop", name)[1].strip()


def fetch(url, path, size, sha, patience=8):
    """A file, gone on with where it broke off, and checked"""
    def right():
        if not os.path.exists(path) or (size and os.path.getsize(path) != size):
            return False
        if not sha:
            return True
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        return h.hexdigest() == sha
    name = os.path.basename(path)
    if sha and right():
        say("  %s: here already, and whole" % name)
        return
    part, tries = path + ".part", 0
    if sha and os.path.exists(path):
        os.remove(path)
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        q = urllib.request.Request(url, headers={"User-Agent": "tropo-os"})
        if have:
            q.add_header("Range", "bytes=%d-" % have)
        try:
            with urllib.request.urlopen(q, timeout=60) as r:
                more = have and r.status == 206
                done, last = have if more else 0, 0
                with open(part, "ab" if more else "wb") as f:
                    while True:
                        b = r.read(1 << 18)
                        if not b:
                            break
                        f.write(b)
                        done += len(b)
                        if time.monotonic() - last > 2 and (not size or size >> 20):
                            last = time.monotonic()
                            print("\r  %s: %d MB%s   " % (name, done >> 20, " of %d" % (size >> 20) if size else ""), end="", flush=True)
            print("\r  %s: %s, all of it      " % (name, "%d MB" % (done >> 20) if done >> 20 else "%d kB" % (done >> 10)), flush=True)
            if size and done < size:
                raise OSError("it broke off")
            break
        except urllib.error.HTTPError as e:
            if e.code == 416 and size and have >= size:
                break
            raise Stop("%s can't be fetched: the server says %d (%s)" % (name, e.code, url))
        except OSError as e:
            tries += 1
            if tries > patience:
                raise Stop("%s can't be fetched: %s. Start again later: it goes on where it was." % (name, e))
            say("\n  It broke off (%s). Again in a moment..." % e)
            time.sleep(min(30, 3 * tries))
    os.replace(part, path)
    if not right():
        os.remove(path)
        raise Stop("%s came damaged, or isn't the file it should be: its SHA-256 is another. Start again." % name)


# --- The steps ------------------------------------------------------------------------------------------------------------------------

class Install:
    def __init__(self, a):
        self.a = a
        self.folder = os.path.abspath(a.folder)
        os.makedirs(self.folder, exist_ok=True)
        self.t = Tools(self.folder)
        self.whole = False          # the files are here, and were looked at in this go
        self.paused = None          # which of NOSY, once that was seen to
        self.kept = {"step": 1}
        try:
            with open(os.path.join(self.folder, "state.json")) as f:
                self.kept.update(json.load(f))
        except (OSError, ValueError):
            pass
        text = WANTS
        if text.startswith("@"):
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "base.json")) as f:
                text = f.read()
        self.wants = json.loads(text)
        self.rom = [n for n in self.wants["files"] if n.startswith("lineage-")][0]
        self.steps = [("What this does", self.what), ("The files", self.files), ("The tablet, checked", self.check),
                      ("Accounts and OEM unlocking", self.unlock), ("Download Mode", self.download), ("The new recovery", self.recovery),
                      ("Into the new recovery", self.into), ("Erase the tablet", self.erase), ("LineageOS", self.lineage),
                      ("Tropo OS", self.tropo), ("The first start", self.start)]

    def at(self, name):
        return os.path.join(self.folder, name)

    def keep(self, **kw):
        self.kept.update(kw)
        with open(self.at("state.json.part"), "w") as f:
            json.dump(self.kept, f)
        os.replace(self.at("state.json.part"), self.at("state.json"))

    def go(self):
        i = self.a.step or self.kept["step"]
        if i > 1 and not self.a.step:
            say("You were at step %d of %d: %s." % (i, len(self.steps), self.steps[i - 1][0]))
            if i in (9, 10):
                say('(Does the tablet say "Install completed with status 0" by now? Then type %d: what was being sent got there.)' % (i + 1))
            n = ask("Enter to go on from there, or the number of the step to begin at:")
            if n.isdigit() and 1 <= int(n) <= len(self.steps):
                i = int(n)
        while i <= len(self.steps):
            name, does = self.steps[i - 1]
            if i > 3 and not self.whole:        # (begun further on: what the tablet is sent has to be here before it waits for it)
                say()
                say("The files first:")
                self.files()
            if i > 3:
                self.hush()
            say()
            say("=== Step %d of %d: %s" % (i, len(self.steps), name))
            self.keep(step=i)
            if i > 1 and not self.t.adb:
                self.t.ready()
            i = does() or i + 1             # (a step gives the number of an earlier one, where it has to go back to that)
        self.keep(step=1)

    def hush(self):
        """What would talk to the tablet in between, on this computer: paused until this ends"""
        if self.paused is not None:
            return
        self.paused = []
        if not sys.platform.startswith("linux") or not shutil.which("systemctl"):
            return
        for unit, what in NOSY.items():
            if subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False).returncode:
                continue
            if subprocess.run(["systemctl", "stop", unit], check=False).returncode:
                raise Stop("%s runs on this computer and would talk to the tablet in between, and it can't be paused. Stop it yourself (systemctl stop %s) and "
                           "start this again. Nothing has been changed on the tablet by this." % (what, unit))
            self.paused.append(unit)
            say("  Paused on this computer until this ends, as it would talk to the tablet too: %s." % what)

    def unhush(self):
        units, self.paused = self.paused or [], None
        for unit in units:          # (all of them before a word is said: where the window is gone, there is nobody to say it to)
            subprocess.run(["systemctl", "--no-block", "start", unit], check=False, start_new_session=True)
        for unit in units:
            say("  Going again: %s." % NOSY[unit])

    def look(self):
        """--check: only whether it is the right tablet. Nothing is kept of it, so the installation itself begins at its beginning"""
        self.t.ready(look=True)
        self.check()
        say("  Nothing has been changed on it.")

    def again(self):
        """--again: this Tropo OS over the one that the tablet has. Nothing is erased, and LineageOS stays as it is"""
        f = self.wants["files"].get("tropo-os.zip")
        if f:
            fetch(f["url"], self.at("tropo-os.zip"), f["bytes"], f["sha256"])
        elif not os.path.exists(self.at("tropo-os.zip")):
            raise Stop("Tropo OS itself isn't here: take tropo-os-install.py from the release, or put tropo-os.zip in %s." % self.folder)
        self.t.ready(look=True)
        self.hush()
        say("""
This puts the newest Tropo OS over the one on the tablet. Nothing is erased: maps, messages and settings stay as they are.

  1. Unplug everything from the tablet, a radio's cable first.
  2. Switch the tablet off: hold Power, then "Power off".
  3. Hold Power + Home + Volume Up until "LineageOS Recovery" shows, then let go.
  4. Plug the tablet into this computer.

In its menu, Volume Up and Down move and Power chooses, or touch it. Don't choose "Factory reset": that would erase it.""")
        while self.tropo():
            pass
        say("""
On the tablet: back to the first menu (the arrow at the top), then "Reboot system now". You can unplug it.
This start takes a few minutes, and then Tropo is there as it was.""")

    def what(self):
        say("""
This puts Tropo OS on a Samsung Galaxy Tab A 8.0 (2017), model SM-T380 with 16 GB. Before you go on:

  - Everything on the tablet is erased: apps, photos, files, accounts. Copy off what you want to keep first, and take the
    memory card out until this is done.
  - It sets Samsung's Knox flag for good. Samsung's own secure apps won't run on this tablet again, not even if
    Samsung's Android is put back.
  - Tropo OS stands on a LineageOS that one person makes (%s), who tried it on one tablet.
    Tropo OS itself has been put on one real tablet by this program, in December 2026; otherwise on simulated ones.
  - Up to step 6 nothing on the tablet has changed, and you can stop. From step 8 on, finish it in one go.
  - Samsung's Android can be put back afterwards, and should this fail after step 8, it may be all that brings the tablet
    back to life. It takes a while to fetch: have it on the computer before you begin. See "The way back" in
    %s

You need a USB cable that carries data, straight into this computer (into a black USB port rather than a blue one, where
it has both: Download Mode is choosy), and about half an hour, with this window left open. On a Raspberry Pi, unplug what
else is on its USB and can be spared: it all shares the Pi's power.""" % (self.wants["page"].split("/releases")[0], GUIDE + "#the-way-back"))
        wait_for("erase", "Do you want the tablet erased and Tropo OS put on it?")

    def files(self):
        free = shutil.disk_usage(self.folder).free
        size = sum(f["bytes"] for f in self.wants["files"].values())
        have = sum(os.path.getsize(self.at(n)) for n in self.wants["files"] if os.path.exists(self.at(n)))
        if free < size - have + (200 << 20):
            raise Stop("This needs %.1f GB free here, and there is %.1f GB." % ((size - have) / 1e9 + 0.2, free / 1e9))
        for n, f in self.wants["files"].items():
            fetch(f.get("url") or self.wants["from"] + n, self.at(n), f["bytes"], f["sha256"])
        if "tropo-os.zip" not in self.wants["files"] and not os.path.exists(self.at("tropo-os.zip")):
            raise Stop("Tropo OS itself isn't here: take tropo-os-install.py from the release, or put tropo-os.zip in %s." % self.folder)
        # For Odin, which takes only a tar
        with tarfile.open(self.at("recovery.tar"), "w", format=tarfile.USTAR_FORMAT) as t:
            t.add(self.at("recovery.img"), "recovery.img", filter=self._plain)
        self.whole = True
        say("  All of them are here, and are what they should be.")

    @staticmethod
    def _plain(i):
        i.uid = i.gid = 0
        i.uname = i.gname = ""
        i.mode, i.mtime = 0o644, 0
        return i

    def plugged(self, *modes, hint="", s=600):
        """The one tablet at the end of adb, in one of these modes"""
        end, told = time.monotonic() + s, None
        while True:
            d = self.t.devices()
            if len(d) == 1 and d[0][1] in modes:
                return d[0]
            # (at a menu of its recovery the tablet is there for adb too, as one that hasn't allowed it. It asks nobody, there)
            now = "more than one device is plugged in: leave only the tablet" if len(d) > 1 else \
                'the tablet is at a menu: the arrow at its top left, until the first menu is there, then "Apply update", then "Apply from ADB"' \
                if d and "sideload" in modes and d[0][1] in ("unauthorized", "recovery", "device") else \
                'the tablet asks "Allow USB debugging?": tap Allow' if d and d[0][1] == "unauthorized" else \
                "the tablet is there, but in another mode (%s)" % d[0][1] if d else "waiting for the tablet..."
            if now != told:
                say("  " + now)
                told = now
            if time.monotonic() > end:
                raise Stop("The tablet doesn't show up here. " + hint)
            time.sleep(1.5)

    def check(self):
        say("""
On the tablet, in Samsung's Android:
  1. Settings > About tablet > Software information: tap "Build number" seven times.
  2. Back in Settings, open "Developer options" (at the bottom) and switch on "USB debugging".
  3. Plug the tablet into this computer. When it asks "Allow USB debugging?", tap Allow.""")
        self.plugged("device", hint="Try another cable (many carry only power), or another USB port." + (
            " On Windows it needs Samsung's USB driver: developer.samsung.com/android-usb-driver" if WINDOWS else ""))
        t, bad = self.t, []

        def line(what, is_, right, why):
            say("  %-22s %-22s %s" % (what, is_ or "?", "ok" if right else "NOT RIGHT"))
            if not right:
                bad.append(why)
        model, boot, rev, android, where = (t.prop(p) for p in ("ro.product.model", "ro.bootloader", "ro.boot.revision", "ro.build.version.release",
                                                                "ro.csc.sales_code"))
        line("Model", model, model == MODEL, "It is a %s. This is for the SM-T380 alone: anything else could be left unable to start." % (model or "tablet that doesn't say what it is"))
        line("Android", android, android == "9", "It has Android %s, and this needs Samsung's Android 9 on it first." % android)
        line("Bootloader", boot, boot == BOOTLOADER, "Its bootloader is %s, and the LineageOS for it was made for %s. An older one: take Samsung's own updates (Settings > "
             "Software update > Download and install), one after another, until the build number ends in %s. If the tablet says that it is up to date before that, see "
             "%s#an-older-version-of-samsungs-software. A newer one: nobody has tried it." % (boot, BOOTLOADER, BOOTLOADER, GUIDE))
        line("Board revision", rev, rev == REVISION, "Its board is revision %s, and the LineageOS for it was made for revision 5." % rev)
        level = re.search(r"(?m)^\s*level: (\d+)", t.run("-d", "shell", "dumpsys", "battery")[1])
        level = int(level.group(1)) if level else 0
        line("Battery", "%d %%" % level, level >= 50, "Its battery is at %d %%: charge it to 50 or more first." % level)
        m = re.fullmatch(r"(\d+):(\d+)", t.run("-d", "shell", "stat", "-f", "-c", "%b:%S", "/data")[1])
        gb = int(m.group(1)) * int(m.group(2)) / 2 ** 30 if m else 0
        line("Storage for apps", "%.1f GB" % gb, 9 <= gb <= 11, "Its storage isn't the 16 GB model's (it has %.1f GB for apps and files, and that one has about 10)." % gb)
        if where:
            say("  %-22s %-22s (whose software Samsung's own is, for the way back)" % ("Samsung's region", where))
        if bad:
            raise Stop("Nothing has been changed on the tablet, and nothing will be:\n  - " + "\n  - ".join(bad))
        say("  This is the tablet that Tropo OS is for.")

    def unlock(self):
        self.plugged("device")
        say("""
On the tablet:
  1. Settings > Accounts and backup > Accounts: remove every Google and Samsung account. (Left on, Android's theft
     protection locks the tablet after it is erased.)
  2. Settings > Developer options: switch on "OEM unlocking". If it isn't in the list, the tablet hasn't been online long
     enough for Samsung: leave it switched on and on the Wi-Fi, for up to seven days, and look again.""")
        while True:
            wait_for("done", "Both of them.")
            left = re.findall(r"Account \{name=[^,}]*, type=([\w.]+)\}", self.t.run("-d", "shell", "dumpsys", "account")[1])
            left = sorted({"Google" if "google" in x else "Samsung" if "osp" in x or "samsung" in x else x for x in left if "google" in x or "osp" in x or "samsung" in x})
            if left:
                say("  There is still an account on it: %s." % ", ".join(left))
                continue
            allowed = self.t.prop("sys.oem_unlock_allowed")
            if allowed == "0":
                say("  Android says that OEM unlocking is still off.")
                continue
            say("  No accounts%s." % (", and OEM unlocking is on" if allowed == "1" else ""))
            return

    def download(self):
        if any(m == "device" for _, m in self.t.devices()):
            say("  Restarting the tablet into Download Mode...")
            self.t.run("-d", "reboot", "download")
        say("""
The tablet goes to a blue-green screen with "Downloading..." and small text at its top left: Download Mode.
If it doesn't within a minute: switch it off, hold Volume Down + Home + Power until a warning shows, then press Volume Up.

Read the small text. It has to be so:
  PRODUCT NAME: SM-T380
  FRP LOCK: OFF         (ON: a Google account is still on it)
  OEM LOCK: OFF         (ON: "OEM unlocking" is off; not every tablet has this line)
  KG STATE or RMM STATE: not "Prenormal" or "Locked"     (not every tablet has this line either)""")
        n = choose("What does it say?", "It is all as above", "FRP LOCK or OEM LOCK is ON", "KG or RMM STATE is Prenormal or Locked", "It shows something else, or nothing")
        if n == 1:
            return None
        say("  To leave Download Mode: hold Power + Volume Down until the screen goes black. Samsung's Android starts again; nothing has changed on it.")
        if n == 2:
            return 4
        if n == 3:
            raise Stop('Samsung holds this tablet back for now. "Prenormal" goes by itself: leave the tablet on and on the Wi-Fi for up to seven days without '
                       'restarting it, until "OEM unlocking" can be switched in Developer options. Then start this again. ("Locked" doesn\'t go by itself.)')
        wait_for("again", "Start it into Samsung's Android, and we try once more.")
        return 3

    # The recovery is written while the tablet is in Download Mode: Heimdall does it here, or Odin on Windows

    def there(self, s=600):
        """Until this computer has the tablet on its USB, in Download Mode. (Asked for the table straight away, Heimdall 2.1.0 would wait for
        one that isn't there without a word, and for ever)"""
        end, told = time.monotonic() + s, False
        while self.t.run("detect", tool=self.t.heimdall)[0]:
            if not told:
                say("  This computer doesn't see the tablet yet. Is the cable in at both ends? Then try another USB port (a black one), or another cable. Waiting...")
                told = True
            if time.monotonic() > end:
                raise Stop("The tablet doesn't show up here in Download Mode, and nothing was written. Many cables carry only power: try one that has moved files.")
            time.sleep(1.5)

    def table(self):
        """The tablet's own table of its storage, held against the one that the LineageOS was made for"""
        self.there()
        pit = self.at("tablet.pit")
        if os.path.exists(pit):
            os.remove(pit)
        code, out = self.t.run("download-pit", "--output", pit, "--no-reboot", tool=self.t.heimdall, timeout=120)
        if code or not os.path.exists(pit):
            raise Stop("Heimdall can't talk to the tablet, and nothing was written:\n%s\nLeave Download Mode (hold Power + Volume Down), start again, and "
                       "try another cable, or another port: a black one (USB 2) rather than a blue one." % out[-600:])
        with open(pit, "rb") as f:
            if hashlib.sha256(f.read(TABLE[1])).hexdigest() == TABLE[0]:
                say("  The tablet's storage is laid out exactly as on the tablet that LineageOS was tried on.")
                return
        out = self.t.run("print-pit", "--file", pit, tool=self.t.heimdall)[1]
        sizes = {}
        for e in re.split(r"(?m)^--- Entry #\d+ ---\s*$", out)[1:]:
            n, c = re.search(r"(?m)^Partition Name: (.+)$", e), re.search(r"(?m)^Partition Block Count: (\d+)$", e)
            if n and c:
                sizes[n.group(1).strip().upper()] = int(c.group(1)) * 512
        off = ["%s has %s bytes, and should have %d" % (n, sizes.get(n) or "no", s) for n, s in SIZES.items() if sizes.get(n) != s]
        if off:
            raise Stop("The tablet's storage is laid out in another way than this LineageOS needs. Nothing was written.\n  - " + "\n  - ".join(off))
        say("  The tablet's storage is laid out as it has to be. (Its table isn't the very same as that of the tablet LineageOS was tried on.)")

    def recovery(self):
        if self.t.heimdall:
            self.table()
            say("  This is the first thing that is written to the tablet: from here on the Knox flag is set.")
            wait_for("write", "Write the new recovery?")
            self.keep(written=True)
            code, out = self.t.run("flash", "--resume", "--no-reboot", "--pit", self.at("tablet.pit"), "--RECOVERY", self.at("recovery.img"),
                                  tool=self.t.heimdall, timeout=300)
            if "RECOVERY upload successful" not in out:
                say(out[-900:])
                return self.unsure()
            say("  Written. Leave the tablet in Download Mode for the next step.")
            return None
        say("""
On Windows, Samsung's own service program does this: Odin. (Not from Samsung for the public: take Odin3 3.13 or newer from a source you
trust. It needs Samsung's USB driver: developer.samsung.com/android-usb-driver)

  1. Start Odin. A box at its top left turns blue and says COM and a number: it sees the tablet.
  2. "Options": untick "Auto Reboot". Leave "Re-Partition" unticked.
  3. "AP": pick this file, and nothing in the other places:
       %s
  4. "Start". This is the first thing that is written to the tablet: from here on the Knox flag is set.
  5. It ends with a green PASS. Leave the tablet in Download Mode for the next step.""" % self.at("recovery.tar"))
        n = choose("How did it end?", "PASS", "FAIL", "Odin doesn't see the tablet (no box with COM)")
        if n == 1:
            self.keep(written=True)
            return None
        if n == 2:
            return self.unsure()
        raise Stop("Nothing was written. Leave Download Mode (hold Power + Volume Down), check the driver, the cable and the port, and start again. A Raspberry "
                   "Pi or another Linux computer needs no driver and no Odin.")

    def unsure(self):
        """Its writing didn't end well: Samsung refused it, or it broke off half way"""
        n = choose("That didn't go well. What does the tablet's screen say now, in its small text?",
                   '"Custom binary blocked by FRP lock", or "Only official released binaries are allowed to be flashed"', "Nothing new, or something else")
        if n == 1:
            say("  Samsung still locks it, and nothing was written. Hold Power + Volume Down until the screen goes black: Samsung's Android starts, as it was.")
            say("  When it is there, we go over the accounts and OEM unlocking once more.")
            return 4
        say("""  Then the recovery may be half written. Writing it again puts that right, so don't let Samsung's Android start now:
  1. Hold Power + Volume Down until the screen goes black.
  2. At once hold Volume Down + Home + Power until a warning shows, then press Volume Up.
  (A screen that says "An error has occurred while updating the device software" is Download Mode as well: stay there.)""")
        wait_for("again", "When the tablet is in Download Mode again:")
        return 5

    def into(self):
        say("""
Now the buttons, and it has to be this once without Samsung's Android starting in between (that puts Samsung's recovery back):
  1. Hold Power + Home + Volume Down, about seven seconds, until the screen goes black.
  2. At once, still holding Power and Home, go from Volume Down to Volume Up.
  3. Let go of all three when "LineageOS Recovery" shows (about ten seconds more).""")
        n = choose("What came?", 'LineageOS Recovery, and it says "%s" and "%s"' % tuple(self.wants["recovery_says"]), "Samsung's Android, or Samsung's own recovery",
                   "The Download Mode warning again", "LineageOS Recovery, but it says something else")
        if n == 1:
            return None
        if n == 2:
            say("  Then Samsung's recovery is back in its place, and the new one has to be written again. Nothing is lost.")
            wait_for("again", "Let Samsung's Android start.")
            return 3
        if n == 3:
            say("  Press Volume Up to be in Download Mode, and do the buttons again. (Not Volume Down: that starts Samsung's Android.)")
            return self.into()
        raise Stop("That isn't the recovery that was written. Choose \"Reboot system now\" in it: Samsung's Android starts, as it was. Then start this again.")

    def erase(self):
        say("""
From here on, finish it in one go. This erases the tablet: Volume Up and Down move, Power chooses (or touch it).
  "Factory reset", then "Format data/factory reset", then "Format data".
Wait until it says that it is done, and go back to the first menu (the arrow at the top).""")
        if choose("What did it say?", "Data wipe complete, or that the format is done", "An error") == 2:
            raise Stop("Try the same in the menu once more. If it says the same again, don't restart the tablet: ask, with the exact words on its screen.")

    def send(self, name, what):
        say("""
On the tablet, from the first menu of its recovery (the arrow at the top left goes back to it):
"Apply update", then "Apply from ADB". It says "Now send the package you want to apply", and this goes on by itself.""")
        self.plugged("sideload", hint='On the tablet it has to be "Apply update" > "Apply from ADB".' + (
            " On Windows it needs Google's USB driver, for the device 18D1:D001: developer.android.com/studio/run/win-usb" if WINDOWS else ""))
        say("  Sending %s. The per cent here may stop at about 47 while the tablet goes on: that is as it should be." % what)
        # (in a session of its own: where the window is lost half way, a phone's SSH say, it still gets there)
        p = subprocess.Popen([self.t.adb, "-d", "sideload", self.at(name)], start_new_session=True)
        try:
            p.wait(3600)
        except subprocess.TimeoutExpired:
            p.kill()
        except KeyboardInterrupt:
            p.kill()
            raise
        say()

    def lineage(self):
        self.send(self.rom, "LineageOS (1 GB, some minutes)")
        n = choose("Wait until the tablet is done. What does it say at the bottom?", '"Install completed with status 0"',
                   '"Signature verification failed", or it asks "Install anyway?"', "An error, or another status")
        if n == 1:
            return None
        if n == 2:
            raise Stop('Choose "No": this one is signed, and has to be found so. Start again: the file is fetched and sent once more.')
        if choose("Don't restart the tablet: it has no Android at the moment. Send it once more?", "Yes", "No, stop here") == 1:
            return 9
        raise Stop("Stopped. The tablet waits in its recovery; start this again to go on from here.")

    def tropo(self):
        say('Tropo OS goes on top. The recovery doesn\'t know who signed it, and asks "Install anyway?": this time, "Yes".\n'
            '(Should it say that the recovery has to be restarted before anything more is installed: "Yes" to that too. It comes back to the same menu.)')
        self.send("tropo-os.zip", "Tropo OS (a minute)")
        n = choose("What does the tablet say?", '"Done. Now: Reboot system now", and "status 0"', '"Not installed:" and why', "An error, or nothing")
        if n == 1:
            return None
        if choose("Nothing is broken by that. Send it once more?", "Yes", "No, stop here") == 1:
            return 10
        raise Stop("Stopped. What the tablet says after \"Not installed:\" is the reason; start this again to go on from here.")

    def start(self):
        say("""
On the tablet: back to the first menu (the arrow at the top), then "Reboot system now". You can unplug it, and put its memory
card back in.

  - Samsung's logo still comes first: that part of the tablet isn't touched.
  - Then Tropo OS's own picture. The first start takes 5 to 15 minutes, this once.
  - Then "Tropo OS: getting the tablet ready", and Tropo.
  - Under More > Wi-Fi, join your home's: it fetches the radio's firmware, the maps and the 3D sea floor by itself.

If it starts to an ordinary home screen instead, open Tropo Tab there; if it goes round and round for more than 20 minutes, hold
Power + Home + Volume Up for the recovery, and send both packages again (this script, with --step 8).""")


def main():
    ap = argparse.ArgumentParser(description="Puts Tropo OS on a Samsung Galaxy Tab A 8.0 (SM-T380), step by step")
    ap.add_argument("--check", action="store_true", help="only look whether the tablet is the right one: nothing is changed on it")
    ap.add_argument("--again", action="store_true", help="the newest Tropo OS over the one that the tablet has: nothing is erased")
    ap.add_argument("--step", type=int, choices=range(1, 12), metavar="N", help="begin at this step")
    ap.add_argument("--folder", default=FOLDER, help="where its files are kept")
    a = ap.parse_args()
    if sys.version_info < (3, 8):
        sys.exit("This needs Python 3.8 or newer.")
    if sys.platform.startswith("linux") and os.geteuid() != 0 and not os.environ.get("TROPO_OS_TRY"):
        sys.exit("Start it with sudo: talking to a tablet over USB needs it.")
    i = Install(a)
    ends = [getattr(signal, n) for n in ("SIGTERM", "SIGHUP") if hasattr(signal, n)]

    def leave(*_):          # (a window closed, an SSH broken off: what was paused has to go again all the same, and once is enough)
        for n in ends:
            signal.signal(n, signal.SIG_IGN)
        sys.exit(1)
    for n in ends:
        signal.signal(n, leave)
    try:
        i.look() if a.check else i.again() if a.again else i.go()
    except Stop as e:
        say()
        say(str(e))
        sys.exit(1)
    except KeyboardInterrupt:
        say()
        say("Stopped. Start it again to go on from this step.")
        sys.exit(1)
    finally:
        i.unhush()


if __name__ == "__main__":
    main()
