# claude.py - Claude let in to work the tablet, for a while (More > Claude, web/tab-claude.js). It comes as any other device does, by a browser on the same Wi-Fi
# and a code off the tablet's screen, but by a door of its own: another port, which is open only while that is switched on, for an hour at a time. And what it
# may do there is less.
#
# It sees the pages, your position on them. What is more private than that has a switch each, off to begin with: messages and mail, pictures, and this tablet's
# own screen. What would change something, the tablet asks about first: a box over whatever page is open there, with what is about to happen in words made here, out of the
# request itself, whatever the page in Claude's window says. What goes on the air, deletes, writes to a radio, uses the camera or switches something off is asked about each time;
# ordinary changes can be allowed until Claude is out again. No answer in a minute is a no, and what was turned down isn't asked again for a while. Some
# things can't be done by this door at all: the tablet's own Wi-Fi, keys and passwords, pairing a radio, and this door itself. Nothing that comes through it can
# open it, hold it open, or answer for whoever holds the tablet.

import collections
import hmac
import json
import os
import re
import secrets
import threading
import time
import traceback

from flask import Response, jsonify, request

from . import door, droid, paths, settings

PORT = 8081
LONG = (30, 60, 180)            # how long it can be let in for at a time, in minutes
ANSWER_S = float(os.environ.get("TROPOTAB_CLAUDE", 60))    # a question that nobody has answered by then: no. (The tests have less patience)
ASKING = 3                      # so many can wait for an answer at once
REST_S = 120                    # what was turned down isn't asked again for so long
KEPT = 200                      # what it did: so much is kept
COOKIE = "claude"
FILE = os.path.join(paths.DATA, "claude.json")

# --- What it may do ------------------------------------------------------------------------------------------------------------------------

FREE, QUIET, CHANGE, EACH, NEVER = "free", "quiet", "change", "each", "never"
SEES = {"messages": "messages, mail and voice memos", "pictures": "pictures", "screen": "this tablet's screen"}

# What is only looked at, where that isn't free: the first that fits. Everything else that only looks is
LOOKS = [(kind, re.compile(path)) for kind, path in (
    (NEVER, r"/camera/live\.jpg|/codeplug/.+|/api/link/.+|/api/tab/(own|star|screen)(/.+)?|/(screen|star)/.+"),
    ("screen", r"/tab/claude/screen\.jpg"),
    ("messages", r"/api/(summary|chat|mail|dmr|tlink|memos)|/api/mail/.+|/api/packet/(aprs|mail)(/.+)?|/packet/terminal\.txt|/(chat|memos|mail/files|dmr/file|tlink/file)/.+"),
    ("pictures", r"/api/(photos|camera|received)|/(photos|camera|received)/.+|/live\.jpg"))]


def _op(**kinds):
    """A request whose "op" says what it does: {op: (kind, words)}"""
    return lambda j: kinds.get(str(j.get("op")), (EACH, None))


def _boards(j):
    if j.get("install"):
        return EACH, "put Tropo's firmware on the radio that is on the cable, or connected by Bluetooth"
    if j.get("fetch") or j.get("keep"):
        return CHANGE, "download the newest firmware for the radios, to keep on the tablet"
    return FREE, "stop the download" if j.get("stop") else "look for newer firmware for the radios"


def _set(j):
    """The tablet's own settings. Not who is let in, or what Claude may see"""
    return (NEVER, "change who is let in") if any(k == "others" or k.startswith("claude") for k in j) else (CHANGE, "change the tablet's settings")


def _load(j):
    return (FREE, "stop loading a map") if j.get("stop") else (EACH, "load a map from the memory card")


