# camera.py - the tablet's own camera in place of the Pi's (camera.py of the Pi's programs keeps its photos, their numbers and
# their sheets as ever): a photo, and the live view to aim it by. The back camera, or the front one where that is picked. A
# picture comes the right way up for how the tablet is held.

import io
import time

from PIL import Image, ImageOps

from . import droid, settings

NAMES = {"back": "the back camera", "front": "the front camera"}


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
        """The live view: the camera open for as long as somebody watches"""

        def _run(self):
            cam = self.store.there()
            try:
                c = droid.cam_open(cam["number"], camera.LIVE_W, camera.WIDTH)
            except OSError as e:
                self.store.lost()
                return "The camera didn't start: %s" % e
            last = time.monotonic()
            try:
                while self._wanted():
                    t = time.monotonic()
                    got = c.live(500, 60)
                    if got:
                        last = time.monotonic()
                        with self._cond:
                            self._jpeg, self._n = got, self._n + 1
                            self._cond.notify_all()
                    elif time.monotonic() - last > camera.LIVE_STUCK_S:
                        return "The camera gave no picture for %d s" % camera.LIVE_STUCK_S
                    time.sleep(max(0, 1 / camera.LIVE_FPS - (time.monotonic() - t)))
                return ""
            except OSError as e:
                self.store.lost()
                return str(e)
            finally:
                c.close()

    def shoot(path):
        cam = store.there()
        import os
        os.makedirs(store.folder, exist_ok=True)
        try:
            c = droid.cam_open(cam["number"], camera.LIVE_W, camera.WIDTH)
            try:
                data = c.photo()
            finally:
                c.close()
        except OSError as e:
            store.lost()
            raise ValueError("The camera took no photo: %s" % e)
        im = Image.open(io.BytesIO(data))
        im.draft("RGB", (camera.WIDTH, camera.WIDTH))
        ImageOps.exif_transpose(im).convert("RGB").save(path, "JPEG", quality=92)
        return cam

    store._find, store._shoot = _find, shoot
    store.live = Live(store)
