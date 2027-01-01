#!/usr/bin/env python3
# sounds.py - how the tablet's sounds (app/src/main/res/raw/s_*.wav) were made: out of takes made with ElevenLabs' sound effects model (eleven_text_to_sound_v3), each
# from the words below, cut to what is wanted, tuned so that all of them are in C, laid together, evened in how loud they are to the ear, and written as the
# app reads them. Three are plain tones made here, and so are the star fix's beeps, the air that something opens with and the solar storm's buzzer.
#
#   python3 tools/sounds.py FOLDER [name ...]
#
# FOLDER has the takes, each as <name>_<number>.mp3. They aren't in this repository: ElevenLabs lets what it makes be used and passed on as part of something, and
# not by itself. Whoever has the account they were made with (the flow "Tropo UI sounds") finds each there by its number. Needs numpy, scipy and ffmpeg.
# What a tablet's small speaker can't play, below 500 Hz or so, is in none of them for its own sake.

import os
import subprocess
import sys
import wave
from fractions import Fraction

import numpy as np
from scipy.signal import bilinear, butter, fftconvolve, lfilter, resample_poly, sosfilt

SR = 48000
RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "src", "main", "res", "raw")
# The takes that were used: their number at ElevenLabs, and the words they were made from
TAKES = {
    "connect_4": ("uzBpHMyTAXi9JIu0jBte", "Two quick soft synthesizer notes rising, warm and round, device connected"),
    "delete_1": ("WXE10P88IsiERKVqfdsM", "Sheet of paper crumpled once quickly, short, dry, close-mic"),
    "disconnect_2": ("Gf1R8swKOdm9pz7VQdLK", "Two quick soft synthesizer notes falling, warm and round, device disconnected"),
    "drops_2": ("Ol5QRUDiT0kljq4snOjV", "Single water drops falling into a still pool, clear bright plop, one per second, close-up recording, no background noise"),
    "fix_1": ("FlBIK2kn06vSu0yxITuN", "Single submarine sonar ping, clean and soft, short underwater echo"),
    "fix_4": ("WSk4xN8Z882EJ7NGoJIp", "Single submarine sonar ping, clean and soft, short underwater echo"),
    "message_2": ("X3WE4cR21Gt9bT5Hz9E6", "Two clear glass bell notes, gentle message chime, soft attack, short decay"),
    "nofix_2": ("8GpsZlgnWHNbjBSYdc5p", "Single low muffled sonar ping, dull, fading underwater"),
    "picture_1": ("MLgac8M4SpG4G2OxaYOt", "Old slide projector advancing one slide, single mechanical clunk, close-mic"),
    "ptt_1": ("5EpOSKw5LcC53a54rmio", "Push-to-talk button on a handheld two-way radio pressed firmly, chunky click, one per second, close-up recording, no background noise"),
    "ready_2": ("xSVlYqPgHpQYaZS3D9S3", "Three kalimba notes rising in a major chord, warm and bright, gentle decay"),
    "sent_3": ("i5aEZ4MOCmww0M344R5s", "Quick light swoosh moving away, soft and airy, ending in a faint high ping"),
    "shutter_2": ("ul77kHUt6SUQY9INl29N", "Single mechanical camera shutter click, crisp, close-mic"),
    "switches_1": ("bTNc5YACE1upTJgYkpjW", "Old wall light switch flipped on and off repeatedly, crisp snappy plastic clicks, one per second, close-up recording, no background noise"),
    "switches_3": ("6qBGgPZJjcNemECmSGFR", "Old wall light switch flipped on and off repeatedly, crisp snappy plastic clicks, one per second, close-up recording, no background noise"),
    "tab_2": ("sAONwDJSEQxnBzDayVwZ", "Single light fingernail tick on thin wood, crisp, quiet, dry, close-mic"),
    "tap_1": ("zNjY2BUBqtRQqAjViAMH", "Single soft UI tap, small wooden key pressed once, dry, close-mic, very short"),
    "tick_2": ("MF2DmOLy3CnmXojGSz24", "Single tiny detent click of a rotary dial, precise, dry, close-mic"),
    "warn_2": ("ArSscTOwfBurCbqKChP7", "Brass ship's bell struck twice quickly, clear ring, medium distance, short decay"),
    "wood_1": ("S7ueNQAKP52HzBMjsYtf", "Small wooden temple block struck with a mallet, clear hollow tock, one per second, close-up recording, no background noise"),
}


