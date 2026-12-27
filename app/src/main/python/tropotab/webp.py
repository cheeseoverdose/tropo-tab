# webp.py - WebP for Pillow: Android's Pillow is built without it, and the Pi's programs send their photos as WebP (over DMR
# data, the 70 cm link and mail) and take the other stations' the same way. What it writes is byte for byte what Pillow
# writes on the Pi at the same quality: the same library, called the same way.

import io

from PIL import Image, ImageFile

from . import native


def _accept(prefix):
    return prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP"


class WebPFile(ImageFile.ImageFile):
    format, format_description = "WEBP", "WebP image"

    def _open(self):
        self._data = self.fp.read()
        info = native.webp_info(self._data)
        if info is None:
            raise SyntaxError("not a WebP this reads")
        self._size = info[:2]
        self._mode = "RGBA" if info[2] else "RGB"
        self.tile = []

    def load(self):
        if self._data is not None:
            got = native.webp_decode(self._data)
            if got is None:
                raise OSError("a damaged WebP")
            self._data = None
            self.im = Image.frombytes(*got).im
        return Image.Image.load(self)

    def load_seek(self, pos):
        pass

    def tell(self):
        return 0


def _save(im, fp, name):
    given = im.encoderinfo
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if im.mode in ("LA", "PA") or "transparency" in im.info else "RGB")
    fp.write(native.webp_encode(im.tobytes(), im.size, im.mode == "RGBA", given.get("quality", 80), given.get("method", 4),
                                bool(given.get("lossless"))))


def install():
    """Pillow told of it, in place of its own that can't"""
    Image.init()
    Image.register_open(WebPFile.format, WebPFile, _accept)
    Image.register_save(WebPFile.format, _save)
    Image.register_extension(WebPFile.format, ".webp")
    Image.register_mime(WebPFile.format, "image/webp")


def works():
    b = io.BytesIO()
    Image.new("RGB", (16, 16), (200, 90, 30)).save(b, "WEBP", quality=60)
    return Image.open(io.BytesIO(b.getvalue())).convert("RGB").getpixel((8, 8))