# What does something: how it is asked about, and what it is, after "Claude wants to". Where one address does several things, a function of what was sent
RULES = [(kind, re.compile("(?:%s) (?:%s)" % (how, path)), words) for kind, how, path, words in (
    # Stops something, or only looks for what is new
    (FREE, "POST", r"/api/(stop|memos/fm/stop|dmr/test/stop)", "stop what is being sent"),
    (FREE, "POST", r"/api/firmware/check", "look for newer firmware"),
    (FREE, "POST", r"/api/nzart/check", "look for newer repeater maps"),
    (FREE, "POST", r"/api/sat/update", "look up where the satellites are"),
    (FREE, "POST", r"/api/tab/tracks", "ask the radio for its newest tracks"),
    (FREE, "POST", r"/api/tab/claude/show", "show a page on the tablet"),
    # What the page does by itself as it opens. From Claude's window it does nothing: your messages stay unread, the tablet's clock as it is, and a storm's warning open
    (QUIET, "POST", r"/api/(clock|chat/read|packet/aprs/[^/]+/read|tab/weather/sun)", ""),
    # Not by this door
    (NEVER, "POST", r"/api/tab/claude", "change what Claude may do"),
    (NEVER, "POST", r"/api/(tab/own|wifi|wifi/band)", "change the tablet's own settings or Wi-Fi"),
    (NEVER, "POST", r"/api/tab/air", "change which radio is used by Bluetooth"),
    (NEVER, "POST", r"/api/tab/(star|screen)", "use the star camera or the screenshots"),
    (NEVER, "POST", r"/api/tab/weather/.+", "change the weather's key or maps"),
    (NEVER, "POST", r"/api/tab/card", "change the tablet's memory card"),
    (NEVER, "POST", r"/api/link/.+", "use the codeplug editor"),
    (NEVER, "POST|PUT|DELETE", r"/api/maps/(sea|aerial)(/.+)?", "change the maps on the tablet"),
    (NEVER, "POST|DELETE", r"/api/firmware/stock", "change the radio's original firmware file"),
    # On the air
    (EACH, "POST", r"/api/send", "send a picture on the radio"),
    (EACH, "POST", r"/api/tone", "send a test tone on the radio"),
    (EACH, "POST", r"/api/aprs/beacon", "send your position on the radio, by APRS"),
    (EACH, "POST", r"/api/packet/aprs(/msg/\d+/again)?", "send an APRS message on the radio"),
    (EACH, "POST", r"/api/packet/connect", "call a station on the radio, by packet"),
    (EACH, "POST", r"/api/packet/line", "send a line on the radio, by packet"),
    (EACH, "POST", r"/api/packet/disconnect", "end the packet connection"),
    (EACH, "POST", r"/api/packet/mail", "leave a message in the packet mailbox, for a station to collect"),
    (EACH, "POST", r"/api/packet/settings", "change packet radio's settings"),
    (EACH, "POST", r"/api/dmr/(send|msg/\d+/again)", "send a message on the radio, by DMR"),
    (EACH, "POST", r"/api/dmr/file", "send a file on the radio, by DMR"),
    (EACH, "POST", r"/api/dmr/test", "send a test on the radio, by DMR"),
    (EACH, "POST", r"/api/dmr/settings", "change DMR's settings"),
    (EACH, "POST", r"/api/tlink/(send|msg/\d+/again)", "send a message on the radio, by the 70 cm link"),
    (EACH, "POST", r"/api/tlink/file", "send a file on the radio, by the 70 cm link"),
    (EACH, "POST", r"/api/tlink/(settings|hz)", "change the 70 cm link's settings"),
    (EACH, "POST", r"/api/memos/rec/[^/]+/(packet|fm)", "send a voice memo on the radio"),
    (EACH, "POST", r"/api/camera/[^/]+/send", "send on a photo from the camera"),
    (EACH, "POST", r"/api/mail/(checkin|home/now|home/check)", "check in for mail on the radio, or read the mailbox"),
    (EACH, "POST", r"/api/mail/cancel", "stop the check-in for mail"),
    (EACH, "POST", r"/api/mail/draft/send", "send the email that is being written, at the next check-in"),
    (EACH, "POST", r"/api/mail/(settings|approved|want|\d+/rest)", "change what mail does"),
    (EACH, "POST", r"/api/chat", "put a message on Tropo Chat, for everybody on this Wi-Fi"),
    (EACH, "POST", r"/api/aprs/region", "set the radio's APRS frequency to New Zealand's"),
    (EACH, "POST", r"/api/board", "change the radio's own settings"),
    (EACH, "POST", r"/api/sat/track", lambda j: (EACH, "stop following the satellite" if j.get("stop") else "tune the radio to a satellite, and follow it")),
    (EACH, "POST", r"/api/sat/radio", _op(read=(EACH, "read the satellites that the radio holds"), load=(EACH, "write the satellites to the radio"))),
    # Written to a radio, or switched off
    (EACH, "POST", r"/api/firmware/install", "write firmware to the radio"),
    (EACH, "POST", r"/api/firmware/radios", _op(find=(EACH, "look for radios on the cables"), install=(EACH, "write firmware to several radios"))),
    (EACH, "POST", r"/api/firmware/map", _op(load=(EACH, "write the contour map to the radio"), check=(EACH, "check the contour map on the radio"), erase=(EACH, "erase the contour map on the radio"))),
    (EACH, "POST", r"/api/codeplug/backup", "read the radio's codeplug, and keep a copy"),
    (EACH, "POST", r"/api/codeplug/[^/]+/[^/]+/restore", "write an older codeplug back to the radio"),
    (EACH, "POST", r"/api/cpedit/write", "write the changed codeplug to the radio"),
    (EACH, "POST", r"/api/tab/boards", _boards),
    (EACH, "POST", r"/api/tab/off", "switch the radio off"),
    (EACH, "POST", r"/api/system/.+", "restart the tablet or switch it off"),
    (EACH, "POST", r"/api/tab/update", _op(look=(FREE, "look for an update"), get=(EACH, "download Tropo's update"), put=(EACH, "install Tropo's update. Tropo starts again, and Claude is out"))),
    (EACH, "POST", r"/api/bridge/.+", "stop or restart the connection to the radio"),
    # The camera, and big downloads
    (EACH, "POST", r"/api/camera/take", "take a photo with the tablet's camera"),
    (EACH, "POST", r"/api/maps/3d/fetch", "download the 3D map"),
    (EACH, "POST", r"/api/tab/closer", _op(get=(EACH, "download a town close up, several gigabytes"), stop=(FREE, "stop the download"), remove=(EACH, "delete the town's close-up maps"))),
    (EACH, "POST", r"/api/tab/load", _load),
    # Deleted
    (CHANGE, "DELETE", r"/api/mail/draft(/.+)?", "take something out of the email that is being written"),
    (EACH, "DELETE", r"/api/places/\d+", "delete a place from the map"),
    (EACH, "POST", r"/api/gps/delete", "delete tracks"),
    (EACH, "DELETE", r"/api/(photos|camera|received)/.+", "delete a picture"),
    (EACH, "DELETE", r"/api/chat/.+", "delete a message from Tropo Chat"),
    (EACH, "DELETE", r"/api/memos/.+", "delete a voice memo"),
    (EACH, "DELETE", r"/api/mail/approved", "take an address off the approved ones for mail"),
    (EACH, "DELETE", r"/api/mail/\d+", "delete an email"),
    (EACH, "DELETE", r"/api/(packet/aprs|dmr/msg|tlink/msg|packet/mail)/.+", "delete messages"),
    (EACH, "DELETE", r"/api/(dmr|tlink)/msgs", "delete all of its messages"),
    (EACH, "DELETE", r"/api/(aprs|packet/heard|packet/term)", "clear what was heard"),
    (EACH, "DELETE", r"/api/codeplug/.+", "delete a copy of the radio's codeplug"),
    (CHANGE, "DELETE", r"/api/cpedit/.+", "take something out of the codeplug that is being edited"),
    # Ordinary changes: nothing leaves the tablet, and they can be changed back
    (CHANGE, "POST", r"/api/settings", "change Tropo's settings"),
    (CHANGE, "POST", r"/api/tab/set", _set),
    (CHANGE, "POST", r"/api/tab/position", "change where the position comes from"),
    (CHANGE, "POST", r"/api/places", "put a place on the map"),
    (CHANGE, "POST", r"/api/places/gpx", "put the places of a file on the map"),
    (CHANGE, "POST", r"/api/places/\d+", "change a place on the map"),
    (CHANGE, "POST", r"/api/rx/.+", "listen for pictures, or stop listening"),
    (CHANGE, "POST", r"/api/sat/(settings|paste)", "change what the satellites page shows"),
    (CHANGE, "POST", r"/api/cpedit/.+", "change the codeplug that is being edited. Nothing goes to the radio yet"),
    (CHANGE, "POST", r"/api/mail/draft(/.+)?", "write an email. It isn't sent yet"),
    (CHANGE, "POST", r"/api/mail/\d+/reply", "begin a reply to an email. It isn't sent yet"),
    (CHANGE, "POST", r"/api/camera/(settings|[^/]+/turn)", "change a photo, or how the camera takes them"),
    (CHANGE, "POST", r"/api/photos|/api/received/[^/]+/use", "add a picture to those to send"),
    (CHANGE, "POST", r"/api/memos", "add a voice memo to those to send"))]


