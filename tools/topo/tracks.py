#!/usr/bin/env python3
# tracks.py - DOC's walking tracks and huts for the topo map, in a file laid out as detail.py says, with lines of its own kinds.
#
#   tracks.py --fetch FOLDER        what the Department of Conservation (Te Papa Atawhai) publishes of them (services1.arcgis.com, CC BY 4.0), into FOLDER
#   tracks.py FOLDER OUT            OUT: app/src/main/assets/tracks.twd. Needs numpy and scipy
#   tracks.py --near FOLDER OUT     OUT: a text file with where they all are, for the radio firmware's tools/gen_topo.py --near: round those its heights are fine
#
# DOC publishes its tracks several times over. The list that is kept up to date (DOC_Tracks_Open_Data) has lines with a point every 90 m, up to 10 m off its own full ones; those, a point every
# 13 m, are in DOC_Tracks_EAM, which is some months older. So: which tracks there are, and whether they are open, from the first; how each one goes from the second, where the two agree.
#
#   a line's kind   0 a walk (DOC's walking tracks and short walks), 1 a tramping track (its great walks among them), 2 a route; and + 4 where DOC has it closed. Its name is
#                   DOC's, written out
#   places          { huts: [[east, north, name, 1 where it is closed]...], asof: the day of the list }

import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detail as d  # noqa: E402

DOC = "https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services"
LISTS = {"tracks": "DOC_Tracks_Open_Data/FeatureServer/0", "tracks-full": "DOC_Tracks_EAM/FeatureServer/0", "huts": "DOC_Huts_Open_Data/FeatureServer/0", "huts-names": "DOC_Huts/FeatureServer/0"}
WALK, TRAMP, ROUTE, CLOSED = 0, 1, 2, 4
KINDS = {"Tramping Track": TRAMP, "Easy Tramping Track": TRAMP, "Great Walk": TRAMP, "Route": ROUTE}       # (whatever else there is, is a walk)
LEVELS = [{"cell": 8192, "unit": 1, "upto": 8, "off": 0.6}, {"cell": 16384, "unit": 4, "upto": 40, "off": 4.0}, {"cell": 65536, "unit": 16, "upto": 260, "off": 24.0}]


# --- Fetching -------------------------------------------------------------------------------------------------------------------------------------------------------

def fetch(folder):
    os.makedirs(folder, exist_ok=True)

    def ask(url, q):
        for k in range(5):
            try:
                r = urllib.request.Request(url, urllib.parse.urlencode(dict(q, f="json")).encode(), {"User-Agent": "Tropo Tab's map (github.com/cheeseoverdose/tropo-tab)"})
                with urllib.request.urlopen(r, timeout=180) as f:
                    j = json.load(f)
                if "error" in j:
                    raise ValueError(json.dumps(j["error"])[:300])
                return j
            except (OSError, ValueError):
                if k == 4:
                    raise
                time.sleep(3 * (k + 1))
    for name, layer in LISTS.items():
        url = DOC + "/" + layer
        info = ask(url, {})
        ids = sorted(ask(url + "/query", {"where": "1=1", "geometry": "%f,%f,%f,%f" % d.BOX, "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects",
                                          "returnIdsOnly": "true"})["objectIds"])
        got = []
        for i in range(0, len(ids), 200):
            part = ask(url + "/query", {"objectIds": ",".join(map(str, ids[i:i + 200])), "outFields": "*", "outSR": 2193, "geometryPrecision": 2})["features"]
            if len(part) != len(ids[i:i + 200]):
                raise SystemExit("%s: %d came of %d" % (name, len(part), len(ids[i:i + 200])))
            got += part
        day = (info.get("editingInfo") or {}).get("dataLastEditDate") or (info.get("editingInfo") or {}).get("lastEditDate")
        with open(os.path.join(folder, name + ".json"), "w", encoding="utf-8") as f:
            json.dump({"from": url, "asof": time.strftime("%Y-%m-%d", time.gmtime(day / 1000)) if day else "", "features": got}, f, ensure_ascii=False)
        print("%s: %d, as of %s" % (name, len(got), day and time.strftime("%Y-%m-%d", time.gmtime(day / 1000))), flush=True)


# --- Names: DOC's own are cut off at forty letters, and short of room in other ways ---------------------------------------------------------------------------------

