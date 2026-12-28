# patches.py - the few places in the Pi's programs that name a Raspberry Pi's own files, pointed at the tablet's. Each is one
# function or one value of a module of theirs; everything else in them runs as it is on the Pi.

import os
import secrets
import time

from . import droid, paths

BOOT = os.path.join(paths.RUN, "boot_id")


def new_start():
    """This start of the app, as the Pi's kernel numbers its own: packet radio, DMR data and the 70 cm link are off at each
    new one, unless they are to stay on"""
    with open(BOOT, "w") as f:
        f.write(secrets.token_hex(16))


def boot_id():
    try:
        with open(BOOT) as f:
            return f.read().strip() or None
    except OSError:
        return None


def stores():
    import dmr_store
    import link_store
    import packet_store
    for m in (packet_store, dmr_store, link_store):
        m.boot_id = boot_id


def clock(radio_link):
    """The time from the radio's GPS, for a tablet of Tropo's own that is away from the internet"""
    def to(t, log):
        try:
            took = droid.clock_from_radio(t)
        except OSError as e:
            log("Clock:", e)
            return False
        if took:
            log("Clock set from the radio's GPS:", time.strftime("%Y-%m-%d %H:%M:%S %Z"))
        return took
    radio_link.set_clock = to


def listening(sstv_rx):
    """The SSTV receiver on what the radio's sound cable is plugged into"""
    sstv_rx.TX_FLAG = os.path.join(paths.PANEL_RUN, "sending")
    sstv_rx.sound_card = lambda: "0" if droid.sound_plugged(True) else None
