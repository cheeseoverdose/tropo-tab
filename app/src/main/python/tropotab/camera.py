# camera.py - the tablet's own camera in place of the Pi's (camera.py of the Pi's programs keeps its photos, their numbers and
# their sheets as ever): a photo, and what the camera sees, which the Camera page shows for as long as it is open. The back
# camera, or the front one where that is picked. A picture comes the right way up for how the tablet is held.

import contextlib
import io
import os
import threading
import time

from PIL import Image, ImageOps

from . import droid, settings

NAMES = {"back": "the back camera", "front": "the front camera"}
FPS = 15                    # as many pictures a second at most (the Pi's camera gives 10)


def which():
    v = settings.get("camera")
    return v if v in NAMES else "back"


def _find():
    side = which()
    n = droid.cam_find(side == "front")
    if n < 0:
        other = "back" if side == "front" else "front"
        side, n = other, droid.cam_find(other == "front")
    if n < 0:
        return {"kind": None, "why": "This tablet has no camera"}
    return {"kind": "module", "name": NAMES[side], "number": n}


def install(camera, store):
    """camera: the Pi's module; store: its Store (tropo_pi.CAM)"""

    class Live(camera.Live):
        """What the camera sees: open for as long as somebody watches. A photo is taken with the camera as it is open then,
        which takes a second, not five; the live view goes on after it"""
        kept = None                         # (its number, the camera, open), from the live view to a photo and back

        def pass_on(self, number):
            """The camera that was kept open, if it is that one: whoever takes it closes it, or keeps it again"""
            kept, self.kept = self.kept, None
            if kept and kept[0] != number:
                kept[1].close()
                kept = None
            return kept and kept[1]

        @contextlib.contextmanager
        def aside(self):
            try:
                with super().aside():
                    yield
            finally:
                with self._cond:            # (the live view, or nobody, closes it: so it is always started again)
                    again = self.kept is not None and not self._on
                    self._on = self._on or again
                if again:
                    threading.Thread(target=self._go, daemon=True).start()

        def _run(self):
            side, cam = which(), self.store.there()
            try:
                c = self.pass_on(cam["number"]) or droid.cam_open(cam["number"], camera.LIVE_W, camera.WIDTH)
            except OSError as e:
                self.store.lost()
                return "The camera didn't start: %s" % e
            last = time.monotonic()
            try:
                while self._wanted() and which() == side:       # (the other one picked: the next asked for opens that)
                    t = time.monotonic()
                    got = c.live(500, 60)
                    if got:
                        last = time.monotonic()
                        with self._cond:
                            self._jpeg, self._n = got, self._n + 1
                            self._cond.notify_all()
                    elif time.monotonic() - last > camera.LIVE_STUCK_S:
                        return "The camera gave no picture for %d s" % camera.LIVE_STUCK_S
                    time.sleep(max(0, 1 / FPS - (time.monotonic() - t)))
                if self._aside and which() == side:
                    self.kept, c = (cam["number"], c), None
                return ""
            except OSError as e:
                self.store.lost()
                return str(e)
            finally:
                if c is not None:
                    c.close()

    def shoot(path):
        cam = store.there()
        os.makedirs(store.folder, exist_ok=True)
        c = open_ = store.live.pass_on(cam["number"])
        try:
            c = c or droid.cam_open(cam["number"], camera.LIVE_W, camera.WIDTH)
            data = c.photo()
        except OSError as e:
            open_ = None
            store.lost()
            raise ValueError("The camera took no photo: %s" % e)
        finally:
            if open_ is not None:
                store.live.kept = (cam["number"], open_)
            elif c is not None:
                c.close()
        im = Image.open(io.BytesIO(data))
        im.draft("RGB", (camera.WIDTH, camera.WIDTH))
        ImageOps.exif_transpose(im).convert("RGB").save(path, "JPEG", quality=92)
        return cam

    # Which one there is, is only counted here: asked each time, so that the page says at once which is picked
    store.camera = lambda again=False: _find()
    store._find, store._shoot = _find, shoot
    store.live = Live(store)