def rule(method, path, j=None):
    """(how it is asked about, what it is in words) of a request"""
    if method in ("GET", "HEAD", "OPTIONS"):
        for kind, p in LOOKS:
            if p.fullmatch(path):
                return kind, "look at " + SEES[kind] if kind in SEES else "look at that"
        return FREE, "look"
    for kind, p, words in RULES:
        if p.fullmatch(method + " " + path):
            if callable(words):
                kind, words = words(j if isinstance(j, dict) else {})
            return kind, words or "do something that Tropo has no words for (%s %s)" % (method, path)
    return EACH, "do something that Tropo has no words for (%s %s)" % (method, path)


# --- What exactly, for who is asked --------------------------------------------------------------------------------------------------------

SAYS = {"to": "To", "text": "Text", "body": "Text", "comment": "Text", "subject": "Subject", "who": "Name", "name": "Name", "mode": "Mode", "via": "By", "call": "Callsign", "callsign": "Callsign",
        "note": "Note", "kind": "Kind", "days": "Days", "install": "For", "tag": "Version", "hz": "Frequency in Hz", "mhz": "MHz", "ssid": "SSID", "addr": "Address", "address": "Address", "id": "Which",
        "peer_id": "Its DMR ID", "mycall": "Callsign", "level": "Loudness", "ack": "Asks for a receipt", "pos": "With your position", "size": "Size", "lit": "Screen stays on"}
