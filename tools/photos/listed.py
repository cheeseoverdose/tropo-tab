#!/usr/bin/env python3
# listed.py - what the tablet is to fetch of a town from close by, for app/src/main/python/tropotab/closer.json (tropotab/closer.py says what it is for).
#
#   listed.py PHOTOS.json GROUND COMMIT > app/src/main/python/tropotab/closer.json
#
# PHOTOS.json: the list that the workflow Photos left in the photos' release (hamilton-photos.json); GROUND: the folder of the laser's squares of half a metre that
# tools/ground/finer.py made; COMMIT: the whole number of the commit of tropo-pi's branch map-3d that has that folder.

import glob
import hashlib
import json
import os
import re
import sys

REPO = "cheeseoverdose"


def main(photos, folder, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit("the whole number of the commit that has it")
    with open(photos, encoding="utf-8") as f:
        p = json.load(f)
    files = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.sq")) + glob.glob(os.path.join(folder, "*.up")) + glob.glob(os.path.join(folder, "*.is"))):
        with open(path, "rb") as f:
            b = f.read()
        files[os.path.basename(path)] = [len(b), hashlib.sha256(b).hexdigest()]
    parts = {
        "photos": {"at": "https://github.com/%s/tropo-tab/releases/download/%s-photos/%%s" % (REPO, p["name"].lower()),
                   "credit": "%s. %s. Changed: %s." % (p["says"], p["credit"], p["changed"]), "files": p["files"]},
        "ground": {"at": "https://raw.githubusercontent.com/%s/tropo-pi/%s/%s/%%s" % (REPO, commit, os.path.basename(os.path.normpath(folder))),
                   "source": ["%s every half metre, by laser from a plane." % p["name"],
                              "What is a building and what a tree, and the finer shape of both and of the ground, is from the laser's own points of 10 November 2023, 24 to a square metre; how high all of it "
                              "is now, and what has been built, pulled down or grown since, from the heights of November 2025."],
                   "credit": "Points: flown by Woolpert NZ Ltd for Hamilton City Council, distributed by OpenTopography and Toitū Te Whenua Land Information New Zealand, CC BY 4.0. Changed: put on the map's grid "
                             "and laid together with those heights", "files": files}}
    rows = []
    for name, q in parts.items():
        of = q.pop("files")
        rows.append(' %s: {%s,\n  "files": {\n   %s\n  }}' % (json.dumps(name), json.dumps(q, ensure_ascii=False)[1:-1], ",\n   ".join("%s: %s" % (json.dumps(n), json.dumps(v)) for n, v in of.items())))
    print('{\n "name": %s,\n%s\n}' % (json.dumps(p["name"]), ",\n".join(rows)))


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("listed.py PHOTOS.json GROUND COMMIT")
    main(*sys.argv[1:])
