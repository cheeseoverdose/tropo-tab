#!/usr/bin/env python3
# check_os.py - Tropo OS's package before it goes anywhere near a tablet: what would keep Android from starting, and what would
# keep Tropo from having it, seen from here.
#
#   python3 tests/check_os.py tropo-os.zip tropo-tab.apk [arm64-v8a]          (needs the Android SDK's build tools)

import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ELF = {"arm64-v8a": 183, "x86_64": 62}
FOLDER = {"arm64-v8a": "arm64", "x86_64": "x86_64"}


def tool(name, *a):
    top = os.path.join(os.environ["ANDROID_HOME"], "build-tools")
    last = sorted(os.listdir(top), key=lambda v: [int(x) for x in re.findall(r"\d+", v)])[-1]
    return subprocess.run([os.path.join(top, last, name), *a], check=True, capture_output=True, text=True).stdout


def signer(apk):
    return re.findall(r"certificate SHA-256 digest: (\w+)", tool("apksigner", "verify", "--print-certs", apk))


def main(package, app, abi="arm64-v8a"):
    z = zipfile.ZipFile(package)
    names = z.namelist()
    assert z.testzip() is None
    assert names[0] == "META-INF/com/google/android/update-binary"
    script = z.read(names[0]).decode()
    assert script.startswith("#!/sbin/sh\n") and not re.search(r"@[A-Z]+@", script), "something in update-binary isn't filled in"
    system = {n[len("system/"):]: z.read(n) for n in names if n.startswith("system/")}
    sums = dict(reversed(line.split("  ")) for line in z.read("sums").decode().splitlines())
    assert sums == {n: hashlib.sha256(d).hexdigest() for n, d in system.items()}
    kept = system["addon.d/70-tropo.sh"].decode().split("<<LIST\n")[1].split("\nLIST")[0].split("\n")
    assert sorted(kept) == sorted(n for n in system if not n.startswith("addon.d/")), "not all of it would be there after an update"
    with open(app, "rb") as f:
        assert system["product/app/TropoTab/TropoTab.apk"] == f.read(), "it isn't the released app"
    # Its libraries, every one, for this processor: Android takes none out of an app in the system's own place
    libs = {os.path.basename(n): d for n, d in system.items() if n.startswith("product/app/TropoTab/lib/%s/" % FOLDER[abi])}
    with zipfile.ZipFile(io.BytesIO(system["product/app/TropoTab/TropoTab.apk"])) as a:
        assert libs == {os.path.basename(n): a.read(n) for n in a.namelist() if n.startswith("lib/%s/" % abi)} and "libtropotab.so" in libs
    for n, d in libs.items():
        assert d[:5] == b"\x7fELF\x02" and int.from_bytes(d[18:20], "little") == ELF[abi], n
    with tempfile.TemporaryDirectory() as tmp:
        def at(n):
            p = os.path.join(tmp, os.path.basename(n))
            with open(p, "wb") as f:
                f.write(system[n])
            return p
        tab, helper, over = (at(n) for n in ("product/app/TropoTab/TropoTab.apk", "product/priv-app/TropoHelper/TropoHelper.apk",
                                             "product/overlay/TropoOverlay.apk"))
        assert signer(tab) == signer(helper) == signer(over) and len(signer(tab)) == 1, "not all signed with the same key"
        name = re.search(r"package: name='([^']+)'", tool("aapt2", "dump", "badging", helper)).group(1)
        assert name == "io.github.cheeseoverdose.tropoos"
        # Android doesn't start at all when a program in /priv-app asks for a permission of the system's that isn't listed
        asks = set(re.findall(r"uses-permission: name='([^']+)'", tool("aapt2", "dump", "permissions", helper)))
        root = ET.fromstring(system["product/etc/permissions/privapp-permissions-tropo.xml"].decode())
        listed = {p.get("name") for g in root.findall("privapp-permissions") if g.get("package") == name for p in g.findall("permission")}
        assert asks == listed, "asked for %s, listed %s" % (sorted(asks), sorted(listed))
        for n in system:
            if n.endswith(".xml"):
                ET.fromstring(system[n].decode())
        manifest = tool("aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", over)
        assert re.search(r'targetPackage\([^)]*\)="android"', manifest) and re.search(r"isStatic\([^)]*\)=true", manifest)
        app_id = re.search(r"package: name='([^']+)'", tool("aapt2", "dump", "badging", tab)).group(1)
        owner = system["product/etc/tropo/own.sh"].decode()
        assert "TROPO=%s\n" % app_id in owner, "own.sh gives the tablet to another app than " + app_id
        parts = tool("aapt2", "dump", "xmltree", "--file", "AndroidManifest.xml", tab)
        assert '"tropo.tab.Owner"' in parts and '"tropo.tab.Home"' in parts
    b = zipfile.ZipFile(io.BytesIO(system["product/media/bootanimation.zip"]))
    assert all(i.compress_type == zipfile.ZIP_STORED for i in b.infolist()), "Android can't show a packed start-up picture"
    print("Tropo OS's package is whole: %d files, %d libraries for %s, %.1f MB" % (len(system), len(libs), abi, os.path.getsize(package) / 1e6))


if __name__ == "__main__":
    main(*sys.argv[1:])
