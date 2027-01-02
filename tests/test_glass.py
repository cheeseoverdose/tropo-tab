#!/usr/bin/env python3
# test_glass.py - Tropo OS starts the touch screen's chip again each time the screen goes off, and after each fault of its driver (os/files/product/etc/tropo/touch.sh): that
# script, by this computer's shell or by $SHELL_TO_TRY, with a pretend kernel that takes the chip from its driver and gives it back. One that is slow to come, one that doesn't, one
# that had been left without its driver; faults that go on and on; and the charger, which has the same number on another bus, is left alone.

import os
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "os", "files", "product", "etc", "tropo", "touch.sh")
STOPPED = "[  12.345678] t380_fts8 3-0049: touch IRQ stopped after controller/transfer error: -5\n"
STUB = r'''#!{python}
import fcntl, os, sys
P, K = {props!r}, {kmsg!r}
me = os.path.basename(sys.argv[0])
if me == "dmesg":
    assert sys.argv[1:] == ["-w"]
    os.execvp("tail", ["tail", "-q", "-n", "+1", "-f", "-s", "0.02", K])
with open(P + ".lock", "w") as l:
    fcntl.flock(l, fcntl.LOCK_EX)
    have = dict(x.split("=", 1) for x in open(P).read().splitlines()) if os.path.exists(P) else {{}}
    if me == "getprop": print(have.get(sys.argv[1], ""))
    else:
        assert len(sys.argv[2]) < 92, sys.argv[2]           # (what a property of Android's holds)
        have[sys.argv[1]] = sys.argv[2]; open(P, "w").write("\n".join("=".join(x) for x in have.items()))
'''


