# serialport.py - pyserial on a tablet: its Serial opens the programming cable through Android's USB (the app's UsbPort), and
# its list of ports is the cables plugged in. The Pi's bridge, the panel's radio jobs and the firmware's own tools all use
# pyserial's names, so they find the cable here as they do on the Pi. An address (rfc2217://, loop://) still opens as pyserial
# opens it. With no cable in, a T-Beam that is paired by Bluetooth counts as one (air.py).

import threading
import time

import serial
from serial import serialutil
from serial.tools import list_ports, list_ports_common

from . import air, droid

PARITY = {serialutil.PARITY_NONE: 0, serialutil.PARITY_ODD: 1, serialutil.PARITY_EVEN: 2, serialutil.PARITY_MARK: 3,
          serialutil.PARITY_SPACE: 4}
STOP = {serialutil.STOPBITS_ONE: 1, serialutil.STOPBITS_ONE_POINT_FIVE: 3, serialutil.STOPBITS_TWO: 2}
BARE = (0x1A86, 0x55D3)     # a CH343P: what a T-Display P4 has before its processor, and some programming cables have in them
_open = {}                  # the ports open in this process, by name (a radio job that takes too long has its port taken away)
_lock = threading.Lock()


def bare_lines(port):
    """On a T-Display P4 the port's two control lines go straight to its processor, with nothing between: RTS holds it in reset,
    DTR has its BOOT button pressed. So neither is ever put on, whatever the program that opens it would have (they all have
    both on unless they are told). A programming cable does without them"""
    return any(p["name"] == port and (p.get("vid"), p.get("pid")) == BARE for p in droid.usb_list())


class Serial(serialutil.SerialBase):
    """The cable, as serial.Serial is on Linux"""

    _p, _bare = None, False
    drives = False                      # whoever opens it means those two lines: what puts firmware on a T-Display P4 (esp32.py)
    _air, _looked = False, 0.0          # a T-Beam's Bluetooth, and when the cables were last looked at

    def open(self):
        if self._port is None:
            raise serialutil.SerialException("Port must be configured before it can be used.")
        if self.is_open:
            raise serialutil.SerialException("Port is already open.")
        try:
            self._air = air.is_air(self._port)
            self._bare = not self._air and not self.drives and bare_lines(self._port)
            if self._air:
                air.near(self._port)
            self._p = droid.usb_open(self._port, *self._set(), *self._lines())
        except OSError as e:
            raise serialutil.SerialException("could not open port %s: %s" % (self._port, e))
        self.is_open = True
        self._stop = False
        with _lock:
            _open[self._port] = self

    def _set(self):
        return self._baudrate, self._bytesize, STOP[self._stopbits], PARITY[self._parity]

    def _reconfigure_port(self, force_update=False):
        if self._p is not None:
            self._do(self._p.set, *self._set())

    def _do(self, f, *a):
        try:
            return f(*a)
        except OSError as e:
            raise serialutil.SerialException(str(e))

    def _ready(self):
        if not self.is_open or self._p is None:
            raise serialutil.PortNotOpenError()
        if self._air and time.monotonic() - self._looked > 2:
            # A cable goes before it, and it goes when it isn't wanted any more: whoever has the port looks for another then
            self._looked = time.monotonic()
            try:
                air.wanted(self._port)
            except OSError as e:
                self.close()
                raise serialutil.SerialException(str(e))
        return self._p

    def close(self):
        p, self._p = self._p, None
        self.is_open = False
        with _lock:
            if _open.get(self._port) is self:
                del _open[self._port]
        if p is not None:
            p.close()

    @property
    def in_waiting(self):
        return self._do(self._ready().waiting)

    @property
    def out_waiting(self):
        return self._do(self._ready().unsent)

    def read(self, size=1):
        p = self._ready()
        if size <= 0:
            return b""
        if self._timeout is not None:
            return self._do(p.read, size, max(0, int(self._timeout * 1000 + 0.5)))
        out = b""
        while len(out) < size and not self._stop:       # (no end to it but close() and cancel_read())
            out += self._do(self._ready().read, size - len(out), 250)
        self._stop = False
        return out

    def cancel_read(self):
        self._stop = True

    def write(self, data):
        data = serialutil.to_bytes(data)
        if data:
            wait = 5000 if self._write_timeout is None else max(1, int(self._write_timeout * 1000))
            try:
                self._ready().write(data, wait)
            except serialutil.SerialException:
                raise
            except OSError as e:
                if "after" in str(e) and "msec" in str(e):
                    raise serialutil.SerialTimeoutException("Write timeout")
                raise serialutil.SerialException("write failed: %s" % e)
        return len(data)

    def flush(self):
        self._do(self._ready().drain)

    def reset_input_buffer(self):
        self._do(self._ready().forget)

    def reset_output_buffer(self):
        self._ready()

    def _lines(self):
        return (False, False) if self._bare else (self._dtr_state, self._rts_state)

    def _update_dtr_state(self):
        self._do(self._ready().lines, *self._lines())

    _update_rts_state = _update_dtr_state

    def _update_break_state(self):
        pass

    def set_low_latency_mode(self, on):
        pass                    # the app asks an FTDI chip for it as it opens one; the others have no such delay

    @property
    def cts(self):
        return True

    dsr = cts

    @property
    def ri(self):
        return False

    @property
    def cd(self):
        return True


def comports(include_links=False):
    """The cables plugged in that Android lets the app use"""
    out = []
    for p in droid.usb_list():
        if not p["allowed"]:
            continue
        i = list_ports_common.ListPortInfo(p["name"], True)
        i.vid, i.pid, i.product = p["vid"], p["pid"], p["product"] or None
        i.description = p["product"] or p["chip"]
        i.manufacturer = i.serial_number = None
        # "/dev/bus/usb/001/004": the bus and the device on it
        i.location = "-".join(str(int(x)) for x in p["name"].split("#")[0].split("/")[-2:] if x.isdigit()) or None
        i.hwid = i.usb_info()
        out.append(i)
    if not out and air.port():
        i = list_ports_common.ListPortInfo(air.port(), True)
        i.vid, i.pid, i.product = 0x303A, 0x1001, "Bluetooth"
        i.description, i.manufacturer, i.serial_number, i.location, i.hwid = "Bluetooth", None, None, None, "Bluetooth"
        out.append(i)
    return out


def take_away(port):
    """A port closed under whatever still holds it: its next read or write fails"""
    with _lock:
        s = _open.get(port)
    if s is not None:
        s.close()


def install():
    serial.Serial = Serial              # serial_for_url opens a plain name with this too
    list_ports.comports = comports