LINES, LETTERS = 12, 1500


def _said(v):
    if isinstance(v, bool):
        return "on" if v else "off"
    if isinstance(v, (list, tuple)):
        if all(isinstance(x, (str, int, float)) for x in v):
            return ", ".join(str(x) for x in v[:12]) + (" and %d more" % (len(v) - 12) if len(v) > 12 else "")
        return "%d of them" % len(v)
    if isinstance(v, dict):
        return ", ".join("%s %s" % (k, _said(x)) for k, x in v.items())
    return str(v)


def lines(j):
    """What was sent along, as [[name, value]]: all of it, shortened only where it says so"""
    flat, out = [], []
    for k, v in (j.items() if isinstance(j, dict) else ()):
        flat += list(v.items()) if isinstance(v, dict) else [(k, v)]
    at = dict(flat)
    if all(isinstance(at.get(k), (int, float)) for k in ("lat", "lon")):
        m = 1e-7 if abs(at["lat"]) > 90 or abs(at["lon"]) > 180 else 1
        out.append(["Position", "%.5f, %.5f" % (at["lat"] * m, at["lon"] * m)])
        flat = [(k, v) for k, v in flat if k not in ("lat", "lon")]
    for k, v in flat:
        v = "(nothing)" if v is None or v == "" else _said(v)
        out.append([SAYS.get(k) or str(k).replace("_", " ").capitalize(), v if len(v) <= LETTERS else v[:LETTERS] + "… (%d more letters)" % (len(v) - LETTERS)])
    return out if len(out) <= LINES else out[:LINES - 1] + [["And", "%d more settings" % (len(out) - LINES + 1)]]


