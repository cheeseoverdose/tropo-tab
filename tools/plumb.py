#!/usr/bin/env python3
# plumb.py - which way is down, all over New Zealand: web/plumb.json, for Star fix (web/starfix.js)
#
#   python3 tools/plumb.py nz_linz_nzgeoid2016.tif
#
# A plumb line doesn't hang quite as the maps have it: hills draw it to them, and deep sea lets it go. The tilt chip feels that, and so a fix by the stars comes
# out some 280 m from where it is (half the towns; 730 m at Kaikoura). By how much, and which way, is the slope of the geoid, the shape that the sea would have
# if it went on under the land, which Toitu Te Whenua Land Information New Zealand has measured: NZGeoid2016 (CC BY 4.0), as a picture of heights by way of
# PROJ (https://github.com/OSGeo/PROJ-data, nz_linz/nz_linz_nzgeoid2016.tif). Here that slope every 3 minutes of arc, some 5 km, one byte each for north and east.
# Read off in straight lines between them, that is within 10 m of the whole of it at half the places, and within 110 m at 19 of 20: the rest are high mountains.
#
# Needs numpy, scipy and tifffile (with imagecodecs).

import base64
import json
import os
import sys

import numpy as np
import tifffile
from scipy.interpolate import RectBivariateSpline

SOUTH, NORTH, WEST, EAST, STEP = -48.0, -33.5, 165.5, 179.5, 0.05
UNIT = 0.6                                              # seconds of arc to one step of a byte: 19 m
A, E2, SEC = 6378137.0, 0.00669438002290, 206264.806    # (the ellipsoid of the maps: GRS80)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "src", "main", "python", "tropotab", "web", "plumb.json")


def main(path):
    with tifffile.TiffFile(path) as t:
        p = t.pages[0]
        high, (dx, dy, _), at = p.asarray().astype(float), p.tags["ModelPixelScaleTag"].value, p.tags["ModelTiepointTag"].value
    lon, lat = at[3] + np.arange(high.shape[1]) * dx, at[4] - np.arange(high.shape[0]) * dy
    f = RectBivariateSpline(lat[::-1], lon, high[::-1], kx=3, ky=3, s=0)
    la, lo = np.meshgrid(np.arange(round((NORTH - SOUTH) / STEP) + 1) * STEP + SOUTH, np.arange(round((EAST - WEST) / STEP) + 1) * STEP + WEST, indexing="ij")
    w = np.sqrt(1 - E2 * np.sin(np.radians(la)) ** 2)
    north = -np.degrees(f.ev(la, lo, dx=1)) / (A * (1 - E2) / w ** 3) * SEC                     # where straight up points, from where the maps have it
    east = -np.degrees(f.ev(la, lo, dy=1)) / (A / w * np.cos(np.radians(la))) * SEC
    pack = lambda v: base64.b64encode(np.clip(np.round(v / UNIT), -127, 127).astype(np.int8).tobytes()).decode()        # noqa: E731
    with open(OUT, "w", encoding="utf-8") as o:
        json.dump({"of": "NZGeoid2016, Toitu Te Whenua Land Information New Zealand, CC BY 4.0: its slope, by tools/plumb.py", "lat": SOUTH, "lon": WEST, "step": STEP,
                   "rows": la.shape[0], "cols": la.shape[1], "unit": UNIT, "north": pack(north), "east": pack(east)}, o, separators=(",", ":"))
    print("%s: %d by %d, %d kB; at most %.0f seconds of arc" % (os.path.basename(OUT), *la.shape, os.path.getsize(OUT) // 1000, np.hypot(north, east).max()))


if __name__ == "__main__":
    main(sys.argv[1])
