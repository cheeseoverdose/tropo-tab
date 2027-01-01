# air.py - a T-Beam Supreme or a T-Deck without its cable: the same requests in the same frames, by Bluetooth (the firmware's docs/cable.md, "By Bluetooth"). Java's BlePort carries
# the bytes, and serialport.py makes a port of it, which the Pi's bridge opens as it does a cable: only when there is none in, as the cable is faster and needs no pairing.
#
# The two are paired once. The radio shows six digits while its Bluetooth page is open, and they are typed here; or, with it on the cable, the tablet asks for them down that, and
# nobody types anything. A few of them can be paired, and one is used at a time: the one that was used last, or another of them when that one isn't about.

import re
import threading
import time
import traceback

from . import droid, settings

SERVICE = "383d0001-7ca6-4489-9efd-34e225a795d0"
LOOK_S, PAIR_MS = 12, 40000
OTHER_S, MOST = 10, 4                   # one that isn't heard for so long, when another that is paired is: that one then; so many are kept
HAVE = ("T-BEAM-SUPREME", "T-DECK")     # the boards whose firmware has Bluetooth for a tablet


def kind(name):
    """What to call it: "T-Deck", of "Tropo T-Deck 1A2B\""""
    m = re.match(r"Tropo (T-\w+)", str(name or ""))
    return m.group(1) if m else "radio"


def paired():
    """All that are paired: [(address, name), ...], the one in use first"""
    s = settings.all()
    out = [(s["air"], s["air_name"])] if s["air"] else []
    for one in s["airs"]:
        if isinstance(one, list) and len(one) == 2 and all(isinstance(x, str) for x in one) and one[0] not in [a for a, _ in out]:
            out.append((one[0], one[1]))
    return out


def use(address):
    """That one of them from now on"""
    all_ = paired()
    name = dict(all_).get(address)
    if name is None:
        raise ValueError("That radio isn't paired")
    settings.put(air=address, air_name=name, air_at=0.0, airs=[list(x) for x in all_])


def port():
    """The port of the radio that is used by Bluetooth, while it is wanted: "ble:" and its address; or None"""
    s = settings.all()
    return "ble:" + s["air"] if s["air"] and s["air_on"] else None


def is_air(name):
    return str(name or "").startswith("ble:")


def wanted(name):
    """OSError once it isn't: a cable goes before it, and it may have been turned off, or forgotten"""
    if port() != name:
        raise OSError("Bluetooth isn't wanted for that radio now")
    if any(p["allowed"] for p in droid.usb_list()):
        raise OSError("The cable is in")


def near(name, s=25):
    """Waits for the radio that is used to say that it is here, which it does every 0.1 to 0.7 seconds; OSError when it doesn't. (To connect to one that is away, Android would keep the
    whole of its radio at it, again and again, for hours; this listens a quarter of the time.) With another of the paired ones here and that one not, the other is used from now on"""
    if abs(time.time() - settings.get("air_at")) < 30 or droid.ble_trouble():
        return                              # the two have just paired, and are still connected from that: it says nothing of itself meanwhile. Or nothing can be heard (Location is off)
    others, other = {a for a, _ in paired() if "ble:" + a != name}, None
    scan, began = droid.ble_scan(SERVICE, False), time.monotonic()
    looked = began
    try:
        while time.monotonic() - began < (OTHER_S if other else s):
            r = scan.next(500)
            if r is not None and "ble:" + r["address"] == name:
                return
            if r is not None and r["address"] in others:
                other = r["address"]
            if time.monotonic() - looked > 2:
                looked = time.monotonic()
                wanted(name)
    finally:
        scan.stop()
    if other:
        use(other)
        raise OSError("Another radio is near")
    raise OSError("The %s is out of range or switched off" % kind(settings.get("air_name")))


