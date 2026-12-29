# air.py - a T-Beam without its cable: the same requests in the same frames, by Bluetooth (the firmware's docs/cable.md, "By Bluetooth"). Java's BlePort carries the bytes, and
# serialport.py makes a port of it, which the Pi's bridge opens as it does a cable: only when there is none in, as the cable is faster and needs no pairing.
#
# The two are paired once. The T-Beam shows six digits while its Bluetooth page is open, and they are typed here; or, with it on the cable, the tablet asks for them down that, and
# nobody types anything. One T-Beam is known at a time.

import re
import threading
import time
import traceback

from . import droid, settings

SERVICE = "383d0001-7ca6-4489-9efd-34e225a795d0"
LOOK_S, PAIR_MS = 12, 40000


def port():
    """The port of the paired T-Beam, while it is wanted: "ble:" and its address; or None"""
    s = settings.all()
    return "ble:" + s["air"] if s["air"] and s["air_on"] else None


def is_air(name):
    return str(name or "").startswith("ble:")


def wanted(name):
    """OSError once it isn't: a cable goes before it, and it may have been turned off, or forgotten"""
    if port() != name:
        raise OSError("Bluetooth isn't wanted for the T-Beam now")
    if any(p["allowed"] for p in droid.usb_list()):
        raise OSError("The cable is in")


def near(name, s=25):
    """Waits for the paired T-Beam to say that it is here, which it does every 0.1 to 0.7 seconds; OSError when it doesn't. (To connect to one that is away, Android would keep the whole
    of its radio at it, again and again, for hours; this listens a quarter of the time.)"""
    if abs(time.time() - settings.get("air_at")) < 30 or droid.ble_trouble():
        return                              # the two have just paired, and are still connected from that: it says nothing of itself meanwhile. Or nothing can be heard (Location is off)
    scan, end, looked = droid.ble_scan(SERVICE, False), time.monotonic() + s, time.monotonic()
    try:
        while time.monotonic() < end:
            r = scan.next(500)
            if r is not None and "ble:" + r["address"] == name:
                return
            if time.monotonic() - looked > 2:
                looked = time.monotonic()
                wanted(name)
    finally:
        scan.stop()
    raise OSError("The T-Beam isn't in reach of Bluetooth, or it is off")


class Air:
    def __init__(self, panel):
        self.tp = panel.tp                  # tropo_pi: what the bridge says, and what it is asked
        self.lock = threading.Lock()
        self.doing = None                   # "looking", "pairing" or None
        self.step = self.error = None
        self.heard = {}                     # address -> {"name", "rssi"}: the T-Beams of the last look
        self.looked = 0.0

    # --- What the bridge knows ---

    def _bridge(self):
        return self.tp.bridge_status()

    def _cabled(self):
        """The T-Beam that is on the cable, as its settings have it: {"on", "up", "name", "addr", "code"...}; {} for one whose firmware has no Bluetooth; None: there is none"""
        b = self._bridge()
        board, gps = b.get("board") or {}, b.get("gps") or {}
        if not board.get("on") or board.get("name") != "T-BEAM-SUPREME" or is_air(gps.get("port")) or not board.get("settings"):
            return None
        return board["settings"].get("bt") or {}

    def view(self):
        s, b = settings.all(), self._bridge()
        gps, cabled = b.get("gps") or {}, self._cabled()
        by = is_air(b.get("cable"))
        return {"address": s["air"] or None, "name": s["air_name"] or None, "on": s["air_on"], "trouble": droid.ble_trouble(),
                "open": by, "there": by and gps.get("state") in ("connected", "copying", "up to date"),
                "why": b.get("cable_error") if not by else None,
                "cable": None if cabled is None else {"bt": bool(cabled), "up": bool(cabled.get("up")), "on": bool(cabled.get("on")), "same": bool(cabled) and cabled.get("addr") == s["air"],
                                                      "crashed": bool(cabled.get("crashed"))},        # (twice in a row with its Bluetooth on: it leaves it off then)
                "doing": self.doing, "step": self.step, "error": self.error, "looked": self.looked,
                "heard": sorted(({"address": a, "name": h["name"], "rssi": h["rssi"]} for a, h in self.heard.items()), key=lambda h: -(h["rssi"] or -999))}

    # --- What is done ---

    def start(self, what, *a):
        with self.lock:
            if self.doing:
                raise ValueError("It is still at it")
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
        """The T-Beams that are about: listened for, closely"""
        self.heard = {}
        scan, end = droid.ble_scan(SERVICE, True), time.monotonic() + LOOK_S
        try:
            while time.monotonic() < end:
                r = scan.next(500)
                if r is None:
                    continue
                a, was = r["address"], self.heard.get(r["address"])
                if was or SERVICE in [str(s).lower() for s in r["services"]]:
                    self.heard = dict(self.heard, **{a: {"name": r["local"] or r["name"] or (was or {}).get("name") or "T-Beam", "rssi": r["rssi"]}})
        finally:
            scan.stop()
            self.looked = time.time()
        if not self.heard:
            self.error = "No T-Beam says that it is here. Its Bluetooth has to be on, and nothing else connected to it"

    def _pair(self, address, name, code):
        self.step = "Pairing"
        # (the bridge leaves its Bluetooth port alone meanwhile: there is one connection to a T-Beam at a time)
        on = settings.get("air_on")
        settings.put(air_on=False)
        try:
            time.sleep(1 if is_air(self._bridge().get("cable")) else 0)
            droid.ble_pair(address, code, PAIR_MS)
        except Exception:
            settings.put(air_on=on)
            raise
        settings.put(air=address, air_name=name, air_on=True, air_at=time.time())

    def pair(self, address, code):
        """With one that was heard, and the code that it shows"""
        code = re.sub(r"\D", "", str(code or ""))
        if len(code) != 6:
            raise ValueError("The code has six digits")
        self._pair(address, (self.heard.get(address) or {}).get("name") or "T-Beam", code)

    def pair_by_cable(self):
        """With the one that is on the cable: it is asked for its code there"""
        c = self._cabled()
        if not c:
            raise ValueError("The T-Beam's firmware is from before Bluetooth: put the newest on it first" if c is not None else "The T-Beam isn't on the cable")
        self.step = "Asking it for a code"
        self._ask(dict({} if c.get("on") else {"bt_on": True}, bt_pair=True))
        end = time.monotonic() + 15
        while not ((self._cabled() or {}).get("code") and (self._cabled() or {}).get("addr")):
            if time.monotonic() > end:
                raise ValueError("The T-Beam gave no code")
            time.sleep(0.3)
        c = self._cabled()
        # Heard first: Android has to know what kind of an address it is
        self.step = "Looking for it"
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
        raise OSError("The tablet doesn't hear the T-Beam's Bluetooth")

    def _ask(self, new):
        with self.tp.pkt_lock:
            self.tp.pkt().add_cmd("board_set", new)

    def forget(self):
        a = settings.get("air")
        settings.put(air="", air_name="", air_on=True, air_at=0.0)
        if a:
            droid.ble_unpair(a)
        self.error = None
