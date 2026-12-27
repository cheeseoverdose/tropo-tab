#!/usr/bin/env python3
# stand_in_radio.py - a DM-32UV running Tropo, for the tests: Tropo Pi's fake_radio.py (RadioFoundry's cpsSim: the codeplug and
# its fast protocol) with the firmware's own navigation behind it too (navSim: a walk on the Hakarimata Range, its track, its
# waypoints and the fix, which goes on walking). On a pseudo-terminal, or over the network for an app on an emulator:
#
#   python3 tests/stand_in_radio.py --firmware ../tropo --port 5600
#
# Needs a Tropo checkout with both built: make -C tests/host cpsSim navSim

import argparse
import hashlib
import os
import re
import socket
import subprocess
import sys
import threading
import time
import tty

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tropo-pi", "tests"))
from fake_radio import FakeRadio  # noqa: E402

NAV = 0x29
PORT = 5600             # (an emulator has 5554 and 5555 for itself)


class StandIn(FakeRadio):
    def __init__(self, firmware, seconds=1500, walks=True):
        host = os.path.join(firmware, "tests", "host")
        self.nav = subprocess.Popen([os.path.join(host, "navSim"), str(seconds)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, bufsize=0)
        super().__init__(os.path.join(host, "cpsSim"), features="FM,DMR,CPS_FAST,HOSTLINK,DEBUGLINK,NAV,NAV_FORGET")
        self.lines = []
        threading.Thread(target=self._from_nav, daemon=True).start()
        if walks:
            threading.Thread(target=self._walk, daemon=True).start()

    def _from_nav(self):
        while not self.stopped:
            data = os.read(self.nav.stdout.fileno(), 4096)
            if not data:
                return
            self._send(data)

    def _walk(self):
        """On it goes: a fresh fix, and new points now and then"""
        while not self.stopped:
            time.sleep(4)
            try:
                self.nav.stdin.write(b"$SIM,walk,20\r\n")
            except (OSError, ValueError):
                return

    def _to_sim(self, data):
        if len(data) > 2 and data[:2] == b"\xA5\x5A" and data[2] == NAV:
            self.nav.stdin.write(data)
            return
        if data[:1] == b"$":
            self.lines.append(data.decode("latin-1").strip())       # the weather, as the bridge sends it
            return
        super()._to_sim(data)

    def close(self):
        super().close()
        try:
            self.nav.stdin.close()
        except OSError:
            pass
        self.nav.kill()
        self.nav.wait(5)


class Loads:
    """That radio with a program flash as well, so that firmware can be installed on it without keys, as over a real cable: the
    debug link's STUB command takes the loader into its memory, and from there on it is the loader's own simulated radio
    (RadioFoundry's stub/stubtool.py), till the loader restarts it. Which version it then says it runs goes by what is in the
    flash: .builds is {what the image's SHA-256 is: its commit}."""

    SPAN = (0x17000, 0x18000)           # the memory a DM-32UV offers the loader

    def __init__(self, firmware, **kw):
        sys.path.insert(0, os.path.join(firmware, "stub"))
        import stubtool
        self.st, self.radio, self.builds = stubtool, StandIn(firmware, **kw), {}
        self.lines = self.radio.lines
        self.flash = {"progmem": bytes(range(251)) * 4177 + bytes(149), "q128": b"\xFF" * (1 << 24)}
        assert len(self.flash["progmem"]) == 1 << 20
        self.enter, self.loader, self.restarts, self.lock = stubtool.FakeRFoundry(self.SPAN), None, 0, threading.Lock()
        self.fd = os.open(self.radio.port, os.O_RDWR | os.O_NOCTTY)
        self.master, self.slave = os.openpty()
        tty.setraw(self.slave)
        self.port, self.stopped = os.ttyname(self.slave), False
        threading.Thread(target=self._host, daemon=True).start()
        threading.Thread(target=self._radio, daemon=True).start()

    def _send(self, data):
        with self.lock:
            while data:
                data = data[os.write(self.master, data):]

    def _radio(self):
        """What the radio says, while it runs"""
        while not self.stopped:
            try:
                data = os.read(self.fd, 4096)
            except OSError:
                return
            if self.loader is None:
                self._send(data)

    def _host(self):
        buf = bytearray()
        while not self.stopped:
            try:
                buf += os.read(self.master, 4096)
            except OSError:
                return
            if self.loader is None:
                self._running(buf)
            else:
                self.loader.write(bytes(buf))
                del buf[:]
                out = self.loader.read(1 << 20)
                if out:
                    self._send(out)
                if self.loader.mem.get(self.st.SYS_SOFT_RSTN) == 0:
                    self._restarted()

    def _running(self, buf):
        """The firmware's: STUB is taken here, the rest is the radio's"""
        while buf:
            i = buf.find(b"\xA5\x5A")
            if i:
                n = i if i > 0 else len(buf) - (buf[-1:] == b"\xA5")
                if n:
                    os.write(self.fd, bytes(buf[:n]))
                    del buf[:n]
                if i < 0:
                    return
                continue
            n = 8 + (buf[4] | buf[5] << 8) if len(buf) >= 6 else 0
            if not n or len(buf) < n:
                return
            f = bytes(buf[:n])
            del buf[:n]
            if f[2] != self.st.DL_STUB:
                os.write(self.fd, f)
                continue
            self.enter.write(f)
            self._send(self.enter.read(4096))
            if self.enter.entered:
                base, image = self.SPAN[0], bytes(self.enter.mem[:self.enter.total])
                r = self.st.FakeRadio(self.flash, load=base)
                r.out, r.running, r.write_op, r.loaded = bytearray(), True, True, bytearray(image)
                r.univ = {"run": base, "end": base + 0x6000, "board": 0, "flags": 0, "honor": True}
                r.mem[self.st.SYS_SOFT_RSTN] = 1
                self.loader, self.enter = r, self.st.FakeRFoundry(self.SPAN)
                return

    def _restarted(self):
        time.sleep(1.5)                                     # (the boot ROM's window, and the start)
        app = self.flash["progmem"][self.st.APP_START:]
        for sha, (size, git) in self.builds.items():
            if hashlib.sha256(app[:size]).hexdigest() == sha:
                self.radio.version = re.sub(rb"git=\w+", b"git=" + git.encode(), self.radio.version)
        self.restarts += 1
        self.loader = None

    def close(self):
        self.stopped = True
        self.radio.close()
        for fd in (self.master, self.slave, self.fd):
            try:
                os.close(fd)
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def listen(port, host="0.0.0.0"):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(4)
    print("A simulated DM-32UV at port %d" % s.getsockname()[1], flush=True)
    return s


def serve(radio, s):
    """The radio over the network: a connection is a cable plugged in"""
    while True:
        c, who = s.accept()
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        fd = os.open(radio.port, os.O_RDWR | os.O_NOCTTY)
        over = threading.Event()

        def out(c=c, fd=fd, over=over):
            import select
            while not over.is_set():
                if select.select([fd], [], [], 0.2)[0]:
                    try:
                        c.sendall(os.read(fd, 4096))
                    except OSError:
                        break
        t = threading.Thread(target=out, daemon=True)
        t.start()
        while True:
            try:
                data = c.recv(4096)
            except OSError:
                data = b""
            if not data:
                break
            os.write(fd, data)
        over.set()
        t.join(2)
        os.close(fd)
        c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firmware", default=os.environ.get("RFOUNDRY_CHECKOUT", os.path.join(HERE, "..", "..", "tropo")))
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args()
    with Loads(a.firmware) as radio:
        serve(radio, listen(a.port))


if __name__ == "__main__":
    main()
