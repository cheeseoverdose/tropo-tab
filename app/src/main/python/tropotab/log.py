# log.py - what each program prints: into Android's log, as Chaquopy has it, and into a file of its own in run/, which is
# what the panel's log card shows (journalctl on the Pi). The newest quarter of a megabyte is kept.

import os
import sys
import threading

from . import paths

MOST = 256 << 10


class _Tee:
    """sys.stdout (or stderr) that writes to a file as well"""

    def __init__(self, first, path):
        self.first, self.path = first, path
        self.lock = threading.Lock()
        self.encoding, self.errors = "utf-8", "replace"

    def write(self, text):
        try:
            self.first.write(text)
        except Exception:
            pass                                # Android's log said no: the file has it
        with self.lock:
            try:
                if os.path.exists(self.path) and os.path.getsize(self.path) > MOST:
                    os.replace(self.path, self.path + ".1")
                with open(self.path, "a", encoding="utf-8", errors="replace") as f:
                    f.write(text)
            except OSError:
                pass
        return len(text)

    def flush(self):
        try:
            self.first.flush()
        except Exception:
            pass

    def isatty(self):
        return False

    def writable(self):
        return True


def path(name):
    return os.path.join(paths.RUN, name + ".log")


def start(name):
    sys.stdout = _Tee(sys.stdout, path(name))
    sys.stderr = _Tee(sys.stderr, path(name))


def tail(name, lines=40):
    """The last lines a program printed"""
    text = ""
    for p in (path(name) + ".1", path(name)):
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                text += f.read()
        except OSError:
            pass
    return "\n".join(text.splitlines()[-lines:])
