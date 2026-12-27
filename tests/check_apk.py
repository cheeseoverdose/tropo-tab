#!/usr/bin/env python3
# check_apk.py - that nothing is missing in the app: every C library in it, for each processor it is for, finds each library it
# was linked with, in the app or in Android (from version 7 on). An app that lacks one only says so when it is run.
#
#   python3 tests/check_apk.py tropo-tab.apk

import io
import os
import re
import struct
import sys
import zipfile

# https://developer.android.com/ndk/guides/stable_apis
ANDROID = set("""libandroid.so libc.so libdl.so libEGL.so libGLESv1_CM.so libGLESv2.so libGLESv3.so libjnigraphics.so liblog.so
    libm.so libOpenMAXAL.so libOpenSLES.so libz.so libmediandk.so libcamera2ndk.so libvulkan.so libstdc++.so""".split())
MACHINE = {(1, 40): "armeabi-v7a", (2, 183): "arm64-v8a", (1, 3): "x86", (2, 62): "x86_64"}


def elf(b):
    """(processor, the name it goes by or None, the libraries it needs) of a shared library's bytes"""
    if b[:4] != b"\x7fELF":
        raise ValueError("not a library")
    big = b[4]
    machine = MACHINE[big, struct.unpack_from("<H", b, 18)[0]]
    phoff, = struct.unpack_from("<Q" if big == 2 else "<I", b, 32 if big == 2 else 28)
    size, count = struct.unpack_from("<HH", b, 54 if big == 2 else 42)
    loads, dynamic = [], None
    for i in range(count):
        at = phoff + i * size
        if big == 2:
            kind, _, off, addr, _, n = struct.unpack_from("<IIQQQQ", b, at)
        else:
            kind, off, addr, _, n = struct.unpack_from("<IIIII", b, at)
        if kind == 1:
            loads.append((addr, off, n))
        elif kind == 2:
            dynamic = off, n
    tags = []
    if dynamic:
        step = 16 if big == 2 else 8
        for at in range(dynamic[0], dynamic[0] + dynamic[1], step):
            t, v = struct.unpack_from("<qQ" if big == 2 else "<iI", b, at)
            if t == 0:
                break
            tags.append((t, v))
    d = dict(tags)
    if 5 not in d:
        return machine, None, []
    names = next(off + d[5] - addr for addr, off, n in loads if addr <= d[5] < addr + n)

    def text(v):
        return b[names + v:b.index(b"\0", names + v)].decode()
    return machine, text(d[14]) if 14 in d else None, [text(v) for t, v in tags if t == 1]


def libraries(z, at=""):
    """Every library in an app file, those in the zips inside it too: (where, its bytes)"""
    for n in z.namelist():
        if n.endswith((".imy", ".zip")):
            yield from libraries(zipfile.ZipFile(io.BytesIO(z.read(n))), at + n + "!")
        elif re.search(r"\.so(\.[\d.]+)?$", n):
            yield at + n, z.read(n)


def main():
    here, wants, bad = {}, [], 0
    with zipfile.ZipFile(sys.argv[1]) as z:
        for where, b in libraries(z):
            m, name, needs = elf(b)
            here.setdefault(m, set()).update({os.path.basename(where)} | ({name} if name else set()))
            wants.append((m, where, needs))
        size = sum(i.compress_size for i in z.infolist())
    for m, where, needs in wants:
        for n in needs:
            if n not in here[m] and n not in ANDROID:
                print("%s (%s) wants %s, which isn't in the app" % (where, m, n))
                bad += 1
    print("%s: %.1f MB, %s" % (os.path.basename(sys.argv[1]), size / 1e6, "; ".join(
        "%d libraries for %s" % (sum(1 for w in wants if w[0] == m), m) for m in sorted(here))))
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
