# update.py - new versions of Tropo Tab: the releases of its own repository on GitHub, looked at every few hours and when the
# page asks. One is fetched when you say so, checked against the SHA-256 the release gives, and handed to Android's own
# installer, which asks, and takes it only when it is signed with the same key as the one installed. What the panel keeps
# stays.

import hashlib
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request

from . import droid

REPO = "cheeseoverdose/tropo-tab"
LATEST = os.environ.get("TROPOTAB_RELEASES", "https://api.github.com/repos/%s/releases/latest" % REPO)
FILE = "tropo-tab.apk"
MOST = 400 << 20
EVERY_S = 6 * 3600


class UpdateError(Exception):
    pass


def why(e):
    """What kept something from the internet from coming, in a few words"""
    r = getattr(e, "reason", None) or e
    if isinstance(r, socket.gaierror):
        return "no internet"
    if isinstance(r, socket.timeout) or "timed out" in str(r):
        return "it took too long"
    if isinstance(r, ssl.SSLError):
        return "its certificate isn't right"
    return str(getattr(r, "strerror", None) or r).lower()


def _open(url, accept, what="Tropo Tab"):
    q = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "tropo-tab"})
    try:
        return urllib.request.urlopen(q, timeout=60)
    except urllib.error.HTTPError as e:
        raise UpdateError("There's no release of %s to be seen on GitHub (while its repository is private, only you "
                          "can see one)" % what if e.code == 404 else "GitHub is busy. Try again later" if e.code in (403, 429) else
                          "GitHub answered HTTP %d" % e.code)
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError("Can't reach GitHub (%s)" % why(e))


def newest():
    """{"code", "name", "date", "subject", "url", "bytes", "sha256"} of the newest release"""
    with _open(LATEST, "application/vnd.github+json") as r:
        try:
            j = json.loads(r.read(2 << 20).decode("utf-8"))
            code = int(re.match(r"^v(\d+)$", j["tag_name"]).group(1))
            assets = {a["name"]: a for a in j["assets"]}
            a = assets[FILE]
            digest = str(a.get("digest") or "")
            sums = assets.get("SHA256SUMS")
            got = {"code": code, "name": str(j.get("name") or j["tag_name"])[:60], "date": j.get("published_at"),
                   "subject": str(j.get("body") or "").strip().split("\n", 1)[0][:200], "url": a["browser_download_url"],
                   "bytes": int(a["size"]), "sha256": digest[7:] if digest.startswith("sha256:") else None}
        except (ValueError, KeyError, TypeError, AttributeError):
            raise UpdateError("GitHub's answer made no sense")
    if got["sha256"] is None and sums:
        with _open(sums["browser_download_url"], "application/octet-stream") as r:
            m = re.search(r"^([0-9a-f]{64}) [ *]%s$" % re.escape(FILE), r.read(1 << 16).decode("utf-8", "replace"), re.M)
            got["sha256"] = m.group(1) if m else None
    if not re.match(r"^[0-9a-f]{64}$", str(got["sha256"])):
        raise UpdateError("The release doesn't say what its file's SHA-256 is")
    return got


class Updates:
    def __init__(self, about):
        self.about = about
        self.lock = threading.Lock()
        self.new, self.error, self.checked = None, None, None
        self.get = {"running": False}

    def look(self):
        """GitHub asked now"""
        try:
            self.new, self.error = newest(), None
        except UpdateError as e:
            self.error = str(e)
        self.checked = time.time()
        return self.view()

    def due(self):
        return self.checked is None or time.time() - self.checked > EVERY_S

    def view(self):
        n = self.new
        return {"version": self.about.get("version"), "code": self.about.get("code"),
                "new": {k: n[k] for k in ("code", "name", "date", "subject", "bytes")} if n else None,
                "newer": bool(n and n["code"] > self.about.get("code", 0)), "error": self.error, "checked": self.checked,
                "get": dict(self.get)}

    def start(self):
        with self.lock:
            if self.get["running"]:
                return
            if not self.new or self.new["code"] <= self.about.get("code", 0):
                raise ValueError("There is no update")
            self.get = {"running": True, "done": 0, "total": self.new["bytes"], "error": None, "file": None}
        threading.Thread(target=self._go, args=(self.new,), daemon=True, name="update").start()

    @staticmethod
    def put(name):
        """One that was fetched, put in: where Tropo has the tablet to itself"""
        if not re.fullmatch(r"tropo-tab-\d+\.apk", str(name)) or not os.path.isfile(os.path.join(droid.out_dir(), name)):
            raise ValueError("There's no such update here")
        try:
            droid.install(name)
        except OSError as e:
            raise UpdateError(str(e))

    def _go(self, n):
        name = "tropo-tab-%d.apk" % n["code"]
        path = os.path.join(droid.out_dir(), name)
        try:
            for old in os.listdir(droid.out_dir()):
                if old.endswith((".apk", ".part")):
                    os.remove(os.path.join(droid.out_dir(), old))
            h, done = hashlib.sha256(), 0
            with _open(n["url"], "application/octet-stream") as r, open(path + ".part", "wb") as f:
                while True:
                    b = r.read(1 << 18)
                    if not b:
                        break
                    done += len(b)
                    if done > MOST:
                        raise UpdateError("The download is bigger than Tropo Tab can be")
                    h.update(b)
                    f.write(b)
                    self.get["done"] = done
            if h.hexdigest() != n["sha256"]:
                raise UpdateError("The download was damaged. Try again")
            os.replace(path + ".part", path)
            self.get = dict(self.get, running=False, file=name)         # the page hands it to Android's installer...
            if droid.owner():                                           # ... but where Tropo has the tablet nobody asks
                self.put(name)
        except (UpdateError, OSError) as e:
            self.get = dict(self.get, running=False, error=str(e))