class Air:
    def __init__(self, panel):
        self.tp = panel.tp                  # tropo_pi: what the bridge says, and what it is asked
        self.lock = threading.Lock()
        self.doing = None                   # "looking", "pairing" or None
        self.step = self.error = None
        self.heard = {}                     # address -> {"name", "rssi"}: the radios of the last look
        self.looked = 0.0

    # --- What the bridge knows ---

    def _bridge(self):
        return self.tp.bridge_status()

    def _cabled(self):
        """The radio that is on the cable, as its settings have it: {"on", "up", "name", "addr", "code"...}; {} for one whose firmware has no Bluetooth; None: there is none"""
        b = self._bridge()
        board, gps = b.get("board") or {}, b.get("gps") or {}
        if not board.get("on") or board.get("name") not in HAVE or is_air(gps.get("port")) or not board.get("settings"):
            return None
        return board["settings"].get("bt") or {}

    def _kind(self):
        """What to call the one that is on the cable"""
        return {"T-DECK": "T-Deck"}.get((self._bridge().get("board") or {}).get("name"), "T-Beam")

    def view(self):
        s, b = settings.all(), self._bridge()
        gps, cabled = b.get("gps") or {}, self._cabled()
        by = is_air(b.get("cable"))
        return {"address": s["air"] or None, "name": s["air_name"] or None, "kind": kind(s["air_name"]), "on": s["air_on"], "trouble": droid.ble_trouble(),
                "paired": [{"address": a, "name": n} for a, n in paired()],
                "open": by, "there": by and gps.get("state") in ("connected", "copying", "up to date"),
                "why": b.get("cable_error") if not by else None,
                "cable": None if cabled is None else {"kind": self._kind(), "bt": bool(cabled), "up": bool(cabled.get("up")), "on": bool(cabled.get("on")),
                                                      "same": bool(cabled) and cabled.get("addr") in [a for a, _ in paired()],
                                                      "crashed": bool(cabled.get("crashed"))},        # (twice in a row with its Bluetooth on: it leaves it off then)
                "doing": self.doing, "step": self.step, "error": self.error, "looked": self.looked,
                "heard": sorted(({"address": a, "name": h["name"], "rssi": h["rssi"]} for a, h in self.heard.items()), key=lambda h: -(h["rssi"] or -999))}

    # --- What is done ---

    def start(self, what, *a):
        with self.lock:
            if self.doing:
                raise ValueError("Still busy. Wait a moment")
            t = droid.ble_trouble()
            if t:
                raise ValueError(t)
            self.doing, self.step, self.error = "looking" if what == self.look else "pairing", None, None

        def run():
            try:
                what(*a)
            except (OSError, ValueError) as e:
                self.error = str(e)
            except Exception as e:
                traceback.print_exc()
                self.error = str(e) or type(e).__name__
            finally:
                self.doing = self.step = None
        threading.Thread(target=run, daemon=True, name="air").start()

    def look(self):
        """The radios that are about: listened for, closely"""
        self.heard = {}
        scan, end = droid.ble_scan(SERVICE, True), time.monotonic() + LOOK_S
        try:
            while time.monotonic() < end:
                r = scan.next(500)
                if r is None:
                    continue
                a, was = r["address"], self.heard.get(r["address"])
                if was or SERVICE in [str(s).lower() for s in r["services"]]:
                    self.heard = dict(self.heard, **{a: {"name": r["local"] or r["name"] or (was or {}).get("name") or "LilyGO radio", "rssi": r["rssi"]}})
        finally:
            scan.stop()
            self.looked = time.time()
        if not self.heard:
            self.error = "No radio found. Check that its Bluetooth is on and that nothing else is connected to it"

    def _pair(self, address, name, code):
        self.step = "Pairing"
        # (the bridge leaves its Bluetooth port alone meanwhile: there is one connection to a radio at a time)
        on = settings.get("air_on")
        settings.put(air_on=False)
        try:
            time.sleep(1 if is_air(self._bridge().get("cable")) else 0)
            droid.ble_pair(address, code, PAIR_MS)
        except Exception:
            settings.put(air_on=on)
            raise
        others = [list(x) for x in paired() if x[0] != address]
        settings.put(air=address, air_name=name, air_on=True, air_at=time.time(), airs=[[address, name]] + others[:MOST - 1])
        for a, _ in others[MOST - 1:]:
            droid.ble_unpair(a)
        self.heard = {a: h for a, h in self.heard.items() if a != address}      # (else it is offered for pairing again, once it is out of reach)

    def pair(self, address, code):
        """With one that was heard, and the code that it shows"""
        code = re.sub(r"\D", "", str(code or ""))
        if len(code) != 6:
            raise ValueError("The code is six digits")
        self._pair(address, (self.heard.get(address) or {}).get("name") or "LilyGO radio", code)

    def pair_by_cable(self):
        """With the one that is on the cable: it is asked for its code there"""
        c = self._cabled()
        if not c:
            raise ValueError("Update the %s's firmware first. This version has no Bluetooth" % self._kind() if c is not None else "The radio isn't connected")
        self.step = "Getting its code"
        self._ask(dict({} if c.get("on") else {"bt_on": True}, bt_pair=True))
        end = time.monotonic() + 15
        while not ((self._cabled() or {}).get("code") and (self._cabled() or {}).get("addr")):
            if time.monotonic() > end:
                raise ValueError("The %s didn't send its code" % self._kind())
            time.sleep(0.3)
        c = self._cabled()
        # Heard first: Android has to know what kind of an address it is
        self.step = "Searching"
        self.look_for(c["addr"])
        self._pair(c["addr"], c["name"], c["code"])

    def look_for(self, address):
        scan, end = droid.ble_scan(SERVICE, True), time.monotonic() + LOOK_S
        try:
            while time.monotonic() < end:
                r = scan.next(500)
                if r is not None and r["address"] == address:
                    return
        finally:
            scan.stop()
        raise OSError("The tablet can't find the radio's Bluetooth")

    def _ask(self, new):
        with self.tp.pkt_lock:
            self.tp.pkt().add_cmd("board_set", new)

    def forget(self, address=None):
        """That one, or the one in use; the next of them is used then"""
        a = address or settings.get("air")
        left = [x for x in paired() if x[0] != a]
        first = next((x for x in left if x[0] == settings.get("air")), left[0] if left else ("", ""))
        settings.put(air=first[0], air_name=first[1], air_on=True, air_at=0.0, airs=[list(x) for x in left])
        if a:
            droid.ble_unpair(a)
        self.error = None

    def use(self, address):
        use(address)
        settings.put(air_on=True)
        self.error = None
