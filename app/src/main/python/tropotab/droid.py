# droid.py - the tablet as the rest of tropotab sees it: plain functions, plain values, and OSError with words for people when
# something doesn't work. On the tablet they are the app's Java classes; the tests put tests/fake_tablet.py in their place
# (TROPOTAB_FAKE), so that everything above this runs on a computer too.

import importlib
import json
import os

from . import standin

FAKE = os.environ.get("TROPOTAB_FAKE")


class _Java:
    """The app's own classes (app/src/main/java/tropo/tab), looked up as they are used"""

    def __init__(self):
        from java import jclass
        self._jclass = jclass
        self._have = {}
        self.context = self.cls("App").context()

    def cls(self, name):
        if name not in self._have:
            self._have[name] = self._jclass("tropo.tab." + name)
        return self._have[name]

    @staticmethod
    def said(e):
        """A Java exception's words"""
        text = None
        try:
            text = e.getMessage()
        except Exception:
            pass
        return str(text or e)


class _Wrap:
    """A Java object whose methods raise OSError, and whose byte arrays come as bytes"""

    def __init__(self, obj):
        self._obj = obj

    def __getattr__(self, name):
        f = getattr(self._obj, name)

        def call(*a):
            return _call(f, *a)
        return call


def _call(f, *a):
    try:
        r = f(*a)
    except Exception as e:
        raise OSError(_Java.said(e)) from None
    if r is not None and type(r).__name__ == "jarray('B')":
        return bytes(r)
    return r


_java = None


def _j(name):
    global _java
    if _java is None:
        _java = _Java()
    return _java.cls(name)


def _ctx():
    _j("App")
    return _java.context


# --- Where the app keeps things -----------------------------------------------------------------------------------------

def files_dir():
    return str(_ctx().getFilesDir().getPath())


def out_dir():
    """What is put here can be given to another app (an update to the installer)"""
    d = os.path.join(str(_ctx().getCacheDir().getPath()), "out")
    os.makedirs(d, exist_ok=True)
    return d


def apk():
    return str(_ctx().getPackageCodePath())


def native_lib():
    """What ctypes opens the C library by"""
    d = os.path.join(str(_ctx().getApplicationInfo().nativeLibraryDir), "libtropotab.so")
    return d if os.path.exists(d) else "libtropotab.so"


# --- The programming cable -------------------------------------------------------------------------------------------------

def usb_list():
    """[{"name", "vid", "pid", "chip", "product", "allowed"}]"""
    return json.loads(str(_call(_j("Usb").list, _ctx()))) + standin.ports(files_dir(), _debug())


def usb_others():
    """What else is on the tablet's USB port, none of which is a cable or a radio to it: [{"vid", "pid", "product"}]"""
    return json.loads(str(_call(_j("Usb").others, _ctx())))


def usb_open(name, baud, bits, stop, parity, dtr=True, rts=True):
    """The cable open, its two control lines as they are to be: .read(n, ms), .write(bytes, ms), .waiting(), .forget(), .drain(),
    .unsent(), .set(baud, bits, stop, parity), .lines(dtr, rts), .close()"""
    if name.startswith("tcp:"):
        return standin.Port(name)
    if name.startswith("ble:"):         # a LilyGO radio without its cable (air.py)
        return _Wrap(_call(_j("BlePort").open, _ctx(), name[4:], 12000))
    return _Wrap(_call(_j("UsbPort").open, _ctx(), name, baud, bits, stop, parity, bool(dtr), bool(rts)))


# --- Bluetooth --------------------------------------------------------------------------------------------------------------

def ble_trouble():
    """What keeps the tablet from looking for Bluetooth devices, in words, or None"""
    t = _call(_j("Ble").trouble, _ctx())
    return None if t is None else str(t)


def ble_pair(address, code, ms):
    """Paired with a radio that shows that code: OSError says why it didn't come to it"""
    _call(_j("Ble").pair, _ctx(), address, code, ms)


def ble_paired(address):
    return bool(_call(_j("Ble").paired, _ctx(), address))


def ble_unpair(address):
    _call(_j("Ble").unpair, _ctx(), address)


class _Scan:
    def __init__(self, obj):
        self._w = _Wrap(obj)

    def next(self, ms):
        r = self._w.next(ms)
        return None if r is None else json.loads(str(r))

    def count(self):
        return int(self._w.count())

    def stop(self):
        self._w.stop()


def ble_scan(service, closely):
    """A look for devices: .next(ms) gives {"address", "name", "local", "services", "rssi"} or None, .count() how many there
    were, .stop(). closely: it listens all the time"""
    return _Scan(_call(_j("Ble$Scan"), _ctx(), service, bool(closely)))


def ble_link(address, ms):
    """A device connected: .connected(), .read(uuid, ms), .close()"""
    return _Wrap(_call(_j("Ble$Link"), _ctx(), address, ms))


# --- Sound --------------------------------------------------------------------------------------------------------------------

def sound_plugged(listening):
    """{"id", "name", "usb"} of what a radio's sound cable is plugged into, or None"""
    r = _call(_j("Sound").plugged, _ctx(), bool(listening))
    return None if r is None else json.loads(str(r))


def sound_play(wav):
    """A WAV on its way out: .ended(ms), .stop(), .error()"""
    return _Wrap(_call(_j("Sound$Play"), _ctx(), wav))


def sound_listen(rate):
    """What comes in: .read(bytes), .stop()"""
    return _Wrap(_call(_j("Sound$Listen"), _ctx(), rate))


def media_sound(path, most_s):
    """A recording's sound as Android reads it: (its rate, 16-bit samples of one channel as bytes)"""
    p = _call(_j("Media").sound, path, int(most_s))
    return int(p.rate), bytes(p.data)


