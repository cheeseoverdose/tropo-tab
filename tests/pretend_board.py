# pretend_board.py - a T-Beam or a T-Deck on the cable that isn't there, for the tests of what puts Tropo on one (tropotab/boards.py, esp32.py): a chip with a flash, whose ROM
# has the program that writes it. The two lines of its port start it in that, as a real one's do (they are read from what tests/fake_tablet.py writes down of them), and with Tropo
# in its flash it answers as Tropo does (Tropo Pi's fake_lily.py). Shop is GitHub with a release of the firmware.

import hashlib
import json
import os
import random
import struct
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tropo-pi", "tests"))
import fake_lily  # noqa: E402

MB = 1 << 20
PARTS = (("nvs", 1, 2, 0x9000, 0x6000), ("phy_init", 1, 1, 0xF000, 0x1000), ("factory", 0, 0, 0x10000, 0x300000), ("nav", 1, 0x40, 0x310000, 0x200000), ("store", 1, 0x81, 0x510000, 0x2F0000))


def image(version, size=150000, mb=8, seed=1, chip=9):
    """What ESP-IDF's merge-bin makes of a build: its starter, the table of the flash's parts, the program; nothing between them"""
    dice = random.Random(seed)
    some = lambda n: b"".join(bytes([dice.randrange(256)]) * dice.randrange(1, 6) for _ in range(n))[:n]                        # noqa: E731
    head = bytes([0xE9, 3, 2, {4: 2, 8: 3, 16: 4}[mb] << 4]) + bytes(8) + struct.pack("<H", chip) + bytes(10)
    table = b"".join(struct.pack("<HBBII16sI", 0x50AA, kind, sub, at, n, name.encode(), 0) for name, kind, sub, at, n in PARTS)
    desc = struct.pack("<III4x32s32s", 0xABCD5432, 0, 0, version.encode(), b"tropo_deck").ljust(256, b"\0")
    b = bytearray(b"\xff" * (0x10000 + size))
    b[:20000], b[0x8000:0x8000 + len(table)], b[0x10000:] = (head + some(20000))[:20000], table, (head + struct.pack("<II", 0x3C000020, size) + desc + some(size))[:size]
    return bytes(b)


