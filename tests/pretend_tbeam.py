#!/usr/bin/env python3
# pretend_tbeam.py - a T-Beam Supreme that isn't there, on the air of an Android emulator (the emulator's own pretend Bluetooth, netsim), so that what the tablet does with
# one by Bluetooth can be tried on Android itself. All but the chip is the real thing: the T-Beam's own program on its own Bluetooth stack, built for a computer
# (cheeseoverdose/tropo-deck: host/ble/build.sh), which finds one of the emulator's chips at a TCP port of this. By Google's bumble, a Bluetooth of Python's:
#
#   pip install "bumble[android]==0.0.236"
#   python3 tests/pretend_tbeam.py cable-ble-sim [--transport android-netsim]
#
# It takes a word a line: "stop" and "start" (its power goes, and it is there again with what it kept), and the T-Beam's own: open, close, on, off, forget, view, each answered with a
# line that says how its Bluetooth is. "layout 0123abcd": from its next start on its flash is laid out as in the image whose table of parts has this CRC-32. What the T-Beam says comes
# out as it is. New firmware that it gets is a T-Beam's own, which doesn't run here: it goes away to start again, and is there once more under that one's name.

import argparse
import asyncio
import functools
import os
import sys
import tempfile

from bumble.transport import open_transport

ADDRESS = "7C:DF:A1:12:1A:2B"       # its chip's, the same each time that it is there again


def say(*what):
    print(*what, flush=True)


class Chip:
    """One of the emulator's, for whoever connects to the port: its packets, both ways (H4)"""

    def __init__(self, transport):
        self.w = self.t = None
        self.spec = transport
        if transport.startswith("android-netsim"):
            self.spec += (":" if ":" not in transport else ",") + "name=t-beam"
            from bumble.transport import android_netsim
            android_netsim.Chip = functools.partial(android_netsim.Chip, address=ADDRESS)       # (bumble leaves it to the emulator, which gives each new one another)

    async def listen(self):
        s = await asyncio.start_server(self.host, "127.0.0.1", 0)
        self.port = s.sockets[0].getsockname()[1]

    async def on(self):
        self.t = await open_transport(self.spec)
        self.t.source.set_packet_sink(self)

    async def off(self):
        """It is gone from the air: whoever was connected to it hears nothing more"""
        t, self.t, self.w = self.t, None, None
        await t.close()

    def on_packet(self, packet):
        if self.w:
            self.w.write(packet)

    async def host(self, r, w):
        self.w = w
        try:
            while True:
                kind = await r.readexactly(1)
                h = await r.readexactly(4 if kind == b"\x02" else 3)
                n = h[2] | h[3] << 8 if kind == b"\x02" else h[2]
                b = await r.readexactly(n)
                if self.t:
                    self.t.sink.on_packet(kind + h + b)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        if self.w is w:
            self.w = None


class TBeam:
    def __init__(self, sim, chip, files):
        self.sim, self.chip, self.files, self.p, self.env = sim, chip, files, None, {}

    async def start(self):
        await self.chip.on()
        self.p = await asyncio.create_subprocess_exec(
            self.sim, "--port", os.path.join(self.files, "tty"), "--dir", os.path.join(self.files, "sd"), "--call", "ZL0TST-7", "--air", "0", "--hci", str(self.chip.port),
            "--chip", "0x7CDFA1121A2B", stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, env=dict(os.environ, NVS_FILES=self.files, **self.env))
        asyncio.ensure_future(self.tells(self.p))

    async def tells(self, p):
        while True:
            line = await p.stdout.readline()
            if not line:
                break
            line = line.decode("utf-8", "replace").rstrip("\n")
            say(line)
            if "restarting as " in line:
                self.env["SIM_BUILD"] = line.split("restarting as ")[1].split(",")[0]
        say("ended", await p.wait())
        if p is self.p and "SIM_BUILD" in self.env:
            self.p = None
            await self.chip.off()
            await asyncio.sleep(3)
            await self.start()

    async def stop(self):
        p, self.p = self.p, None
        p.kill()
        await p.wait()
        await self.chip.off()

    async def word(self, w):
        if w == "stop" and self.p:
            await self.stop()
        elif w == "start" and not self.p:
            await self.start()
        elif w.startswith("layout "):
            self.env["SIM_LAYOUT"] = w[7:]
        elif self.p:
            self.p.stdin.write(w.encode() + b"\n")
            await self.p.stdin.drain()
        else:
            say("it is off")


async def main():
    ap = argparse.ArgumentParser(description="A T-Beam Supreme that isn't there, for an Android emulator's Bluetooth")
    ap.add_argument("sim", help="the T-Beam's program, built for this computer")
    ap.add_argument("--transport", default="android-netsim", help="where its chip is, as bumble writes it")
    a = ap.parse_args()
    chip = Chip(a.transport)
    await chip.listen()
    with tempfile.TemporaryDirectory(prefix="pretend-tbeam-") as files:
        t = TBeam(os.path.abspath(a.sim), chip, files)
        await t.start()
        words = asyncio.StreamReader()
        await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(words), sys.stdin)
        while True:
            line = await words.readline()
            if not line:
                break
            await t.word(line.decode().strip())
        if t.p:
            await t.stop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
