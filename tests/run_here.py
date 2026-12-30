#!/usr/bin/env python3
# run_here.py - Tropo Tab on a computer, without a tablet or a radio: the app's Python as it is, on fake_tablet.py, with
# RadioFoundry's simulated radio on the cable when a firmware checkout is there. For the tests, and to look at the page:
#
#   python3 tests/run_here.py [--firmware ../tropo] [--files DIR] [--no-radio]
#
# It prints the page's address with the pass in it (/?tab=...: only here, for a browser that isn't the app's window).

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
PI = os.path.join(TOP, "tropo-pi", "pi")
sys.path.insert(0, os.path.join(TOP, "tropo-pi", "tests"))


# Whom the programs ask while the tablet is online, some of them by themselves: NOAA, AMSAT, NZART, the weather's. From a test nobody, unless it says whom
ASKED = ["TROPOTAB_" + n for n in ("SWPC", "RADAR", "RAINBOW", "GIBS", "DUCTING", "WIND", "SEA", "ALGAE", "NTP")] + \
        ["TROPO_" + n for n in ("SAT_KEPS", "SAT_ISS", "SAT_CELESTRAK", "SAT_STATUS", "NZART_MAPS", "NZART_PLANS")]


class Here:
    """The app running: .address, .key, .files; .given(usb=[...]) changes what the tablet has. asks: it may ask the real ones"""

    def __init__(self, files=None, radio=None, python=sys.executable, more=None, asks=False):
        self.own = None if files else tempfile.TemporaryDirectory(prefix="tropo-tab-")
        self.files = files or self.own.name
        self.radio = radio
        self.what = dict({"usb": [{"name": radio.port}] if radio else []}, **(more or {}))
        self.given()
        for n in ("ready.json",):
            if os.path.exists(os.path.join(self.files, n)):
                os.remove(os.path.join(self.files, n))
        env = dict({} if asks else {n: "http://127.0.0.1:9/nobody" for n in ASKED}, **os.environ)
        env.update(TROPOTAB_FAKE="fake_tablet", TROPOTAB_FILES=self.files, TROPOTAB_PI=PI,
                   PYTHONPATH=os.pathsep.join([HERE, os.path.join(TOP, "app", "src", "main", "python")]), PYTHONUNBUFFERED="1")
        self.p = subprocess.Popen([python, "-c", "from tropotab import panel; panel.main()"], env=env, start_new_session=True)
        end = time.monotonic() + 60
        while not os.path.exists(os.path.join(self.files, "ready.json")):
            if self.p.poll() is not None or time.monotonic() > end:
                self.close()
                raise RuntimeError("it didn't start")
            time.sleep(0.05)
        with open(os.path.join(self.files, "ready.json")) as f:
            r = json.load(f)
        self.address, self.key = r["address"], r["key"]

    def given(self, **kw):
        self.what.update(kw)
        path = os.path.join(self.files, "tablet.json")
        with open(path + ".part", "w") as f:
            json.dump(self.what, f)
        os.replace(path + ".part", path)

    def ask(self, path, body=None, method=None, raw=False, cookie=True, data=None, headers=None):
        """A request as the app's window makes it: (status, JSON or bytes)"""
        import urllib.error
        import urllib.request
        h = {"X-Tropo": "1"}
        if cookie:
            h["Cookie"] = "tab=" + (self.key if cookie is True else cookie)
        if body is not None:
            data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
        h.update(headers or {})
        q = urllib.request.Request(self.address + path, data=data, headers=h, method=method or ("POST" if data is not None else "GET"))
        try:
            with urllib.request.urlopen(q, timeout=60) as r:
                code, out = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, out = e.code, e.read()
        return code, out if raw else json.loads(out)

    def close(self):
        try:
            os.killpg(self.p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        subprocess.run(["pkill", "-9", "-f", "tropotab import worker; worker.main"], env=dict(os.environ))
        try:
            self.p.wait(5)
        except subprocess.TimeoutExpired:
            os.killpg(self.p.pid, signal.SIGKILL)
        if self.own:
            self.own.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firmware", default=os.environ.get("RFOUNDRY_CHECKOUT", os.path.join(TOP, "..", "tropo")))
    ap.add_argument("--files")
    ap.add_argument("--no-radio", action="store_true")
    a = ap.parse_args()
    sim, radio = os.path.join(a.firmware, "tests", "host", "navSim"), None
    if not a.no_radio and os.path.exists(sim):
        import stand_in_radio
        radio = stand_in_radio.StandIn(a.firmware)
    with Here(a.files, radio, asks=True) as h:
        print("Tropo Tab at %s/ (cookie tab=%s)" % (h.address, h.key), flush=True)
        try:
            h.p.wait()
        except KeyboardInterrupt:
            pass
    if radio:
        radio.close()


if __name__ == "__main__":
    main()
