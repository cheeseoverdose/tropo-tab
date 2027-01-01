# worker.py - one of the Pi's own programs, in a process of the app's by itself (the app's WorkService): "bridge", the owner of
# the radio's programming cable (tropo_bridge.py), or "sstv", the SSTV receiver on the headset jack (sstv_rx.py). It runs
# until its process is ended. After a fault it ends too, a few seconds later, and Android starts it again for as long as
# the panel wants it: what systemd does on the Pi.

import asyncio
import fcntl
import os
import sys
import time
import traceback

from . import log, paths, proc, serialport

AGAIN_S = 5


def lock_path(name):
    return os.path.join(paths.RUN, name + ".lock")


def running(name):
    """Whether that program runs now, in whatever process: it holds its lock for as long as it does"""
    try:
        with open(lock_path(name), "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
    except OSError:
        return True


def bridge(folder):
    import radio_lily
    import radio_link
    import tropo_bridge

    from . import droid, patches, renew, tracks
    patches.stores()
    patches.clock(radio_link)
    tracks.noting(radio_link)
    renew.adds(radio_lily)
    sys.argv = ["tropo_bridge.py", "--gps-db", os.environ["TROPO_GPS_DB"], "--packet-db", os.environ["TROPO_PACKET_DB"],
                "--dmr-dir", os.environ["TROPO_DMR_DIR"], "--link-dir", os.environ["TROPO_LINK_DIR"]]
    if not droid.owner():               # (somebody else's tablet: its clock is Android's)
        sys.argv.append("--no-clock")
    asyncio.run(tropo_bridge.main())


def sstv(folder):
    import sstv_rx

    from . import patches
    patches.listening(sstv_rx)
    sys.argv = ["sstv_rx.py"]
    sstv_rx.main()


def main(name):
    # The app's own process unpacks Python's parts and the Pi's programs first; this one is started only after it
    while not os.path.exists(paths.STARTED):
        time.sleep(0.1)
    folder = paths.setup()
    log.start(name)
    proc.install()
    serialport.install()
    held = open(lock_path(name), "a")
    fcntl.flock(held, fcntl.LOCK_EX)
    print(time.strftime("%H:%M:%S"), "Started", flush=True)
    try:
        {"bridge": bridge, "sstv": sstv}[name](folder)
        print(time.strftime("%H:%M:%S"), "It ended", flush=True)
    except (Exception, SystemExit):
        traceback.print_exc()
    time.sleep(AGAIN_S)