class Glass(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="glass-")
        self.addCleanup(t.cleanup)
        self.at = lambda *a: os.path.join(t.name, *a)
        self.driver, self.devices = self.at("sys/bus/i2c/drivers/t380_fts8"), self.at("sys/bus/i2c/devices")
        for d in (self.driver, self.devices, self.at("dev"), self.at("bin"), self.at("sys/power")):
            os.makedirs(d)
        for n, name in (("3-0049", "t380-fts8"), ("8-0049", "sm5703-charger"), ("3-0025", "muic")):
            os.mkdir(os.path.join(self.devices, n))
            with open(os.path.join(self.devices, n, "name"), "w") as f:
                f.write(name + "\n")
        for n in ("getprop", "setprop", "dmesg"):
            with open(self.at("bin", n), "w") as f:
                f.write(STUB.format(python=sys.executable, props=self.at("props"), kmsg=self.at("dev/kmsg")))
            os.chmod(self.at("bin", n), stat.S_IRWXU)
        for n in ("bind", "unbind"):
            open(os.path.join(self.driver, n), "w").close()
        open(self.at("dev/kmsg"), "w").close()
        self.link = os.path.join(self.driver, "3-0049")
        os.symlink("../../devices/3-0049", self.link)
        self.env = dict(os.environ, PATH=self.at("bin") + os.pathsep + os.environ["PATH"], ROOT=self.at("")[:-1])
        self.did, self.refuses, self.faults, self.on = [], 0, 0, True
        self.k = threading.Thread(target=self.kernel, daemon=True)
        self.k.start()
        self.addCleanup(self.k.join, 5)
        self.addCleanup(setattr, self, "on", False)

    def log(self, line):
        with open(self.at("dev/kmsg"), "a") as f:
            f.write(line)

    def kernel(self):
        while self.on:
            for n in ("unbind", "bind"):
                p = os.path.join(self.driver, n)
                with open(p) as f:
                    said = f.read().strip()
                if not said:
                    continue
                open(p, "w").close()
                self.did.append((n, said))
                if n == "unbind" and said == "3-0049" and os.path.lexists(self.link):
                    os.remove(self.link)
                elif n == "bind" and said == "3-0049" and not os.path.lexists(self.link):
                    if self.refuses:
                        self.refuses -= 1
                        continue
                    os.symlink("../../devices/3-0049", self.link)
                    if self.faults:                         # (not long, and it stops once more)
                        self.faults -= 1
                        threading.Timer(0.3, self.log, (STOPPED,)).start()
            time.sleep(0.002)

    def says(self, name=""):
        try:
            with open(self.at("props")) as f:
                return dict(x.split("=", 1) for x in f.read().splitlines()).get("debug.tropo.touch" + name, "")
        except FileNotFoundError:
            return ""

    def once(self):
        p = subprocess.run(["sh", SCRIPT], env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return self.says()

    def until(self, what, s=20):
        end = time.monotonic() + s
        while not what():
            self.assertLess(time.monotonic(), end, "%s; %s; %s" % (self.did, self.says(), self.says(".faults")))
            time.sleep(0.02)

    def times(self):
        return [x for x, _ in self.did].count("unbind")

    def watch(self):
        p = subprocess.Popen(["sh", SCRIPT, "watch"], env=self.env, start_new_session=True)

        def end():
            try:
                os.killpg(p.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            p.wait(5)
        self.addCleanup(end)
        return p

    def test_taken_from_its_driver_and_given_back(self):
        said = self.once()
        self.assertTrue(os.path.lexists(self.link))
        self.assertEqual(self.did[:2], [("unbind", "3-0049"), ("bind", "3-0049")])
        self.assertEqual({x for _, x in self.did}, {"3-0049"})
        self.assertRegex(said, r"^\d\d:\d\d:\d\d started again \(screen off\), try \d; 1 times$")
        self.assertRegex(self.once(), "; 2 times$")
        with open(self.at("sys/power/wake_lock")) as a, open(self.at("sys/power/wake_unlock")) as b:
            self.assertEqual((a.read().split()[0], b.read().strip()), ("tropo_touch", "tropo_touch"))

    def test_slow_to_come_back(self):
        self.refuses = 3
        self.assertRegex(self.once(), r"try [45]; 1 times$")
        self.assertTrue(os.path.lexists(self.link))

    def test_it_doesnt_come_back_and_the_next_time_it_does(self):
        self.refuses = 99
        self.assertRegex(self.once(), r"doesn't start again \(screen off\)$")
        self.refuses, self.did[:] = 0, []
        self.assertRegex(self.once(), "; 2 times$")
        self.assertEqual(self.did[0][0], "bind")            # (there was nothing to take away)

    def test_another_tablet_or_driver(self):
        self.on = False
        self.k.join()
        os.rename(self.driver, self.driver + "-not")
        self.assertEqual(self.once(), "no such driver")
        self.assertEqual(self.watch().wait(5), 0)           # (nothing to watch: it ends)
        self.assertEqual(self.did, [])

    def test_one_at_a_time(self):
        self.refuses = 3
        a = subprocess.Popen(["sh", SCRIPT], env=self.env)
        time.sleep(0.4)
        t = time.monotonic()
        subprocess.run(["sh", SCRIPT], env=self.env, check=True, timeout=30)
        self.assertLess(time.monotonic() - t, 0.4)
        self.assertEqual(a.wait(30), 0)
        self.assertEqual(self.times(), 1)

    def test_after_each_fault(self):
        self.watch()
        time.sleep(0.5)
        self.assertEqual(self.did, [])
        self.log("[   9.1] wlan: touch IRQ stopped\n[   9.2] t380_fts8 3-0049: FTS8 ID 36 70, 799x1279 inclusive raw bounds, 10 slots\n")
        self.log(STOPPED + STOPPED)                         # (the driver's own new start failed too: that is one)
        self.until(lambda: "(fault 1)" in self.says())
        self.assertTrue(os.path.lexists(self.link))
        time.sleep(1.5)
        self.assertEqual(self.times(), 1)
        self.log(STOPPED)
        self.until(lambda: "(fault 2)" in self.says())
        self.assertEqual(self.times(), 2)
        self.assertRegex(self.says(".faults"), r"^2, the last at \d\d:\d\d:\d\d \(-5\)$")
        self.assertRegex(self.once(), r"\(screen off\), try \d; 3 times$")

    def test_faults_without_end(self):
        """Each time a little later: after 1 s, 2, 4, 5, 5 ..."""
        self.faults = 99
        t = time.monotonic()
        self.log(STOPPED)
        self.watch()
        self.until(lambda: self.times() == 5, 40)
        self.assertGreater(time.monotonic() - t, 1 + 2 + 4 + 5 + 5)
        self.assertLess(time.monotonic() - t, 1 + 2 + 4 + 5 + 5 + 12)

    def test_a_fault_while_the_screen_goes_off(self):
        """Somebody else is at it: that is enough, and the next fault is seen all the same"""
        self.watch()
        self.refuses = 4
        a = subprocess.Popen(["sh", SCRIPT], env=self.env)
        self.log(STOPPED)
        a.wait(30)
        time.sleep(0.5)
        self.assertEqual(self.times(), 1)
        self.log(STOPPED)
        self.until(lambda: "(fault 2)" in self.says())


if __name__ == "__main__":
    unittest.main()
