# tiles.py - the T-Deck's own maps for the flat map as this tablet draws it (web/map-fast.js): several tiles to a request, as they
# lie in the files. The Pi gives them one by one, and makes a picture of each of the sea floor's itself (map_packs.png()); here a
# request costs more than reading a tile does, and the page's worker makes the pictures in a hundredth of the time (tools/map/map.c).

import os
import re
import struct

MOST = 32                   # tiles to a request
KEY = re.compile(r"^(\d{1,2})/(\d{1,7})/(\d{1,7})$")


def keys(text):
    """"12/4036/2517,12/4037/2517": [(12, 4036, 2517), ...]"""
    out = []
    for t in text.split(","):
        m = KEY.match(t)
        if not m or int(m.group(1)) > 22:
            raise ValueError("z/x/y,z/x/y…")
        out.append(tuple(int(v) for v in m.groups()))
    if len(out) > MOST:
        raise ValueError("%d tiles at the most" % MOST)
    return out


def several(folders, wanted):
    """For each: four bytes that say how long it is, with its format in the highest (map_packs.py: 0 a list of colours and its
    dots, 1 a picture), and then itself. All four 0: there isn't one. folders: a map's, or several: each tile is the first's that has it"""
    folders = [folders] if isinstance(folders, str) else folders
    import map_packs as mp
    out, files = [], {}
    try:
        for z, x, y in wanted:
            data, fmt = b"", 0
            for folder in folders:
                at = os.path.join(folder, str(z), "%d_%d.tdp" % (x // mp.BLOCK, y // mp.BLOCK))
                try:
                    if at not in files:
                        files[at] = None
                        f = open(at, "rb")
                        files[at] = (f, mp.head(f.read(mp.HDR))["fmt"])
                    if files[at]:
                        f, fmt = files[at]
                        f.seek(mp.HDR + ((y % mp.BLOCK) * mp.BLOCK + x % mp.BLOCK) * 8)
                        start, n = struct.unpack("<II", f.read(8))
                        if 0 < n <= 4 << 20:
                            f.seek(start)
                            data = f.read(n)
                            if len(data) != n:
                                data = b""
                except (OSError, ValueError, struct.error):
                    data = b""
                if data:
                    break
            out += [struct.pack("<I", len(data) | (fmt << 24 if data else 0)), data]
    finally:
        for f in files.values():
            if f:
                f[0].close()
    return b"".join(out)


def colours(pack):
    """The other colours that the sea floor's tiles can be shown in, and which of a tile's are the sea floor's own
    (map_packs.colours()): {"map": [[a colour, [r, g, b]], ...], "sea": [r, g, b, what it becomes], "land": [paper, ink]}, or None"""
    c = pack.colours()
    if not c:
        return None
    return {"map": [[k, list(v)] for k, v in c["map"].items()][:256], "sea": [v for t in c["sea"] for v in t], "land": [v for t in c["land"] for v in t]}
