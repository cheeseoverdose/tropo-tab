# What Tropo Tab is made of

The app's own code is MIT licensed ([LICENSE](LICENSE)). It carries these, each under its own licence:

| What | Where | Licence |
|---|---|---|
| [Tropo Pi](https://github.com/cheeseoverdose/tropo-pi): the panel, the bridge and all they do | `tropo-pi` (a submodule) | MIT; its map data CC BY 4.0 and public domain, as its `pi/maps/README.md` says |
| [Chaquopy](https://chaquo.com/chaquopy/): Python in an Android app, with CPython 3.11 | added by the build | MIT; Python's own licence |
| Flask, Werkzeug, Jinja2, MarkupSafe, Click, ItsDangerous, Blinker | added by the build (`requirements.txt`) | BSD-3-Clause (Blinker: MIT) |
| Waitress | the same | Zope Public License 2.1 |
| NumPy, pySerial | the same | BSD-3-Clause |
| Pillow | the same | MIT-CMU |
| PySSTV | the same | MIT |
| [usb-serial-for-android](https://github.com/mik3y/usb-serial-for-android): the drivers for the cable's USB chip | `third_party/usb-serial-for-android` (a submodule) | MIT |
| [Codec 2](https://github.com/drowe67/codec2) 1.2.0, the parts that modes 1300 and 700C use | `app/src/main/cpp/codec2` | LGPL-2.1 (`COPYING` beside it) |
| [libwebp](https://github.com/webmproject/libwebp) | `third_party/libwebp` (a submodule) | BSD-3-Clause |
| DejaVu Sans Bold | `app/src/main/python/tropotab/web` | the Bitstream Vera licence, its changes public domain |

Codec 2 is in the app as part of `libtropotab.so`, which `app/src/main/cpp` builds from the sources here: change them, build the
app again, and it runs with yours.
