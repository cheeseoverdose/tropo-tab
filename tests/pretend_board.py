# pretend_board.py - a T-Beam, a T-Deck, a T-Display P4 or a T3-S3 on the cable that isn't there, for the tests of what puts Tropo on one (tropotab/boards.py, esp32.py): a chip with a flash, whose ROM
# has the program that writes it. The two lines of its port start it in that, as a real one's do (they are read from what tests/fake_tablet.py writes down of them), and with Tropo
# in its flash it answers as Tropo does (Tropo Pi's fake_lily.py). Shop is GitHub with a release of the firmware.

import functools
import hashlib
import json
import os
import random
import re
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
# ... and with room for two programs, between which an update by Bluetooth goes
TWO = (*PARTS[:2], ("ota_0", 0, 0x10, 0x10000, 0x17E000), ("otadata", 1, 0, 0x18E000, 0x2000), ("ota_1", 0, 0x11, 0x190000, 0x180000), *PARTS[3:])

P4_PARTS = (("nvs", 1, 2, 0x9000, 0x6000), ("phy_init", 1, 1, 0xF000, 0x1000), ("factory", 0, 0, 0x10000, 0x400000), ("web", 1, 0x41, 0x410000, 0x200000), ("nav", 1, 0x40, 0x610000, 0x200000),
            ("store", 1, 0x81, 0x810000, 0x7F0000))
RELAY_PARTS = (("nvs", 1, 2, 0x9000, 0x6000), ("phy_init", 1, 1, 0xF000, 0x1000), ("factory", 0, 0, 0x10000, 0x1F0000), ("store", 1, 0x81, 0x200000, 0x200000))


