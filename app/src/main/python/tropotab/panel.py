# panel.py - the app's own process: the Pi's panel (tropo_pi.py, its web server) for the app's window, and what a Pi runs beside
# it: the home station's mailbox, what is fetched each hour, the photos asked for over the air. It has the other two programs
# started and stopped (worker.py), as systemctl does there.

import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback

from . import air, boards, cards, claude, closer, detail, door, droid, fields, foretell, ground, jobs, log, own, page, patches, paths, position, proc, screen, serialport, settings, shelf, starfix, tiles, tracks, update, weather, webp, worker

PORTS = range(8088, 8099)           # the panel's own address on the tablet: the first of these that is free
OTHERS = 8080                       # ... and on its Wi-Fi, while it is open to other devices
UNITS = {"tropo-bridge.service": "bridge", "tropo-sstv.service": "sstv"}
FONT = os.path.join(paths.WEB, "DejaVuSans-Bold.ttf")


# --- The two other programs, as systemctl has them ----------------------------------------------------------------------------

class Programs:
    def __init__(self):
        self.lock = threading.RLock()

    def start(self, name, wait=30.0):
        with self.lock:
            os.makedirs(paths.BRIDGE_RUN, exist_ok=True)
            if not droid.program_start(name):
                return 1, "", "Android didn't start it. Try again"
            end = time.monotonic() + wait
            while not worker.running(name) and time.monotonic() < end:
                time.sleep(0.1)
        return 0, "", ""

    def stop(self, name):
        with self.lock:
            if not droid.program_stop(name):
                return 1, "", "It didn't stop. Close Tropo Tab and open it again"
            # What it was doing is over: gone with it, as systemd clears a service's folder in /run
            folder = paths.BRIDGE_RUN if name == "bridge" else paths.SSTV_RUN
            shutil.rmtree(folder, ignore_errors=True)
            os.makedirs(folder, exist_ok=True)
        return 0, "", ""

    def ctl(self, action, unit="", *more):
        name = UNITS.get(unit)
        if action == "poweroff":
            droid.quit()
            return 0, "", ""
        if name is None:
            return 4, "unknown", ""
        if action == "is-active":
            # Wanted counts as running: one that is being started, or started again after a fault, has the cable next
            return (0, "active", "") if droid.program_wanted(name) else (3, "inactive", "")
        if action == "start":
            return self.start(name)
        if action == "stop":
            return self.stop(name)
        if action == "restart":
            self.stop(name)
            return self.start(name)
        return 1, "", "not on a tablet"


# --- The tablet, as the page shows the Pi --------------------------------------------------------------------------------------------

class Tablet:
    def __init__(self):
        self.about = droid.about()
        self._now = (0.0, None)
        self._net = (0.0, None)
        self._own = (0.0, None)
        self.claude = lambda: None          # how it stands with Claude, while it is let in (claude.Visit.now)

    def now(self):
        """What changes (asked every 3 s at most: the page asks each second)"""
        if self._now[1] is None or time.monotonic() - self._now[0] > 3:
            v = droid.now()
            plug = droid.sound_plugged(False)
            v["jack"] = plug["name"] if plug else None
            v["listen"] = droid.sound_plugged(True) is not None
            v["cables"] = droid.usb_list()
            self._now = (time.monotonic(), v)
        return self._now[1]

    def own(self):
        """Whether Tropo has the tablet to itself, and what Tropo OS it is on"""
        if self._own[1] is None or time.monotonic() - self._own[0] > 5:
            c = droid.controls()
            self._own = (time.monotonic(), {"has": c["owner"], "os": c["os"]})
        return self._own[1]

    def network(self):
        if self._net[1] is None or time.monotonic() - self._net[0] > 10:
            self._net = (time.monotonic(), droid.network())
        return self._net[1]

    def status(self):
        """tropo_pi.pi_status() of a tablet"""
        import radio_panel
        n = self.now()
        return {"time": time.time(), "uptime": n["uptime"], "free_mb": n["free_mb"], "addresses": n["addresses"],
                "clock_synced": True, "card": n["jack"], "wifi_name": None, "read_only": False, "wifi_adapter": False,
                "wifi_band": None, "wifi_5": False,
                "tab": {"cables": [{k: c[k] for k in ("name", "allowed")} for c in n["cables"]], "battery": n["battery"],
                        "charging": n["charging"], "working": bool(radio_panel.jobs.running()), "claude": self.claude()}}


# --- The panel, fitted to the tablet --------------------------------------------------------------------------------------------------

