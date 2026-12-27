# tropotab - what stands between Tropo Pi's own programs (the tropo-pi submodule: its panel, its bridge, all it can do) and
# an Android tablet. Those programs run here as they are on the Pi, unchanged. They reach the world through a few things a
# Raspberry Pi has and a tablet hasn't, and each of those has its stand-in here:
#
#   droid.py       the tablet as Python sees it: the app's Java classes (or, in the tests, tests/fake_tablet.py)
#   paths.py       where everything is kept: the names the Pi's programs take from the environment
#   proc.py        the other programs they run (systemctl, aplay, arecord, ffmpeg, c2enc, pdftoppm ...), as functions here
#   serialport.py  pyserial's port and its list of ports: the programming cable through Android's USB
#   ../bleak       the little of the bleak library that the Kestrel DROP needs, through Android's Bluetooth
#   native.py      the C library: Codec2, WebP, filters for sound (cpp/tropotab.c)
#   webp.py        Pillow's WebP, which Android's Pillow comes without
#   jobs.py        the radio jobs (firmware, codeplug, contour map, satellites), in the panel's own process
#   camera.py      the tablet's camera in place of the Pi's
#   cards.py       the maps from the memory card in the tablet's slot, or a T-Deck's; the photos as an overview only
#   door.py        who may use the panel: the app's own window, and who has typed the code it shows
#   page.py        the panel's page for the tablet: its words, its own cards (web/tab.js, web/tab.css)
#   update.py      new versions of Tropo Tab from GitHub
#   panel.py       the app's main process: the panel's web server, mail, what is fetched each hour
#   worker.py      the bridge, or the SSTV receiver, each in a process of its own

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")      # numpy's matrix library takes memory for each thread it may start
