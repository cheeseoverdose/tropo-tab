#!/usr/bin/env python3
# page_diff.py - the tablet's own words and order on the Pi's page. The Pi's panel.html is taken as it is (the tropo-pi submodule), the
# short list of page.py is said over it, and then this diff goes on: app/src/main/python/tropotab/web/panel.diff. To change it:
#
#   python3 tools/page_diff.py take work.html      the page as the tablet has it now, to edit
#   python3 tools/page_diff.py make work.html      the diff, made anew from what was edited
#   python3 tools/page_diff.py check               whether all of it still fits (after an update of Tropo Pi)
#
# Where a piece no longer fits, page.py leaves the Pi's own words there, and tests/test_words.py says which.

import difflib
import os
import sys
import tempfile

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("TROPOTAB_FAKE", "fake_tablet")
os.environ.setdefault("TROPOTAB_FILES", tempfile.mkdtemp())
os.environ.setdefault("TROPOTAB_PI", os.path.join(TOP, "tropo-pi", "pi"))
sys.path[:0] = [os.path.join(TOP, "tests"), os.path.join(TOP, "app", "src", "main", "python")]
from tropotab import page, paths                                                                                       # noqa: E402

NAME = "panel.html"


def before():
    with open(os.path.join(TOP, "tropo-pi", "pi", NAME), encoding="utf-8") as f:
        return page.said(NAME, f.read())


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "check"
    path = os.path.join(paths.WEB, page.DIFFS[NAME])
    if what == "take":
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write(page.patched(before(), page.own(page.DIFFS[NAME]))[0])
    elif what == "make":
        with open(sys.argv[2], encoding="utf-8") as f:
            now = f.read()
        lines = difflib.unified_diff(before().split("\n"), now.split("\n"), "a/" + NAME, "b/" + NAME, lineterm="", n=1)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        text, left = page.patched(before(), page.own(page.DIFFS[NAME]))
        assert text == now and not left, left
        print("%d KB" % (os.path.getsize(path) // 1024))
    else:
        left = page.patched(before(), page.own(page.DIFFS[NAME]))[1]
        print("all of it fits" if not left else "doesn't fit: " + "; ".join(left))
        sys.exit(bool(left))


if __name__ == "__main__":
    main()
