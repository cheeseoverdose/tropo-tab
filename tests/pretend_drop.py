#!/usr/bin/env python3
# pretend_drop.py - a Kestrel DROP D3 that isn't there, on the air of an Android emulator (the emulator's own pretend Bluetooth,
# netsim), so that what the tablet does with a DROP can be tried on Android itself: found, connected to, read, lost. It has the
# name, the service and the four values of the real one's that Tropo reads, and lets one thing connect at a time, as that does.
# By Google's bumble, a Bluetooth of Python's:
#
#   pip install "bumble[android]==0.0.236"
#   python3 tests/pretend_drop.py [--public] [--quiet-ms 1000] [--others 3] [--temp 21.34]
#
# It says what happens to it, a line each: "there", "connected", "read temp", "let go". --others: so many other things about,
# that aren't a DROP.

import argparse
import asyncio
import struct
import sys

from bumble.core import AdvertisingData
from bumble.device import AdvertisingType, Device, DeviceConfiguration
from bumble.gatt import Characteristic, CharacteristicValue, Service
from bumble.hci import Address, OwnAddressType
from bumble.transport import open_transport

BASE = "-CC25-497D-9854-9B6C02C77054"
SERVICE = "12630000" + BASE
NAME = "D3 - 1234567"


def say(*what):
    print(*what, flush=True)


def reading(what, values):
    def read(connection):
        say("read", what)
        v = values[what]
        return b"\x00\x00\x00" if v is None else b"\x07" + v
    return CharacteristicValue(read=read)


def drop(values):
    """Its service: a flag (7: a reading) and the number, little endian"""
    return Service(SERVICE, [Characteristic(uuid + BASE, Characteristic.Properties.READ | Characteristic.Properties.NOTIFY,
                                            Characteristic.READABLE, reading(what, values))
                             for uuid, what in (("12630001", "temp"), ("12630002", "rh"), ("12630004", "dew"), ("12630007", "press"))])


def on_the_air(name, uuid=None):
    """What it says of itself, and what more when it is asked: the service's number leaves little room beside it"""
    ad = [(AdvertisingData.FLAGS, bytes([AdvertisingData.LE_GENERAL_DISCOVERABLE_MODE_FLAG | AdvertisingData.BR_EDR_NOT_SUPPORTED_FLAG]))]
    more = [(AdvertisingData.COMPLETE_LOCAL_NAME, name.encode())]
    if uuid is None:
        return bytes(AdvertisingData(ad + more)), b""
    ad.append((AdvertisingData.COMPLETE_LIST_OF_128_BIT_SERVICE_CLASS_UUIDS, bytes.fromhex(uuid.replace("-", ""))[::-1]))
    return bytes(AdvertisingData(ad)), bytes(AdvertisingData(more))


async def device(name, address, source, sink, services=(), uuid=None, public=False, every=1000.0):
    d = Device.from_config_with_hci(DeviceConfiguration(name=name, address=Address(address)), source, sink)
    d.add_services(list(services))
    ad, more = on_the_air(name, uuid)

    async def there():
        await d.start_advertising(advertising_type=AdvertisingType.UNDIRECTED_CONNECTABLE_SCANNABLE,
                                  own_address_type=OwnAddressType.PUBLIC if public else OwnAddressType.RANDOM,
                                  advertising_data=ad, scan_response_data=more,
                                  advertising_interval_min=every, advertising_interval_max=every)

    def connected(connection):
        say("connected")

        def gone(reason):
            say("let go")
            asyncio.ensure_future(there())
        connection.on("disconnection", gone)
    if services:
        d.on("connection", connected)
    await d.power_on()
    await there()
    return d


async def main():
    ap = argparse.ArgumentParser(description="A Kestrel DROP that isn't there, for an Android emulator")
    ap.add_argument("--transport", default="android-netsim", help="where its Bluetooth is, as bumble writes it")
    ap.add_argument("--public", action="store_true", help="an address of its own (else one it made up, as many small devices have)")
    ap.add_argument("--quiet-ms", type=float, default=1000.0, help="how long it is silent between saying that it is there")
    ap.add_argument("--others", type=int, default=0, help="so many other things about")
    ap.add_argument("--no-drop", action="store_true", help="only those")
    ap.add_argument("--temp", type=float, default=21.34)
    a = ap.parse_args()
    values = {"temp": struct.pack("<h", round(a.temp * 100)), "rh": struct.pack("<H", 5678), "dew": struct.pack("<h", 1240),
              "press": struct.pack("<H", 10132)}
    kept = []
    for i in range(a.others + (not a.no_drop)):
        last = i == a.others
        spec = a.transport if not a.transport.startswith("android-netsim") else \
            a.transport + (":" if ":" not in a.transport else ",") + "name=" + ("drop" if last else "other%d" % i)
        t = await open_transport(spec)
        kept.append(t)
        if last:
            kept.append(await device(NAME, "C4:64:E3:12:34:56", t.source, t.sink, [drop(values)], SERVICE, a.public, a.quiet_ms))
        else:
            kept.append(await device("Lamp %d" % i, "F0:F1:F2:F3:F4:%02X" % i, t.source, t.sink, every=300.0))
    say("there")
    await asyncio.get_running_loop().create_future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
