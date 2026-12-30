# patches.py - the few places in the Pi's programs that name a Raspberry Pi's own files, pointed at the tablet's. Each is one
# function or one value of a module of theirs; everything else in them runs as it is on the Pi.

import os
import secrets
import sqlite3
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


class Db(sqlite3.Connection):
    """A database that is new and that two of the programs open in the same moment, as they do at the app's very first start: one of them has it for itself
    while it is put to WAL, and SQLite tells the other so at once, however long it was told to wait. It waits here"""

    def execute(self, sql, *a):
        end = time.monotonic() + 10
        while True:
            try:
                return super().execute(sql, *a)
            except sqlite3.OperationalError as e:
                if not sql.startswith("PRAGMA journal_mode") or "locked" not in str(e) or time.monotonic() > end:
                    raise
                time.sleep(0.02)


class _Sqlite:
    def __getattr__(self, name):
        return getattr(sqlite3, name)

    @staticmethod
    def connect(*a, **kw):
        return sqlite3.connect(*a, **{"factory": Db, **kw})


def stores():
    import dmr_store
    import gps_store
    import link_store
    import mail_store
    import packet_store
    import places_store
    for m in (packet_store, dmr_store, link_store):
        m.boot_id = boot_id
    for m in (packet_store, dmr_store, link_store, gps_store, mail_store, places_store):
        m.sqlite3 = _Sqlite()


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
