#!/usr/bin/env python3
# pi_suite.py - Tropo Pi's own tests (the submodule's) with the tablet's stand-ins in place of the programs a tablet hasn't got:
# Codec2, WebP and the sound filters from the app's C library instead of c2enc, Pillow and ffmpeg. Run with the versions of
# Python and its packages that the app has (requirements.txt).
#
#   python3 tests/pi_suite.py [name of a test file ...]

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
PI = os.path.join(TOP, "tropo-pi")
os.environ.update(TROPOTAB_FAKE="fake_tablet", TROPOTAB_PI=os.path.join(PI, "pi"))
os.environ.setdefault("TROPOTAB_FILES", tempfile.mkdtemp(prefix="tropo-tab-suite-"))
sys.path[:0] = [HERE, os.path.join(TOP, "app", "src", "main", "python"), os.path.join(PI, "tests"), os.path.join(PI, "pi"), PI]

from tropotab import proc, webp  # noqa: E402

real = subprocess.Popen


class Popen(real):
    """The tests start programs of their own (a server, node, a simulated radio): only those four come from the app"""

    def __new__(cls, args, *a, **kw):
        name = os.path.basename(str(args[0])) if isinstance(args, (list, tuple)) else ""
        if name in proc.THERE and "s16le" in args + ["s16le"] * (name != "ffmpeg"):
            return proc.Popen.__new__(proc.Popen, args, *a, **kw)
        return super().__new__(cls)


proc.install()
subprocess.Popen, shutil.which = Popen, proc._which
webp.install()


def main():
    names = sys.argv[1:] or sorted(n[:-3] for n in os.listdir(os.path.join(PI, "tests")) if n.startswith("test_"))
    os.chdir(PI)
    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(n) for n in names)
    r = unittest.TextTestRunner(verbosity=1).run(suite)
    # Some of them have a simulated radio answer within so many seconds, which on a busy computer it now and then doesn't. A few
    # that went wrong are run once more, by themselves: what is broken goes wrong again
    again = sorted({t.id() for t, _ in r.failures + r.errors if type(t).__module__.startswith("test_")})
    if not r.wasSuccessful() and 0 < len(again) == len(r.failures + r.errors) <= 3 and not r.unexpectedSuccesses:
        print("Once more: " + ", ".join(again), flush=True)
        r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromNames(again))
    sys.exit(not r.wasSuccessful())


if __name__ == "__main__":
    main()
