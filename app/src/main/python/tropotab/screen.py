# screen.py - the films and pictures of the tablet's own screen that were taken with the button at the top of the page (Recorder.java makes them, web/tab-screen.js
# asks for them): which there are, and one of them for the page to show. They are in the app's own storage until they are saved to Downloads or deleted: where
# Tropo has the tablet to itself there is no other app to look at them with, or to delete them.

import os
import re

from . import paths

FOLDER = os.path.join(paths.DATA, "screen")
NAME = re.compile(r"(Screen|Screenshot) \d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d\.(mp4|png)")
KINDS = {"mp4": "video/mp4", "png": "image/png"}


def path(name):
    if not NAME.fullmatch(str(name)) or not os.path.isfile(os.path.join(FOLDER, name)):
        raise ValueError("That isn't there any more")
    return os.path.join(FOLDER, name)


def listed():
    """The newest first: [{"name", "kind", "at", "bytes"}]"""
    out = []
    for e in os.scandir(FOLDER) if os.path.isdir(FOLDER) else ():
        if NAME.fullmatch(e.name):
            s = e.stat()
            out.append({"name": e.name, "kind": e.name[-3:], "at": s.st_mtime, "bytes": s.st_size})
    return sorted(out, key=lambda f: -f["at"])


def begun():
    """What was being recorded when the app ended is no film: Android's recorder writes how to read it at the end"""
    for n in os.listdir(FOLDER) if os.path.isdir(FOLDER) else ():
        if n.endswith(".part"):
            os.remove(os.path.join(FOLDER, n))


def routes(app, ok, door):
    from flask import abort, request, send_file

    def mine():
        if door.known() != "app":                           # what was on the screen is for who holds the tablet
            abort(403)

    @app.route("/api/tab/screen", methods=["GET", "POST"])
    def api_tab_screen():
        """What there is of the screen; POST {"delete": name}"""
        mine()
        if request.method == "POST":
            os.remove(path((request.get_json(force=True) or {}).get("delete")))
        return ok(files=listed())

    @app.route("/screen/<name>")
    def screen_file(name):
        mine()
        try:
            return send_file(path(name), mimetype=KINDS[name[-3:]], conditional=True, max_age=0)      # (a film is asked for in parts)
        except ValueError:
            abort(404)