class Board(fake_lily.FakeLily):
    """files: the app's folder, for its lines.txt. inside: the MB of flash and of PSRAM in the chip. stays: its lines don't get it into the ROM's program (a person's finger on
    BOOT does: press()). spoil: this many blocks of what is written come wrong into the flash. slow: seconds that it takes over a block"""

    def __init__(self, files, flash=None, inside=(8, 0), stays=False, spoil=0, slow=0, **kw):
        self.files, self.inside, self.stays, self.spoil, self.slow = files, inside, stays, spoil, slow
        self.flash = bytearray(b"\xff" * (8 * MB))
        self.flash[:len(flash or b"")] = flash or b""
        self.regs, self.buf, self.loading, self.log = {}, bytearray(), None, []
        self.loader = self.by_button = False
        self.dead = True
        super().__init__(**kw)
        self.board = kw.get("board", "T-BEAM-SUPREME")
        self.start(False)
        threading.Thread(target=self._watch, daemon=True).start()

    def usb(self, **kw):
        return dict({"name": self.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}, **kw)

    # --- How it starts ---

    def start(self, loader, by_button=False):
        self.loader, self.by_button, self.regs, self.buf = loader, by_button, {}, bytearray()
        self.log.append("loader" if loader else "program")
        at = self.flash.find(struct.pack("<I", 0xABCD5432), 0x10020, 0x10024)
        self.runs = bytes(self.flash[at + 16:at + 48]).split(b"\0")[0].decode() if at > 0 and self.flash[0] == 0xE9 else None
        self.dead = loader or self.runs is None
        if self.runs:
            self.version = b"\n".join(b"git=" + self.runs.encode() if x.startswith(b"git=") else x for x in self.version.split(b"\n"))

    def press(self):
        """A finger on BOOT while RST is pressed"""
        self.start(True, by_button=True)

    def _watch(self):
        at, stay, path = 0, False, os.path.join(self.files, "lines.txt")
        while not self.stopped:
            time.sleep(0.003)
            try:
                with open(path) as f:
                    f.seek(at)
                    new = f.read()
            except OSError:
                continue
            whole = new[:new.rfind("\n") + 1]
            at += len(whole)
            for x in whole.splitlines():
                port, dtr, rts = x.split()
                if port != self.port:
                    continue
                if (dtr, rts) == ("0", "0"):
                    stay = False
                elif (dtr, rts) == ("1", "0"):
                    stay = True
                elif (dtr, rts) == ("0", "1"):
                    self.start(stay and not self.stays)

    # --- The program in its ROM ---

    def hears(self, b):
        if not self.loader:
            return b if not self.dead else b""
        self.buf += b
        while True:
            a = self.buf.find(0xC0)
            z = self.buf.find(0xC0, a + 1)
            if a < 0 or z < 0:
                return b""
            f = bytes(self.buf[a + 1:z]).replace(b"\xdb\xdc", b"\xc0").replace(b"\xdb\xdd", b"\xdb")
            del self.buf[:z + (0 if z == a + 1 else 1)]
            if len(f) >= 8 and f[0] == 0 and len(f) - 8 == struct.unpack_from("<H", f, 2)[0]:
                for what, v, data, bad in self.rom(f[1], struct.unpack_from("<I", f, 4)[0], f[8:]):
                    body = data + bytes([bool(bad), bad, 0, 0])
                    out = struct.pack("<BBHI", 1, what, len(body), v) + body
                    os.write(self.master, b"\xc0" + out.replace(b"\xdb", b"\xdb\xdd").replace(b"\xc0", b"\xdb\xdc") + b"\xc0")
                if not self.loader:
                    return b""

    def rom(self, what, check, q):
        w = lambda n: struct.unpack_from("<%dI" % n, q)                                                                          # noqa: E731
        ok = [(what, 0, b"", 0)]
        time.sleep(self.slow * {0x02: 20, 0x11: 1}.get(what, 0))
        if what == 0x08:
            return [(what, 0x20120707, b"", 0)] * 8
        if what == 0x0A:
            return [(what, self.reg(w(1)[0]), b"", 0)]
        if what == 0x09:
            at, v, mask, _ = w(4)
            self.regs[at] = self.reg(at) & ~mask & 0xFFFFFFFF | v & mask
            if at == 0x60008098 and v >> 31:                        # its watchdog, on: the whole chip starts again
                threading.Timer(0.03, self.start, (False,)).start()
            return ok
        if what in (0x0B, 0x0D):
            self.size = w(6)[1] if what == 0x0B else None
            return ok
        if what == 0x02:
            n, blocks, _, at, _ = w(5)
            self.log.append(("erased", at, n))
            self.flash[at:at + n] = b"\xff" * n
            return ok
        if what == 0x10:
            n, blocks, size, at, _ = w(5)
            self.loading = [at, n, blocks, b"", 0]
            self.flash[at:at + n] = b"\xff" * n
            return ok
        if what == 0x11:
            n, k, _, _ = w(4)
            b, c = q[16:], 0xEF
            for x in b:
                c ^= x
            L = self.loading
            if c != check or len(b) != n or L is None or k != L[4]:
                return [(what, 0, b"", 7)]
            L[3], L[4] = L[3] + b, k + 1
            if L[4] == L[2]:
                data = bytearray(zlib.decompress(L[3]))
                if len(data) != L[1]:
                    return [(what, 0, b"", 11)]
                if self.spoil:
                    self.spoil -= 1
                    data[len(data) // 2] ^= 1
                self.flash[L[0]:L[0] + L[1]] = data
                self.log.append(("wrote", L[0], L[1]))
            return ok
        if what == 0x13:
            at, n, _, _ = w(4)
            return [(what, 0, hashlib.md5(self.flash[at:at + n]).hexdigest().encode(), 0)]
        return [(what, 0, b"", 5)]

    def reg(self, at):
        inside = {8: 1, 4: 2, 0: 0}[self.inside[0]] << 27, {8: 1, 2: 2, 0: 0}[self.inside[1]] << 3
        fuses = {0x60007044: 0xDDEEFF01, 0x60007048: 0xAABB, 0x60007050: inside[0], 0x60007054: inside[1]}
        return self.regs.get(at, {0x40001000: 9, 0x60004038: 0 if self.by_button else 8, **fuses}.get(at, 0))


class Shop:
    """GitHub, with the newest release: .put({file: bytes}, sha, subject); .down: it doesn't answer; .asked"""

    def __init__(self):
        self.files, self.sha, self.subject, self.down, self.asked, self.spoilt = {}, "0" * 40, "", False, [], False
        shop = self

        class One(BaseHTTPRequestHandler):
            def do_GET(self):
                shop.asked.append(self.path)
                if self.path == "/latest" and not shop.down:
                    at = "http://127.0.0.1:%d/file/" % shop.server.server_port
                    b = json.dumps({"tag_name": "v7", "name": "Tropo Deck and Tropo Beam 1.7", "target_commitish": shop.sha, "published_at": "2026-12-29T07:00:00Z", "body": shop.subject + "\n\nMore of it.",
                                    "assets": [{"name": n, "size": len(f), "browser_download_url": at + n, "digest": "sha256:" + hashlib.sha256(f).hexdigest()} for n, f in shop.files.items()]}).encode()
                elif self.path.startswith("/file/") and not shop.down:
                    b = shop.files[self.path[6:]]
                    b = b[:-1] + b"!" if shop.spoilt else b
                else:
                    self.send_error(503)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), One)
        self.env = {"TROPOTAB_BOARDS": "http://127.0.0.1:%d/latest" % self.server.server_port}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def put(self, files, sha, subject):
        self.files, self.sha, self.subject = files, sha, subject

    def close(self):
        self.server.shutdown()
        self.server.server_close()
