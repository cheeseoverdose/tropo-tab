# jobs.py - the radio jobs (radio_tools.py: the firmware, the codeplug, the contour map, the satellites) run in the panel's own
# process. On the Pi each is a program of its own; an app has no Python to start one with. What that gave there is done here:
# a job sees only the tools of the build it was started with, several run at once (a radio on each cable), and one that takes
# longer than it may has its cable taken away, which ends it.

import json
import os
import sys
import threading

from . import serialport

_lock = threading.Lock()
_now = {"tools": None, "runs": 0}


def _forget(tools):
    """The modules of a build's tools out of Python, so that a newer build's come in their place"""
    if not tools:
        return
    root = os.path.realpath(tools) + os.sep
    for name, m in list(sys.modules.items()):
        at = getattr(m, "__file__", None) or next(iter(getattr(m, "__path__", None) or []), None)
        if at and os.path.realpath(at).startswith(root):
            del sys.modules[name]
    sys.path[:] = [p for p in sys.path if not (os.path.realpath(p or ".") + os.sep).startswith(root)]


class _Lines:
    """radio_tools.py's stdout: its JSON lines, given on one at a time"""

    def __init__(self, line):
        self.line, self.rest = line, ""

    def write(self, text):
        *whole, self.rest = (self.rest + text).split("\n")
        for w in whole:
            self.line(w)

    def flush(self):
        pass


def tool(panel):
    """radio_panel.tool's stand-in: (job, *args, timeout) -> the tool's result; panel is the module it is for"""
    import radio_tools

    def run(job, *args, timeout=panel.JOB_TIMEOUT_S):
        tools = panel.fw_store.tools_dir()
        if tools is None:
            raise panel.JobError("There is no firmware on the tablet yet. Connect to the internet, then tap Check for updates in More > DM-32UV firmware")
        with _lock:
            if _now["runs"] and _now["tools"] != tools:
                tools = _now["tools"]           # a newer build came while others of this job run: all with the same
            elif _now["tools"] != tools:
                _forget(_now["tools"])
                _now["tools"] = tools
            _now["runs"] += 1
        got = {}

        def line(text):
            try:
                msg = json.loads(text)
            except ValueError:
                if text.strip():
                    job.log(text.rstrip())
                return
            if not isinstance(msg, dict):
                return
            if "log" in msg:
                job.log(msg["log"])
            if "progress" in msg:
                job.progress = msg["progress"]
            if "state" in msg:
                job.step = msg["state"]
                job.progress = None
            got.update({k: msg[k] for k in ("result", "error", "code") if k in msg})
        args = [str(a) for a in args]
        port = args[args.index("--port") + 1] if "--port" in args else None
        late = []

        def end():
            late.append(True)
            serialport.take_away(port)
        timer = threading.Timer(timeout, end)
        timer.daemon = True
        timer.start()
        try:
            code = radio_tools.main(["--tools", tools] + args, _Lines(line))
        except SystemExit as e:
            code = e.code
        finally:
            timer.cancel()
            serialport.take_away(port)          # (a tool that failed may have left it open: on the Pi its end closed it)
            with _lock:
                _now["runs"] -= 1
                sys.path[:] = dict.fromkeys(sys.path)       # (each run puts the tools' folders in again)
        if late:
            raise panel.JobError("It took longer than %d minutes and was stopped" % (timeout // 60))
        if got.get("error"):
            raise panel.JobError(got["error"], code=got.get("code"))
        if got.get("result") is None:
            raise panel.JobError("The radio's program stopped (%s)" % code)
        return got["result"]
    return run
