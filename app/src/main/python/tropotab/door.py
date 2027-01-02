# door.py - who may use the panel. What it can do is put a radio on the air, so it isn't open to whatever else is on the tablet
# or its Wi-Fi: the app's own window comes with a pass nobody else has, and any other browser is asked once for the code that
# the tablet shows (More > The tablet > Other devices), which is only while that is on. The Pi's panel has its hotspot's
# password for this.

import hashlib
import hmac
import json
import os
import secrets
import threading
import time

from flask import Response, request

COOKIE = "tab"
CLAUDE = "tropo.claude"     # in a request's environment: it came by Claude's own door (claude.py), which has other rules
KEEP_S = 90 * 86400         # a browser that gave the code is known this long
GUESTS = 20
TRIES, REST_S = 8, 60

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Tropo Tab</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><style>
body { margin:0; background:#0b1014; color:#f1f6f4; font:17px/1.4 -apple-system, "Segoe UI", Roboto, sans-serif; }
form { max-width:340px; margin:18vh auto 0; padding:0 20px; text-align:center; }
input { font-size:30px; letter-spacing:.25em; text-align:center; width:100%%; box-sizing:border-box; padding:12px; border-radius:12px;
  border:1.5px solid #4a5d6c; background:#0f161c; color:#f1f6f4; margin:14px 0; }
button { font:inherit; font-weight:600; width:100%%; padding:14px; border:0; border-radius:12px; background:#4fd79d; color:#04150d; }
p { color:#aebbc4; } .bad { color:#ffc53d; }</style></head><body><form method="post" action="/tab/door">
<h1>Tropo Tab</h1><p>%s</p><input name="code" inputmode="numeric" autocomplete="off" maxlength="6" autofocus>
<button>Open</button></form></body></html>"""
ASK = "Type the code from the tablet. It is in More &gt; Tablet, under Other devices."


def _mark(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Door:
    def __init__(self, folder):
        self.path = os.path.join(folder, "guests.json")
        self.key = secrets.token_urlsafe(24)        # the app's own window's, new each start
        self.code = self._new()
        self.inside = threading.local()             # .yes: the panel asking itself (tropo_pi.inner)
        self.lock = threading.Lock()
        self.wrong, self.shut = 0, 0.0
        self.others = False                         # whether anybody else may come
        self.claude = None                          # claude.Visit, which answers for who comes by that door

    @staticmethod
    def _new():
        return "%06d" % secrets.randbelow(1000000)

    def _guests(self):
        try:
            with open(self.path) as f:
                v = json.load(f)
            now = time.time()
            return {k: t for k, t in v.items() if now - KEEP_S < t <= now + 86400}
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def _keep(self, guests):
        with open(self.path + ".part", "w") as f:
            json.dump(guests, f)
        os.replace(self.path + ".part", self.path)

    def forget(self):
        """Every other browser out, and a new code"""
        with self.lock:
            self.code = self._new()
            self._keep({})

    def known(self):
        """Whose window asks: app, the tablet's own; guest, another device's with the code; claude; or None"""
        if request.environ.get(CLAUDE):
            return self.claude.known()
        t = request.cookies.get(COOKIE) or ""
        if hmac.compare_digest(t.encode(), self.key.encode()):
            return "app"
        return "guest" if self.others and len(t) > 20 and _mark(t) in self._guests() else None

    def ask(self):
        """Before every request: None to let it in, or the answer instead"""
        if getattr(self.inside, "yes", False):
            return None
        if request.environ.get(CLAUDE):
            return self.claude.ask()
        if self.known():
            return None
        if not self.others:
            return Response("Tropo Tab doesn't let other devices in. Turn that on in More > Tablet, under Other devices.\n", status=403, mimetype="text/plain")
        if request.path == "/tab/door" and request.method == "POST":
            return self._try(request.form.get("code") or "")
        if request.path == "/" and request.method == "GET":
            return Response(PAGE % ASK, status=401, mimetype="text/html", headers={"Cache-Control": "no-store"})
        return Response("Open Tropo Tab's page first.\n", status=401, mimetype="text/plain")

    def _try(self, code):
        with self.lock:
            now = time.monotonic()
            if now < self.shut:
                said = "Too many wrong codes. Wait a minute, then type the new one from the tablet."
            elif hmac.compare_digest("".join(c for c in code if c.isdigit()), self.code):
                self.wrong = 0
                token = secrets.token_urlsafe(24)
                guests = self._guests()
                guests[_mark(token)] = time.time()
                self._keep(dict(sorted(guests.items(), key=lambda g: g[1])[-GUESTS:]))
                r = Response(status=303, headers={"Location": "/"})
                r.set_cookie(COOKIE, token, max_age=KEEP_S, httponly=True, samesite="Strict")
                return r
            else:
                self.wrong += 1
                said = "That isn't the code. " + ASK
                if self.wrong >= TRIES:
                    self.wrong, self.shut, self.code = 0, now + REST_S, self._new()
        return Response(PAGE % ('<span class="bad">%s</span>' % said), status=401, mimetype="text/html",
                        headers={"Cache-Control": "no-store"})