class Panel:
    def __init__(self, folder):
        self.folder = folder
        self.programs = Programs()
        self.tablet = Tablet()
        self.door = door.Door(paths.DATA)
        self.pages = page.Pages(folder)
        self.updates = update.Updates(self.tablet.about)
        self.ground, self.closer = ground.Ground(), closer.Closer()
        self.weather, self.fields, self.drop = weather.Weather(), fields.Fields(), foretell.Log(os.path.join(paths.DATA, "weather", "kestrel.db"))
        self.fetching = None
        self.guest = None                   # the second server, while the panel is open to other devices
        proc.add(systemctl=self.programs.ctl, journalctl=self._journal,
                 timedatectl=lambda *a: (0, "yes", ""),        # (Android keeps the tablet's clock)
                 hostname=lambda *a: (0, " ".join(self.tablet.now()["addresses"]), ""),
                 ip=lambda *a: (0, "default", "") if self.tablet.network()["online"] else (0, "", ""))
        import camera
        import tropo_pi
        self.tp = tropo_pi
        self._fit(tropo_pi, camera)
        self._routes(tropo_pi.app)

    @staticmethod
    def _journal(*a):
        unit = a[a.index("-u") + 1] if "-u" in a else ""
        return 0, log.tail(UNITS.get(unit, "panel"), int(a[a.index("-n") + 1]) if "-n" in a else 40), ""

    def _fit(self, tp, camera):
        """What of the panel's names a Raspberry Pi"""
        import pi_update
        import radio_panel
        patches.stores()
        tp.FONT = camera.FONT = FONT
        tp.pi_status, tp.pi_slow = self.tablet.status, self.tablet.status
        tp.card_read_only = pi_update.read_only = lambda *a: False
        tp.sound_card = lambda: ("tablet", (droid.sound_plugged(False) or {}).get("name"))
        radio_panel.tool = jobs.tool(radio_panel)
        self.boards = boards.Boards(radio_panel, self.tp)
        self.air = air.Air(self)
        from . import camera as own
        own.install(camera, tp.CAM)
        self.star = starfix.Star(tp.CAM)
        import chat
        tp.CHAT.kind, tp.CHAT.device, tp.CHAT.ways, tp.CHAT.sure = chat.TABLET, lambda: "", droid.everybody, lambda: True
        # Where you are, when the radio doesn't say: put in where all of the Pi's programs look for the radio's
        self.position = position.Position(tp.bridge_status, tp.gps_db)
        tp.bridge_status = radio_panel.bridge_status = self.position.status
        tp.gps_receivers = self.position.receivers
        # The biggest maps: in the tablet, or on a memory card of its own. Whoever loads one, it goes where the tablet keeps it; and the aerial photos come as close
        # in as there is room for
        import sea3d_store
        self.shelf = shelf.Shelf(tp, self.ground, lambda: self.loader.busy() or sea3d_store.busy() or self.ground.busy() or self.closer.busy(), self.closer)
        self.closer.away, self.closer.moving, self.ground.finer = lambda: self.shelf.away("closer"), lambda: self.shelf.job["running"], self.closer.finer
        for kind, pack in (("sea", tp.SEA), ("aerial", tp.AERIAL)):
            self._kept(kind, pack)
        lines, read, tile = tp.AERIAL.lines, tp.AERIAL._read, tp.AERIAL.tile

        def _read(now=True):
            got = self.closer.over(read(now))   # (with a town's from close by, where those are here)
            if got and "whole" not in got:      # (it keeps what it gives out, so once is enough)
                got.update(cards.reach(got["have"]))
            return got

        def dot(z):
            m = 156543 * 0.79 / 2 ** z
            return "about %d m" % round(m) if m > 0.8 else "half a metre" if m > 0.35 else "about %d cm" % (round(m * 20) * 5)

        def sharp():
            got = tp.AERIAL._read()
            if not got:
                return []
            near = " Closer in some places: down to %s." % dot(got["zmax"]) if got["zmax"] > got["whole"] else ""
            return ["Sharp to %s to a dot.%s" % (dot(got["whole"]), near)]
        # (the map builder says of a card that is closer in some places how close, in its own words, which is said here)
        def near(*a, **kw):
            """A tile: the town's from close by before the others"""
            data = tiles.several(self.closer.folder, [a[:3]])[4:]
            return ("image/webp" if data[:4] == b"RIFF" else "image/jpeg", data) if data else tile(*a, **kw)

        def whose():
            v = self.closer.photos() and self.closer.view()
            return ["%s close up: %s." % (v["name"], v["credits"][0])] if v and v["credits"] else []
        tp.AERIAL._read, tp.AERIAL.tile = _read, near
        tp.AERIAL.lines = lambda: [re.sub(r" \(to zoom \d+\)$", "", t) for t in lines()] + sharp() + whose()
        self.loader = cards.Loader({"sea": tp.SEA, "aerial": tp.AERIAL}, self.shelf)
        # The panel asking itself (a camera photo sent on) needs no pass
        ask = tp.inner

        def inner(*a, **kw):
            self.door.inside.yes = True
            try:
                return ask(*a, **kw)
            finally:
                self.door.inside.yes = False
        tp.inner = inner
        # Claude let in for a while, by a door of its own
        self.door.claude = self.claude = claude.Visit(tp.app, lambda: self.tablet.now()["addresses"], inner)
        self.tablet.claude = self.claude.now

    def _kept(self, kind, pack):
        begin, end, off = pack.start, pack.finish, pack.remove

        def start(files):
            self.shelf.hold(kind)
            try:
                return begin(cards.photos(files, cards.room(pack), self.shelf.leave(kind)) if kind == "aerial" else files)
            except Exception:
                self.shelf.release(kind)
                raise

        def finish(*a, **kw):
            end(*a, **kw)
            self.shelf.release(kind)
            return pack.info()
        pack.start, pack.finish, pack.remove = start, finish, lambda: self.shelf.remove(kind, off)

    def _looked(self):
        """Before each request: somebody looks at the page while it asks how things are"""
        from flask import request
        if request.path in ("/api/status", "/api/gps/now"):
            self.position.looked = time.monotonic()

    # --- Its pages ---

    def _text(self, text, kind, keep=False):
        from flask import Response, request
        r = Response(text, mimetype=kind)
        r.set_etag(hashlib.sha256(text.encode()).hexdigest()[:32])
        r.headers["Cache-Control"] = "no-cache"
        return r.make_conditional(request)

    def _routes(self, app):
        from flask import Response, abort, jsonify, request, send_file

        import nzart_store
        import radio_panel
        tp, V = self.tp, app.view_functions
        first = app.before_request_funcs.setdefault(None, [])
        first[:] = [self.door.ask, self._looked] + [f for f in first if f is not tp.captive_portal]

        def pi(name, kind="text/javascript"):
            return lambda **kw: self._text(self.pages.get(name % kw if kw else name), kind)

        def sea3d_js(name):
            if not re.fullmatch(r"\w+", name) or not os.path.isfile(os.path.join(self.folder, "sea3d", name + ".js")):
                abort(404)
            return self._text(self.pages.get("sea3d/" + name + ".js"), "text/javascript")
        V["index"], V["sea3d_page"] = pi("panel.html", "text/html"), pi("sea3d/index.html", "text/html")
        V["map_js"], V["sat_js"], V["sea3d_js"] = pi("map.js"), pi("sat.js"), sea3d_js
        V["radio.pi_link_js"] = lambda: self._text(self.pages.get("pi_link.js") + "\n" + page.own("tab-save.js"),
                                                   "text/javascript")
        V["manifest"] = lambda: jsonify(name="Tropo Tab", short_name="Tropo Tab", start_url="/", display="standalone",
                                        background_color="#0b1014", theme_color="#0b1014",
                                        icons=[{"src": "/icon.png", "sizes": "192x192", "type": "image/png"}])
        V["icon"] = lambda: send_file(os.path.join(paths.WEB, "icon.png"), mimetype="image/png")
        V["api_update"] = lambda: jsonify(ok=True, installed=None, newest=None, newest_error="", run={}, read_only=False)

        # The 3D map, with the laser's ground in it once that is here (ground.py): a version of the map's own, so that a browser asks for its files afresh
        maps3d, file3d, get3d = V["api_sea3d"], V["sea3d_file"], V["api_sea3d_fetch"]

        def api_sea3d():
            self.shelf.look()
            j, got = maps3d().get_json(), self.ground.here()
            if j.get("map") and got:
                j["map"]["v"] += "-" + got.v
            return jsonify(dict(j, ground=self.ground.view(), away=self.shelf.away("3d")))

        def api_sea3d_fetch():
            if self.shelf.away("3d"):
                raise ValueError("The 3D map is on the tablet's memory card. Put it back in its slot")
            r = get3d()
            threading.Thread(target=self.ground.fetch, daemon=True, name="ground").start()
            return r

        def sea3d_file(v, name):
            import sea3d_store
            v, _, more = v.partition("-")
            data = self.ground.file(more, name, sea3d_store.file_path(v, name)) if more else None
            if data is None:
                return file3d(v, name)
            r = Response(data, mimetype="image/png" if name.endswith(".png") else "application/json")
            r.headers["Cache-Control"] = "max-age=31536000, immutable"
            return r
        V["api_sea3d"], V["sea3d_file"], V["api_sea3d_fetch"] = api_sea3d, sea3d_file, api_sea3d_fetch

        where = V["api_gps_now"]

        def gps_now():
            """Where you are, for the 3D map, each second: with no radio to say it, the tablet's own or a phone's. In its fix "stays": it goes nowhere"""
            p = self.position.now()
            if not p:
                r = where()
                j = r.get_json(silent=True) if hasattr(r, "get_json") else None
                if not j or not j.get("live") or not j.get("fix"):
                    return r
                j["fix"]["stays"] = self.position.stays("radio", time.monotonic() - j["age"], j["fix"])
                return jsonify(j)
            keys = ("lat", "lon", "speed_kmh", "course", "sats", "hdop", "alt")
            return jsonify(state="connected", live=True, age=round(time.monotonic() - p["at"], 2), fix=dict({k: p["fix"].get(k) for k in keys}, stays=self.position.stays(p["from"], p["at"], p["fix"])))
        V["api_gps_now"] = gps_now

        editor = V["radio.editor_page"]

        def editor_page():
            r = app.make_response(editor())
            if r.status_code == 200:            # (its styles for a finger, and a way out of the tablet's own sizes)
                r.set_data(r.get_data(as_text=True).replace("Tropo Pi", "Tropo Tab"))
            return r
        V["radio.editor_page"] = editor_page

        @app.after_request
        def in_our_words(r):
            if r.mimetype == "application/json" and request.path.startswith("/api/") and not r.direct_passthrough:
                data = r.get_data()
                if b" Pi" in data:
                    # (a place's note is the user's own: only an error is the program's there)
                    mine = {"error"} if request.path.startswith("/api/places") else page.TOLD
                    r.set_data(json.dumps(page.told(json.loads(data), names=mine)))
            return r

        for name, kind in (("tab.css", "text/css"), ("tab.js", "text/javascript"), ("tab-head.js", "text/javascript"), ("sound.js", "text/javascript"), ("tab-sound.js", "text/javascript"),
                           ("tab-unit.js", "text/javascript"), ("tab-boards.js", "text/javascript"), ("tab-air.js", "text/javascript"), ("tab-shelf.js", "text/javascript"), ("tab-closer.js", "text/javascript"), ("tab-own.js", "text/javascript"), ("tab-save.js", "text/javascript"),
                           ("tab-gps.js", "text/javascript"), ("tab-tracks.js", "text/javascript"), ("tab-weather.js", "text/javascript"), ("tab-rain.js", "text/javascript"), ("rain-worker.js", "text/javascript"), ("tab-kestrel.js", "text/javascript"),
                           ("tab-field.js", "text/javascript"), ("tab-wind.js", "text/javascript"), ("tab-sea.js", "text/javascript"), ("tab-today.js", "text/javascript"),
                           ("sunmoon.js", "text/javascript"), ("bites.js", "text/javascript"), ("tab-fish.js", "text/javascript"), ("tab-front.js", "text/javascript"), ("fish.json", "application/json"),
                           ("tab-screen.js", "text/javascript"), ("tab-claude.js", "text/javascript"), ("tab-star.js", "text/javascript"), ("starfix.js", "text/javascript"), ("starfix-worker.js", "text/javascript"), ("stars.json", "application/json"),
                           ("tides.js", "text/javascript"), ("tides.json", "application/json"),
                           ("wx-coast.json", "application/json"), ("sea3d.css", "text/css"), ("sea3d-ground.js", "text/javascript"), ("sea3d-light.js", "text/javascript"), ("sea3d-tracks.js", "text/javascript"), ("sea3d-reader.js", "text/javascript"),
                           ("sea3d-wasm.js", "text/javascript"), ("map-fast.js", "text/javascript"), ("map-worker.js", "text/javascript"),
                           ("map-wasm.js", "text/javascript")):
            app.add_url_rule("/" + name, "tab_" + name.replace(".", "_").replace("-", "_"),
                             lambda name=name, kind=kind: self._text(page.own(name), kind))

        @app.route("/fish/<name>.webp")
        def fish_photo(name):
            """A photograph of the fishing almanac's (web/fish.json has whose)"""
            path = os.path.join(paths.WEB, "fish", name + ".webp")
            return send_file(path, mimetype="image/webp", max_age=86400) if name.isalpha() and os.path.isfile(path) else abort(404)

        ok = tp.ok
        own.routes(app, ok, self.door)
        starfix.routes(app, ok, self.door, self.star)
        screen.routes(app, ok, self.door)
        screen.begun()
        claude.routes(app, ok, self.door, self.claude)

        @app.route("/api/tab")
        def api_tab():
            if request.args.get("on") == "wx":              # its Weather page is looked at
                try:
                    with open(paths.KESTREL_WATCH, "w"):
                        pass
                except OSError:
                    pass
            return ok(**self.view(by=self.door.known()))

        @app.route("/api/tab/set", methods=["POST"])
        def api_tab_set():
            j = request.get_json(force=True) or {}
            if any(k.startswith("claude") for k in j):
                raise ValueError("That is set in More > Claude")                       # (/api/tab/claude)
            if any(k.startswith("air") for k in j):
                raise ValueError("That is set in More > Radio by Bluetooth")           # (/api/tab/air)
            if "card" in j:
                raise ValueError("That is set in GPS > Memory card")                   # (/api/tab/card)
            if "boot" in j:
                droid.at_boot(bool(j.pop("boot")))
            if j:
                was = settings.get("others")
                if j.get("others") is False or (j.get("others") and not was):
                    self.door.forget()              # off: every other device out; on: a code of its own each time
                settings.put(**j)
                self.others()
                if "camera" in j:
                    tp.CAM.lost()
            return ok(**self.view(by=self.door.known()))

        @app.route("/api/tab/load", methods=["POST"])
        def api_tab_load():
            """A map from the card in the tablet's slot: {kind: sea or aerial}, or {stop: true}"""
            j = request.get_json(force=True) or {}
            if j.get("stop"):
                self.loader.stop()
            else:
                self.loader.start(str(j.get("kind")))
            return ok(maps=self.loader.view())

        @app.route("/api/tab/update", methods=["POST"])
        def api_tab_update():
            j = request.get_json(force=True) or {}
            if j.get("op") == "look":
                self.updates.look()
            elif j.get("op") == "get":
                self.updates.start()
            elif j.get("op") == "put":
                try:
                    self.updates.put(j.get("file"))
                except update.UpdateError as e:
                    raise ValueError(str(e))
            else:
                raise ValueError("op: look, get or put")
            return ok(update=self.updates.view())

        @app.route("/api/tab/boards", methods=["GET", "POST"])
        def api_tab_boards():
            """Tropo on a LilyGO radio that is on the cable, and the firmware of all of them kept on the tablet; POST {"look": true}: for newer ones, {"fetch": true}: all of them
            here now, {"stop": true}, {"keep": by itself from now on}, {"install": its board, "anyway"}"""
            j = request.get_json(force=True) or {} if request.method == "POST" else {}
            if "keep" in j:
                settings.put(fw_keep=bool(j["keep"]))
            if j.get("stop"):
                self.boards.stop()
            elif j.get("fetch") or j.get("look") or j.get("keep"):
                threading.Thread(target=self.boards.fetch if j.get("fetch") else self.boards.look_and_keep, daemon=True, name="boards").start()
            elif j.get("install"):
                self.boards.install(str(j["install"]), bool(j.get("anyway")))
            return ok(**self.boards.view())

        @app.route("/api/tab/air", methods=["GET", "POST"])
        def api_tab_air():
            """A LilyGO radio without its cable; POST {"op": look | pair (with "address" and "code") | cable (paired with the one that is on it) | use (one of the paired ones, by its
            "address") | forget (that one, or the one in use) | set (with "on")}"""
            if request.method == "POST":
                if self.door.known() != "app":
                    return jsonify(ok=False, error="Bluetooth is set on the tablet itself"), 403
                j = request.get_json(force=True) or {}
                op = j.get("op")
                if op == "look":
                    self.air.start(self.air.look)
                elif op == "pair":
                    self.air.start(self.air.pair, str(j.get("address") or ""), j.get("code"))
                elif op == "cable":
                    self.air.start(self.air.pair_by_cable)
                elif op == "forget":
                    self.air.forget(str(j.get("address") or "") or None)
                elif op == "use":
                    self.air.use(str(j.get("address") or ""))
                elif op == "set":
                    settings.put(air_on=bool(j.get("on")))
                else:
                    raise ValueError("op: look, pair, cable, use, forget or set")
            return ok(**self.air.view())

        @app.route("/api/tab/off", methods=["GET", "POST"])
        def api_tab_off():
            """The LilyGO radio that is connected switched off, by its cable or by Bluetooth (renew.py). GET: {"can", "t", "state": asked, done or error, "says"}"""
            now = lambda: tp.bridge_status().get("off") or {"can": False}                                                       # noqa: E731
            if request.method == "GET":
                return ok(off=now())
            if not now()["can"]:
                raise ValueError("This radio can't be switched off from here")
            t = time.time()
            with tp.pkt_lock:
                tp.pkt().add_cmd("board_off", {"t": t})
            return ok(t=t)

        packs = V["api_maps"]

        def api_map_packs():
            self.shelf.look()
            return packs()
        V["api_maps"] = api_map_packs

        @app.route("/api/tab/card", methods=["GET", "POST"])
        def api_tab_card():
            """The tablet's own memory card for the biggest maps (shelf.py). POST {"op": use, go (on, after what went wrong) or stop}"""
            if request.method == "POST":
                if self.door.known() != "app":
                    return jsonify(ok=False, error="The memory card is set on the tablet itself"), 403
                op = (request.get_json(force=True) or {}).get("op")
                if op == "use":
                    self.shelf.use()
                elif op == "stop":
                    self.shelf.stop()
                else:
                    raise ValueError("op: use or stop")
            return ok(card=self.shelf.view())

        @app.route("/api/tab/closer", methods=["GET", "POST"])
        def api_tab_closer():
            """A town from close by, its photos and its ground by laser (closer.py). POST {"op": get, stop or remove}"""
            if request.method == "POST":
                op = (request.get_json(force=True) or {}).get("op")
                if op not in ("get", "stop", "remove"):
                    raise ValueError("op: get, stop or remove")
                {"get": self.closer.start, "stop": self.closer.stop, "remove": self.closer.remove}[op]()
            return ok(closer=self.closer.view())

        @app.route("/tab/tiles/<any(sea, aerial):name>")
        def tab_tiles(name):
            """Tiles of the T-Deck's own maps, for the page's worker (web/map-worker.js): ?t=z/x/y,z/x/y,...; without, the sea floor's
            other colours"""
            pack = self.tp.AERIAL if name == "aerial" else self.tp.SEA
            if "t" not in request.args:
                return ok(colours=tiles.colours(pack) if name == "sea" else None)
            r = Response(tiles.several([self.closer.folder, pack.folder] if name == "aerial" else pack.folder, tiles.keys(request.args["t"])), mimetype="application/octet-stream")
            r.headers["Cache-Control"] = "no-store"
            return r

        @app.route("/api/tab/position", methods=["GET", "POST"])
        def api_tab_position():
            """Who says where you are; POST {"first": radio, tablet or phone, "track", "phone": on or off, "phone_at"}"""
            if request.method == "POST":
                j = request.get_json(force=True) or {}
                if "first" in j:
                    if j["first"] not in position.ORDER:
                        raise ValueError("first: radio, tablet or phone")
                    settings.put(position=j["first"])
                if "phone_at" in j and not re.fullmatch(r"(?:[\w.-]{1,50}(?::\d{1,5})?)?", str(j["phone_at"])):
                    raise ValueError("Type an address like 192.168.1.23 or 192.168.1.23:11123")
                settings.put(**{k: j[k] for k in ("track", "phone", "phone_at") if k in j})
            return ok(addresses=self.tablet.now()["addresses"], **self.position.view())

        @app.route("/api/tab/tracks", methods=["GET", "POST"])
        def api_tab_tracks():
            """Whose tracks are here (tracks.py); POST {"now": true}: what the radio that is connected has recorded since is asked for at once"""
            import gps_store
            st = tp.bridge_status()
            link = st.get("gps") or {}
            if request.method == "POST":
                if link.get("state") not in ("connected", "copying", "up to date"):
                    raise ValueError("No radio is connected")
                gps_store.nudge()
            db = tp.gps_db()
            try:
                return ok(radios=tracks.view(db, link, st.get("cable")), state=link.get("state") or "off")
            finally:
                db.close()

        @app.route("/api/tab/weather/<part>", methods=["GET", "POST"])
        def api_tab_weather(part):
            """What the Weather tab shows from the internet: sun (POST {"closed": true}: its warning was read), radar, rainbow (POST {"key"}), satellite (?kind=ir or day), ducting (POST {"on"});
            wind, sea and algae (?map=n, i or z: which of their maps are here, and that one looked at); place (?kind=air or sea&lat=&lon=);
            and, from no internet at all, kestrel: what the DROP by itself says of the weather to come, and its last day's readings"""
            w = self.weather
            if part == "kestrel":
                now = time.time()
                return ok(now=now, judge=self.drop.judge(now), rows=[[t, p, a, d] for t, p, a, _, d in self.drop.rows(now - 86400)])
            own = self.door.known() == "app"
            if part == "sun":
                if request.method == "POST" and own and (request.get_json(force=True) or {}).get("closed") is True:
                    w.storm_closed()
                return ok(**w.sun_view())
            if part == "radar":
                return ok(ahead=w.rain_ahead(), rainbow=w.bow_view(own), **w.radar())
            if part == "rainbow":                   # the key of Rainbow Weather's: POST {"key"}, "" to take it out
                if request.method == "POST":
                    if not own:
                        return jsonify(ok=False, error="The key is set on the tablet itself"), 403
                    try:
                        w.bow_set((request.get_json(force=True) or {}).get("key") or "")
                    except weather.WeatherError as e:
                        return jsonify(ok=False, error=str(e)), 400
                return ok(rainbow=w.bow_view(own))
            if part == "satellite" and request.args.get("kind", "ir") in weather.LAYERS:
                return ok(**w.satellite(request.args.get("kind", "ir")))
            if part in ("wind", "sea", "algae") and request.args.get("map", "n") in fields.MAPS:
                return ok(**self.fields.view(part, request.args.get("map", "n")))
            if part == "aloft":                     # (the radar's worker asks: the wind that carries the rain)
                return ok(**self.fields.aloft())
            if part == "place" and request.args.get("kind") in fields.PLACES:
                lat, lon = (float(request.args.get(k, "nan")) for k in ("lat", "lon"))
                if not (-60 < lat < -20 and 150 < lon <= 180):
                    raise ValueError("That place is outside New Zealand")
                return ok(**self.fields.place(request.args["kind"], lat, lon))
            if part == "ducting":
                if not own:                             # (his licence: shown to whoever has the tablet, passed on to nobody)
                    return ok(on=False, elsewhere=True)
                if request.method == "POST":
                    w.duct_set((request.get_json(force=True) or {}).get("on") is True)
                return ok(**w.duct_view())
            abort(404)

        def rain(get):
            try:
                data = get()
            except weather.WeatherError as e:           # (told as it is: web/rain-worker.js shows it)
                return Response(str(e), status=502 if e.code not in (401, 403, 429) else e.code, mimetype="text/plain", headers={"X-Tropo": "1"})
            return Response(data, mimetype="image/png", headers={"Cache-Control": "private, max-age=3600"}) if data else abort(404)

        @app.route("/tab/rain/<int:t>/<int:z>/<int:x>/<int:y>.png")
        def tab_rain(t, z, x, y):
            return rain(lambda: self.weather.rain_tile(t, z, x, y))

        @app.route("/tab/rainbow/<int:at>/<int:step>/<int:z>/<int:x>/<int:y>.png")
        def tab_rainbow(at, step, z, x, y):
            return rain(lambda: self.weather.bow_tile(at, step, z, x, y))

        @app.route("/tab/detail/<any(land, sea, tracks):of>.json")
        def tab_detail(of):
            """The topo map's detail (detail.py): what there is; and the cells of it that a worker asks for"""
            m = detail.has(of)
            return Response(json.dumps(m.head), mimetype="application/json", headers={"Cache-Control": "no-store"}) if m else abort(404)

        @app.route("/tab/detail/<any(land, sea, tracks):of>")
        def tab_detail_cells(of):
            m = detail.has(of)
            return Response(m.several(request.args.get("c", "")), mimetype="application/octet-stream", headers={"Cache-Control": "no-store"}) if m else abort(404)

        @app.route("/maps/north-island.topo")
        def tab_heights():
            """What the contour lines are drawn from: this tablet's own, or, in an app without it, the Pi's (which is the one for the radio, too)"""
            h = detail.heights()
            if not h:
                return self.tp.map_file("north-island.topo")
            r = Response(h[0], mimetype="application/octet-stream", headers={"Cache-Control": "no-cache"})
            r.set_etag(h[1])
            return r.make_conditional(request)

        @app.route("/tab/map/<kind>-<name>.json")
        def tab_map(kind, name):
            if name not in fields.MAPS or kind not in ("wind", "sea", "algae") or not os.path.exists(self.fields.file(kind, name)):
                abort(404)
            path = self.fields.file(kind, name)
            return send_file(path, mimetype="application/json", max_age=86400)

        @app.route("/tab/ducting/<name>.png")
        def tab_ducting(name):
            path = self.weather.duct_file(name)
            if self.door.known() != "app" or not re.fullmatch(r"f\d{3}|p[1-7]", name) or not settings.get("ducts") or \
                    not os.path.exists(path):
                abort(404)
            return send_file(path, mimetype="image/png", max_age=86400)

        @app.route("/tab/pdf/<name>")
        def tab_pdf(name):
            """One of NZART's PDFs in the window: Android's browser part shows none itself"""
            path = nzart_store.file_path(name)
            if path is None or not name.lower().endswith(".pdf"):
                abort(404)
            try:
                n = droid.pdf_pages(path)
            except OSError as e:
                raise ValueError("The PDF won't open: %s" % e)
            imgs = "".join('<img loading="lazy" src="/tab/pdf/%s/%d.png" alt="Page %d">' % (name, i + 1, i + 1)
                           for i in range(n))
            return self._text('<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width='
                              'device-width, initial-scale=1"><link rel="enclosure" href="/nzart/%s"><title>%s</title><style>body{margin:0;background:#2a323a}img{'
                              'display:block;width:100%%;min-height:60vh;background:#fff;margin-bottom:8px}</style></head>'
                              '<body>%s</body></html>' % (name, name.rsplit(".", 1)[0].replace("-", " "), imgs), "text/html")

        pdf_lock = threading.Lock()

        @app.route("/tab/pdf/<name>/<int:n>.png")
        def tab_pdf_page(name, n):
            path = nzart_store.file_path(name)
            if path is None or not name.lower().endswith(".pdf") or n < 1:
                abort(404)
            folder = os.path.join(paths.RUN, "pdf")
            os.makedirs(folder, exist_ok=True)
            st = os.stat(path)
            png = os.path.join(folder, "%s-%d-%d.png" % (hashlib.sha256(name.encode()).hexdigest()[:12], st.st_mtime, n))
            with pdf_lock:
                if not os.path.exists(png):
                    try:
                        droid.pdf_page(path, n - 1, 170, 2600, png + ".part")
                    except OSError:
                        abort(404)
                    os.replace(png + ".part", png)
            return send_file(png, mimetype="image/png", max_age=3600)
        assert radio_panel

    def view(self, by="app"):
        """/api/tab: what the tablet's own cards show"""
        n = self.tablet.now()
        others = self.guest is not None
        v = {"app": by == "app", "about": self.tablet.about, "now": {k: n[k] for k in (
            "battery", "charging", "battery_c", "free_mb", "may", "bluetooth", "jack", "listen", "uptime")},
            "cables": [{k: c[k] for k in ("name", "chip", "product", "allowed")} for c in n["cables"]],
            "maps": dict(self.loader.view(), card=self.shelf.view(), closer=self.closer.view()), "set": settings.all(), "boot": droid.at_boot(), "update": self.updates.view(),
            "net": {k: self.tablet.network()[k] for k in ("online", "free")}, "own": self.tablet.own(), "kestrel": self.kestrel(), "sun": self.weather.told(),
            "gps": dict(self.position.own_state, live=self.position.tablet(), acc=(self.position.own or {}).get("acc")),
            "others": {"on": others, "addresses": ["http://%s:%d" % (a, OTHERS) for a in n["addresses"]] if others else []}}
        if by == "app":
            v["others"]["code"] = self.door.code
        return v

    def kestrel(self):
        """How the look for the DROP goes (bleak/ writes it down): {"doing", "heard", "why"}, or None"""
        try:
            with open(paths.KESTREL) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    # --- Its servers ---

    def others(self):
        """The panel open to other devices on the Wi-Fi, or not, as the setting says"""
        from waitress import create_server
        want = settings.get("others")
        self.door.others = want
        if want and self.guest is None:
            try:
                self.guest = create_server(self.tp.app, host="0.0.0.0", port=OTHERS, threads=6, ident="Tropo Tab")
            except OSError as e:
                settings.put(others=False)
                self.door.others = False
                raise ValueError("Port %d is taken by another app: %s" % (OTHERS, e))
            threading.Thread(target=self.guest.run, daemon=True, name="others").start()
        elif not want and self.guest is not None:
            g, self.guest = self.guest, None
            g.close()

    def server(self):
        from waitress import create_server
        why = None
        for port in PORTS:
            try:
                s = create_server(self.tp.app, host="127.0.0.1", port=port, threads=8, ident="Tropo Tab")
            except OSError as e:
                why = e
                continue
            return s, "http://127.0.0.1:%d" % port
        raise RuntimeError("No port is free for the panel: %s" % why)

    # --- What goes on beside them ---

    def fetches(self):
        """The Pi's hourly timer (tropo-fetch.service): a newer build of the radio's firmware, NZART's maps, the satellites;
        and on a Wi-Fi that costs nothing the 3D map, once"""
        import fw_store
        import nzart_store
        import sat_store
        import sea3d_store
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        except OSError:
            pass
        last, wait = None, 60
        while True:
            time.sleep(wait)
            wait = 60
            try:
                self.closer.go()                        # (what is still to come of it, after the tablet was off or its card out)
                net = droid.network()
                if not net["online"] or (last is not None and time.monotonic() - last < 3600):
                    continue
                if self.shelf.job["running"]:           # (the maps are moving: nothing new comes to them meanwhile)
                    continue
                last = time.monotonic()
                self.fetching = "maps and firmware"
                for get in (fw_store.fetch, nzart_store.fetch, sat_store.fetch):
                    get()
                if self.updates.due():
                    self.updates.look()
                self.boards.timer(net["free"])
                self.shelf.look()
                if net["free"] and not self.shelf.away("3d") and not self.shelf.away("ground"):
                    self.fetching = "the 3D map"
                    sea3d_store.fetch()
                    self.ground.fetch()
            except Exception:                   # one that goes wrong must not be the last
                traceback.print_exc()
            finally:
                self.fetching = None

    def mailbox(self):
        """tropo-mail.service: nothing to do until More > Mail makes this the home station"""
        import mail_home
        while True:
            try:
                mail_home.main()
            except (Exception, SystemExit):
                traceback.print_exc()
            time.sleep(30)

    def busy(self):
        """Something that Android isn't to put to sleep, but for what the cable keeps it awake for"""
        import radio_panel
        import sea3d_store
        return bool(self.tp.sender.busy() or radio_panel.jobs.running() or radio_panel.link.session or self.loader.busy() or self.shelf.job["running"] or
                    self.updates.get["running"] or self.boards.get["running"] or self.fetching or droid.program_wanted("sstv") or sea3d_store.busy() or self.ground.busy() or
                    self.closer.busy() or self.guest is not None or self.claude.on() or self.position.busy())

    def tells(self):
        """The app's notification, and what it needs to know to rest or stop"""
        import radio_panel
        while True:
            try:
                self.shelf.look()
                says = self.tp.bridge_status()
                st, lily, by = says.get("gps") or {}, False, False
                self.drop.add(says.get("reading"))
                cables = droid.usb_list()
                job = radio_panel.jobs.job
                if job is not None and job.finished is None:
                    line = job.title
                elif cables and not any(c["allowed"] for c in cables):
                    line = "A radio cable is plugged in. Open Tropo Tab to allow it"
                elif st.get("state") in ("connected", "copying", "up to date"):
                    by = air.is_air(says.get("cable"))
                    line, lily = air.kind(settings.get("air_name")).replace("radio", "Radio") + " connected by Bluetooth" if by else "Radio connected", bool((st.get("radio") or {}).get("lily"))
                elif cables:
                    line = "The radio isn't answering"
                else:
                    line = "Looking for the %s by Bluetooth" % air.kind(settings.get("air_name")) if air.port() else "No radio connected" if not self.drop.about() else "Kestrel connected"
                droid.panel_state(line, self.busy(), settings.get("stay"), lily, bool(self.drop.about() or air.port()), by)
            except Exception:
                traceback.print_exc()
            time.sleep(4)


