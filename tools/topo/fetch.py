#!/usr/bin/env python3
# fetch.py - what tools/topo/detail.py makes the topo map's detail from, into a folder, all of it from public map services and under CC BY 4.0. Each a file with a feature a line:
# {"g": its lines or rings, in metres on NZTM2000, to 0.1 m, "name", "what"}
#
#   land.ndjson     the coast and every island (LINZ, NZ Coastline)
#   rivers.ndjson   every river, stream, canal and drain of the Topo50 map, with its name where it has one; what: river_cl, canal_cl or drain_cl (LINZ, NZ River Name Lines)
#   water.ndjson    lakes and ponds (LINZ, NZ Lake Polygons, Topo 1:50k), rivers and canals wide enough to be areas (LINZ, NZ River Name Polygons)
#   cover.ndjson    what grows there: bush, forestry, scrub; what: its class in 2023 (Land Cover Database 6.0, Manaaki Whenua - Landcare Research, as Eagle Technology passes it on)
#   roads.ndjson    every road with a name or a number (LINZ, NZ Roads (Addressing))
#   huts.ndjson     DOC's huts (Department of Conservation Te Papa Atawhai)
#   names.ndjson    bays, channels, reefs, rocks, islands, points, waterfalls (LINZ, NZ Place Names), for depths.py; what: which of those it is
#   sources.txt     how many, from which service
#
#   fetch.py --list                        the services there are
#   fetch.py FOLDER [land rivers ...]      all of it, or only those. What a broken-off run has got stays, and isn't asked for again

import concurrent.futures
import gzip
import json
import os
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from detail import BOX  # noqa: E402

LINZ = "https://services.arcgis.com/xdsHIIxuCWByZiCB/ArcGIS/rest/services"
EAGLE = "https://services.arcgis.com/XTtANUDT8Va4DLwI/arcgis/rest/services"
DOC = "https://mapserver.doc.govt.nz/arcgis/rest/services/DTO"
# What is wanted: the file, where it is, which of its features, and the field that says what a feature is
GROWS = ("Indigenous Forest", "Broadleaved Indigenous Hardwoods", "Manuka and/or Kanuka", "Exotic Forest", "Forest - Harvested", "Deciduous Hardwoods", "Gorse and/or Broom",
         "Mixed Exotic Shrubland", "Matagouri or Grey Scrub", "Sub Alpine Shrubland", "Fernland", "Flaxland", "Mangrove")
