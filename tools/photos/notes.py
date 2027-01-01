#!/usr/bin/env python3
# notes.py - what goes beside the photos that make.py makes: what the release says of them, and the list that the tablet checks each file against.
#
#   notes.py AREA.json [title]                      the release's text, or its title: what the photos are, whose, under which licence, and what was done to them
#   notes.py sums FOLDER                            {file: [how long, SHA-256]} of a folder's files of tiles
#   notes.py list AREA.json FOLDER [FOLDER ...]     all of those (the sums.json in them as well) in one list: for app/src/main/python/tropotab/closer.json

import glob
import hashlib
import json
import os
import sys

LICENCE = "https://creativecommons.org/licenses/by/4.0/"


def sums(folder):
    out = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.tdp"))):
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
        out[os.path.basename(path)] = [os.path.getsize(path), h.hexdigest()]
    return out


def area(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def text(a):
    return """Aerial photos of %s from close by, 6 cm to a dot, for the map and the 3D map on Tropo Tab. The tablet fetches them onto its memory card by itself: **GPS > Aerial photos**. There is nothing here to install.

**The photos:** %s. %s.

**What was changed:** the photos are %s. Otherwise they are as they were.

- The originals: %scollection.json
- LINZ Data Service: https://data.linz.govt.nz
- The licence: %s

That licence is the photos' own: the programs in this repository have another. You may share and change them too, as long as you give the same credit, link to the licence and say what you changed.
""" % (a["name"], a["says"], a["credit"], a["changed"], a["url"], LICENCE)


def main(a):
    if a[0] == "sums":
        print(json.dumps(sums(a[1])))
    elif a[0] == "list":
        j, files = area(a[1]), {}
        for folder in a[2:]:
            files.update(sums(folder))
            for path in glob.glob(os.path.join(folder, "**", "sums.json"), recursive=True):
                files.update(area(path))
        print(json.dumps({"name": j["name"], "says": j["says"], "credit": j["credit"], "changed": j["changed"], "files": dict(sorted(files.items()))}, ensure_ascii=False, separators=(",", ":")))
    else:
        j = area(a[0])
        print("%s from the air, close up (December 2025)" % j["name"] if a[1:] == ["title"] else text(j))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
