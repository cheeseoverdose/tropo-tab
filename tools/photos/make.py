#!/usr/bin/env python3
# make.py - aerial photos closer in than the T-Deck's map builder fetches them, for one town, out of LINZ's open photos on AWS (the bucket nz-imagery): the same kind of files of
# tiles that the builder makes (tropo-deck, tools/mappack; each holds 64 x 64 tiles), for every zoom from 16 to 21, which is 6 cm to a dot. The tablet fetches them onto its
# memory card (tropotab/closer.py), and the map and the 3D map show them where it is looked at from close by.
#
#   make.py AREA.json OUT part X_Y [X_Y ...]        what lies in one block of 64 x 64 tiles of zoom 19 (AREA.json: blocks): whole files of zoom 19, 20 and 21 into OUT, and
#                                                   what it has of 16, 17 and 18 into OUT/some
#   make.py AREA.json OUT join FOLDER [FOLDER ...]  those of 16, 17 and 18 put together
#   make.py AREA.json OUT blocks                    the blocks, for the workflow (.github/workflows/photos.yml), which does all this on GitHub's computers
#
# AREA.json says where the photos are, whose they are, and which tiles of zoom 19 there are to be, row by row. A tile that the photos don't cover is left out, and so is one of a
# coarser zoom that hasn't all four of its own: each is made out of those.
#
# The photos lie on New Zealand's own grid (NZTM2000), 5 cm to a dot, in sheets of 480 x 720 m. What a tile of zoom 16 covers is read at once, from the two to six sheets it lies
# on, laid on the web's grid by a cubic spline at zoom 21, and halved from there, so that every zoom has the same picture. WebP, at a quality at which the eye finds nothing missing.
#
# Needs numpy, Pillow and rasterio.

import concurrent.futures as futures
import io
import json
import math
import os
import re
import struct
import sys
import time
import zlib

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tiff", GDAL_HTTP_MAX_RETRY="8", GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_MULTIRANGE="YES",
                  GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES", GDAL_HTTP_TIMEOUT="120", GDAL_CACHEMAX="256", GDAL_NUM_THREADS="2")
import numpy as np

E = math.pi * 6378137
FINEST, COARSEST, AREA_ZOOM = 21, 16, 19
BLOCK, HEAD = 64, 32
QUALITY = 65
SHEET = re.compile(r"^([A-Z]{2})(\d\d)_(\d+)_(\d\d)(\d\d)$")


