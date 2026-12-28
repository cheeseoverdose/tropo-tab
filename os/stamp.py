#!/usr/bin/env python3
# stamp.py OUT TROPO-OS.zip URL - the installer as a release has it: with what files it fetches, and their sums, in itself.

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def stamp(out, package, url, base=None):
    with open(base or os.path.join(HERE, "base.json")) as f:
        wants = json.load(f)
    with open(package, "rb") as f:
        data = f.read()
    wants["files"]["tropo-os.zip"] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "url": url}
    with open(os.path.join(HERE, "install.py")) as f:
        s = f.read()
    assert s.count("@WANTS@") == 1
    with open(out, "w") as f:
        f.write(s.replace("@WANTS@", json.dumps(wants, indent=1)))


if __name__ == "__main__":
    stamp(*sys.argv[1:])
