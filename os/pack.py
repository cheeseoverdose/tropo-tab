#!/usr/bin/env python3
# pack.py - Tropo OS's package, for LineageOS's recovery: Tropo Tab in the system's own place (with its libraries beside it, as
# Android wants them there), the helper, the settings, the start-up picture, and what puts them on (os/recovery/update-binary).
#
#   python3 os/pack.py OUT.zip --app tropo-tab.apk --helper helper.apk --overlay overlay.apk --picture bootanimation.zip
#                      --version 1.16 [--abi arm64-v8a] [--device gta2swifi] [--sdk 37]

import argparse
import hashlib
import json
import os
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = {"arm64-v8a": "arm64", "x86_64": "x86_64"}
WHEN = (2026, 1, 1, 0, 0, 0)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def files(a):
    """{the file's place under /system: its bytes}"""
    out = {}
    top = os.path.join(HERE, "files")
    for folder, _, names in os.walk(top):
        for n in names:
            p = os.path.join(folder, n)
            out[os.path.relpath(p, top)] = read(p)
    out["product/app/TropoTab/TropoTab.apk"] = read(a.app)
    with zipfile.ZipFile(a.app) as z:
        libs = [n for n in z.namelist() if n.startswith("lib/%s/" % a.abi)]
        assert libs, "the app has nothing for " + a.abi
        for n in libs:
            out["product/app/TropoTab/lib/%s/%s" % (FOLDER[a.abi], os.path.basename(n))] = z.read(n)
    out["product/priv-app/TropoHelper/TropoHelper.apk"] = read(a.helper)
    out["product/overlay/TropoOverlay.apk"] = read(a.overlay)
    out["product/media/bootanimation.zip"] = read(a.picture)
    out["product/etc/tropo/os.json"] = (json.dumps({"version": a.version}) + "\n").encode()
    keep = sorted(out)
    s = out["addon.d/70-tropo.sh"].decode()
    assert "@FILES@" in s
    out["addon.d/70-tropo.sh"] = s.replace("@FILES@", "\n".join(f for f in keep if not f.startswith("addon.d/"))).encode()
    return out


def pack(a):
    have = files(a)
    sums = "".join("%s  %s\n" % (hashlib.sha256(have[f]).hexdigest(), f) for f in sorted(have))
    needs = sum(len(v) for v in have.values()) // 1024 + 20 * 1024
    script = read(os.path.join(HERE, "recovery", "update-binary")).decode()
    for k, v in (("VERSION", a.version), ("DEVICE", a.device), ("SDK", a.sdk), ("NEEDS", needs), ("WHEN", time.strftime("%Y%m%d%H%M.%S", time.gmtime()))):
        assert "@%s@" % k in script
        script = script.replace("@%s@" % k, str(v))
    with zipfile.ZipFile(a.out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def put(name, data, mode=0o644):
            i = zipfile.ZipInfo(name, WHEN)
            i.external_attr, i.compress_type = (0o100000 | mode) << 16, zipfile.ZIP_DEFLATED
            z.writestr(i, data)
        put("META-INF/com/google/android/update-binary", script, 0o755)
        put("META-INF/com/google/android/updater-script", "# Tropo OS: update-binary does it all\n")
        put("sums", sums)
        for f in sorted(have):
            put("system/" + f, have[f])
    return needs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    for n in ("app", "helper", "overlay", "picture", "version"):
        ap.add_argument("--" + n, required=True)
    ap.add_argument("--abi", default="arm64-v8a")
    ap.add_argument("--device", default="gta2swifi")
    ap.add_argument("--sdk", default="37")
    a = ap.parse_args()
    n = pack(a)
    print("%s: %.1f MB, and %d MB in the system partition" % (a.out, os.path.getsize(a.out) / 1e6, n // 1024 - 20))
