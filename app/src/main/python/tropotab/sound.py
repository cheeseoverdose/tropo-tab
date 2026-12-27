# sound.py - recordings read and made ready, as the Pi's programs ask ffmpeg to: any file Android can play (and any WAV, here),
# through a chain of ffmpeg's filters by their names, to 16-bit samples of one channel at the rate asked for.

import wave

import numpy as np

from . import droid, native

MOST_S = 600        # a recording is read this far (a memo is a minute at most)


def _wav(path):
    """A WAV's (rate, floats of one channel), or None when it isn't one of the plain kinds"""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
                return None
            kind = rate = ch = bits = None
            while True:
                c = f.read(8)
                if len(c) < 8:
                    return None
                n = int.from_bytes(c[4:], "little")
                if c[:4] == b"fmt ":
                    b = f.read(n)
                    kind, ch = int.from_bytes(b[:2], "little"), int.from_bytes(b[2:4], "little")
                    rate, bits = int.from_bytes(b[4:8], "little"), int.from_bytes(b[14:16], "little")
                    if kind == 0xFFFE and len(b) >= 26:
                        kind = int.from_bytes(b[24:26], "little")
                    f.seek(n & 1, 1)
                elif c[:4] == b"data":
                    if not rate or not ch:
                        return None
                    data = f.read(min(n, rate * ch * (bits // 8) * MOST_S))
                    break
                else:
                    f.seek(n + (n & 1), 1)
    except (OSError, wave.Error):
        return None
    if kind == 1 and bits == 16:
        x = np.frombuffer(data[:len(data) // 2 * 2], "<i2").astype(np.float32) / 32768
    elif kind == 1 and bits == 8:
        x = (np.frombuffer(data, np.uint8).astype(np.float32) - 128) / 128
    elif kind == 1 and bits == 24:
        b = np.frombuffer(data[:len(data) // 3 * 3], np.uint8).reshape(-1, 3).astype(np.int32)
        x = (((b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16) ^ 0x800000) - 0x800000).astype(np.float32) / 8388608
    elif kind == 1 and bits == 32:
        x = np.frombuffer(data[:len(data) // 4 * 4], "<i4").astype(np.float32) / 2147483648
    elif kind == 3 and bits == 32:
        x = np.nan_to_num(np.frombuffer(data[:len(data) // 4 * 4], "<f4")).astype(np.float32)
    else:
        return None
    return rate, x[:len(x) // ch * ch].reshape(-1, ch).mean(axis=1)


def load(path):
    """A recording: (its rate, floats of one channel). OSError when it can't be read"""
    got = _wav(path)
    if got is None:
        rate, pcm = droid.media_sound(path, MOST_S)
        got = rate, np.frombuffer(pcm[:len(pcm) // 2 * 2], "<i2").astype(np.float32) / 32768
    return got


def through(x, rate, chain):
    """ "highpass=f=250,lowpass=f=2800,acompressor=threshold=0.1:ratio=3...": those filters, one after another"""
    for step in filter(None, (chain or "").split(",")):
        name, _, given = step.partition("=")
        v = dict(p.split("=", 1) for p in given.split(":") if "=" in p)
        if name == "highpass":
            x = native.band(x, rate, high=float(v["f"]))
        elif name == "lowpass":
            x = native.band(x, rate, low=float(v["f"]))
        elif name == "acompressor":
            x = native.compress(x, rate, float(v.get("threshold", 0.125)), float(v.get("ratio", 2)),
                                float(v.get("attack", 20)), float(v.get("release", 250)), float(v.get("makeup", 1)))
        else:
            raise OSError("No such filter here: %s" % name)
    return x


def pcm16(x):
    return np.clip(np.round(np.asarray(x) * 32768.0), -32768, 32767).astype("<i2").tobytes()