def take(k, n):
    p = os.path.join(sys.argv[1], "%s_%d.mp3" % (k, n))
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).astype(np.float64)


rng = np.random.default_rng(7)
def ms(t): return int(round(t * SR / 1000))
def cut(x, a, b, fin=1.0, fout=12.0):                                   # from a to b ms, faded in and out
    s = x[max(ms(a), 0):ms(b)].copy(); n, m = max(ms(fin), 2), max(ms(fout), 2); s[:n] *= np.sin(np.linspace(0, np.pi / 2, n)) ** 2; s[-m:] *= np.cos(np.linspace(0, np.pi / 2, m)) ** 2; return s
def pitch(x, r):                                                        # r times as high, and as short
    f = Fraction(1 / r).limit_denominator(400); return resample_poly(x, f.numerator, f.denominator)
def hp(x, f, o=2): return sosfilt(butter(o, f, "high", fs=SR, output="sos"), x)
def lp(x, f, o=2): return sosfilt(butter(o, f, "low", fs=SR, output="sos"), x)
def bp(x, a, b, o=2): return sosfilt(butter(o, (a, b), "band", fs=SR, output="sos"), x)
def tail(x, t, tau):                                                    # let it die away from t ms on, with tau ms
    k = np.arange(len(x)); return x * np.where(k < ms(t), 1, np.exp(-(k - ms(t)) / (tau * SR / 1000)))
def pk(x): return x / np.abs(x).max()
def mix(*parts):                                                        # (at ms, gain, sound) …
    n = max(ms(a) + len(s) for a, g, s in parts); y = np.zeros(n)
    for a, g, s in parts: y[ms(a):ms(a) + len(s)] += g * s
    return y
db = lambda v: 10 ** (v / 20)
# --- How loud a sound is to the ear: A-weighted, over an eighth of a second at a time (a meter's "fast")
def aweigh(x):
    f1, f2, f3, f4 = 20.598997, 107.65265, 737.86223, 12194.217; num = [(2 * np.pi * f4) ** 2 * 10 ** (1.9997 / 20), 0, 0, 0, 0]
    den = np.polymul([1, 4 * np.pi * f4, (2 * np.pi * f4) ** 2], [1, 4 * np.pi * f1, (2 * np.pi * f1) ** 2]); den = np.polymul(np.polymul(den, [1, 2 * np.pi * f3]), [1, 2 * np.pi * f2]); b, a = bilinear(num, den, SR); return lfilter(b, a, x)
