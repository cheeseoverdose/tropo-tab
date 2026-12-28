# paths.py - where the tablet keeps what the Pi keeps in /var/lib/tropo-pi and /run, given to the Pi's programs by the names
# they take from the environment. Everything is in the app's own storage, which no other app can read:
#
#   files/pi-<its CRC>/   the Pi's programs and pages, out of the app (pi.zip), new with each version of the app
#   files/data/           what is kept: settings, the GPS copy, messages, photos, maps, the radio's firmware and codeplugs
#   files/run/            what is going on now: emptied each time the app starts
#
# Taking the app off the tablet takes all of it; an update of the app leaves data/ alone.

import io
import os
import shutil
import sys
import zipfile

from . import droid

FILES = droid.files_dir()
DATA = os.path.join(FILES, "data")
RUN = os.path.join(FILES, "run")
BRIDGE_RUN = os.path.join(RUN, "bridge")
PANEL_RUN = os.path.join(RUN, "panel")
SSTV_RUN = os.path.join(RUN, "sstv")
STARTED = os.path.join(RUN, "started")
KESTREL = os.path.join(BRIDGE_RUN, "kestrel.json")          # how the look for the DROP goes (bleak/)
KESTREL_WATCH = os.path.join(BRIDGE_RUN, "kestrel-watch")   # touched for as long as its page is looked at
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PACK = "assets/pi.zip"


def pi():
    """The Pi's programs as files, unpacked from the app when this version's aren't there yet: their folder"""
    fixed = os.environ.get("TROPOTAB_PI")
    if fixed:
        return fixed                        # (the tests: the submodule itself)
    with zipfile.ZipFile(droid.apk()) as z:
        name = "pi-%08x" % z.getinfo(PACK).CRC
        folder = os.path.join(FILES, name)
        if not os.path.exists(os.path.join(folder, "tropo_pi.py")):
            droid.panel_doing("Unpacking (once for each version)")
            part = folder + ".part"
            shutil.rmtree(part, ignore_errors=True)
            with zipfile.ZipFile(io.BytesIO(z.read(PACK))) as inner:
                inner.extractall(part)
            shutil.rmtree(folder, ignore_errors=True)
            os.replace(part, folder)
    for n in os.listdir(FILES):             # the version before's
        if n.startswith("pi-") and n != name:
            shutil.rmtree(os.path.join(FILES, n), ignore_errors=True)
    return folder


def names():
    """What the Pi's programs are told by the environment"""
    return {
        "TROPO_PI_DATA": DATA, "TROPO_DATA": DATA, "TROPO_PI_RUN": PANEL_RUN,
        "KESTREL_STATUS": os.path.join(BRIDGE_RUN, "status.json"),
        "SSTV_SPOOL": os.path.join(BRIDGE_RUN, "sstv"), "VOICE_SPOOL": os.path.join(BRIDGE_RUN, "voice"),
        "SSTV_RADIO_RUN": os.path.join(BRIDGE_RUN, "tropo-sstv"), "SSTV_RUN": SSTV_RUN,
        "TROPO_GPS_DB": os.path.join(DATA, "gps", "gps.db"),
        "TROPO_GPS_NUDGE": os.path.join(BRIDGE_RUN, "gps-nudge"), "TROPO_GPS_WATCH": os.path.join(BRIDGE_RUN, "gps-watch"),
        "TROPO_PLACES_DB": os.path.join(DATA, "places", "places.db"),
        "TROPO_PACKET_DB": os.path.join(DATA, "packet", "packet.db"),
        "TROPO_MAIL_DIR": os.path.join(DATA, "mail"), "TROPO_DMR_DIR": os.path.join(DATA, "dmr"),
        "TROPO_LINK_DIR": os.path.join(DATA, "link"), "TROPO_CAMERA_DIR": os.path.join(DATA, "camera"),
        "TROPO_USB_CONF": os.path.join(DATA, "no-usb-choice"),      # (tropo-usb is the shack Pi's: every cable here is ours)
        # To a LilyGO radio on the cable: this end runs on a battery, so it isn't to charge its own from it; and has the time
        "TROPO_ON_BATTERY": "1", "TROPO_CLOCK_RIGHT": "1",
    }


def setup(first=False):
    """The folders there, the names in the environment, the Pi's programs importable: their folder. first: the app's own
    process, which starts before the others and clears what was going on when it last ran"""
    if first:
        shutil.rmtree(RUN, ignore_errors=True)
    for d in (DATA, RUN, BRIDGE_RUN, PANEL_RUN, SSTV_RUN):
        os.makedirs(d, exist_ok=True)
    folder = pi()
    os.environ.update(names())
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return folder
