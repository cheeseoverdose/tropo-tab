# native.py - the app's C library (cpp/tropotab.c) by ctypes: Codec2, WebP, and the filters that make a recording ready.
# Sound is 32-bit floats of one channel, 1.0 full scale, in numpy arrays.

import ctypes

import numpy as np

from . import droid

_lib = None
_F = ctypes.POINTER(ctypes.c_float)


def lib():
    global _lib
    if _lib is None:
        x = ctypes.CDLL(droid.native_lib())
        i, d, z, p, b = ctypes.c_int, ctypes.c_double, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_char_p
        for name, back, takes in (
                ("tt_version", i, []), ("tt_free", None, [p]),
                ("tt_c2_encode", i, [i, p, i, p, i]), ("tt_c2_decode", i, [i, b, i, p, i]),
                ("tt_webp_info", i, [b, z] + [ctypes.POINTER(i)] * 3), ("tt_webp_decode", i, [b, z, i, p, z, i]),
                ("tt_webp_encode", z, [b, i, i, i, i, i, ctypes.c_float, i, ctypes.POINTER(p)]),
                ("tt_band", None, [_F, i, d, d, d]), ("tt_compress", None, [_F, i] + [d] * 6),
                ("tt_resample", i, [_F, i, d, _F, i, d])):
            f = getattr(x, name)
            f.restype, f.argtypes = back, takes
        _lib = x
    return _lib


# --- Codec2: whole frames of 40 ms at 8 kHz ----------------------------------------------------------------------------------

C2 = {"1300": (1300, 7), "700C": (700, 4)}      # the mode's name: its number in the library, the bytes of a frame


def c2_encode(mode, pcm):
    """8 kHz 16-bit samples as bytes to bits"""
    number, per = C2[mode]
    n = len(pcm) // 2
    out = ctypes.create_string_buffer(max(1, n // 320 * per))
    got = lib().tt_c2_encode(number, ctypes.create_string_buffer(bytes(pcm), max(1, len(pcm))), n, out, len(out))
    if got < 0:
        raise OSError("Codec2 didn't start")
    return out.raw[:got]


def c2_decode(mode, bits):
    """... and back"""
    number, per = C2[mode]
    room = len(bits) // per * 320
    out = ctypes.create_string_buffer(max(2, room * 2))
    got = lib().tt_c2_decode(number, bytes(bits), len(bits), out, room)
    if got < 0:
        raise OSError("Codec2 didn't start")
    return out.raw[:got * 2]


# --- WebP ----------------------------------------------------------------------------------------------------------------------

def webp_info(data):
    """(width, height, whether it has see-through parts), or None when it isn't one"""
    w, h, a = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    if not lib().tt_webp_info(data, len(data), w, h, a):
        return None
    return w.value, h.value, bool(a.value)


def webp_decode(data):
    """("RGB" or "RGBA", (width, height), the pixels), or None"""
    info = webp_info(data)
    if info is None:
        return None
    w, h, alpha = info
    per = 4 if alpha else 3
    out = ctypes.create_string_buffer(w * h * per)
    if not lib().tt_webp_decode(data, len(data), alpha, out, len(out), w * per):
        return None
    return "RGBA" if alpha else "RGB", (w, h), out.raw


def webp_encode(px, size, alpha=False, quality=80, method=4, lossless=False):
    """A WebP of RGB (or RGBA) pixels"""
    w, h = size
    at = ctypes.c_void_p()
    n = lib().tt_webp_encode(px, w, h, w * (4 if alpha else 3), alpha, lossless, quality, method, ctypes.byref(at))
    if not n:
        raise OSError("The photo didn't fit a WebP")
    try:
        return ctypes.string_at(at, n)
    finally:
        lib().tt_free(at)


# --- Sound ------------------------------------------------------------------------------------------------------------------------

def _f(x):
    return x.ctypes.data_as(_F)


def _own(x):
    return np.array(x, dtype=np.float32, copy=True, order="C")


def band(x, rate, high=0, low=0):
    """Only what is over high Hz and under low Hz (ffmpeg's highpass and lowpass)"""
    x = _own(x)
    lib().tt_band(_f(x), len(x), rate, high, low)
    return x


def compress(x, rate, threshold, ratio, attack_ms, release_ms, makeup):
    """The loud parts held down, then all of it louder (ffmpeg's acompressor)"""
    x = _own(x)
    lib().tt_compress(_f(x), len(x), rate, threshold, ratio, attack_ms, release_ms, makeup)
    return x


def resample(x, rate, to):
    if rate == to or not len(x):
        return _own(x)
    x = _own(x)
    out = np.zeros(int(len(x) * to / rate) + 1, dtype=np.float32)
    return out[:lib().tt_resample(_f(x), len(x), rate, _f(out), len(out), to)]
