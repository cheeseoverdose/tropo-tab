# settings.py - what is set for the tablet itself (More > The tablet), in data/tab.json. The Pi's own settings are where the
# Pi's programs keep them.

import fcntl
import json
import os
import threading

from . import paths

FILE = os.path.join(paths.DATA, "tab.json")
FIRST = {
    "others": False,        # the panel open to other devices on the tablet's Wi-Fi, to who has the code
    "stay": False,          # running on with nothing plugged in and nobody looking
    "lit": False,           # the screen stays on while a radio is connected; for the map it does in any case (web/tab.js)
    "camera": "back",       # or "front"
    "solar": False,         # the Weather tab's page of the sun's storms (they are looked for whether it shows or not)
    "ducts": False,         # its page of William Hepburn's ducting maps, which are fetched twice a day while it shows (weather.py)
    "storm": "",            # the storm whose warning was closed: its grade, and when it was to begin and to end
    "position": "radio",    # where you are, when more than one knows (position.py): radio, tablet or phone goes first
    "track": False,         # ... a track kept of it, when it isn't the radio's
    "phone": False,         # a phone's GPS, or whatever sends NMEA over the Wi-Fi, listened to
    "phone_at": "",         # its address, when it has to be asked
    "air": "",              # the LilyGO radio that is used by Bluetooth (air.py): its address, its name, whether it is wanted, and when it was paired
    "air_name": "",
    "air_on": True,
    "air_at": 0.0,
    "airs": [],             # ... and all that are paired, that one with them: [address, name] each
    "snd_touch": True,      # the tablet's own sounds (web/tab-sound.js, Sfx.java): what is under the finger; what has come; warnings
    "snd_news": True,
    "snd_warn": True,
    "snd_level": 70,        # ... how loud the first two are, 0 to 100
    "fw_keep": True,        # the newest firmware for the LilyGO radios fetched by itself and kept (boards.py), for a place without internet
    "closer": False,        # a town's photos and laser squares from close by are to come, and haven't all (closer.py)
    "card": {},             # the memory card that is the tablet's own (shelf.py): its id, its name, and which of the biggest maps are on it
    "claude_sees": {"messages": False, "pictures": False, "screen": False},     # what Claude may see of what is private, while it is let in (claude.py)
    "radios": "auto",       # a radio's pages and settings (web/tab-unit.js): auto, while one is attached; all, always
}
_lock = threading.Lock()


def all():
    try:
        with open(FILE) as f:
            v = json.load(f)
    except (OSError, ValueError):
        v = {}
    return dict(FIRST, **{k: x for k, x in v.items() if k in FIRST and type(x) is type(FIRST[k])})


def get(name):
    return all()[name]


def put(**new):
    with _lock, open(FILE + ".lock", "w") as one:
        fcntl.flock(one, fcntl.LOCK_EX)             # (the bridge is a process of its own, and sets something too: which radio is used by Bluetooth)
        v = all()
        for k, x in new.items():
            if k not in FIRST or type(x) is not type(FIRST[k]):
                raise ValueError("No such setting: %s" % k)
            v[k] = x
        with open(FILE + ".part", "w") as f:
            json.dump(v, f, indent=1)
        os.replace(FILE + ".part", FILE)
    return v
