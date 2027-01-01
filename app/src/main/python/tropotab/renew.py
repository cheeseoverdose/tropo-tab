# renew.py - new firmware for a T-Beam Supreme or a T-Deck by Bluetooth, in the bridge's process, which has the connection to it. The panel (boards.py) leaves the program in a file and
# asks for it ("board_prog"); here it goes to the radio a piece at a time, beside all else that is asked of it (the firmware's docs/cable.md, PROGRAM), and the bridge's status says how
# far it is ("prog"). The radio keeps what it runs until the new one is there whole. Where the two lose each other it goes on from there once they have found each other again.
#
# And the same radios switched off from here, by either way ("board_off"; docs/cable.md, BOARD): the radio answers how it is switched on again, which only its own button can do, and is
# off a second later. The bridge's status has that ("off") until it is back.

import hashlib
import struct
import time

PROGRAM, FEATURE = 0x71, "PROGRAM"
B_OFF, CAN_OFF = 5, "POWER_OFF"        # (one of the radio's BOARD)
B_BEGIN, B_DATA, B_END = 1, 2, 3
PIECE = 976                             # with what is round it, two of Bluetooth's packets
TURN_S = 0.4                            # so long at a time, then the others that want something of the radio have their turn


def adds(radio_lily):
    """The Pi's own part for such a radio, with this beside its settings"""

    class Control(radio_lily.Control):
        prog = None                     # {"job", "board", "version", "layout", "bytes", "id", "at", "sent"}
        how = None                      # {"job", "state": waiting, sending, restarting, done or error, "done", "size", "error"}
        takes = begun = can = False
        off = None                      # {"t": when it was asked to switch itself off, "state": asked, done or error, "says": how it is switched on again, or why it isn't off}

        def reset(self, radio, features=None, about=None):
            self.takes, self.begun = radio is not None and FEATURE in (features or []), False
            self.can = radio is not None and CAN_OFF in (features or [])
            if radio is not None:
                self.off = None
            p = self.prog
            if radio is not None and p is not None and p["sent"]:       # (it has started again)
                self._over(None if (about or {}).get("firmware") == p["version"] else "The new firmware didn't start, so the radio went back to the one it had")
            super().reset(radio, features, about)
            self._tell()

        def command(self, kind, arg):
            if kind == "board_off":
                self.off = {"t": (arg or {}).get("t"), "state": "asked" if self.can else "error", "says": None if self.can else "The radio isn't connected"}
                return self._tell()
            if kind != "board_prog":
                return super().command(kind, arg)
            self.begun = False
            if not arg:                         # (what the radio has of it stays there: the next time it goes on from that)
                self.prog = self.how = None
            else:
                with open(arg["file"], "rb") as f:
                    b = f.read()
                self.prog = dict({k: arg[k] for k in ("job", "board", "version", "layout")}, bytes=b, id=hashlib.sha256(b).digest()[:8], at=0, sent=False)
                self.how = {"job": arg["job"], "state": "waiting", "done": 0, "size": len(b), "error": None}
            self._tell()

        def _goes(self):
            return self.radio is not None and self.off is not None and self.off["state"] == "asked"

        def _switch_off(self):
            try:
                says = self.request(radio_lily.BOARD, bytes([B_OFF])).decode("utf-8", "replace").strip()
                self.off.update(state="done", says=says)
                self.log("The radio switches itself off.", says)
            except self.link_error as ex:
                if self.no_answer is not None and isinstance(ex, self.no_answer):
                    raise
                self.off.update(state="error", says="The radio didn't take it: %s" % ex)
            self._tell()

        def _wants(self):
            return self.radio is not None and self.prog is not None and not self.prog["sent"]

        def busy(self):
            return super().busy() or self._wants() or self._goes()

        def due(self, now):
            return super().due(now) or self._wants() or self._goes()

        def step(self, now):
            if self._goes():
                return self._switch_off()
            if not self._wants() or self.hello or self.asks or self.settings is None or now >= self.next_state:
                return super().step(now)
            try:
                self._send()
            except self.link_error as ex:
                if self.no_answer is not None and isinstance(ex, self.no_answer):
                    raise                                               # (asked again; and after some of them the bridge looks for the radio anew)
                why = bytes(getattr(ex, "data", None) or b"").decode("utf-8", "replace")
                self._over(why or "The radio didn't take it: %s" % ex)

        def _send(self):
            p = self.prog
            if (self.about or {}).get("board") != p["board"]:
                return self._over("Another radio is connected now")
            if not self.takes:
                return self._over("This radio needs one more install by its cable first. After that it updates by Bluetooth")
            if not self.begun:
                p["at"] = self._got(bytes([B_BEGIN]) + p["id"] + struct.pack("<II", len(p["bytes"]), p["layout"]) + p["board"].encode())
                self.begun = True
            end = self.now() + TURN_S
            while p["at"] < len(p["bytes"]) and self.now() < end:
                p["at"] = self._got(bytes([B_DATA]) + struct.pack("<I", p["at"]) + p["bytes"][p["at"]:p["at"] + PIECE])
            self.how.update(state="sending", done=p["at"])
            if p["at"] >= len(p["bytes"]):
                self.request(PROGRAM, bytes([B_END]))                   # (an answer that got lost: asked once more, and it says the same)
                p["sent"] = True
                self.how.update(state="restarting")
                self.log("New firmware sent: %s, %d bytes" % (p["version"], len(p["bytes"])))
            self._tell()

        def _got(self, what):
            """How much of it the radio has"""
            return struct.unpack_from("<I", self.request(PROGRAM, what), 12)[0]

        def _over(self, error):
            self.how = dict(self.how, state="error" if error else "done", error=error)
            self.prog = None
            self.log("New firmware: %s" % (error or "the radio runs it"))
            self._tell()

        def _tell(self):
            self.status(prog=dict(self.how or {}, takes=self.takes, updated=time.time()), off=dict(self.off or {}, can=self.can))

    radio_lily.Control = Control