def image(version, size=150000, mb=8, seed=1, chip=9, revs=(0, 99), parts=None):
    """What ESP-IDF's merge-bin makes of a build: its starter, the table of the flash's parts, the program; nothing between them. A T-Display P4's (chip=18) starts 8 KB in,
    and after its program comes its browser's"""
    dice = random.Random(seed)
    some = lambda n: b"".join(bytes([dice.randrange(256)]) * dice.randrange(1, 6) for _ in range(n))[:n]                        # noqa: E731
    head = bytes([0xE9, 3, 2, {4: 2, 8: 3, 16: 4}[mb] << 4]) + bytes(8) + struct.pack("<HBHH", chip, 0, *revs) + bytes(5)
    table = b"".join(struct.pack("<HBBII16sI", 0x50AA, kind, sub, at, n, name.encode(), 0) for name, kind, sub, at, n in parts or (P4_PARTS if chip == 18 else RELAY_PARTS if mb == 4 else PARTS))
    table += b"\xeb\xeb" + b"\xff" * 14 + hashlib.md5(table).digest()
    desc = struct.pack("<III4x32s32s", 0xABCD5432, 0, 0, version.encode(), b"tropo_deck").ljust(256, b"\0")
    # (the program as ESP-IDF's elf2image writes one: a part of it here, the sum of what is in it, and its SHA-256)
    size &= ~15
    b, at, text = bytearray(b"\xff" * (0x10000 + size)), 0x2000 if chip == 18 else 0, (desc + some(size))[:size - 80]
    app = bytes([0xE9, 1]) + head[2:23] + b"\1" + struct.pack("<II", 0x3C000020, len(text)) + text
    app += bytes(size - 33 - len(app)) + bytes([functools.reduce(lambda a, x: a ^ x, text, 0xEF)])
    b[at:at + 20000], b[0x8000:0x8000 + len(table)], b[0x10000:] = (head + some(20000))[:20000], table, app + hashlib.sha256(app).digest()
    return bytes(b.ljust(0x410000, b"\xff") + some(size // 2) if chip == 18 else b)


class Board(fake_lily.FakeLily):
    """files: the app's folder, for its lines.txt. inside: the MB of flash and of PSRAM in the chip. stays: its lines don't get it into the ROM's program (a person's finger on
    BOOT does: press()). spoil: this many blocks of what is written come wrong into the flash. slow: seconds that it takes over a block"""

    MB, START = 8, 0

    def __init__(self, files, flash=None, inside=(8, 0), stays=False, spoil=0, slow=0, **kw):
        self.files, self.inside, self.stays, self.spoil, self.slow = files, inside, stays, spoil, slow
        self.flash = bytearray(b"\xff" * (self.MB * MB))
        self.flash[:len(flash or b"")] = flash or b""
        self.regs, self.buf, self.loading, self.log = {}, bytearray(), None, []
        self.loader = self.by_button = False
        self.dead = True
        super().__init__(**kw)
        self.start(False)
        threading.Thread(target=self._watch, daemon=True).start()

    def usb(self, **kw):
        return dict({"name": self.port, "vid": 0x303A, "pid": 0x1001, "chip": "CdcAcm", "product": "USB JTAG/serial debug unit"}, **kw)

    # --- How it starts ---

    def start(self, loader, by_button=False):
        self.loader, self.by_button, self.regs, self.buf = loader, by_button, {}, bytearray()
        self.log.append("loader" if loader else "program")
        at = self.flash.find(struct.pack("<I", 0xABCD5432), 0x10020, 0x10024)
        self.runs = bytes(self.flash[at + 16:at + 48]).split(b"\0")[0].decode() if at > 0 and self.flash[self.START] == 0xE9 else None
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
                if port == self.port:
                    stay = self.line(dtr == "1", rts == "1", stay)

    def line(self, dtr, rts, stay):
        """The two lines of an ESP32-S3's own USB port: what they were is what counts"""
        if rts and not dtr:
            self.start(stay and not self.stays)
        return stay if rts else dtr

    # --- The program in its ROM ---

    def hears(self, b):
        if not self.loader:
            return super().hears(b) if not self.dead else b""
        if not self.reads():
            return b""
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
                self.said()
                if not self.loader:
                    return b""

    def reads(self):                    # (whether what comes is anything but rubbish to it)
        return True

    def said(self):
        pass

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


class Relay(Board, fake_lily.FakeRelay):
    """A T3-S3: a chip with 4 MB of flash and 2 of PSRAM in it. Tropo makes it a relay"""

    MB = 4

    def __init__(self, files, **kw):
        super().__init__(files, **{"inside": (4, 2), **kw})


class P4(Board, fake_lily.FakeP4):
    """A T-Display P4. Its lines go straight to the processor: RTS is its reset, DTR its BOOT button. Its port has a speed, and at another one it hears rubbish. rev: the chip's
    (103: 1.3); kind: what the chip says it is; quickest: the speed that its ROM's program goes up to, or 0, it refuses to"""

    MB, START = 16, 0x2000

    def __init__(self, files, rev=103, kind=18, quickest=921600, **kw):
        self.rev, self.kind, self.quickest, self.pressed, self.next_rom = rev, kind, quickest, False, None
        super().__init__(files, **kw)

    def usb(self, **kw):
        return dict({"name": self.port, "vid": 0x1A86, "pid": 0x55D3, "chip": "CdcAcm", "product": "USB Single Serial"}, **kw)

    def line(self, dtr, rts, held):
        if rts:
            self.loader, self.dead = False, True                        # in reset for as long as that is on
        elif held:
            self.start(dtr and not self.stays)
        return rts

    def start(self, loader, by_button=False):
        self.baud, self.next_rom = 115200, None
        super().start(loader, by_button)

    def reads(self):
        return self._same()

    def said(self):
        if self.next_rom:
            self.baud, self.next_rom = self.next_rom, None
            self.bauds.append(self.baud)

    def rom(self, what, check, q):
        if what == 0x14:
            return [(what, 0, bytes(12) + struct.pack("<II", self.kind, 0), 0)]
        if what == 0x0F:
            baud = struct.unpack_from("<I", q)[0]
            if not self.quickest:
                return [(what, 0, b"", 5)]
            self.next_rom = baud if baud <= self.quickest else 1        # (more than it can: nothing is heard any more)
            return [(what, 0, b"", 0)]
        return super().rom(what, check, q)

    def reg(self, at):
        major, minor = divmod(self.rev, 100)
        fuses = {0x5012D044: 0xDDEEFF02, 0x5012D048: 0xAABB, 0x5012D04C: minor | (major & 3) << 4 | (major >> 2) << 23}
        return self.regs.get(at, fuses.get(at, 0))


class Renews:
    """Before one of fake_lily.py's radios: it takes new firmware from a tablet into the other half of its flash and starts with it (the firmware's docs/cable.md, PROGRAM). image: what is
    on it. bad: what comes doesn't start, so the one that was there comes back. deaf: of these requests every so many'th gets no answer. slow: what each takes, in s.
    gone, back: its Bluetooth goes, and comes"""
    PROGRAM, ROOM, AWAY_S = 0x71, 0x17E000, 3

    def __init__(self, image, bad=False, deaf=0, slow=0.01, gone=lambda: None, back=lambda: None, **kw):
        super().__init__(**kw)
        self.bad, self.deaf, self.slow, self.gone, self.back = bad, deaf, slow, gone, back
        self.layout, self.board = zlib.crc32(image[0x8000:0x9000]), re.search(rb"board=([^\n]*)", self.version).group(1).decode()
        self.version = self.version.replace(b"MSG_ALL", b"MSG_ALL,PROGRAM")
        self.begins, self.n = [], 0         # (how much it had of it at each beginning)
        self._none()
        self._runs(image[0x10000:])

    def _none(self):
        self.id, self.size, self.got, self.restarts = bytes(8), 0, bytearray(), False

    def _runs(self, program):
        self.program = bytes(program)
        self.version = re.sub(rb"git=[^\n]*", b"git=" + self.program[0x30:0x50].split(b"\0")[0], self.version)

    def _answer(self, cmd, seq, q):
        if cmd != self.PROGRAM:
            return super()._answer(cmd, seq, q)
        why, self.n = self._takes(q), self.n + 1
        time.sleep(self.slow)
        if self.deaf and self.n % self.deaf == 0:
            return b""
        return fake_lily.frame(cmd | 0x80, seq, b"\7" + why.encode() if why else b"\0" + struct.pack("<IIII8sB", self.ROOM, self.layout, self.size, len(self.got), self.id, 0))

    def _takes(self, q):
        """Why not, or None"""
        if q[0] == 1:
            size, layout = struct.unpack_from("<II", q, 9)
            if q[17:].decode() != self.board:
                return "That is firmware for another radio"
            if layout != self.layout:
                return "This firmware arranges the radio's memory in another way. Install it once by the cable"
            if size > self.ROOM:
                return "This firmware is too large for the radio"
            if q[1:9] != self.id:
                self._none()
                self.id, self.size = q[1:9], size
            self.begins.append(len(self.got))
        elif q[0] == 2:
            if not self.size:
                return "No firmware is on its way"
            if struct.unpack_from("<I", q, 1)[0] == len(self.got):
                self.got += q[5:]
        elif q[0] == 3 and not self.restarts:
            if not self.size or len(self.got) != self.size:
                return "Not all of the firmware has come"
            if hashlib.sha256(self.got[:-32]).digest() != self.got[-32:]:
                self._none()
                return "The firmware came damaged. Nothing was changed. Try again"
            self.restarts = True
            threading.Thread(target=self._again, daemon=True).start()
        elif q[0] == 4:
            self._none()

    def _again(self):
        time.sleep(0.7)
        self.dead = True
        self.gone()
        time.sleep(self.AWAY_S)
        if not self.bad:
            self._runs(self.got)
        self._none()
        self.dead = False
        self.back()


class Shop:
    """GitHub, with the newest release: .put({file: bytes}, sha, subject), and the T-Display P4's: .put_p4(bytes, sha, subject); .down: it doesn't answer; .slow: how long a file takes, in s; .late: how long the answer to what there is takes; .asked"""

    def __init__(self):
        self.files, self.sha, self.subject, self.down, self.asked, self.spoilt, self.p4, self.slow, self.late = {}, "0" * 40, "", False, [], False, None, 0, 0
        shop = self

        class One(BaseHTTPRequestHandler):
            def do_GET(self):
                shop.asked.append(self.path)
                if self.path in ("/latest", "/p4") and not shop.down:
                    time.sleep(shop.late)
                    at, own = "http://127.0.0.1:%d/file/" % shop.server.server_port, self.path == "/p4"
                    if own and shop.p4 is None:
                        self.send_error(404)
                        return
                    files, sha, subject = ({"tropo-p4.bin": shop.p4[0]}, *shop.p4[1:]) if own else (shop.files, shop.sha, shop.subject)
                    b = json.dumps({"tag_name": "p4" if own else "v7", "name": "Tropo P4 1.8" if own else "Tropo Deck and Tropo Beam 1.7", "target_commitish": sha,
                                    "published_at": "2026-12-30T01:00:00Z" if own else "2026-12-29T07:00:00Z", "body": subject + "\n\nMore of it",
                                    "assets": [{"name": n, "size": len(f), "browser_download_url": at + n, "digest": "sha256:" + hashlib.sha256(f).hexdigest()} for n, f in files.items()]}).encode()
                elif self.path.startswith("/file/") and not shop.down:
                    b = shop.p4[0] if self.path[6:] == "tropo-p4.bin" else shop.files[self.path[6:]]
                    b = b[:-1] + b"!" if shop.spoilt else b
                else:
                    self.send_error(503)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                try:
                    for i in range(0, len(b), max(1, len(b) // 20)):
                        self.wfile.write(b[i:i + max(1, len(b) // 20)])
                        time.sleep(shop.slow / 20 if self.path.startswith("/file/") else 0)
                except OSError:             # (stopped)
                    pass

            def log_message(self, *a):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), One)
        self.env = {"TROPOTAB_BOARDS": "http://127.0.0.1:%d/latest" % self.server.server_port, "TROPOTAB_BOARDS_P4": "http://127.0.0.1:%d/p4" % self.server.server_port}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def put(self, files, sha, subject):
        self.files, self.sha, self.subject = files, sha, subject

    def put_p4(self, image, sha, subject):
        self.p4 = image, sha, subject

    def close(self):
        self.server.shutdown()
        self.server.server_close()
