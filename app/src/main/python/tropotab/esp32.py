# esp32.py - an ESP32's flash written over a cable: what puts Tropo on a LilyGO radio from the tablet (boards.py). The chip has a small program in its
# ROM for that, which is reached whatever is in the flash, and nothing else is needed on it. This is the other end of what that speaks, written from
# Espressif's own description of it (docs.espressif.com: esptool, Serial Protocol; the registers are ESP-IDF's). Two chips: an ESP32-S3, which is on the
# cable itself (Rom), and an ESP32-P4 with a serial port's chip before it (RomP4).
#
# A request is a SLIP frame: 0, what is asked, how long its data are, a checksum of a block of the flash's (else 0), the data. The answer: 1, what was asked, a length, a number, and
# data that end in four bytes, the first of them 0 when it was done.

import hashlib
import struct
import time
import zlib

BEGIN, REG_WRITE, REG_READ, SYNC, SPI_SET, SPI_ATTACH, SPEED, PACKED_BEGIN, PACKED_DATA, MD5, WHO = 0x02, 0x09, 0x0A, 0x08, 0x0B, 0x0D, 0x0F, 0x10, 0x11, 0x13, 0x14
BLOCK, SECTOR = 0x400, 0x1000              # so much in one request; so much is erased at once
S3, P4 = 9, 18                             # Espressif's numbers for the two, as each program for them has it in its head
START = {S3: 0, P4: 0x2000}                # where in the flash what starts the program is
# The ESP32-S3's registers
MAGIC_AT, MAGIC = 0x40001000, 9            # what tells it from its relatives
RTC, FUSES, PINS = 0x60008000, 0x60007000, 0x60004000
WATCH, WATCH_S, WATCH_LOCK, WATCH_KEY = RTC + 0x98, RTC + 0x9C, RTC + 0xB0, 0x50D83AA1
SUPER, SUPER_LOCK, SUPER_KEY = RTC + 0xB4, RTC + 0xB8, 0x8F1D312A
OPTION = RTC + 0x12C                       # bit 0: it is held in this program
STRAPS = PINS + 0x38                       # how its pins were as it started: bit 3, BOOT not pressed
# The ESP32-P4's
P4_FUSES, P4_OPTION = 0x5012D044, 0x50110008                # (bit 2 of the second: it is held in this program)
SLOW, FAST = 115200, 921600                # the speeds of its serial port: how it starts, and what it is put up to
WHY = {5: "it doesn't take that", 6: "it couldn't do that", 7: "a block came damaged", 8: "the flash didn't take it", 9: "the flash didn't answer", 10: "too much at once", 11: "a block wouldn't unpack"}


class FlashError(Exception):
    pass


class NoAnswer(FlashError):
    pass


def slip(data):
    return b"\xc0" + data.replace(b"\xdb", b"\xdb\xdd").replace(b"\xc0", b"\xdb\xdc") + b"\xc0"


def parts_of(image):
    """What there is to write of an image of the whole flash: [(where, the bytes)], whole sectors. Those with nothing in them are left out, and with
    them what lies between the parts: the settings of the radio"""
    out = []
    for at in range(0, len(image), SECTOR):
        s = image[at:at + SECTOR]
        if s.count(0xFF) == len(s):
            continue
        s = s.ljust(SECTOR, b"\xff")
        if out and out[-1][0] + len(out[-1][1]) == at:
            out[-1][1].extend(s)
        else:
            out.append((at, bytearray(s)))
    return [(at, bytes(b)) for at, b in out]


def about(image):
    """{"chip": S3 or P4, "version", "project", "flash": MB, "revs": the oldest and the newest of the chip it is for (103: 1.3)} of an image of the whole
    flash, as ESP-IDF writes it into each program. ValueError: it isn't one"""
    app, no = 0x10000, ValueError("That is no firmware for an ESP32")
    if len(image) < app + 0x100 or image[app] != 0xE9 or image[0x8000:0x8002] != b"\xaa\x50" or struct.unpack_from("<I", image, app + 0x20)[0] != 0xABCD5432:
        raise no
    chip, oldest, newest = struct.unpack_from("<HxHH", image, app + 12)
    if chip not in START:
        raise ValueError("That is firmware for another chip")
    if image[START[chip]] != 0xE9:
        raise no
    text = lambda at, n: image[app + 0x20 + at:app + 0x20 + at + n].split(b"\0")[0].decode("utf-8", "replace")               # noqa: E731
    return {"chip": chip, "version": text(16, 32), "project": text(48, 32), "flash": 1 << (image[START[chip] + 3] >> 4), "revs": (oldest, newest)}