class Visit:
    """The door, and what is going on behind it. app: the panel's (Flask); addresses: the tablet's on its Wi-Fi; inner: the panel asking itself"""

    def __init__(self, app, addresses, inner):
        self.app, self.addresses, self.inner = app, addresses, inner
        self.lock = threading.RLock()
        self.server, self.until, self.long, self.running = None, 0.0, 60, None
        self.code, self.keys, self.wrong, self.shut = "", set(), 0, 0.0
        self.changes = False                # ordinary changes are allowed until it is out
        self.asks, self.n = [], 0           # the questions that wait for an answer, the oldest first
        self.noes = {}                      # what was turned down, and when
        self.seen, self.looked = 0.0, set()     # when Claude's window last asked for something; and what it has seen of what has a switch
        self.shown = None                   # the page that it has the tablet show
        self.did = collections.deque(self._kept(), maxlen=KEPT)

    # --- Open and shut ---

    def on(self):
        return self.server is not None and time.monotonic() < self.until

    def open(self, minutes=60):
        """Let in for so many minutes from now: with a new code when it was shut, for longer when it was open"""
        from waitress import create_server
        if minutes not in LONG:
            raise ValueError("For %s minutes" % ", ".join(map(str, LONG)))
        with self.lock:
            more, until = self.on(), time.monotonic() + 60 * minutes
            if not more:
                self._end()
                if self.running:
                    self.running.join(5)    # (the one before is gone, and its port free again)

                def theirs(env, start):
                    env[door.CLAUDE] = True
                    return self.app(env, start)
                try:
                    server = create_server(theirs, host="0.0.0.0", port=PORT, threads=8, ident="Tropo Tab")
                except OSError as e:
                    raise ValueError("Port %d is taken by another app: %s" % (PORT, e))
                self.server, self.code, self.keys, self.wrong, self.shut = server, door.Door._new(), set(), 0, 0.0
                self.changes, self.noes, self.seen, self.looked, self.shown, self.until = False, {}, 0.0, set(), None, until
                self.running = threading.Thread(target=self._run, args=(server,), daemon=True, name="claude")
                self.running.start()
            self.until, self.long = until, minutes
        self.tell("You let Claude in %sfor %s" % ("again " if more else "", "%d minutes" % minutes if minutes < 60 else "an hour" if minutes == 60 else "%d hours" % (minutes // 60)))

    def _run(self, server):
        threading.Thread(target=self._clock, args=(server,), daemon=True, name="claude-clock").start()
        try:
            server.run()
        except Exception:
            traceback.print_exc()

    def _clock(self, server):
        while self.server is server:
            if time.monotonic() >= self.until:
                self.close("The time was up")
                return
            time.sleep(0.5)

    def close(self, why="You stopped it"):
        with self.lock:
            was = self._end()
        if was:
            self.tell(why + ": Claude is out")

    def _end(self):
        """(The questions that still wait are a no; a browser that was let in is out, its connection open or not: ask() looks at this, not at the port)"""
        s, self.server, self.until, self.keys = self.server, None, 0.0, set()
        for q in self.asks:
            q["event"].set()
        if s is not None:
            threading.Thread(target=self._shut, args=(s,), daemon=True, name="claude-ends").start()
        return s is not None

    @staticmethod
    def _shut(server):
        """The port closed, once what was just being answered has gone, and with it the connections that a browser keeps open. By the server's own thread, which would hold
        the port a second longer if another closed it"""
        time.sleep(0.5)
        for c in list(server.active_channels.values()):
            c.will_close = True
        server.trigger.pull_trigger(server.close)

    # --- Who comes through it (door.py asks) ---

    def known(self):
        t = request.cookies.get(COOKIE) or ""
        return "claude" if self.on() and len(t) > 20 and door._mark(t) in self.keys else None

    def no(self, why, code=403):
        return jsonify(ok=False, error=why), code

    def ask(self):
        """Before every request by this door: None to let it go on, or the answer instead. What is asked about waits here until the tablet has answered"""
        if not self.on():
            return Response("Claude isn't let in now. That is switched on in More > Claude, on the tablet.\n", status=403, mimetype="text/plain")
        if not self.known():
            if request.path == "/tab/door" and request.method == "POST":
                return self._try(request.form.get("code") or "")
            if request.path == "/" and request.method == "GET":
                return Response(door.PAGE % ASK, status=401, mimetype="text/html", headers={"Cache-Control": "no-store"})
            return Response("Open Tropo Tab's page first.\n", status=401, mimetype="text/plain")
        self.seen = time.monotonic()
        looks = request.method in ("GET", "HEAD", "OPTIONS")
        if not looks and request.headers.get("X-Tropo") != "1":             # (as the panel itself has it: nobody is asked about what it would refuse)
            return self.no("Only from Tropo's own page")
        j = None if looks or request.files else request.get_json(force=True, silent=True)
        kind, words = rule(request.method, request.path, j)
        if kind in SEES:
            if settings.get("claude_sees").get(kind) is not True:
                return self.no("Claude can't see %s. That is switched on in More > Claude, on the tablet" % SEES[kind])
            with self.lock:
                new = kind not in self.looked
                self.looked.add(kind)
            if new:                                                         # (once: a page asks for its list every few seconds)
                self.tell(words, "free")
            return None
        if kind == QUIET:
            return jsonify(ok=True)
        if looks:
            return None if kind == FREE else self.no("That is only for the tablet itself")
        if kind == NEVER:
            self.tell(words, "never")
            return self.no("That can only be done on the tablet itself")
        if kind == FREE or kind == CHANGE and self.changes:
            self.tell(words, "free" if kind == FREE else "all", j)
            return None
        return self._question(kind, words, j)

    def _try(self, code):
        with self.lock:
            now = time.monotonic()
            if now < self.shut:
                said = "Too many wrong codes. Wait a minute, then type the new one from the tablet."
            elif hmac.compare_digest("".join(c for c in code if c.isdigit()), self.code):
                self.wrong = 0
                token = secrets.token_urlsafe(24)
                self.keys.add(door._mark(token))
                r = Response(status=303, headers={"Location": "/"})
                r.set_cookie(COOKIE, token, httponly=True, samesite="Strict")
                return r
            else:
                self.wrong += 1
                said = "That isn't the code. " + ASK
                if self.wrong >= door.TRIES:
                    self.wrong, self.shut, self.code = 0, now + door.REST_S, door.Door._new()
        return Response(door.PAGE % ('<span class="bad">%s</span>' % said), status=401, mimetype="text/html", headers={"Cache-Control": "no-store"})

    # --- What the tablet is asked ---

    def _which(self, method, path):
        """What a number in the address stands for: ([[name, value]], a picture of it)"""
        m = re.fullmatch(r"/api/(photos|camera)/(\w+)(/send)?", path)
        if m and m.group(2) not in ("take", "settings"):
            return [], "/%s/%s/thumb.jpg" % m.group(1, 2)
        m = re.fullmatch(r"/api/received/([\w-]+)(/use)?", path)
        if m:
            return [], "/received/%s.jpg" % m.group(1)
        for p, list_, get, name in ((r"/api/places/(\d+)", "/api/places", "places", "name"), (r"/api/chat/(\w+)", "/api/chat", "posts", "text")):
            m = re.fullmatch(p, path)
            if m and method == "DELETE":
                try:
                    return [[name.capitalize(), str(x[name])] for x in self.inner("GET", list_).get(get) or () if str(x.get("id")) == m.group(1) and x.get(name)], None
                except ValueError:
                    return [], None
        return [], None

    def _question(self, kind, words, j):
        path = request.method + " " + request.path
        what, picture = self._which(request.method, request.path)
        sent = dict(j) if isinstance(j, dict) else {}
        if "op" in sent and rule(request.method, request.path, dict(sent, op=None))[1] != words:
            del sent["op"]                      # (the words say what that is)
        for k, at in (("photo", "photos"), ("camera", "camera")) if picture is None and request.path in ("/api/send", "/api/chat") else ():
            if re.fullmatch(r"[\w-]+", str(sent.get(k) or "")):
                picture = "/%s/%s/thumb.jpg" % (at, sent.pop(k))
        what += lines({k: v for k, v in request.args.items()}) + lines(sent) + lines({k: v for k, v in request.form.items()})
        for f in request.files.values():
            what.append(["File", "%s, %d KB" % (f.filename or "without a name", max(1, (request.content_length or 0) // 1000))])
        if j is None and not request.files and not request.form and (request.content_length or 0) > 2:
            what.append(["With it", "%d bytes that aren't in words" % request.content_length])
        with self.lock:
            now = time.monotonic()
            self.noes = {k: t for k, t in self.noes.items() if now - t < REST_S}
            if path in self.noes:
                return self.no("That was turned down on the tablet just now")
            if len(self.asks) >= ASKING:
                return self.no("The tablet is asking about something else. Wait for its answer")
            self.n += 1
            q = {"id": self.n, "words": words, "what": what, "picture": picture, "all": kind == CHANGE, "ends": now + ANSWER_S, "yes": None, "event": threading.Event()}
            self.asks.append(q)
        q["event"].wait(ANSWER_S)
        with self.lock:
            self.asks.remove(q)
            yes = q["yes"] is True and self.on()
            if not yes and q["yes"] is False:
                self.noes[path] = time.monotonic()
        self.tell(words, "yes" if yes else "no" if q["yes"] is False else "none", sent, what)
        return None if yes else self.no("It was turned down on the tablet" if q["yes"] is False else "Nobody answered on the tablet, so it wasn't done")

    def answer(self, n, yes, all_=False):
        """What whoever holds the tablet says to a question; all_: and to every ordinary change after it"""
        with self.lock:
            for q in self.asks:
                if q["id"] == n and q["yes"] is None:
                    q["yes"] = bool(yes)
                    if yes and all_ and q["all"]:
                        self.changes = True
                        for o in self.asks:             # (those that wait behind it too)
                            if o["all"] and o["yes"] is None:
                                o["yes"] = True
                                o["event"].set()
                    q["event"].set()
                    return
        raise ValueError("That question isn't open any more")

    # --- What it did, and how it stands ---

    def _kept(self):
        try:
            with open(FILE) as f:
                return [d for d in json.load(f)["did"] if isinstance(d, dict) and "t" in d and "words" in d][-KEPT:]
        except (OSError, ValueError, KeyError, TypeError):
            return []

    def tell(self, words, how="", j=None, what=None):
        """Written down: how: free, all (with the ordinary changes), yes, no, none (nobody answered), never; "": what you did yourself"""
        what = lines(j) if what is None else what
        d = {"t": time.time(), "words": words, "how": how, "what": "; ".join("%s: %s" % (k, v) for k, v in what)[:300]}
        with self.lock:
            self.did.append(d)
            try:
                with open(FILE + ".part", "w") as f:
                    json.dump({"did": list(self.did)}, f)
                os.replace(FILE + ".part", FILE)
            except OSError:
                traceback.print_exc()

    def now(self):
        """For the page's status each second, in every window: None while nobody is let in"""
        with self.lock:
            if not self.on():
                return None
            t = time.monotonic()
            return {"left": round(self.until - t), "here": t - self.seen < 10, "asks": [dict({k: q[k] for k in ("id", "words", "what", "picture", "all")}, left=max(0, round(q["ends"] - t)))
                                                                                       for q in self.asks if q["yes"] is None], "show": self.shown}

    def view(self, by):
        """Its page: {"me": whose window this is: app, guest or claude, ...}. The code is for the tablet's own alone"""
        v = {"me": by, "now": self.now(), "sees": settings.get("claude_sees")}
        if by == "app":
            v.update(code=self.code if self.on() else None, addresses=["http://%s:%d" % (a, PORT) for a in self.addresses()], changes=self.changes, long=self.long, did=list(self.did)[::-1][:60])
        return v

    def show(self, page, view=None, layer=None):
        if not re.fullmatch(r"s-[a-z]{1,12}", str(page)):
            raise ValueError("Which page?")
        at = None
        if isinstance(view, dict):
            at = {k: float(view[k]) for k in ("x", "y", "r")}
        with self.lock:
            self.n += 1                     # (one count with the questions, for as long as Tropo runs: a number that the page hasn't had is a new one)
            self.shown = {"n": self.n, "page": page, "view": at, "layer": layer if layer in ("topo", "sea", "dark", "aerial") else None}


ASK = "Type the code from the tablet. It is in More &gt; Claude. This window is for Claude to work in."


def routes(app, ok, whose, visit):
    from flask import abort

    @app.route("/api/tab/claude", methods=["GET", "POST"])
    def api_tab_claude():
        """POST, from the tablet's own window only: {"on": minutes, or 0 to stop}, {"answer": a question's number, "yes", "all"}, {"sees": {messages, pictures or screen: on or off}} or {"clear": true}: the list"""
        by = whose.known()
        if request.method == "POST":
            if by != "app":
                return jsonify(ok=False, error="That is set on the tablet itself"), 403
            j = request.get_json(force=True) or {}
            if "answer" in j:
                visit.answer(int(j["answer"]), j.get("yes") is True, j.get("all") is True)
            if "sees" in j:
                v = dict(settings.get("claude_sees"))
                v.update({k: bool(x) for k, x in dict(j["sees"]).items() if k in SEES})
                settings.put(claude_sees=v)
            if "on" in j:
                visit.open(int(j["on"])) if j["on"] else visit.close()
            if j.get("clear") is True:
                visit.did.clear()
                visit.tell("You cleared this list")
        return ok(**visit.view(by))

    @app.route("/api/tab/claude/show", methods=["POST"])
    def api_tab_claude_show():
        """The tablet's own window goes to a page, and its map to a place: {"page", "view": {x, y, r}, "layer"}"""
        if whose.known() != "claude":
            return jsonify(ok=False, error="Only from Claude's window"), 403
        j = request.get_json(force=True) or {}
        try:
            visit.show(j.get("page"), j.get("view"), j.get("layer"))
        except (KeyError, TypeError) as e:
            raise ValueError("Where? %s" % e)
        return ok()

    @app.route("/api/tab/touch")
    def api_tab_touch():
        """What the tablet wrote down of the fingers on its glass (Grip.java): its turns, and those that only held it. For whoever looks for the reason when it seemed dead"""
        try:
            with open(os.path.join(paths.DATA, "touch.log"), encoding="utf-8", errors="replace") as f:
                return ok(lines=f.read().splitlines()[-300:])
        except OSError:
            return ok(lines=[])

    @app.route("/tab/claude/screen.jpg")
    def tab_claude_screen():
        """What Tropo has on the tablet's screen now: for Claude's window, while it may see that. Never another app's: the web browser, or Android's settings"""
        if whose.known() != "claude":
            abort(403)
        try:
            return Response(droid.screen(1280), mimetype="image/jpeg", headers={"Cache-Control": "no-store"})
        except OSError as e:
            return jsonify(ok=False, error=str(e)), 409
