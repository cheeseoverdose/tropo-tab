# standin.py - for trying a debug build of the app where there is no radio: a simulated one (tests/stand_in_radio.py) reached
# over the network in place of the cable, by the address in files/stand-in.txt ("10.0.2.2:5600": the computer that an emulator
# runs on). Only a debug build looks for that file; the app that is installed never does.

import os
import socket
import threading
import time


def ports(folder, debug):
    if not debug:
        return []
    try:
        with open(os.path.join(folder, "stand-in.txt")) as f:
            at = f.read().strip()
    except OSError:
        return []
    return [{"name": "tcp:" + at, "vid": 0x1A86, "pid": 0x7523, "chip": "Stand-in", "product": "A radio that is simulated",
             "allowed": True}] if at else []


class Port:
    """What the app's UsbPort is, over a socket"""

    def __init__(self, name):
        host, port = name[4:].rsplit(":", 1)
        self.s = socket.create_connection((host, int(port)), timeout=5)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.s.settimeout(None)
        self.buf, self.gone, self.has = bytearray(), None, threading.Condition()
        threading.Thread(target=self._listen, daemon=True, name="stand-in").start()

    def _listen(self):
        why = "it hung up"
        while True:
            try:
                b = self.s.recv(65536)
            except OSError as e:
                b, why = b"", str(e)
            with self.has:
                if b:
                    self.buf += b
                else:
                    self.gone = "The cable went: " + why
                self.has.notify_all()
            if not b:
                return

    def _take(self, n):
        if not self.buf and self.gone:
            raise OSError(self.gone)
        out = bytes(self.buf[:n])
        del self.buf[:n]
        return out

    def read(self, n, ms):
        end = time.monotonic() + ms / 1000
        with self.has:
            while len(self.buf) < n and not self.gone:
                left = end - time.monotonic()
                if left <= 0 or not self.has.wait(left):
                    break
            return self._take(n)

    def waiting(self):
        with self.has:
            if not self.buf and self.gone:
                raise OSError(self.gone)
            return len(self.buf)

    def forget(self):
        with self.has:
            self.buf.clear()

    def write(self, data, ms):
        self.s.sendall(data)

    def drain(self):
        pass

    def unsent(self):
        return 0

    def set(self, *a):
        pass

    def lines(self, *a):
        pass

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()