def program_of(image):
    """The program alone out of an image of the whole flash: its parts, their sum, and the SHA-256 that it ends with. ValueError: it isn't whole"""
    app, at = image[0x10000:], 24
    for _ in range(app[1]):
        at += 8 + struct.unpack_from("<I", app, at + 4)[0]
    end = at // 16 * 16 + 16
    if app[0] != 0xE9 or app[23] != 1 or hashlib.sha256(app[:end]).digest() != app[end:end + 32]:
        raise ValueError("That firmware is damaged")
    return app[:end + 32]


class Rom:
    """The program in the chip's ROM, at the other end of ser (a pyserial port): an ESP32-S3's"""

    knocked = False                     # it started in there because it was asked to, not by its button

    def __init__(self, ser, log=lambda t: None):
        self.ser, self.log, self.buf = ser, log, bytearray()

    # --- Frames ---

    def _frame(self, until):
        """The next whole frame that comes before then, or None"""
        while True:
            a = self.buf.find(0xC0)
            b = self.buf.find(0xC0, a + 1) if a >= 0 else -1
            if b == a + 1 and a >= 0:                       # (one ends and the next begins)
                del self.buf[:b]
                continue
            if b > 0:
                got = bytes(self.buf[a + 1:b])
                del self.buf[:b + 1]
                return got.replace(b"\xdb\xdc", b"\xc0").replace(b"\xdb\xdd", b"\xdb")
            left = until - time.monotonic()
            if left <= 0:
                return None
            self.ser.timeout = min(left, 0.25)
            self.buf += self.ser.read(max(1, self.ser.in_waiting))
            if len(self.buf) > 1 << 16:                     # (the other end talks, and not to us)
                del self.buf[:-4096]

    def ask(self, what, data=b"", check=0, wait=3.0):
        """(the number, the data without their end) that it answers"""
        self.ser.write(slip(struct.pack("<BBHI", 0, what, len(data), check) + data))
        until = time.monotonic() + wait
        while True:
            f = self._frame(until)
            if f is None:
                raise NoAnswer("The radio doesn't answer")
            if len(f) < 12 or f[0] != 1 or f[1] != what:    # (what is left of another answer, or no frame at all)
                continue
            body = f[8:8 + struct.unpack_from("<H", f, 2)[0]]
            if len(body) < 4:
                continue
            if body[-4]:
                raise FlashError("The radio refused: " + WHY.get(body[-3], "code %d" % body[-3]))
            return struct.unpack_from("<I", f, 4)[0], body[:-4]

    def reg(self, at):
        return self.ask(REG_READ, struct.pack("<I", at))[0]

    def put(self, at, v, mask=0xFFFFFFFF):
        self.ask(REG_WRITE, struct.pack("<IIII", at, v, mask, 0))

    # --- Into it, and out again ---

    def knock(self):
        """The two lines of its USB port as they have to go for the chip to start again in its ROM's program"""
        s = self.ser
        s.rts = False
        s.dtr = False
        time.sleep(0.1)
        s.dtr = True                    # it is to stay in the ROM ...
        time.sleep(0.1)
        s.rts = True
        s.dtr = False                   # ... from the start that this makes
        time.sleep(0.1)
        s.rts = False

    def faster(self):
        """The cable's speed put up, where it has one"""

    def hello(self, wait=1.0):
        """Whether it is there: it answers this eight times over"""
        self.buf.clear()
        try:
            self.ser.reset_input_buffer()
            self.ask(SYNC, b"\x07\x07\x12\x20" + b"\x55" * 32, wait=wait)
        except NoAnswer:
            return False
        end = time.monotonic() + 0.15
        while self._frame(end):
            pass
        return True

    def chip(self):
        """{"mac", "rev", "flash", "psram"}: which one it is, and how many MB of each are in the chip itself. What it is to be left alone by is turned off"""
        if self.reg(MAGIC_AT) != MAGIC:
            raise FlashError("That radio has a different chip")
        w = [self.reg(FUSES + 0x44 + 4 * i) for i in range(6)]
        # The watchdogs that a start by way of USB leaves on would start it anew in the middle of it
        self.put(WATCH_LOCK, WATCH_KEY)
        self.put(WATCH, 0)
        self.put(WATCH_LOCK, 0)
        self.put(SUPER_LOCK, SUPER_KEY)
        self.put(SUPER, 1 << 31, 1 << 31)
        self.put(SUPER_LOCK, 0)
        mac = struct.pack(">HI", w[1] & 0xFFFF, w[0])
        return {"mac": mac.hex(":"), "rev": None, "flash": {1: 8, 2: 4}.get(w[3] >> 27 & 7, 0), "psram": {1: 8, 2: 2, 3: 16, 4: 4}.get((w[4] >> 3 & 3) | (w[5] >> 19 & 1) << 2, 0)}

    def attach(self, mb):
        """Its flash made ready, of so many MB"""
        self.ask(SPI_ATTACH, struct.pack("<II", 0, 0))
        self.ask(SPI_SET, struct.pack("<IIIIII", 0, mb << 20, 0x10000, SECTOR, 0x100, 0xFFFF))

    def erase(self, at, n, wait=None):
        """So much of the flash emptied: it is what a write begins with"""
        self.ask(BEGIN, struct.pack("<IIIII", n, 0, BLOCK, at, 0), wait=wait or 10 + 40 * n / (1 << 20))

    def write(self, at, data, done=lambda n: None):
        """Whole sectors written, packed on their way there; done(how many bytes of data are there)"""
        packed = zlib.compress(data, 9)
        blocks = (len(packed) + BLOCK - 1) // BLOCK
        self.ask(PACKED_BEGIN, struct.pack("<IIIII", len(data), blocks, BLOCK, at, 0), wait=10 + 40 * len(data) / (1 << 20))
        for k in range(blocks):
            b = packed[k * BLOCK:(k + 1) * BLOCK]                               # (the last as short as it is: it unpacks no further than its end)
            check = 0xEF
            for x in b:
                check ^= x
            self.ask(PACKED_DATA, struct.pack("<IIII", len(b), k, 0, 0) + b, check, wait=20)
            done(len(data) * (k + 1) // blocks)

    def same(self, at, data):
        """Whether that is what is in the flash there now, by the chip's own reckoning"""
        got = self.ask(MD5, struct.pack("<IIII", at, len(data), 0, 0), wait=8 + 8 * len(data) / (1 << 20))[1]
        return got.lower() == hashlib.md5(data).hexdigest().encode()

    def restart(self):
        """Out of the ROM's program, into what is in the flash now. True: by itself; False: it was told to stay by its BOOT button, and only its watchdog
        gets it out of that, which may or may not be so. (Then RST does)"""
        by_button = False
        try:
            self.put(OPTION, 0, 1)
            by_button = not self.reg(STRAPS) & 8
        except FlashError:
            pass
        if by_button:
            try:
                self.put(WATCH_LOCK, WATCH_KEY)
                self.put(WATCH_S, 5000)                                         # (some 30 ms)
                self.put(WATCH, 1 << 31 | 5 << 28 | 1 << 8 | 2)                 # on, the whole chip
                self.put(WATCH_LOCK, 0)
            except FlashError:
                pass                                                            # (it was as quick as that)
            time.sleep(0.4)
            return False
        s = self.ser
        s.dtr = False
        s.rts = True
        time.sleep(0.1)
        s.rts = False
        return True


class RomP4(Rom):
    """The same in an ESP32-P4. Before it is a serial port's chip (a T-Display P4's CH343P), which stays on the cable whatever the processor does, and whose
    two lines go straight to the processor: RTS to its reset, DTR to its BOOT button. And its wire has a speed"""

    def knock(self):
        s = self.ser
        s.baudrate = SLOW
        s.dtr = False
        s.rts = True                    # in reset ...
        time.sleep(0.1)
        s.dtr = True                    # ... with BOOT pressed as it comes out of it
        s.rts = False
        time.sleep(0.1)
        s.dtr = False

    def faster(self):
        s = self.ser
        try:
            self.ask(SPEED, struct.pack("<II", FAST, 0))
        except NoAnswer:
            raise
        except FlashError:
            return                      # (it won't: at the speed that it has, then)
        s.baudrate = FAST
        time.sleep(0.05)
        if not (self.hello(0.5) or self.hello(0.5)):
            raise NoAnswer("The radio doesn't answer at the higher speed")

    def chip(self):
        who = self.ask(WHO)[1]
        if len(who) < 16 or struct.unpack_from("<I", who, 12)[0] != P4:
            self._start()
            raise FlashError("That radio has a different chip")
        w = [self.reg(P4_FUSES + 4 * i) for i in range(3)]
        mac = struct.pack(">HI", w[1] & 0xFFFF, w[0])
        return {"mac": mac.hex(":"), "rev": 100 * ((w[2] >> 23 & 1) << 2 | w[2] >> 4 & 3) + (w[2] & 15), "flash": 0, "psram": 0}

    def _start(self):
        s = self.ser
        s.dtr = False
        s.rts = True
        time.sleep(0.1)
        s.rts = False

    def restart(self):
        s = self.ser
        try:
            self.put(P4_OPTION, 0, 4)
        except FlashError:
            pass
        self._start()
        if self.knocked:
            return True                 # (the lines reach it, then)
        s.baudrate = SLOW
        time.sleep(0.4)
        return not self.hello(0.4)      # (it may be in there still: then its own Reset button does)
