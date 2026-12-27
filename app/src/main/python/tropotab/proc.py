# proc.py - the other programs that the Pi's code runs, as functions of the app: there is no systemctl, aplay or ffmpeg on a
# tablet. subprocess.Popen is put in front of here, so all of subprocess works as it does on the Pi, and shutil.which knows
# them. A program this doesn't have isn't there (FileNotFoundError), as on a Pi without it.
#
# What the panel itself answers for (systemctl, journalctl, hostname ...) is added by panel.py with add().

import os
import shutil
import subprocess
import threading

from . import droid           # (native and sound where they are used: they bring numpy, which the bridge's process does without)

_real = subprocess.Popen
_which = shutil.which
PIPE, STDOUT, DEVNULL = subprocess.PIPE, subprocess.STDOUT, subprocess.DEVNULL
RUNS = {}               # a program's name: a function of its arguments -> (code, what it says, what it says of errors)
THERE = {"ffmpeg", "c2enc", "c2dec", "pdftoppm"}        # what shutil.which finds


def add(**runs):
    RUNS.update(runs)


class Done:
    """A program that has run to its end by the time there is an object for it"""

    def __init__(self, args, code, out, err, stdout, stderr, text):
        self.args, self.returncode, self.pid = args, code, 0
        out, err = _bytes(out), _bytes(err)
        if stderr == STDOUT:
            out, err = out + err, b""
        self._out = (out.decode("utf-8", "replace") if text else out) if stdout == PIPE else None
        self._err = (err.decode("utf-8", "replace") if text else err) if stderr == PIPE else None
        for where, what in ((stdout, out), (stderr, err)):
            if hasattr(where, "write"):
                where.write(what)
        self.stdin = self.stdout = self.stderr = None

    def communicate(self, input=None, timeout=None):
        return self._out, self._err

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        pass

    terminate = kill

    def send_signal(self, sig):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def _bytes(x):
    return x.encode("utf-8", "replace") if isinstance(x, str) else bytes(x or b"")


class _Text:
    """What a program has said of errors, read once"""

    def __init__(self, get):
        self.get = get

    def read(self, n=-1):
        return _bytes(self.get())

    def close(self):
        pass


class Aplay(Done):
    """aplay: a WAV on its way out of the headset jack, or a USB sound card"""

    def __init__(self, args):
        self.args, self.pid, self.returncode = args, 0, None
        self.stdin = self.stdout = None
        self._play = droid.sound_play(args[-1])
        self._told = False
        self.stderr = _Text(lambda: self._play.error() or "")

    def poll(self):
        if self.returncode is None and self._play.ended(1):
            self.returncode = -15 if self._told else 1 if self._play.error() else 0
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None and self._play.ended(3600000 if timeout is None else max(1, int(timeout * 1000))):
            self.poll()
        if self.returncode is None:
            raise subprocess.TimeoutExpired(self.args, timeout)
        return self.returncode

    def terminate(self):
        self._told = True
        self._play.stop()

    kill = terminate

    def communicate(self, input=None, timeout=None):
        self.wait(timeout)
        return None, self.stderr.read()


class Arecord(Done):
    """arecord: 16-bit samples as they come in"""

    def __init__(self, args):
        self.args, self.pid, self.returncode = args, 0, None
        self.stdin, self._said = None, ""
        rate = int(args[args.index("-r") + 1])
        try:
            self._in = droid.sound_listen(rate)
        except OSError as e:
            self._in, self._said = None, str(e)
        self.stdout = self
        self.stderr = _Text(lambda: self._said)

    def read(self, n):
        if self._in is None:
            return b""
        try:
            return self._in.read(n)
        except OSError as e:
            self._said = str(e)
            return b""

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        if self._in is not None:
            self._in.stop()
            self._in = None
        self.returncode = -9

    terminate = kill


class Popen(_real):
    """subprocess.Popen, with the app's own programs before the system's"""

    def __new__(cls, args, bufsize=-1, executable=None, stdin=None, stdout=None, stderr=None, *a, **kw):
        args = [args] if isinstance(args, (str, bytes, os.PathLike)) else list(args)
        name = os.path.basename(str(args[0]))
        text = bool(kw.get("text") or kw.get("universal_newlines") or kw.get("encoding"))
        if name == "aplay" and "-l" not in args:
            return Aplay(args)
        if name == "arecord":
            return Arecord(args)
        run = RUNS.get(name)
        if run is None:
            raise FileNotFoundError(2, "No such program on the tablet", name)
        try:
            code, out, err = run(*[str(x) for x in args[1:]])
        except OSError as e:
            code, out, err = 1, "", str(e)
        return Done(args, code, out, err, stdout, stderr, text)


def which(name, mode=os.F_OK | os.X_OK, path=None):
    return "/tablet/" + name if name in THERE else None


# --- The programs that every process here may run -------------------------------------------------------------------------------

def _after(args, flag, otherwise=None):
    return args[args.index(flag) + 1] if flag in args else otherwise


def ffmpeg(*args):
    """The one thing the Pi's code asks of it but pictures: a recording to 16-bit samples of one channel, on stdout"""
    if _after(args, "-f") != "s16le" or args[-1] != "-":
        return 1, "", "only sound here"
    from . import native, sound
    rate, x = sound.load(_after(args, "-i"))
    x = sound.through(x, rate, _after(args, "-af"))
    return 0, sound.pcm16(native.resample(x, rate, int(_after(args, "-ar", rate)))), ""


def c2enc(mode, src, dst):
    from . import native
    with open(src, "rb") as f:
        bits = native.c2_encode(mode, f.read())
    with open(dst, "wb") as f:
        f.write(bits)
    return 0, "", ""


def c2dec(mode, src, dst):
    from . import native
    with open(src, "rb") as f:
        pcm = native.c2_decode(mode, f.read())
    with open(dst, "wb") as f:
        f.write(pcm)
    return 0, "", ""


_pdf = threading.Lock()         # one page at a time: each is some 10 MB of memory while it is drawn


def pdftoppm(*args):
    """A PDF's pages as PNGs beside each other: p-1.png, p-2.png ..."""
    pdf, stem = args[-2], args[-1]
    dpi, last = int(_after(args, "-r", 150)), int(_after(args, "-l", 1000))
    with _pdf:
        for i in range(min(last, droid.pdf_pages(pdf))):
            droid.pdf_page(pdf, i, dpi, 4000, "%s-%d.png" % (stem, i + 1))
    return 0, "", ""


def nothing(*args):
    """Programs that set up what Android sets up itself"""
    return 0, "", ""


def missing(*args):
    return 1, "", "not on a tablet"


def install():
    """From here on: before any of the Pi's programs is imported (some of them take subprocess.Popen as a default)"""
    add(ffmpeg=ffmpeg, c2enc=c2enc, c2dec=c2dec, pdftoppm=pdftoppm, amixer=nothing, rfkill=nothing, bluetoothctl=nothing,
        nmcli=missing, iw=missing, date=missing)
    subprocess.Popen = Popen
    shutil.which = which