# --- PDFs, the camera ----------------------------------------------------------------------------------------------------------

def pdf_pages(path):
    return int(_call(_j("Media").pages, path))


def pdf_page(path, page, dpi, most, png):
    _call(_j("Media").page, path, int(page), int(dpi), int(most), png)


def cam_find(front):
    """The number of the camera that looks away from the screen (or at who holds it), or -1"""
    return int(_call(_j("Cam").find, bool(front)))


def cam_open(number, live, still):
    """The camera open: .live(ms, quality), .photo(), .close()"""
    return _Wrap(_call(_j("Cam"), _ctx(), int(number), int(live), int(still)))


def star_cams():
    """What each camera can do when it is set by hand (Stars.java)"""
    return json.loads(str(_call(_j("Stars").cameras, _ctx())))


def star_open(which):
    """That camera looking on, and the tilt chip read: .set(ns, iso, near), .look(path, frames, ms), .now(ms), .close()"""
    return _Wrap(_call(_j("Stars"), _ctx(), str(which)))


# --- The tablet itself -----------------------------------------------------------------------------------------------------------

def now():
    return json.loads(str(_call(_j("Tablet").now, _ctx())))


def about():
    return json.loads(str(_call(_j("Tablet").about, _ctx())))


_is = {}


def _debug():
    """Whether this is a debug build of the app"""
    if "debug" not in _is:
        _is["debug"] = bool(about().get("debug"))
    return _is["debug"]


def everybody():
    """Where a packet for everybody on the Wi-Fi goes: [address]"""
    return json.loads(str(_call(_j("Tablet").everybody)))


def network():
    """{"online", "free", "wifi", "gateway"}"""
    return json.loads(str(_call(_j("Tablet").network, _ctx())))


def gps_want(ms):
    """The tablet's own satellite receiver on for so long from now"""
    _call(_j("Gps").want, _ctx(), int(ms))


def gps_state():
    """What it hears and says (Gps.java)"""
    return json.loads(str(_call(_j("Gps").state, _ctx())))


def cards():
    """The memory cards the app may read: [{"path", "name", "usb", "own": the folder on it that the app may write in}]"""
    return json.loads(str(_call(_j("Tablet").cards, _ctx())))


def program_start(name):
    """The bridge ("bridge") or the SSTV receiver ("sstv") wanted, in a process of its own"""
    return bool(_call(_j("Programs").start, _ctx(), name))


def program_stop(name):
    """... and not wanted, its process gone when this returns: whether it has"""
    return bool(_call(_j("Programs").stop, _ctx(), name))


def program_wanted(name):
    return bool(_call(_j("Programs").wanted, name))


def panel_ready(address, key):
    _call(_j("PanelService").ready, address, key)


def panel_doing(text):
    _call(_j("PanelService").doing, text)


def panel_state(text, busy, stay, lily=False, drop=False, by_air=False):
    """What the notification says; whether something is under way; whether the app is to stay on; whether it is a LilyGO radio
    that is on the cable, which nothing on that cable can key; whether a Kestrel DROP is about, or a radio is to be looked
    for, so that the tablet is to wake now and then; whether a radio is connected by Bluetooth, which keeps it awake as a cable does"""
    _call(_j("PanelService").state, text, bool(busy), bool(stay), bool(lily), bool(drop), bool(by_air))


def at_boot(yes=None):
    """Whether Tropo Tab starts with the tablet; yes: set"""
    p = _ctx().getSharedPreferences("tab", 0)
    if yes is not None:
        p.edit().putBoolean("at_boot", bool(yes)).commit()
    return bool(p.getBoolean("at_boot", False))


def screen(most):
    """What Tropo has on the tablet's screen now, as a JPEG no longer on a side than most. OSError: it isn't in front"""
    return _call(_j("Recorder").glance, most)


def quit():
    _call(_j("PanelService").quit, _ctx())


# --- The whole tablet, where Tropo has it to itself (Owner.java, and Tropo OS: os/) ------------------------------------------------

def owner():
    return bool(_call(_j("Owner").has, _ctx()))


def give_back():
    _call(_j("Owner").giveBack, _ctx())


def install(name):
    """An update in out_dir() put in without questions; when it works this app ends, and the new one starts"""
    _call(_j("Install").now, _ctx(), name)


def controls():
    """{"bright", "off_s", "turn", "media", "warnings", "now", "auto_time", "zone", "zone_name", "zone_h", "bluetooth", "owner",
    "os": {"version", "base"} or null}"""
    return json.loads(str(_call(_j("Controls").state, _ctx())))


def control(what, value):
    _call(_j("Controls").set, _ctx(), what, value)


def clock_from_radio(t):
    """The tablet's clock to this Unix time, where it has none from the internet: whether it took it"""
    return bool(_call(_j("Controls").fromRadio, _ctx(), int(t * 1000)))


def power(what):
    """restart, off, or again (Tropo to have the tablet from its next start on, which this is)"""
    _call(getattr(_j("Controls"), what), _ctx())


def wifi(look):
    """How the Wi-Fi is, and what there is near (Wifi.java); look: have it look round"""
    return json.loads(str(_call(_j("Wifi").state, _ctx(), bool(look))))


def wifi_power(on):
    _call(_j("Wifi").power, _ctx(), bool(on))


def wifi_join(name, password):
    _call(_j("Wifi").join, _ctx(), name, password)


def wifi_forget(name):
    _call(_j("Wifi").forget, _ctx(), name)


if FAKE:
    _fake = importlib.import_module(FAKE)
    globals().update({k: getattr(_fake, k) for k in dir(_fake) if not k.startswith("_") and callable(getattr(_fake, k))})
