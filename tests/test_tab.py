#!/usr/bin/env python3
# test_tab.py - Tropo Tab's Python, all of it running as on the tablet (run_here.py: the panel in one process, the bridge in
# another), on a tablet that is pretend (fake_tablet.py) with a simulated radio on the cable (stand_in_radio.py).
#
#   RFOUNDRY_CHECKOUT=../tropo python3 -m unittest tests.test_tab       (with cpsSim and navSim built there)

import hashlib
import http.client
import io
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import wave
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import run_here  # noqa: E402

FIRMWARE = os.environ.get("RFOUNDRY_CHECKOUT", os.path.join(TOP, "..", "tropo"))
RADIO = os.access(os.path.join(FIRMWARE, "tests", "host", "navSim"), os.X_OK)


def until(get, ok, s=30, every=0.1):
    """What get() gives once ok() likes it; what it gave last after s seconds"""
    end = time.monotonic() + s
    while True:
        v = get()
        if ok(v) or time.monotonic() > end:
            return v
        time.sleep(every)


def photo(size=(900, 700)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, (40, 110, 60))
    ImageDraw.Draw(im).ellipse((100, 100, 500, 500), fill=(220, 200, 40))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()


def form(field, name, data, kind):
    edge = "----tropotab"
    body = ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: %s\r\n\r\n" % (
        edge, field, name, kind)).encode() + data + ("\r\n--%s--\r\n" % edge).encode()
    return {"data": body, "headers": {"Content-Type": "multipart/form-data; boundary=" + edge}}


def tone(rate=48000, seconds=2.0, hz=700):
    import numpy as np
    t = np.arange(int(rate * seconds)) / rate
    x = (np.sin(2 * np.pi * hz * t) * 0.4 * np.minimum(1, 8 * np.minimum(t, seconds - t)) * 32767).astype("<i2")
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(x.tobytes())
    return b.getvalue()


def block(z, cx, cy, tiles, fmt=1):
    """One of the T-Deck's map files: tiles {(x, y): bytes} (map_packs.py says how it is made)"""
    index, body, at = bytearray(64 * 64 * 8), b"", 32 + 64 * 64 * 8
    for (x, y), data in sorted(tiles.items(), key=lambda t: (t[0][1], t[0][0])):
        struct.pack_into("<II", index, ((y % 64) * 64 + x % 64) * 8, at + len(body), len(data))
        body += data
    rest = bytes(index) + body
    return b"TDPK" + struct.pack("<HBBII", 1, z, fmt, cx, cy) + b"builder." + struct.pack("<II", zlib.crc32(rest), len(tiles)) + rest