class Area:
    def __init__(self, path):
        with open(path, encoding="utf-8") as f:
            j = json.load(f)
        self.url, self.sheets, self.corner = j["url"], set(j["sheets"]), j["corner"]
        self.rows = {int(y): r for y, r in j["tiles"].items()}
        self.w, self.h = 480.0, 720.0

    def has(self, x, y):
        """Whether a tile of zoom 19 is one of the area's"""
        r = self.rows.get(y, ())
        return any(r[i] <= x < r[i + 1] for i in range(0, len(r), 2))

    def all(self):
        return [(x, y) for y, r in sorted(self.rows.items()) for i in range(0, len(r), 2) for x in range(r[i], r[i + 1])]

    def blocks(self):
        return sorted({(x // BLOCK, y // BLOCK) for x, y in self.all()})

    def under(self, box):
        """The sheets that a box on New Zealand's grid lies on, with the corner of each: {name: (west, north)}. A sheet's name is its row and its column on the 1 : 50,000 sheet"""
        out, (m50, we, no) = {}, self.corner
        a, b = re.match(r"([A-Z]{2})(\d\d)", m50).groups()
        for name in self.sheets:
            s, k, _, r, c = SHEET.match(name).groups()
            x = we + (int(k) - int(b)) * 24000 + (int(c) - 1) * self.w
            y = no - (ord(s[1]) - ord(a[1])) * 36000 - (int(r) - 1) * self.h
            if x < box[2] and x + self.w > box[0] and y > box[1] and y - self.h < box[3]:
                out[name] = (x, y)
        return out


def picture(area, x16, y16):
    """What a tile of zoom 16 covers, in dots of zoom 21: (rows, columns, 3); and which of them there is a photo of"""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject, transform_bounds
    from rasterio.windows import Window
    side = 256 << (FINEST - COARSEST)
    res = 2 * E / (1 << FINEST) / 256
    to = from_origin(x16 * side * res - E, E - y16 * side * res, res, res)
    w, s, e, n = transform_bounds(3857, 2193, to.c, to.f - side * res, to.c + side * res, to.f, densify_pts=21)
    dot = 0.05
    w, n = math.floor(w / dot) * dot - 1, math.ceil(n / dot) * dot + 1
    wide, high = int((e - w) / dot) + 20, int((n - s) / dot) + 20
    a = np.zeros((4, high, wide), np.uint8)                  # (the fourth: where the photos are)
    for name, (left, top) in sorted(area.under((w, n - high * dot, w + wide * dot, n)).items()):
        for tries in range(6):
            try:
                with rasterio.open("/vsicurl/%s%s.tiff" % (area.url, name)) as d:
                    if abs(d.transform.a - dot) > 1e-9 or abs(d.transform.c - left) > 1e-3 or abs(d.transform.f - top) > 1e-3:
                        raise SystemExit("%s doesn't lie where its name says" % name)
                    c0, r0 = int(round((left - w) / dot)), int(round((n - top) / dot))
                    x0, x1, y0, y1 = max(c0, 0), min(c0 + d.width, wide), max(r0, 0), min(r0 + d.height, high)
                    if x0 < x1 and y0 < y1:
                        a[:, y0:y1, x0:x1] = d.read((1, 2, 3, 4), window=Window(x0 - c0, y0 - r0, x1 - x0, y1 - y0))
                break
            except rasterio.errors.RasterioError as why:
                if tries == 5:
                    raise
                print(name, repr(why)[:160], "again", flush=True)
                time.sleep(5 + 10 * tries)
    out, here = np.zeros((3, side, side), np.uint8), from_origin(w, n, dot, dot)
    reproject(a[:3], out, src_transform=here, src_crs=2193, dst_transform=to, dst_crs=3857, resampling=Resampling.cubic, num_threads=2)
    there = np.zeros((side // 8, side // 8), np.uint8)
    reproject((a[3, ::4, ::4] > 0).astype(np.uint8), there, src_transform=from_origin(w, n, 4 * dot, 4 * dot), src_crs=2193,
              dst_transform=from_origin(to.c, to.f, 8 * res, 8 * res), dst_crs=3857, resampling=Resampling.nearest)
    return np.moveaxis(out, 0, -1), there > 0


def halved(a):
    a = a.astype(np.uint16)
    return ((a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2] + 2) >> 2).astype(np.uint8)


def tiles(area, x16, y16):
    """{(zoom, x, y): a tile's file} of what a tile of zoom 16 covers"""
    from PIL import Image
    a, there = picture(area, x16, y16)
    n19, out = 1 << (AREA_ZOOM - COARSEST), {}
    step = there.shape[0] // n19
    ok = {(x, y) for y in range(n19) for x in range(n19) if area.has(x16 * n19 + x, y16 * n19 + y) and there[y * step:(y + 1) * step, x * step:(x + 1) * step].mean() > 0.998}
    for z in range(FINEST, COARSEST - 1, -1):
        n = 1 << (z - COARSEST)
        for y in range(n):
            for x in range(n):
                if z >= AREA_ZOOM:
                    yes = (x >> (z - AREA_ZOOM), y >> (z - AREA_ZOOM)) in ok
                else:
                    k = 1 << (AREA_ZOOM - z)
                    yes = all((x * k + i, y * k + j) in ok for i in range(k) for j in range(k))
                if yes:
                    b = io.BytesIO()
                    Image.fromarray(a[y * 256:y * 256 + 256, x * 256:x * 256 + 256]).save(b, "WEBP", quality=QUALITY, method=5)
                    out[z, x16 * n + x, y16 * n + y] = b.getvalue()
        if z > COARSEST:
            a = halved(a)
    return out


def write(folder, z, cx, cy, have):
    """A file of tiles (tropo-deck, main/tiles.c has how it is laid out): have: {(x, y): a tile's file}"""
    at, index, body = HEAD + BLOCK * BLOCK * 8, [], []
    for y in range(BLOCK):
        for x in range(BLOCK):
            b = have.get((cx * BLOCK + x, cy * BLOCK + y), b"")
            index.append(struct.pack("<II", at if b else 0, len(b)))
            body.append(b)
            at += len(b)
    rest = b"".join(index) + b"".join(body)
    crc = zlib.crc32(rest)
    path = os.path.join(folder, "z%d_%d_%d.tdp" % (z, cx, cy))
    with open(path, "wb") as f:
        f.write(b"TDPK" + struct.pack("<HBBII", 1, z, 1, cx, cy) + struct.pack("<II", crc, zlib.crc32(b"closer 1")) + struct.pack("<II", crc, len(have)) + rest)
    return path


def read(path):
    with open(path, "rb") as f:
        b = f.read()
    z, cx, cy = b[6], *struct.unpack_from("<II", b, 8)
    out = {}
    for i in range(BLOCK * BLOCK):
        start, n = struct.unpack_from("<II", b, HEAD + 8 * i)
        if n:
            out[cx * BLOCK + i % BLOCK, cy * BLOCK + i // BLOCK] = b[start:start + n]
    return z, cx, cy, out


def part(area, out, blocks):
    some = os.path.join(out, "some")
    os.makedirs(some, exist_ok=True)
    for bx, by in blocks:
        mine = sorted({(x >> 3, y >> 3) for x, y in area.all() if (x // BLOCK, y // BLOCK) == (bx, by)})
        have, start = {}, time.time()
        print("block %d_%d: %d pieces" % (bx, by, len(mine)), flush=True)
        with futures.ProcessPoolExecutor(max(1, os.cpu_count() or 1)) as pool:
            for i, got in enumerate(pool.map(tiles, [area] * len(mine), *zip(*mine))):
                for (z, x, y), b in got.items():
                    have.setdefault((z, x // BLOCK, y // BLOCK), {})[x, y] = b
                # a file of zoom 21 is two by two of these pieces, one of 20 four by four: each goes out as soon as no piece that is still to come is in it
                left = {(x, y) for x, y in mine[i + 1:]}
                for key in [k for k in have if k[0] in (20, 21)]:
                    z, cx, cy = key
                    k = BLOCK >> (z - COARSEST)
                    if not any(x // k == cx and y // k == cy for x, y in left):
                        write(out, z, cx, cy, have.pop(key))
                if i % 8 == 7 or i + 1 == len(mine):
                    print("  %d of %d, %.0f s" % (i + 1, len(mine), time.time() - start), flush=True)
        for (z, cx, cy), t in have.items():
            write(out if z >= AREA_ZOOM else some, z, cx, cy, t)
    return 0


def join(out, folders):
    have = {}
    for folder in folders:
        for at, _, names in os.walk(folder):
            for n in names:
                if n.endswith(".tdp"):
                    z, cx, cy, t = read(os.path.join(at, n))
                    have.setdefault((z, cx, cy), {}).update(t)
    os.makedirs(out, exist_ok=True)
    for (z, cx, cy), t in sorted(have.items()):
        print(write(out, z, cx, cy, t), len(t), flush=True)
    return 0


def main(a):
    area = Area(a[0])
    if a[2] == "blocks":
        print(json.dumps(["%d_%d" % b for b in area.blocks()]))
        return 0
    os.makedirs(a[1], exist_ok=True)
    if a[2] == "part":
        return part(area, a[1], [tuple(int(v) for v in b.split("_")) for b in a[3:]])
    if a[2] == "join":
        return join(a[1], a[3:])
    raise SystemExit("part, join or blocks")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
