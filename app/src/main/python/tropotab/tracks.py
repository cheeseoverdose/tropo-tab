# tracks.py - whose each day of the tracks is. The Pi's programs copy the track of any radio that is connected into one store (gps_store.py), by its cable
# or by Bluetooth, and don't say there which of them a day came from. Here that is written beside it as it is copied, for the Tracks card on the GPS page:
# a radio at a time, with its days, how long ago it was copied, and what it is doing now.

import json
import time

KEY = "tab-track:"                      # in the store's meta, one for each radio, by its id
OWN = "own"                             # and the tablet's own, from its satellites or a phone's
AGAIN_S = 600                           # with nothing new the time of the copy is written down this often: the page has it from the bridge until then


def _write(db, rid, was, now):
    """Its line, when it says something new"""
    old = dict(was or {}, at=0)
    if was is None or dict(now, at=0) != old or now["at"] - was.get("at", 0) > AGAIN_S:
        db.put(KEY + rid, now)


def noting(radio_link):
    """In the bridge's process: each copy of a radio's track leaves a line about that radio"""
    import gps_store
    copy = radio_link.RadioLink._copy_track

    def copied(self, info):
        rid, db = self.radio["id"], self.store
        was = db.get(KEY + rid)
        if was is None and db.get("place:" + rid) is not None:
            db.put("place:" + rid, None)            # copied before there were such lines: once more from its oldest, to see which days are its own
        days, newest = set((was or {}).get("days") or ()), (was or {}).get("newest") or 0
        add = db.add_points

        def added(pts, radio=None):
            nonlocal newest
            for t in {p["time"] // 900 * 900 for p in pts if p["time"]}:        # (no day starts within a quarter of an hour, anywhere)
                days.add(gps_store.local_day(t))
            newest = max([newest] + [p["time"] or 0 for p in pts])
            return add(pts, radio)
        db.add_points = added
        try:
            copy(self, info)
        finally:
            del db.add_points
            _write(db, rid, was, {"board": self.radio.get("board"), "lily": bool(self.radio.get("lily")), "days": sorted(days), "newest": newest,
                                  "points": info["points"], "at": time.time()})
    radio_link.RadioLink._copy_track = copied


def own(db, points):
    """The tablet's own points have been added to the store: their days"""
    import gps_store
    was = db.get(KEY + OWN)
    days = set((was or {}).get("days") or ()) | {gps_store.local_day(p["time"]) for p in points}
    _write(db, OWN, was, {"days": sorted(days), "newest": max(p["time"] for p in points), "at": time.time()})


def view(db, link, cable):
    """[{"id", "board", "lily", "here": it is connected now, "by": "Bluetooth" or "cable", "state": as the bridge says it, "progress", "recording", "at": when it was
    copied last, "newest": its newest point, "points": how many the radio has, "days": those that are still kept, newest first}]: the one that is connected, then those that
    were last, and the tablet itself"""
    have = {d for (d,) in db.db.execute("SELECT day FROM days")}
    lines = {k[len(KEY):]: json.loads(v) for k, v in db.db.execute("SELECT k, v FROM meta WHERE k LIKE ?", (KEY + "%",))}
    r = link.get("radio") if link.get("state") in ("connected", "copying", "up to date") else None
    if r and r.get("id") and r.get("gps", True):                # (a relay has no GPS, and so no track)
        lines.setdefault(r["id"], {"board": r.get("board"), "lily": bool(r.get("lily")), "days": [], "newest": 0, "at": 0})
    out = []
    for rid, n in lines.items():
        here = bool(r) and rid == r.get("id")
        one = {"id": rid, "board": n.get("board"), "lily": bool(n.get("lily")), "own": rid == OWN, "here": here, "at": n.get("at") or None, "newest": n.get("newest") or None,
               "points": n.get("points"), "days": sorted((d for d in n["days"] if d in have), reverse=True)}
        if here:
            info = link.get("info") or {}
            one.update(by="Bluetooth" if str(cable or "").startswith("ble:") else "cable", state=link["state"], progress=link.get("progress"), at=link.get("copied") or one["at"],
                       points=info.get("points", one["points"]), recording="recording" in (info.get("flags") or ()), error=link.get("error"))
        if here or one["days"] or not one["own"]:
            out.append(one)
    return sorted(out, key=lambda o: (not o["here"], o["own"], -(o["at"] or 0)))
