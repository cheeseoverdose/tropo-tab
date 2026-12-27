#!/usr/bin/env python3
# unpack.py - the system partition out of a LineageOS package (system.new.dat.br and its transfer list), as one image file.
#
#   python3 os/unpack.py lineage-....zip system.img       (needs brotli: the program or Python's module)

import io
import os
import subprocess
import sys
import zipfile

BLOCK = 4096


def ranges(text):
    n = [int(x) for x in text.split(",")]
    assert n[0] == len(n) - 1 and n[0] % 2 == 0, text
    return [(n[i], n[i + 1]) for i in range(1, len(n), 2)]


def unpack(package, image):
    with zipfile.ZipFile(package) as z:
        names = z.namelist()
        lines = z.read("system.transfer.list").decode().splitlines()
        assert int(lines[0]) >= 4, "a transfer list this doesn't know: version " + lines[0]
        packed = "system.new.dat.br" in names
        with z.open("system.new.dat.br" if packed else "system.new.dat") as src:
            p = subprocess.Popen(["brotli", "-dc"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) if packed else None
            if p:
                import shutil
                import threading

                def feed():
                    shutil.copyfileobj(src, p.stdin, 1 << 20)
                    p.stdin.close()
                threading.Thread(target=feed, daemon=True).start()
            data = p.stdout if p else src
            end = 0
            with open(image, "wb") as out:
                for line in lines[4:]:
                    what, _, rest = line.partition(" ")
                    if what == "new":
                        for a, b in ranges(rest):
                            out.seek(a * BLOCK)
                            left = (b - a) * BLOCK
                            while left:
                                d = data.read(min(left, 1 << 22))
                                assert d, "the package ends too soon"
                                out.write(d)
                                left -= len(d)
                            end = max(end, b)
                    elif what in ("zero", "erase"):
                        end = max([end] + [b for _, b in ranges(rest)])
                    else:
                        raise SystemExit("a transfer list with more than a whole image in it: " + what)
                out.truncate(end * BLOCK)
            if p:
                assert p.wait() == 0
    return end * BLOCK


if __name__ == "__main__":
    print("%s: %.2f GB" % (sys.argv[2], unpack(sys.argv[1], sys.argv[2]) / 1e9))
assert io and os
