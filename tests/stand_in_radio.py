#!/usr/bin/env python3
# stand_in_radio.py - a DM-32UV running Tropo, for the tests: Tropo Pi's fake_radio.py (RadioFoundry's cpsSim: the codeplug and
# its fast protocol) with the firmware's own navigation behind it too (navSim: a walk on the Hakarimata Range, its track, its
# waypoints and the fix, which goes on walking). On a pseudo-terminal, or over the network for an app on an emulator:
#
#   python3 tests/stand_in_radio.py --firmware ../tropo --port 5555
#
# Needs a Tropo checkout with both built: make -C tests/host cpsSim navSim

import argparse
import os
import socket
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tropo-pi", "tests"))
from fake_radio import FakeRadio  # noqa: E402

NAV = 0x29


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


def serve(radio, port, host="0.0.0.0"):
    """The radio over the network: a connection is a cable plugged in"""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((host, port))
    s.listen(4)
    print("A simulated DM-32UV at port %d" % s.getsockname()[1], flush=True)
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
    ap.add_argument("--port", type=int, default=5555)
    a = ap.parse_args()
    with StandIn(a.firmware) as radio:
        serve(radio, a.port)


if __name__ == "__main__":
    main()
