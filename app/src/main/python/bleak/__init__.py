# bleak - the little of the bleak library (https://github.com/hbldh/bleak) that tropo_bridge.py uses, on a tablet: a Kestrel
# DROP found, connected to and read, through Android's own Bluetooth (the app's Ble). Bleak itself wants Linux's BlueZ. The
# names are bleak's, so the bridge runs unchanged. How it goes is written down for the tablet's Weather page (paths.KESTREL).

import asyncio
import functools
import json
import os
import time

from tropotab import droid, paths

__version__ = "tropo-tab"
KESTREL = "12630000-cc25-497d-9854-9b6c02c77054"    # with the screen off Android looks only for something named
WATCHED_S = 20.0            # its page was looked at so lately: it is looked for closely
CLOSELY_FIRST = 2           # ... and so are the first looks after a start or a lost link: it is likely about


class BleakError(Exception):
    pass


class _How:
    """How it goes: "looking" with how many other devices the last looks heard, "connecting", "connected"; and why it
    didn't, the last time it was found and didn't connect"""
    def __init__(self):
        self.now, self.looks, self.said = {"doing": "looking", "heard": None, "why": None}, 0, None

    def tell(self, **kw):
        self.now.update(kw)
        if self.now == self.said and os.path.exists(paths.KESTREL):
            return
        self.said = dict(self.now)
        try:
            with open(paths.KESTREL + ".part", "w") as f:
                json.dump(self.now, f)
            os.replace(paths.KESTREL + ".part", paths.KESTREL)
        except OSError:
            pass                    # the bridge is being stopped: its folder has gone

    def closely(self):
        """Whether to listen all the time in this look, which finds it soonest and leaves the Wi-Fi less"""
        self.looks += 1
        try:
            return self.looks <= CLOSELY_FIRST or time.time() - os.stat(paths.KESTREL_WATCH).st_mtime < WATCHED_S
        except OSError:
            return False


how = _How()


class BLEDevice:
    def __init__(self, address, name=None, details=None, rssi=0):
        self.address, self.name, self.details, self.rssi = address, name, details, rssi

    def __str__(self):
        return "%s: %s" % (self.address, self.name)


class AdvertisementData:
    def __init__(self, local_name=None, service_uuids=(), rssi=0):
        self.local_name, self.service_uuids, self.rssi = local_name, list(service_uuids), rssi
        self.manufacturer_data, self.service_data, self.tx_power = {}, {}, None


async def _away(f, *a):
    """Android's answer waited for off the loop's thread"""
    try:
        return await asyncio.get_running_loop().run_in_executor(None, functools.partial(f, *a))
    except OSError as e:
        raise BleakError(str(e))


class BleakScanner:
    @staticmethod
    async def find_device_by_filter(filterfunc, timeout=10.0, **more):
        """The first device heard that the filter says yes to, or None within timeout seconds"""
        end = time.monotonic() + timeout
        why = await _away(droid.ble_trouble)
        if why is not None:                             # said when it would have given up, not five times a second
            how.tell(doing="looking", heard=None)
            while time.monotonic() < end:
                await asyncio.sleep(1)
                now = await _away(droid.ble_trouble)
                if now is None:
                    return None                         # it can now: looked for from the start
                why = now
            raise BleakError(why)
        how.tell(doing="looking")
        scan = await _away(droid.ble_scan, KESTREL, how.closely())
        try:
            while time.monotonic() < end:
                got = await _away(scan.next, 500)
                if got is None:
                    if scan.count() > (how.now["heard"] or 0):      # more than the look before: said as they are heard
                        how.tell(heard=scan.count())
                    continue
                d = BLEDevice(got["address"], got["name"] or got["local"] or None, None, got["rssi"])
                if filterfunc(d, AdvertisementData(got["local"] or None, got["services"], got["rssi"])):
                    how.tell(doing="connecting")
                    return d
            how.tell(heard=scan.count(), why=None)
            return None
        finally:
            await _away(scan.stop)


class BleakClient:
    def __init__(self, device, disconnected_callback=None, timeout=10.0, **more):
        self.address = device if isinstance(device, str) else device.address
        self.timeout, self._link = timeout, None

    async def connect(self, **more):
        try:
            self._link = await _away(droid.ble_link, self.address, int(self.timeout * 1000))
        except BleakError as e:
            how.tell(doing="looking", why=str(e))
            raise
        how.looks = 0
        how.tell(doing="connected", why=None)
        return True

    async def disconnect(self):
        link, self._link = self._link, None
        if link is not None:
            how.tell(doing="looking", heard=None)
            await _away(link.close)
        return True

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *a):
        await self.disconnect()

    @property
    def is_connected(self):
        return self._link is not None and bool(self._link.connected())

    async def read_gatt_char(self, char, **more):
        if self._link is None:
            raise BleakError("Not connected")
        return bytearray(await _away(self._link.read, str(char), 10000))