WANT = [
    ("land", LINZ, "LINZ_NZ_Coastline/FeatureServer/0", "1=1", None),
    ("rivers", LINZ, "LINZ_NZ_River_Name_Lines_Pilot/FeatureServer/0", "1=1", "feat_type"),
    ("water", LINZ, "NZ_Lake_Polygons_Topo_1_50k/FeatureServer/0", "1=1", None),
    ("water", LINZ, "LINZ_NZ_River_Name_Polygons_Pilot/FeatureServer/0", "1=1", "feat_type"),
    ("cover", EAGLE, "New_Zealand_Land_Cover/FeatureServer/0", "Name_2023 IN (%s)" % ",".join("'%s'" % g for g in GROWS), "Name_2023"),
    ("roads", LINZ, "LINZ_NZ_Addresses_Roads/FeatureServer/0", "is_land = 'T'", None),
    ("huts", DOC, "Huts/MapServer/0", "1=1", None),
    ("names", LINZ, "LINZ_NZ_Place_Names/FeatureServer/0", "status NOT LIKE '%Replaced%' AND status NOT LIKE '%Discontinued%' AND status NOT LIKE '%Original%'", "feat_type"),
]
PAGE = 1000
AT_ONCE = 4


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def get(url, tries=5):
    for k in range(tries):
        try:
            q = urllib.request.Request(url, headers={"User-Agent": "Tropo Tab's map (github.com/cheeseoverdose/tropo-tab)", "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(q, timeout=180) as r:
                b = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.decompress(b)
            j = json.loads(b.decode("utf-8-sig"))
            if "error" in j:
                raise RuntimeError(json.dumps(j["error"])[:300])
            return j
        except (OSError, ValueError, RuntimeError) as e:
            if k == tries - 1:
                raise RuntimeError("%s: %s" % (url[:200], e))
            time.sleep(3 * (k + 1))


def ask(layer, **kw):
    q = {"geometry": "%f,%f,%f,%f" % BOX, "geometryType": "esriGeometryEnvelope", "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "f": "json"}
    q.update({k: str(v) for k, v in kw.items()})
    return get(layer + "/query?" + urllib.parse.urlencode(q))


def layer(url, where, what, folder, key):
    """All of its features in the box, page by page (each kept as it comes)"""
    info = get(url + "?f=json")
    fields = [f["name"] for f in info.get("fields", [])]
    oid = info.get("objectIdField") or next((f["name"] for f in info.get("fields", []) if f["type"] == "esriFieldTypeOID"), "OBJECTID")
    name = next((f for f in fields if f.lower() in ("name", "full_road_name")), None)
    ids = sorted(ask(url, where=where, returnIdsOnly="true").get("objectIds") or [])
    log("%s: %d features" % (key, len(ids)))
    page = min(PAGE if "olygon" not in info.get("geometryType", "") else PAGE // 2, info.get("maxRecordCount") or PAGE)
    os.makedirs(os.path.join(folder, "pages"), exist_ok=True)

    def some(these):
        j = ask(url, where="(%s) AND %s >= %d AND %s <= %d" % (where, oid, these[0], oid, these[-1]), outFields=",".join(f for f in (name, what) if f) or oid, outSR=2193,
                geometryPrecision=1, orderByFields=oid, resultRecordCount=len(these))
        got = j.get("features", [])
        if len(got) >= len(these):
            return got
        if len(these) == 1:
            raise RuntimeError("%s: %s doesn't come" % (key, these[0]))
        half = len(these) // 2              # (too much for one answer: large areas of bush are)
        return some(these[:half]) + some(these[half:])

    def one(i):
        path = os.path.join(folder, "pages", "%s-%07d.json" % (key, i))
        if not os.path.exists(path):
            got = []
            for f in some(ids[i:i + page]):
                g, a = f.get("geometry") or {}, f.get("attributes") or {}
                g = g.get("rings") or g.get("paths") or ([g["points"]] if g.get("points") else [[[g["x"], g["y"]]]] if isinstance(g.get("x"), (int, float)) else None)
                got.append({"g": g, "name": (a.get(name) or "").strip() if name else "", "what": a.get(what) if what else None})
            with open(path + ".part", "w", encoding="utf-8") as f:
                json.dump(got, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(path + ".part", path)
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    n = 0
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        for k, got in enumerate(pool.map(one, range(0, len(ids), page))):
            n += len(got)
            if k % 50 == 49:
                log("%s: %d of %d" % (key, n, len(ids)))
            yield from got
    if n != len(ids):
        raise RuntimeError("%s: %d features came of %d" % (key, n, len(ids)))


def main():
    if sys.argv[1] == "--list":
        for at in (LINZ, EAGLE):
            print(at + "\n  " + "\n  ".join(sorted("%s (%s)" % (s["name"], s["type"]) for s in get(at + "?f=json").get("services", []))))
        return
    folder, only = sys.argv[1], sys.argv[2:]
    os.makedirs(folder, exist_ok=True)
    said, files = [], {}
    try:
        for name, at, which, where, what in WANT:
            if only and name not in only:
                continue
            f = files.get(name) or files.setdefault(name, open(os.path.join(folder, name + ".ndjson"), "w", encoding="utf-8"))
            n = 0
            for ft in layer(at + "/" + which, where, what, folder, name + "-" + which.split("/")[0]):
                if ft["g"]:
                    f.write(json.dumps(ft, ensure_ascii=False, separators=(",", ":")) + "\n")
                    n += 1
            said.append("%s.ndjson: %d of %s" % (name, n, at + "/" + which))
            log(said[-1])
    finally:
        for f in files.values():
            f.close()
    with open(os.path.join(folder, "sources.txt"), "a" if only else "w", encoding="utf-8") as f:
        f.write("\n".join(said) + "\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("fetch.py --list | FOLDER [land rivers ...]")
    main()