def loud(x): y = aweigh(np.concatenate([x, np.zeros(SR // 5)])) ** 2; k = np.exp(-1 / (.125 * SR)); return 10 * np.log10(lfilter([1 - k], [1, -k], y).max() + 1e-12)
def even(x, want, top=.89):                                             # to that loudness; never over the top: what is over it is rounded off
    x = x * db(want - loud(x))
    for _ in range(3):
        if np.abs(x).max() <= top: break
        t = top * .7; a = np.abs(x); x = np.where(a > t, np.sign(x) * (t + (top - t) * np.tanh((a - t) / (top - t))), x); x = x * min(1, top / np.abs(x).max())
    return x
def tone(f, t, har=(1,), a=5, r=30, tau=None):                          # a plain tone with its overtones
    k = np.arange(ms(t)) / SR; y = sum(h * np.sin(2 * np.pi * f * (i + 1) * k) for i, h in enumerate(har)); e = np.minimum(1, k * 1000 / a) * np.minimum(1, (t / 1000 - k) * 1000 / r).clip(0); return y * e * (np.exp(-k * 1000 / tau) if tau else 1)
# --- The instruments: one clean note of each
C5, D5, E5, G5, A5, C6, D6, E6, G6, A6, C7, E7 = 523.25, 587.33, 659.26, 783.99, 880, 1046.5, 1174.66, 1318.5, 1568, 1760, 2093, 2637
KAL = hp(cut(take("ready", 2), 30, 1450, .5, 200), 120); KAL_F = 504.0
GLASS = lp(hp(cut(take("message", 2), 14, 1080, .3, 250), 300), 5200, 1); GLASS_F = 1576.0
WOOD = cut(take("wood", 1), 2036.5, 2030 + 120, .3, 40); WOOD_F = 992.0
def kal(f, t=900, tau=220): x = pitch(KAL, f / KAL_F); return tail(x[:ms(t)], t * .25, tau) * np.minimum(1, np.linspace(len(x[:ms(t)]) / ms(60), 0, len(x[:ms(t)])))
def glass(f, t=900, tau=230): x = pitch(GLASS, f / GLASS_F); x = x[:ms(t)]; return tail(x, t * .3, tau) * np.minimum(1, np.linspace(len(x) / ms(80), 0, len(x)))
def wood(f): return pitch(WOOD, f / WOOD_F)
def air(t, f0, f1, top, w=.55):                                         # air moving: noise in a band that goes from f0 to f1; loudest at `top` of its time
    n = ms(t); z = rng.standard_normal(n + 4000); out = np.zeros(n); k = np.linspace(0, 1, n); c = f0 * (f1 / f0) ** (k ** 1.1); step = 240
    for i in range(0, n, step // 2):                                    # (short pieces, each through its own band, laid over each other)
        a = max(i - step // 2, 0); b = min(i + step // 2, n); s = z[a + 0:b + 2000]; f = c[min(i, n - 1)]; y = bp(s, f * (1 - w * .55), min(f * (1 + w), 15000), 1)[:b - a]; ww = np.hanning(2 * (b - a) + 1)[: 2 * (b - a)][::2]; out[a:b] += y * ww
    e = np.where(k < top, np.sin(np.pi / 2 * k / top) ** 2, np.cos(np.pi / 2 * (k - top) / (1 - top)) ** 2); return out * e / np.abs(out).max()
def hall(x, t60, wet, lo, top, more, z0):                                # a big bare hall round it, that rings for t60 s, with the first echoes off its walls; `more` s of that after the end
    n = int(t60 * SR); z = bp(z0.standard_normal(n) * 10 ** (-3 * np.arange(n) / n), lo, top, 1); z[:int(.022 * SR)] = 0; z *= np.minimum(1, np.arange(n) / (.05 * SR))
    for t, g in ((31, .9), (47, .7), (74, .6), (118, .5), (163, .35)): z[int(t / 1000 * SR)] += g * np.abs(z).max() * 2.2
    x = np.concatenate([x, np.zeros(int(more * SR))]); y = fftconvolve(x, z)[:len(x)]; return (1 - wet) * x + wet * y * np.sqrt(np.mean(x ** 2) / np.mean(y ** 2))
STEEL = ((165, 9, .5), (250, 8, .4), (390, 7, .28), (640, 6, .26), (1130, 6, .36), (1560, 5, .35), (1875, 11, 1.7), (2080, 7, 1), (2290, 6, .85), (2450, 5, .7), (2880, 4, .45), (3250, 3, .25))    # the notes of its plate: Hz, for how many ms each rings, how much of it
def horn(on, z0, up=.05, down=.13):                                     # an old buzzer on the mains, for `on` s: its coil pulls a steel plate twice in each turn of it, the two pulls not quite alike
    f4 = SR * 4; n = int((on + .05) * f4); per = f4 / 125; hit = np.zeros(n); w = int(.00028 * f4); j = 0; t = 0.
    while t < n - 200: i = int(t + (.035 * per if j % 2 else 0)); hit[i:i + w] += (.62 if j % 2 else 1) * (1 + .03 * z0.standard_normal()) * np.sin(np.pi * np.arange(w) / w); t += per; j += 1
    y = np.zeros(n)
    for f, t, g in STEEL: r = np.exp(-1 / (t / 1000 * f4)); th = 2 * np.pi * f / f4; y += g * lfilter([0, r * np.sin(th)], [1, -2 * r * np.cos(th), r * r], hit)
    y = np.tanh(1.6 * pk(y)); y = sosfilt(butter(1, 110, "high", fs=f4, output="sos"), sosfilt(butter(2, 3900, fs=f4, output="sos"), y)); y = resample_poly(y, 1, 4); k = np.arange(len(y)) / SR; return pk(y) * np.minimum(1, k / up) * np.clip((on - k) / down, 0, 1) ** 1.3
R = {}
def snd(want, **kw):
    def d(f): R[f.__name__.rstrip("_")] = (f, want); return f
    return d
# --- Under the finger
@snd(-25)
def tap(): x = take("tap", 1); return tail(hp(cut(x, 118, 205, .5, 30), 200), 22, 14)
@snd(-21.5)
def press(): x = take("ptt", 1); return mix((0, 1, pk(tail(hp(cut(x, 1632, 1690, .5, 15), 170), 25, 12))), (4, .55, pk(wood(G5))))
@snd(-24)
def nav(): return tail(WOOD, 60, 25)
@snd(-24)
def back(): return mix((0, .8, wood(A5)), (62, 1, wood(D5 * 1.12)))
@snd(-26)
def tab(): x = take("tab", 2); return tail(hp(cut(x, 276, 360, .5, 25), 250), 20, 12)
@snd(-23.5)
def on(): x = take("switches", 1); return tail(hp(cut(x, 694, 746, .5, 15), 250), 25, 10)
@snd(-23.5)
def off(): x = take("switches", 3); return tail(hp(cut(x, 3597, 3660, .5, 18), 200), 30, 12)
@snd(-31)
def tick(): x = take("tick", 2); return tail(hp(cut(x, 246, 282, .3, 10), 400), 8, 6)
@snd(-26)
def open_(): return mix((0, 1, pk(air(170, 750, 4200, .62))), (128, .3, pk(wood(C6))))
@snd(-26)
def close(): return mix((0, 1, pk(air(160, 3600, 650, .35))), (118, .36, pk(wood(E5))))
@snd(-23)
def deny(): k = pk(lp(wood(G5 * .75), 2600)); return mix((0, 1, k), (105, .9, k))
@snd(-23)
def delete(): x = take("delete", 1); return mix((0, 1, pk(tail(hp(cut(x, 60, 430, 2, 90), 350), 190, 70))), (300, .3, pk(wood(D5))))
@snd(-22)
def pin(): x = take("drops", 2); return tail(hp(cut(x, 318, 420, .5, 30), 250), 60, 25)
@snd(-25)
def locate(): x = pitch(take("fix", 1), 1.02 * G6 / 1026); return tail(hp(cut(x, 4, 320, 2, 120), 300), 60, 60)
# --- What comes of it
@snd(-19)
def done(): return mix((0, .85, kal(G5, 500)), (95, 1, kal(C6, 700)))
@snd(-19)
def error(): return mix((0, 1, lp(kal(G5, 330, 110), 3000)), (135, 1, lp(kal(D5, 620, 170), 3000)))
@snd(-21)
def info(): return kal(C6, 620, 170)
@snd(-17.5)
def ready(): return mix((0, .75, kal(G5, 600)), (85, .8, kal(C6, 650)), (170, .9, kal(E6, 700)), (255, 1, kal(G6, 1000, 280)))
# --- What comes in, and goes out
@snd(-16)
def message(): return mix((0, .8, glass(C6, 700)), (130, 1, glass(G6, 950)))
@snd(-16)
def chat(): return mix((0, .9, glass(G6, 420, 130)), (120, 1, glass(E6, 420, 150)), (240, 1, glass(G6, 850)))
@snd(-16)
def mail(): return mix((0, .75, glass(C6, 600)), (105, .85, glass(E6, 650)), (210, 1, glass(G6, 950)))
@snd(-16)
def memo(): return mix((0, .9, glass(E6, 420, 130)), (150, .9, glass(E6, 420, 130)), (330, 1, glass(C7, 700, 200)))
@snd(-22)
def sent(): x = take("sent", 3); return mix((0, 1, pk(hp(cut(x, 205, 600, 20, 160), 500))), (225, .32, pk(glass(E7, 520, 150))))
@snd(-24)
def ack(): return glass(E7, 300, 70)
@snd(-19)
def picture(): x = take("picture", 1); return mix((0, 1, pk(tail(hp(cut(x, 396, 800, 1, 150), 200), 200, 80))), (190, .5, pk(kal(G6, 700))))
@snd(-19)
def connect(): return tail(hp(cut(take("connect", 4), 14, 640, 1, 200), 250), 330, 110)
@snd(-20)
def disconnect(): return tail(hp(cut(take("disconnect", 2), 26, 620, 1, 200), 250), 300, 110)
@snd(-18)
def fix(): return tail(hp(cut(pitch(take("fix", 4), C6 / 1034), 15, 1150, 2, 350), 300), 450, 200)
@snd(-20)
def nofix(): return tail(hp(cut(pitch(take("nofix", 2), G5 / 732 * .75), 10, 1100, 2, 350), 200), 350, 170)
@snd(-19)
def shutter(): return tail(hp(cut(take("shutter", 2), 13, 215, .5, 40), 200), 120, 35)
@snd(-22)
def rec(): return tone(C6, 130, (1, .12, .05), 4, 40)
@snd(-22)
def recstop(): return mix((0, 1, tone(C6, 90, (1, .12, .05), 4, 30)), (125, 1, tone(G5, 150, (1, .2, .08), 4, 50)))
@snd(-19)
def start():
    k = np.arange(ms(2300)) / SR; e = np.where(k < .85, np.sin(np.pi / 2 * k / .85) ** 2, np.exp(-(k - .85) / .42)); y = np.zeros(len(k))
    for f, g in ((C5 / 2, .5), (G5 / 2, .7), (C5, .9), (E5, .7), (G5, .6)):
        for d in (-.9, 0, 1.1):
            for h in range(1, 7): y += g / h ** 1.25 * np.sin(2 * np.pi * (f + d * h) * k + rng.uniform(0, 6.28)) * np.minimum(1, (k / .85) ** (.35 * h))
    pad = hp(y, 180) * e * np.minimum(1, (2.3 - k) / .3); return mix((0, .5, pk(pad)), (760, 1, pk(fix())))
# --- Warnings
@snd(-11)
def warn(): return tail(hp(cut(take("warn", 2), 62, 1700, .5, 400), 300), 600, 350)
@snd(-12.5)
def storm():                                                            # the buzzer of a freight lift in a big concrete dock: four times, one every 1.2 s. Made here from nothing
    z = np.random.default_rng(1998); x = hall(mix(*((1200 * i, 1, horn(.66, z)) for i in range(4)), (0, 0, np.zeros(ms(4800)))), 2.2, .45, 300, 3000, 1.6, z); return x * np.minimum(1, np.arange(len(x))[::-1] / ms(250)) ** 2
@snd(-20)
def eased(): return mix((0, .9, kal(E6, 420, 130)), (120, .9, kal(C6, 480, 150)), (240, 1, kal(G5, 800, 220)))
# --- The star fix, whose beeps say what to do with the tablet lying on its face
B = (1, .45, .3, .12)
def beeps(*l): return mix(*((a, 1, tone(f, t, B if f > 600 else (1, .8, .9, .5, .6, .3, .3), 6, 25)) for f, a, t in l))
@snd(-13)
def star1(): return beeps((C6, 0, 350))
@snd(-13)
def star2(): return beeps((C6, 0, 250), (C6, 400, 250))
@snd(-13)
def star3(): return beeps((C6, 0, 200), (C6, 320, 200), (C6, 640, 200))
@snd(-13)
def starlow(): return beeps((C5 * .75, 0, 700))
@snd(-15)
def startaken(): return beeps((G6, 0, 80))
@snd(-13)
def stardone(): return beeps((G5, 0, 180), (C6, 200, 180), (G6, 400, 480))
if __name__ == "__main__":
    for n, (f, want) in R.items():
        if sys.argv[2:] and n not in sys.argv[2:]:
            continue
        x = even(f(), want)
        m = max(ms(3), 2)
        x[-m:] *= np.linspace(1, 0, m)
        x[0] = 0
        r = SR if len(x) < ms(360) else SR // 2             # (the longer ones with half as many samples: there is nothing above 11 kHz in them to miss)
        y = x if r == SR else resample_poly(x, 1, 2)
        y = y * min(1, .9 / np.abs(y).max())
        with wave.open(os.path.join(RAW, "s_%s.wav" % n), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(r)
            w.writeframes((y * 32767).round().astype("<i2").tobytes())
        print("%-10s %4.0f ms  loud %.1f" % (n, len(x) / 48, loud(x)))