def card(folder):
    """A T-Deck's card: a sea floor at zoom 12, aerial photos at 12, 13, 14 and 16"""
    def put(path, data):
        path = os.path.join(folder, "maps", *path.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    x, y = 4042, 2487
    sea = struct.pack("<B2H", 2, 0x3D9F, 0xFFFF) + zlib.compress(bytes([0, 1]) * (128 * 256))
    put("sea/12/%d_%d.tdp" % (x // 64, y // 64), block(12, x // 64, y // 64, {(x, y): sea}, fmt=0))
    put("sea/info.txt", b"The sea floor\nzoom 12\n")
    for z in (12, 13, 14, 16):
        k = 1 << (z - 12)
        put("aerial/%d/%d_%d.tdp" % (z, x * k // 64, y * k // 64), block(z, x * k // 64, y * k // 64, {(x * k, y * k): photo((256, 256))}))
    put("aerial/info.txt", b"Aerial photos\n")
    return folder


class GitHub(BaseHTTPRequestHandler):
    """The one release of Tropo Tab there is, for the updates"""
    apk = b"PK\x03\x04" + bytes(range(256)) * 4000
    code, spoil = 7, False

    def do_GET(self):
        if self.path == "/latest":
            at = "http://127.0.0.1:%d/tropo-tab.apk" % self.server.server_port
            body = json.dumps({"tag_name": "v%d" % self.code, "name": "Tropo Tab 7", "published_at": "2026-12-27T00:00:00Z",
                               "body": "Better maps\n\nmore", "assets": [{"name": "tropo-tab.apk", "browser_download_url": at,
                                                                          "size": len(self.apk), "digest": "sha256:" +
                                                                          hashlib.sha256(self.apk).hexdigest()}]}).encode()
        else:
            body = self.apk[:-1] + b"x" if GitHub.spoil else self.apk
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class Tab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="tropo-tab-test-")
        cls.hub = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
        threading.Thread(target=cls.hub.serve_forever, daemon=True).start()
        os.environ["TROPOTAB_RELEASES"] = "http://127.0.0.1:%d/latest" % cls.hub.server_port
        cls.radio = None
        if RADIO:
            import stand_in_radio
            cls.radio = stand_in_radio.Loads(FIRMWARE)
        cls.files = os.path.join(cls.tmp.name, "files")
        os.makedirs(cls.files)
        # The newest build's tools, as fw_store.py would have fetched them: the checkout's own
        rel = os.path.join(cls.files, "data", "firmware", "releases", "tropo-20261227-test000")
        os.makedirs(rel)
        os.symlink(os.path.abspath(FIRMWARE), os.path.join(rel, "tools"))
        with open(os.path.join(rel, "release.json"), "w") as f:
            json.dump({"tag": "tropo-20261227-test000", "git": "b0c7aef5", "file": "x.bin", "manifest": "x.json",
                       "committed": 1798000000, "bytes": 1, "subject": "test"}, f)
        cls.h = run_here.Here(cls.files, cls.radio, more={"faster": 20})

    @classmethod
    def tearDownClass(cls):
        cls.h.close()
        if cls.radio:
            cls.radio.close()
        cls.hub.shutdown()
        cls.hub.server_close()
        cls.tmp.cleanup()

    def ask(self, *a, **kw):
        code, j = self.h.ask(*a, **kw)
        self.assertEqual(code, 200, j if isinstance(j, dict) else j[:300])
        return j

    def status(self):
        return self.ask("/api/status")

    def radio_up(self, after=False):
        """The bridge has the radio, and all its GPS. after: a job had the cable (what the bridge said before it can be told
        half a second longer, tropo_pi.bridge_status, and a job with a simulated radio takes less)"""
        if not self.radio:
            self.skipTest("needs a Tropo checkout with cpsSim and navSim built (RFOUNDRY_CHECKOUT)")
        if after:
            time.sleep(0.6)
        st = until(self.status, lambda s: (s["bridge"].get("gps") or {}).get("state") == "up to date")
        self.assertEqual(st["bridge"]["gps"]["state"], "up to date", st["bridge"].get("gps"))
        return st

    # --- The page, and who may have it ---
    def test_the_page_is_the_tablets(self):
        page = self.ask("/", raw=True).decode()
        self.assertTrue("<title>Tropo Tab</title>" in page and '<script src="/tab.js">' in page and "/tab-head.js" in page)
        for path in ("/tab.js", "/tab.css", "/tab-head.js", "/map.js", "/sat.js", "/3d", "/3d/app.js", "/pi-link.js", "/icon.png",
                     "/maps/basemap.bin", "/maps/north-island.topo", "/maps/world.map", "/manifest.json"):
            self.assertGreater(len(self.ask(path, raw=True)), 100, path)
        self.assertEqual(self.h.ask("/3d/..%2Fapp.js", raw=True)[0], 404)

    def test_the_door(self):
        for path in ("/", "/api/status", "/api/tab", "/maps/basemap.bin"):
            self.assertEqual(self.h.ask(path, cookie=False, raw=True)[0], 403, path)
            self.assertEqual(self.h.ask(path, cookie="x" * 32, raw=True)[0], 403, path)
        # Something that changes something is only for the page: another one can't send its header
        self.assertEqual(self.h.ask("/api/tab/set", {"stay": True}, headers={"X-Tropo": ""})[0], 403)

    def test_other_devices_and_their_code(self):
        self.assertFalse(self.ask("/api/tab")["others"]["on"])
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", 8080), timeout=2)
        v = self.ask("/api/tab/set", {"others": True})
        self.addCleanup(lambda: self.h.ask("/api/tab/set", {"others": False}))
        code = v["others"]["code"]
        self.assertRegex(code, r"^\d{6}$")
        self.assertEqual(v["others"]["addresses"], ["http://127.0.0.1:8080"])

        def ask(path, cookie=None, body=None):
            c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
            h = {"Cookie": "tab=" + cookie} if cookie else {}
            if body is not None:
                h["Content-Type"] = "application/x-www-form-urlencoded"
            c.request("POST" if body is not None else "GET", path, body, h)
            r = c.getresponse()
            out = r.status, r.read().decode("utf-8", "replace"), r.headers
            c.close()
            return out
        s, text, _ = ask("/")
        self.assertEqual(s, 401)
        self.assertIn("Type the code from the tablet", text)
        self.assertEqual(ask("/api/status")[0], 401)
        wrong = "%06d" % ((int(code) + 1) % 1000000)
        self.assertEqual(ask("/tab/door", body="code=" + wrong)[0], 401)
        s, _, h = ask("/tab/door", body="code=" + code)
        self.assertEqual((s, h["Location"]), (303, "/"))
        self.assertIn("HttpOnly", h["Set-Cookie"])
        guest = re.search(r"tab=([^;]+)", h["Set-Cookie"]).group(1)
        self.assertEqual(ask("/", guest)[0], 200)
        j = json.loads(ask("/api/tab", guest)[1])
        self.assertFalse(j["app"])
        self.assertNotIn("code", j["others"])           # a guest can't pass it on
        # Too many wrong ones: a new code, and a minute's rest
        for _ in range(8):
            ask("/tab/door", body="code=" + wrong)
        self.assertNotEqual(self.ask("/api/tab")["others"]["code"], code)
        self.assertIn("Too many", ask("/tab/door", body="code=" + self.ask("/api/tab")["others"]["code"])[1])
        # Off: nobody but the app
        self.ask("/api/tab/set", {"others": False})
        time.sleep(0.5)
        with self.assertRaises(OSError):
            ask("/", guest)
        self.assertEqual(self.h.ask("/", cookie=guest, raw=True)[0], 403)

    # --- The radio ---
    def test_gps_comes_from_the_radio(self):
        self.radio_up()
        j = self.ask("/api/gps")
        self.assertGreater(j["points"], 100)
        now = until(lambda: self.ask("/api/gps/now"), lambda n: n["live"], 20)
        self.assertTrue(now["live"], now)
        self.assertEqual(now["state"], "connected")
        self.assertLess(abs(now["fix"]["lat"] + 37.65) + abs(now["fix"]["lon"] - 175.14), 0.1)
        gpx = self.ask("/gps/%s.gpx" % j["days"][0]["day"], raw=True).decode()
        self.assertIn("<trkpt", gpx)

    def test_weather_goes_to_the_radio(self):
        self.radio_up()
        r = until(self.status, lambda s: s["bridge"].get("reading"))["bridge"]["reading"]
        self.assertEqual((r["temp_c"], r["rh"], r["press_hpa"]), (21.34, 56.78, 1013.2))
        line = until(lambda: self.radio.lines[-1:], bool)
        self.assertTrue(line[0].startswith("$WIMDA,"), line)

    def test_a_job_has_the_cable_and_gives_it_back(self):
        self.radio_up()
        self.ask("/api/codeplug/backup", {})
        j = until(lambda: self.ask("/api/radio/job"), lambda j: j["job"] and not j["job"]["running"], 90)
        self.assertIsNone(j["job"]["error"], j["job"])
        uid = self.ask("/api/codeplug")["backups"][0]["uid"]
        self.assertEqual(uid, bytes(range(0x30, 0x3C)).hex())
        self.assertIsNone(j["cable"])
        # The bridge is back at the radio by itself
        self.radio_up(after=True)
        # The codeplug edited on the page, then written
        ed = self.ask("/api/cpedit")
        name = ed["model"]["channels"][0]["name"]
        self.ask("/api/cpedit/channel", dict(ed["model"]["channels"][0], name="Tab test"))
        self.ask("/api/cpedit/write", {})
        j = until(lambda: self.ask("/api/radio/job"), lambda j: j["job"]["kind"] == "cpwrite" and not j["job"]["running"], 90)
        self.assertIsNone(j["job"]["error"], j["job"])
        self.radio_up(after=True)
        self.assertEqual(self.ask("/api/cpedit")["model"]["channels"][0]["name"], "Tab test")
        self.assertNotEqual(name, "Tab test")

    def test_new_firmware_goes_on_the_radio(self):
        """A build installed without keys: the loader into the radio's memory, the sectors that differ, each checked, the restart,
        and the radio says it runs the new one"""
        self.radio_up()
        sys.path.insert(0, os.path.join(FIRMWARE, "tools", "rfoundry"))
        from rfoundry import boards, manifest
        # Three quarters of what is in the radio already, and 40 sectors of it new: the start of the image, some in the middle
        old = self.radio.flash["progmem"][0xC000:0xC000 + 0xA0000]
        new = bytearray(old)
        for at in [0] + list(range(0x30000, 0x30000 + 39 * 0x1000, 0x1000)):
            new[at:at + 0x1000] = os.urandom(0x1000)
        image, git = bytes(new), "c1d2e3f4"
        m = manifest.generate(boards.get("dm32"), image, "20261227", git + "0" * 32, file_name="new.bin")
        rel = os.path.join(self.files, "data", "firmware", "releases", "tropo-20261227-test001")
        os.makedirs(rel)
        self.addCleanup(shutil.rmtree, rel)
        with open(os.path.join(rel, "new.bin"), "wb") as f:
            f.write(image)
        with open(os.path.join(rel, "new.json"), "w") as f:
            f.write(manifest.dumps(m))
        with open(os.path.join(rel, "release.json"), "w") as f:
            json.dump({"tag": "tropo-20261227-test001", "git": git, "file": "new.bin", "manifest": "new.json",
                       "committed": 1799000000, "bytes": len(image), "subject": "a newer one"}, f)
        self.radio.builds[hashlib.sha256(image).hexdigest()] = (len(image), git)
        self.ask("/api/firmware/install", {"tag": "tropo-20261227-test001"})
        j = until(lambda: self.ask("/api/radio/job"), lambda j: j["job"]["kind"] == "update" and not j["job"]["running"], 180)["job"]
        self.assertIsNone(j["error"], j)
        self.assertEqual(self.radio.flash["progmem"][0xC000:0xC000 + len(image)], image)
        self.assertEqual(self.radio.flash["progmem"][:0xC000], (bytes(range(251)) * 4177)[:0xC000])     # its own loader untouched
        self.assertEqual(self.radio.restarts, 1)
        self.assertEqual(j["result"]["git"], git, j)
        self.assertTrue([n for n in j["log"] if "40 sector(s) written" in str(n)], j["log"])
        # The bridge has the radio again, with the new firmware in it
        self.radio_up(after=True)

    def test_the_bridge_stops_and_starts(self):
        self.radio_up()
        self.ask("/api/bridge/stop", {})
        st = self.status()["bridge"]
        self.assertEqual(st, {"service": "inactive"})            # what it was doing is gone with it
        self.assertEqual(self.ask("/api/gps/now")["state"], "off")
        self.ask("/api/bridge/start", {})
        self.radio_up()
        self.assertIn("Radio answering: DM-32UV", self.ask("/api/bridge/log")["log"])

    def test_the_cable_unplugged(self):
        self.radio_up()
        usb = self.h.what["usb"]
        self.addCleanup(lambda: self.h.given(usb=usb))
        self.h.given(usb=[])
        st = until(self.status, lambda s: s["bridge"]["gps"]["state"] == "no cable" and not s["pi"]["tab"]["cables"])
        self.assertEqual(st["bridge"]["gps"]["state"], "no cable")
        self.assertEqual(st["pi"]["tab"]["cables"], [])
        # In again, but Android hasn't let the app use it: not a cable the bridge sees; then it has
        self.h.given(usb=[dict(usb[0], allowed=False)])
        st = until(self.status, lambda s: s["pi"]["tab"]["cables"])
        self.assertEqual(st["pi"]["tab"]["cables"][0]["allowed"], False)
        self.assertEqual(st["bridge"]["gps"]["state"], "no cable")
        self.h.given(usb=usb)
        self.radio_up()

    # --- Sound: pictures and memos ---
    def test_a_picture_through_the_headset_jack_and_back(self):
        self.ask("/api/settings", {"callsign": "ZL1ABC", "send_via": "card", "countdown": 0, "mode": "robot36"})
        self.addCleanup(lambda: self.h.ask("/api/settings", {"send_via": "auto"}))
        pid = self.ask("/api/photos", **form("photo", "a.jpg", photo(), "image/jpeg"))["id"]
        self.ask("/api/send", {"photo": pid, "mode": "robot36"})
        st = until(self.status, lambda s: s["sender"]["state"] in ("done", "error"), 60)["sender"]
        self.assertEqual(st["state"], "done", st)
        self.assertEqual(st["card"], "Headset jack")
        played = os.path.join(self.files, "played.wav")
        with wave.open(played) as w:
            self.assertGreater(w.getnframes() / w.getframerate(), 36)
            rate, pcm = w.getframerate(), w.readframes(w.getnframes())
        sent = len(self.ask("/api/received")["pictures"])
        self.assertGreaterEqual(sent, 1)
        # What went out is what comes in: the receiver on the same jack hears it
        import numpy as np
        x = np.frombuffer(pcm, "<i2").astype(float)
        x = np.interp(np.arange(int(len(x) * 48000 / rate)) * rate / 48000, np.arange(len(x)), x).astype("<i2")
        with wave.open(os.path.join(self.files, "heard.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(x.tobytes())
        self.ask("/api/rx/start", {})
        self.addCleanup(lambda: self.h.ask("/api/rx/stop", {}))
        got = until(lambda: self.ask("/api/received")["pictures"], lambda p: any(not q.get("sent") for q in p), 90)
        heard = [q for q in got if not q.get("sent")]
        self.assertTrue(heard, self.status()["rx"])
        self.assertEqual((heard[0]["mode"], heard[0]["complete"]), ("Robot 36", True))
        self.ask("/api/rx/stop", {})
        self.assertEqual(self.status()["rx"]["service"], "inactive")

    def test_a_memo(self):
        # A WAV, as the page records one; an .m4a, which Android's own decoder reads
        kinds = [("Recording.wav", tone(), "audio/wav")]
        if shutil.which("ffmpeg"):
            src = os.path.join(self.tmp.name, "t.wav")
            with open(src, "wb") as f:
                f.write(tone(44100))
            m4a = src[:-3] + "m4a"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, m4a], check=True)
            with open(m4a, "rb") as f:
                kinds.append(("memo.m4a", f.read(), "audio/mp4"))
        for name, data, kind in kinds:
            r = self.ask("/api/memos", **form("audio", name, data, kind))["recording"]
            self.assertLess(abs(r["ms"] - 2000), 260, name)
            self.assertEqual(self.ask("/memos/rec/%s.wav" % r["id"], raw=True)[:4], b"RIFF")
            self.ask("/api/memos/rec/%s/packet" % r["id"], {"to": "ZL1ABC-7", "mode": "700C"})
        j = self.ask("/api/memos")
        self.assertTrue(j["codec"] and j["ffmpeg"])
        self.assertEqual(j["memos"][0]["mode"], "700C")
        code, j = self.h.ask("/api/memos", **form("audio", "x.m4a", b"not a recording", "audio/mp4"))
        self.assertEqual(code, 400)
        self.assertIn("the tablet can read", j["error"])

    # --- The camera ---
    def test_the_camera(self):
        self.h.given(exif=6)                       # it hands its photo over on its side, and says so
        self.addCleanup(lambda: self.h.given(exif=None))
        j = self.ask("/api/camera?again=1")
        self.assertEqual(j["camera"]["name"], "the back camera")
        cid = self.ask("/api/camera/take", {})["id"]
        from PIL import Image
        im = Image.open(io.BytesIO(self.ask("/camera/%s.jpg" % cid, raw=True)))
        self.assertEqual(im.size, (1200, 1600))
        self.assertGreater(im.getpixel((1150, 40))[0], 200)           # its top left corner, turned to the top right
        # What it sees now: one picture after another
        def live(after):
            return self.h.ask("/camera/live.jpg?after=%d" % after, raw=True)
        got = until(lambda: live(0), lambda r: r[0] == 200, 10)
        self.assertEqual(got[1][:2], b"\xff\xd8")
        self.ask("/api/tab/set", {"camera": "front"})
        self.assertEqual(self.ask("/api/camera?again=1")["camera"]["name"], "the front camera")
        self.ask("/api/tab/set", {"camera": "back"})
        # Sent on as a picture: the panel asks itself for that, past its own door
        self.assertTrue(self.ask("/api/camera/%s/send" % cid, {"via": "sstv"})["photo"])
        self.h.given(camera_allowed=False)
        self.addCleanup(lambda: self.h.given(camera_allowed=True))
        time.sleep(6)                               # (the live view has let go of it by now)
        code, j = self.h.ask("/api/camera/take", {})
        self.assertEqual(code, 400)
        self.assertIn("isn't allowed to use the camera", j["error"])

    # --- The maps ---
    def test_maps_from_the_card(self):
        self.h.given(cards=[])
        time.sleep(0.2)
        code, j = self.h.ask("/api/tab/load", {"kind": "sea"})
        self.assertEqual(code, 400)
        self.assertIn("T-Deck's card", j["error"])
        self.h.given(cards=[card(os.path.join(self.tmp.name, "card"))])
        v = until(lambda: self.ask("/api/tab")["maps"], lambda m: m["cards"], 10)
        self.assertEqual(v["cards"], [{"name": "SD card", "sea": True, "aerial": True}])
        for kind in ("sea", "aerial"):
            self.ask("/api/tab/load", {"kind": kind})
            m = until(lambda: self.ask("/api/tab")["maps"]["load"], lambda m: not m["running"])
            self.assertIsNone(m["error"])
            self.assertEqual(m["done"], m["total"])
        j = self.ask("/api/maps")
        self.assertEqual((j["sea"]["zmin"], j["sea"]["zmax"]), (12, 12))
        # The photos as close in as there is room for: these are small ones
        self.assertEqual((j["aerial"]["zmin"], j["aerial"]["zmax"], j["aerial"]["files"]), (12, 16, 4))
        self.assertEqual(j["aerial"]["lines"][-1], "Sharp to about 2 m to a dot.")
        self.assertEqual(self.ask("/maps/aerial/%s/12/4042/2487" % j["aerial"]["v"], raw=True)[:2], b"\xff\xd8")
        self.assertEqual(self.ask("/maps/sea/%s/12/4042/2487" % j["sea"]["v"], raw=True)[:4], b"\x89PNG")
        # The same from a computer's browser: what is too big to leave room for anything else isn't asked for
        files = []
        for z in (13, 14, 15):
            k = 1 << (z - 12)
            b = block(z, 4042 * k // 64, 2487 * k // 64, {(4042 * k, 2487 * k): photo((256, 200))})
            files.append({"name": "%d/%d_%d.tdp" % (z, 4042 * k // 64, 2487 * k // 64), "size": len(b) if z < 15 else 1 << 50, "head": b[:32].hex()})
        j = self.ask("/api/maps/aerial/start", {"files": files})
        self.assertEqual([n.split("/")[0] for n in j["send"]], ["13", "14"])

    def test_how_close_the_photos_come(self):
        """The overview always; of what is closer in as many zooms as leave two and a half GB of the tablet"""
        app = os.path.join(os.path.dirname(HERE), "app", "src", "main", "python")
        with mock.patch.dict(os.environ, TROPOTAB_FAKE="fake_tablet", TROPOTAB_FILES=self.files), mock.patch.object(sys, "path", [HERE, app] + sys.path):
            from tropotab import cards
        gb = 1 << 30
        sizes = {12: gb // 16, 13: gb // 4, 14: gb, 15: 4 * gb, 16: 16 * gb}
        for room, far in ((0.1, 13), (3.7, 13), (3.9, 14), (7.7, 14), (7.9, 15), (23.7, 15), (23.9, 16)):
            self.assertEqual(cards.closest(sizes, int(room * gb)), far, room)
        files = [{"name": "%d/1_1.tdp" % z, "size": n} for z, n in sizes.items()] + [{"name": "info.txt", "size": 4}, {"name": "16/2_2.tdp"}, "no", None]
        self.assertEqual([f["name"] for f in cards.photos(files, 4 * gb)], ["12/1_1.tdp", "13/1_1.tdp", "14/1_1.tdp", "info.txt"])
        self.assertEqual((cards.photos(None, gb), cards.photos("x", gb)), ([], []))

    def test_the_3d_sea_floor_waits_for_a_free_wifi(self):
        j = self.ask("/api/maps/3d")
        self.assertIsNone(j["map"])
        self.assertGreater(j["size"], 250e6)

    # --- The tablet's own ---
    def test_its_settings(self):
        v = self.ask("/api/tab")
        self.assertEqual(v["about"]["model"], "samsung SM-T380")
        self.assertEqual(v["set"], {"others": False, "stay": False, "lit": False, "camera": "back", "solar": False, "ducts": False, "storm": "", "snd_touch": True, "snd_news": True, "snd_warn": True, "snd_level": 70, "position": "radio", "track": False,
                                    "phone": False, "phone_at": "", "radios": "auto", "air": "", "air_name": "", "air_on": True, "air_at": 0.0, "airs": [], "card": {}, "claude_sees": {"messages": False, "pictures": False, "screen": False}, "fw_keep": True,
                                    "closer": False})
        for one in ({"air": "7C:DF:A1:12:1A:2B"}, {"airs": [["7C:DF:A1:12:1A:2B", "Mine"]]}, {"card": {"id": "x", "name": "x", "kinds": ["sea"]}}):
            self.assertEqual(self.h.ask("/api/tab/set", one)[0], 400)
        self.assertTrue(self.ask("/api/tab/set", {"stay": True, "boot": True})["boot"])
        self.assertTrue(self.ask("/api/tab")["set"]["stay"])
        self.ask("/api/tab/set", {"stay": False, "boot": False})
        self.assertEqual(self.h.ask("/api/tab/set", {"nonsense": True})[0], 400)
        self.assertEqual(self.h.ask("/api/tab/set", {"camera": 3})[0], 400)
        def notice():
            with open(os.path.join(self.files, "state.json")) as f:
                return json.load(f)
        s = until(notice, lambda s: s["text"] != "", 10)
        self.assertIn("radio", s["text"].lower())

    def test_the_tablets_own_pages(self):
        """Where Tropo has the tablet to itself: its Wi-Fi, screen, sound, clock and power"""
        def did():
            try:
                with open(os.path.join(self.files, "own.json")) as f:
                    return json.load(f)
            except OSError:
                return []
        self.assertEqual(self.ask("/api/tab")["own"], {"has": False, "os": None})
        self.assertEqual(self.h.ask("/api/tab/own", {"set": {"bright": 20}})[0], 400)       # somebody else's tablet
        self.h.given(own=True, os=True)
        try:
            v = until(lambda: self.ask("/api/tab")["own"], lambda o: o["has"], 10)
            self.assertEqual((v["has"], v["os"]["version"]), (True, "1.16"))
            v = self.ask("/api/tab/own", {"set": {"bright": 20, "auto_time": False, "zone": "Etc/UTC", "turn": "side"}})
            self.assertEqual([v["controls"][k] for k in ("bright", "auto_time", "zone", "turn")], [20, False, "Etc/UTC", "side"])
            self.assertEqual(self.h.ask("/api/tab/own", {"set": {"nonsense": 1}})[0], 400)
            self.assertEqual(self.h.ask("/api/tab/own", {"power": "explode"})[0], 400)
            self.assertEqual(self.h.ask("/api/tab/own", {})[0], 400)
            # The Wi-Fi: a password too short, a wrong one, the right one; forgotten again
            near = {n["name"]: n for n in self.ask("/api/tab/own?look=1")["wifi"]["near"]}
            self.assertEqual((near["Home Wi-Fi"]["wants"], near["Home Wi-Fi"]["saved"], near["Cafe"]["wants"]), ("wpa", False, "open"))
            code, j = self.h.ask("/api/tab/own", {"join": {"name": "Home Wi-Fi", "password": "short"}})
            self.assertEqual((code, j["error"]), (400, "A Wi-Fi password has 8 to 63 characters"))
            wifi = lambda: self.ask("/api/tab/own")["wifi"]  # noqa: E731
            self.assertEqual(self.ask("/api/tab/own", {"join": {"name": "Home Wi-Fi", "password": "wrong password"}})["wifi"]["joining"], "Home Wi-Fi")
            self.assertIn("password", until(wifi, lambda w: w.get("failed"), 5)["failed"]["why"])
            self.ask("/api/tab/own", {"join": {"name": "Home Wi-Fi", "password": "right password"}})
            w = until(wifi, lambda w: w.get("now"), 5)
            self.assertEqual((w["now"]["name"], w.get("failed"), w["saved"]), ("Home Wi-Fi", None, ["Boat"]))
            self.ask("/api/tab/own", {"forget": "Home Wi-Fi"})
            self.assertIsNone(wifi().get("now"))
            self.assertFalse(self.ask("/api/tab/own", {"wifi": False})["wifi"]["on"])
            self.ask("/api/tab/own", {"wifi": True})
            self.ask("/api/tab/own", {"power": "restart"})
            self.ask("/api/tab/own", {"give_back": True})
            self.assertEqual(did()[-2:], [["power", "restart"], ["give_back"]])
            # Who has the page open on another device has the radio, not the tablet
            self.ask("/api/tab/set", {"others": True})
            guest = "a-guest-that-gave-the-code"
            with open(os.path.join(self.files, "data", "guests.json"), "w") as f:
                json.dump({hashlib.sha256(guest.encode()).hexdigest(): time.time()}, f)
            for path, body in (("/api/tab/own", None), ("/api/tab/own", json.dumps({"power": "off"}))):
                c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
                c.request("POST" if body else "GET", path, body, {"Cookie": "tab=" + guest, "X-Tropo": "1", "Content-Type": "application/json"})
                self.assertEqual(c.getresponse().status, 403)
                c.close()
            self.assertEqual(did()[-1], ["give_back"])
        finally:
            self.ask("/api/tab/set", {"others": False})
            self.h.given(own=False, os=False)

    def test_an_update(self):
        v = self.ask("/api/tab/update", {"op": "look"})["update"]
        self.assertTrue(v["newer"], v)
        self.assertEqual((v["new"]["code"], v["new"]["subject"]), (7, "Better maps"))
        GitHub.spoil = True
        self.ask("/api/tab/update", {"op": "get"})
        g = until(lambda: self.ask("/api/tab")["update"]["get"], lambda g: not g["running"])
        self.assertIn("damaged", g["error"])
        self.assertIsNone(g["file"])
        GitHub.spoil = False
        self.ask("/api/tab/update", {"op": "get"})
        g = until(lambda: self.ask("/api/tab")["update"]["get"], lambda g: not g["running"])
        self.assertEqual((g["error"], g["file"]), (None, "tropo-tab-7.apk"))
        with open(os.path.join(self.files, "out", g["file"]), "rb") as f:
            self.assertEqual(f.read(), GitHub.apk)
        # Where Tropo has the tablet it goes in by itself
        put = lambda: open(os.path.join(self.files, "own.json")).read() if os.path.exists(os.path.join(self.files, "own.json")) else ""  # noqa: E731
        self.assertNotIn("install", put())
        self.assertEqual(self.h.ask("/api/tab/update", {"op": "put", "file": g["file"]})[0], 400)
        self.h.given(own=True)
        self.addCleanup(lambda: self.h.given(own=False))
        self.ask("/api/tab/update", {"op": "get"})
        self.assertIn('["install", "tropo-tab-7.apk"]', until(put, lambda s: "install" in s))
        self.assertEqual(self.h.ask("/api/tab/update", {"op": "put", "file": "../x.apk"})[0], 400)

    def test_pdfs_come_as_pages(self):
        if not shutil.which("pdftoppm"):
            self.skipTest("needs poppler's pdftoppm")
        from PIL import Image
        folder = os.path.join(self.files, "data", "nzart", "files")
        os.makedirs(folder, exist_ok=True)
        Image.new("RGB", (300, 400), (255, 255, 255)).save(os.path.join(folder, "Plan-2026.pdf"), save_all=True,
                                                          append_images=[Image.new("RGB", (300, 400), (0, 0, 200))])
        page = self.ask("/tab/pdf/Plan-2026.pdf", raw=True).decode()
        self.assertEqual(page.count("<img"), 2)
        file = re.search('<link rel="enclosure" href="([^"]+)">', page).group(1)       # what the window's Save keeps
        self.assertEqual(self.ask(file, raw=True)[:4], b"%PDF")
        self.assertEqual(self.ask("/tab/pdf/Plan-2026.pdf/2.png", raw=True)[:4], b"\x89PNG")
        self.assertEqual(self.h.ask("/tab/pdf/..%2Fx.pdf", raw=True)[0], 404)


OPENS = """
import os, sys
sys.path[:0] = [%r, %r]
import dmr_store, places_store
from tropotab import patches
patches.stores()
for line in sys.stdin:
    folder = line.strip()
    dmr_store.Store(folder)
    places_store.Store(os.path.join(folder, "places.db"))
    print("ok", flush=True)
"""


class TestStores(unittest.TestCase):
    def test_two_that_open_a_new_one_at_once(self):
        """The panel and the bridge at the app's first start: neither is turned away because the other has a new database for itself for a moment (without
        patches.py that is so in some three of a hundred)"""
        code = OPENS % (os.path.join(TOP, "tropo-pi", "pi"), os.path.join(TOP, "app", "src", "main", "python"))
        env = dict(os.environ, TROPOTAB_FAKE="fake_tablet", TROPOTAB_FILES=tempfile.mkdtemp(prefix="tropo-tab-"), PYTHONPATH=HERE)
        both = [subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env) for _ in range(2)]
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(200):
                folder = os.path.join(tmp, str(i))
                os.mkdir(folder)
                for p in both:
                    p.stdin.write(folder + "\n")
                for p in both:
                    p.stdin.flush()
                self.assertEqual([p.stdout.readline() for p in both], ["ok\n"] * 2, i)
        for p in both:
            p.stdin.close()
            p.stdout.close()
            p.wait(10)


if __name__ == "__main__":
    unittest.main()