SHORT = ((r"^(?:\{\}\s*)?(?:T\d\s*(?:[:-]\s*|\s+))?(?:HR:\s*)?", ""), (r"\s*\((?:H|Icon|PCL Section|Bca|Nvm|Tt|\d{4,6})\)", ""), (r"\s*(?:-\s*)?\(?\b20[012]\d\)?\s*$", ""),
         (r"\(TNC\)", "(Tongariro Northern Circuit)"), (r"\((?:off )?RTMT\)", "(Round the Mountain)"), (r"\bRTMT\b", "Round the Mountain"), (r"\bTRT\b", "Tongariro River Trail"), (r"\bTAC\b", "Tongariro Alpine Crossing"),
         (r"\bGLT\b", "Great Lake Trail"), (r"\bOCR\b", "Old Coach Road"), (r"\bAmc\b\s*-?", "Around the Mountain -"), (r"\bWcww\b", "White Cliffs Walkway"), (r"\bBTN\b", "Bridge to Nowhere"),
         (r"\bW/ ?Way\b|\bWw\b", "Walkway"), (r"\bH/Way\b", "Highway"), (r"\bS/ ?Bri?dge\b|\bSB\b|\bS bridge\b", "Swingbridge"), (r"\bTks\b", "Tracks"), (r"\b(?:Tk|TK|Trk|Ttrack)\b\.?", "Track"), (r"\bWk\b", "Walk"), (r"\bTt\b", "Track"),
         (r"\bStm\b\.?", "Stream"), (r"\bRD\b|\bRd\b\.?", "Road"), (r"\bRoadend\b", "Road End"), (r"\bBivy?\b\.?", "Bivvy"), (r"\bHt\b", "Hut"), (r"\bMtn\b", "Mountain"), (r"\bLwr\b", "Lower"), (r"\bNrthn\b", "Northern"),
         (r"\b(?:Jn|Jct|Jtn|Junc|Jnc|Jnct|Jctn|Jcn|Junctn|Junct|Junt)\b\.?", "Junction"), (r"\bCrp?r?k\b|\bCpk\b", "Carpark"), (r"\bSr\b|\bSR\b", "Scenic Reserve"), (r"\bPk\b(?= \d)", "Point"), (r"\bPk\b", "Peak"),
         (r"\bPt\b", "Point"), (r"\bVal\b\.?", "Valley"), (r"\bNth\b", "North"), (r"\bSth\b", "South"), (r"\bBdry\b", "Boundary"), (r"\bDoc\b", "DOC"), (r"\bMtb\b|\bMbt\b", "MTB"), (r"\bU/", "Upper "),
         (r"\bDv\b", "Dive"), (r"\bSp\b", "Springs"), (r"\b[Bb]twn\b", "between"), (r"(?<=\S )(?:To|Via|And|Of|The|Off)\b(?!$)", lambda m: m.group(0).lower()), (r"\s*[–-]\s+|\s+[–-]\s*", " – "), (r"\s+", " "),
         (r"\(\s+", "("), (r" ?, ?", ", "))


def named(name, words=()):
    """words: those that DOC writes elsewhere. A name of forty letters whose last word isn't one of them was cut off in it"""
    name = name or ""
    if len(name) == 40 and re.search(r"[\w'][\w']*$", name) and re.split(r"[^\w']", name)[-1] not in words:
        name = re.sub(r"(?:\s+(?:to|of|the|via|and|-))*$", "", re.sub(r"[^\s]*$", "", name).rstrip(" -/("), flags=re.I) + "…"
    name = re.sub(r"\s+", " ", name.strip())
    for a, b in SHORT:
        name = re.sub(a, b, name)
    name = name.strip(" -–,")
    return name[:1].upper() + name[1:]


def words_of(names):
    """(the last one of a name of forty letters may be half a word)"""
    out = {}
    for n in names:
        for w in re.split(r"[^\w']", n or "")[:-1 if len(n or "") == 40 else None]:
            out[w] = out.get(w, 0) + 1
    return {w for w, k in out.items() if len(w) > 3 or w in ("Hut", "Tk", "Rd", "Trk", "Tks", "Stm", "Bay", "Pt", "Mt")}


# --- The lines ------------------------------------------------------------------------------------------------------------------------------------------------------

def paths(f):
    return [np.asarray(p, float) - (d.OX, d.OY) for p in (f.get("geometry") or {}).get("paths", []) if len(p) > 1]


def dense(p, step):
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    t = np.linspace(0, s[-1], max(2, int(s[-1] / step) + 1))
    return np.c_[np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])]


def apart(a, b):
    """How far the lines a get from the lines b at the most, and those from these"""
    from scipy.spatial import cKDTree
    a, b = (np.concatenate([dense(p, 5) for p in q]) for q in (a, b))
    return max(cKDTree(b).query(a)[0].max(), cKDTree(a).query(b)[0].max())


