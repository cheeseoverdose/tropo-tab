#!/usr/bin/env python3
# pack_pi.py - Tropo Pi's programs and pages (tropo-pi/pi) into one zip for the app (paths.py unpacks it on the tablet), each
# program with its compiled form beside it, so the tablet doesn't spend its first start compiling. Run by Gradle with the
# same Python as the app has (3.11): another one's compiled files would only be left unused.
#
#   python3.11 tools/pack_pi.py OUT.zip
#
# What only a Raspberry Pi has a use for stays out. The same files always make the same zip.

import importlib.util
import os
import py_compile
import sys
import tempfile
import zipfile

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = os.path.join(TOP, "tropo-pi", "pi")
OUT = {"install.sh", "nanovna-flash.sh", "tropo-usb.sh", "README.md"}
WHEN = (2026, 1, 1, 0, 0, 0)


def files():
    for folder, dirs, names in os.walk(PI):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for n in sorted(names):
            path = os.path.join(folder, n)
            name = os.path.relpath(path, PI).replace(os.sep, "/")
            if n not in OUT and not n.endswith((".service", ".timer", ".md")):
                yield name, path


def main(out):
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z, tempfile.TemporaryDirectory() as tmp:
        def put(name, data):
            i = zipfile.ZipInfo(name, WHEN)
            i.compress_type, i.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            z.writestr(i, data)
        for name, path in files():
            with open(path, "rb") as f:
                put(name, f.read())
            if name.endswith(".py"):
                pyc = os.path.join(tmp, "x.pyc")
                # (unchecked: it belongs to the file beside it, whatever time that is written with)
                py_compile.compile(path, pyc, dfile=name, doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                with open(pyc, "rb") as f:
                    put(importlib.util.cache_from_source(name), f.read())
        put("LICENSE", open(os.path.join(TOP, "tropo-pi", "LICENSE"), "rb").read())
    os.replace(out + ".part", out)


if __name__ == "__main__":
    main(sys.argv[1])