def main():
    began = time.monotonic()
    droid.panel_doing("Starting")
    for name in UNITS.values():             # left from a start that Android cut short: it may still have the cable
        droid.program_stop(name)
    folder = paths.setup(first=True)
    log.start("panel")
    proc.install()
    serialport.install()
    patches.new_start()
    droid.panel_doing("Starting")
    sys.argv = ["tropo_pi.py"]
    webp.install()
    p = Panel(folder)
    os.makedirs(p.tp.PHOTOS, exist_ok=True)
    # Everything the other processes import, imported here first: it unpacks what they need, once
    import sstv_rx
    import tropo_bridge
    import bleak
    assert sstv_rx and tropo_bridge and bleak
    server, at = p.server()
    try:
        p.others()
    except ValueError as e:
        print(e, flush=True)
    for name, f in (("camera", p.tp.cam_loop), ("mail", p.mailbox), ("fetch", p.fetches), ("tells", p.tells), ("chat", p.tp.CHAT.run),
                    ("weather", p.weather.run), ("fields", p.fields.run), ("position", p.position.run), ("phone", p.position.phone.run)):
        threading.Thread(target=f, daemon=True, name=name).start()
    droid.panel_ready(at, p.door.key)
    print(time.strftime("%H:%M:%S"), "Tropo Tab %s at %s after %.1f s" % (p.tablet.about.get("version"), at,
                                                                         time.monotonic() - began), flush=True)
    if p.tablet.about.get("debug"):         # (tests/on_device.py asks as the app's window does)
        with open(os.path.join(paths.RUN, "pass"), "w") as f:
            f.write(p.door.key)
    open(paths.STARTED, "w").close()
    threading.Thread(target=p.programs.start, args=("bridge",), daemon=True, name="bridge").start()
    server.run()
