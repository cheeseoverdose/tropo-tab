#!/usr/bin/env python3
# plumb.py - which way is down, all over the world and closer in New Zealand: assets/world.lean and new-zealand.lean, for Star fix (tropotab/lean.py, web/starfix.js)
#
#   python3 tools/plumb.py world us_nga_egm08_25.tif
#   python3 tools/plumb.py nz nz_linz_nzgeoid2016.tif
#
# A plumb line doesn't hang quite as the maps have it: hills draw it to them, and deep sea lets it go. The tilt chip feels that, and so a fix by the stars comes
# out some 280 m from where it is (half the towns of New Zealand; 730 m at Kaikoura, and 2 km under the Himalaya). By how much, and which way, is the slope of the geoid,
# the shape that the sea would have if it went on under the land. That has been measured, and comes as a picture of heights by way of PROJ (https://github.com/OSGeo/PROJ-data):
#
#   New Zealand     NZGeoid2016 of Toitu Te Whenua Land Information New Zealand (CC BY 4.0; nz_linz/nz_linz_nzgeoid2016.tif), every minute of arc, 1.8 km: all of it
#   the world       EGM2008 of the US National Geospatial-Intelligence Agency (public domain; us_nga/us_nga_egm08_25.tif), its slope every 5 minutes of arc, 9 km, as
#                   much as it knows. Read off in straight lines between those
#
# A .lean file, all numbers little-endian: "LEANMAP1"; how many rows and columns (u32 each); its first row's latitude and first column's longitude, and how far apart they are
# (seconds of arc: i32, i32, u32); how much a step of a byte is (thousandths of a second of arc, u32); and then row by row from the south, for each point from the west a byte for
# how far the plumb line's upper end leans to the north and one for how far to the east. The world's last column is its first once more, so that nothing has to go round.
#
# Needs numpy, scipy and tifffile (with imagecodecs).

import os
import struct
import sys

import numpy as np
import tifffile
from scipy.interpolate import RectBivariateSpline
from scipy.linalg import solveh_banded

A, E2, SEC = 6378137.0, 0.00669438002290, 206264.806    # (the ellipsoid of the maps: GRS80)
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "main", "assets")
HEAD = struct.Struct("<8sIIiiII")


def heights(path):
    """The heights, and the latitude and the longitude of their rows and columns: from the north, as the file has them"""
    with tifffile.TiffFile(path) as t:
        p = t.pages[0]
        high, (dx, dy, _), at = p.asarray(), p.tags["ModelPixelScaleTag"].value, p.tags["ModelTiepointTag"].value
    return high, at[4] - np.arange(high.shape[0]) * dy, at[3] + np.arange(high.shape[1]) * dx


def round_(lat):
    """How far a radian to the north and one to the east go at a latitude, m"""
    w = np.sqrt(1 - E2 * np.sin(np.radians(lat)) ** 2)
    return A * (1 - E2) / w ** 3, A / w * np.maximum(np.cos(np.radians(lat)), 1e-3)


def save(name, north, east, south, west, step, unit):
    """north, east: seconds of arc, from the south; south, west, step: degrees"""
    b = np.empty(north.shape + (2,), np.int8)
    for k, v in enumerate((north, east)):
        q = np.round(v / unit)
        if np.abs(q).max() > 127:
            raise SystemExit("%s leans more than a byte can say: %.0f seconds of arc" % (name, np.abs(v).max()))
        b[..., k] = q
    path = os.path.join(ASSETS, name)
    with open(path, "wb") as f:
        f.write(HEAD.pack(b"LEANMAP1", *north.shape, round(south * 3600), round(west * 3600), round(step * 3600), round(unit * 1000)) + b.tobytes())
    print("%s: %d by %d, %.2f MB; at most %.0f seconds of arc" % (name, *north.shape, os.path.getsize(path) / 1e6, np.hypot(north, east).max()))


def nz(path, south=-48.0, north=-33.5, west=165.5, east=179.5):
    high, lat, lon = heights(path)
    f = RectBivariateSpline(lat[::-1], lon, high[::-1].astype(float), kx=3, ky=3, s=0)
    step = 1 / 60
    la, lo = np.meshgrid(south + np.arange(round((north - south) / step) + 1) * step, west + np.arange(round((east - west) / step) + 1) * step, indexing="ij")
    n, e = round_(la)
    save("new-zealand.lean", -np.degrees(f.ev(la, lo, dx=1)) / n * SEC, -np.degrees(f.ev(la, lo, dy=1)) / e * SEC, south, west, step, 0.6)


def between(v):
    """Of every other row, what fits all of them best when it is read off in straight lines between those"""
    n = v.shape[0] // 2 + 1
    b = v[::2].astype(float)
    b[1:] += v[1::2] / 2
    b[:-1] += v[1::2] / 2
    d = np.full(n, 1.5)
    d[0] = d[-1] = 1.25
    return solveh_banded(np.stack([np.r_[0, np.full(n - 1, 0.25)], d]), b)


def world(path):
    high, lat, lon = heights(path)
    rows, cols = high.shape
    d = np.radians(lat[0] - lat[1])
    if rows != cols // 2 + 1 or abs(lat[0] - 90) > 1e-9 or abs(lon[0] + 180) > 1e-9:
        raise SystemExit("not the whole world, pole to pole")
    # The slope of it: as it goes round, east; and on over the poles, up one meridian and down the one opposite, north. All that it has in it is longer than two of its steps
    k = np.fft.rfftfreq(cols, 1 / cols) * 1j
    ea = np.empty((rows, cols), np.float32)
    for i in range(0, rows, 512):
        ea[i:i + 512] = np.fft.irfft(np.fft.rfft(high[i:i + 512].astype(float), axis=1) * k, cols, axis=1)
    no = np.empty((rows, cols), np.float32)
    half = cols // 2
    for j in range(0, half, 512):
        q = slice(j, min(half, j + 512))
        o = slice(q.start + half, q.stop + half)
        v = np.concatenate([high[:, q], high[-2:0:-1, o]]).astype(float)
        s = -np.fft.irfft(np.fft.rfft(v, axis=0) * k[:, None], cols, axis=0)          # (rows go to the south)
        no[:, q] = s[:rows]
        no[1:-1, o] = -s[:rows - 1:-1]
        no[0, o], no[-1, o] = -s[0], -s[rows - 1]
    n, e = round_(lat)
    no, ea = -no / n[:, None] * SEC, -ea / e[:, None] * SEC
    ea[0] = ea[1]
    ea[-1] = ea[-2]
    out = []
    for v in (no, ea):
        v = between(v)                                                                  # rows; then columns, some more of them at both ends, as it goes round
        w = between(np.concatenate([v[:, -64:], v, v[:, :65]], axis=1).T).T[:, 32:-32]
        w[:, -1] = w[:, 0]
        out.append(w[::-1])
    unit = np.ceil(max(np.abs(v).max() for v in out) / 127 * 1000) / 1000
    save("world.lean", *out, -90.0, -180.0, 2 * (lat[0] - lat[1]), unit)


if __name__ == "__main__":
    {"world": world, "nz": nz}[sys.argv[1]](sys.argv[2])