def lines(folder, say=lambda s: None):
    """[(kind, name, points)], and the day of the list"""
    def read(name):
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            return json.load(f)
    now, full = read("tracks"), {f["attributes"]["FlocID"]: f for f in read("tracks-full")["features"]}
    words = words_of(f["attributes"]["TechObjectName"] for f in now["features"])
    out, plain, km = [], [], [0.0] * 8
    for f in now["features"]:
        a, ps = f["attributes"], paths(f)
        if not ps or d.south(ps[0][0]):
            continue
        fine = paths(full.get(a["FlocID"], {}))
        # (one that was laid out anew since the full ones were given out goes the new way)
        if fine and apart(ps, fine) < 25:
            ps = fine
        else:
            plain.append(a["TechObjectName"])
        kind = KINDS.get(a["SubObjectType"], WALK) + (CLOSED if a["CharValue2"] == "CLSD" else 0)
        name = named(a["TechObjectName"], words)
        for p in ps:
            p = p[np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 0]]
            if len(p) > 1:
                out.append((kind, name, p))
                km[kind] += d.length(p) / 1000
    say("%d lines, %.0f km: %s; %d only in the plainer list: %s" % (len(out), sum(km), ", ".join("%s %.0f" % (n + (" closed" if c else ""), km[k + c]) for c in (0, CLOSED) for k, n in enumerate(("walks", "tramping tracks", "routes"))),
                                                                    len(plain), "; ".join(plain)))
    return out, now["asof"]


def huts(folder):
    """Those of the list that is kept up to date, by the names on DOC's site where they have one there"""
    def points(name):
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            return [(q["attributes"], q["geometry"]["x"] - d.OX, q["geometry"]["y"] - d.OY) for q in json.load(f)["features"] if q.get("geometry")]
    site, out = [(a["name"].strip(), x, y) for a, x, y in points("huts-names") if (a["name"] or "").strip() and not a["name"].startswith("History")], []
    for a, x, y in points("huts"):
        if d.south((x, y)):
            continue
        near = min(((math.hypot(x - p, y - q), n) for n, p, q in site), default=(1e9, ""))
        name = near[1] if near[0] < 150 else named(a["TechObjectName"])
        name = re.sub(r"\s+Hut(?=$|\s*[(–-]).*$", "", name)            # (the sign on the map says that it is one, and there is little room)
        if not any(math.hypot(x - q[0], y - q[1]) < 60 for q in out):          # (a new hut beside the old one that it takes the place of)
            out.append([round(x), round(y), name] + ([1] if a["CharValue2"] == "CLSD" else []))
    return out


def degrees(x, y):
    """Latitude and longitude of metres east and north of the map's origin: d.grid() the other way round, by trying"""
    lat, lon = np.full(len(x), -38.0), np.full(len(x), 175.5)
    for _ in range(9):
        e, n = d.grid(lat, lon)
        lat, lon = lat + (y - n) / 111000, lon + (x - e) / (111300 * np.cos(np.radians(lat)))
    return lat, lon


def near(folder, out):
    """A point every 100 m of each track, and each hut"""
    p = np.concatenate([dense(q, 100) for _, _, q in lines(folder)[0]] + [np.array([h[:2] for h in huts(folder)], float)])
    with open(out, "w", encoding="utf-8") as f:
        f.write("# DOC's tracks, a point every 100 m, and its huts\n" + "".join("%.6f,%.6f\n" % q for q in zip(*degrees(p[:, 0], p[:, 1]))))


def cut(all_, level):
    cell, cells = level["cell"], {}
    for kind, name, p in all_:
        for c, r, q in d.pieces(d.simpler(p, level["off"]), cell):
            cells.setdefault((c, r), {}).setdefault(kind, []).append((name, q))
    return cells


def main():
    if sys.argv[1] == "--fetch":
        return fetch(sys.argv[2])
    if sys.argv[1] == "--near":
        return near(*sys.argv[2:4])
    folder, out = sys.argv[1:3]
    say = lambda s: print(time.strftime("%H:%M:%S ") + s, flush=True)                                                         # noqa: E731
    all_, day = lines(folder, say)
    joined = d.joined(all_)
    d.write(out, [dict(l, land=False, cells=cut(joined, l)) for l in LEVELS], {"huts": huts(folder)}, {"asof": day}, say)


if __name__ == "__main__":
    main()
