# What Tropo Tab is made of

The app's own code is MIT licensed ([LICENSE](LICENSE)). It carries these, each under its own licence:

| What | Where | Licence |
|---|---|---|
| [Tropo Pi](https://github.com/cheeseoverdose/tropo-pi): the panel, the bridge and all they do | `tropo-pi` (a submodule) | MIT; its map data CC BY 4.0 and public domain, as its `pi/maps/README.md` says |
| [Chaquopy](https://chaquo.com/chaquopy/): Python in an Android app, with CPython 3.11 | added by the build | MIT; Python's own licence. In it OpenSSL (Apache-2.0) and SQLite (public domain) |
| Flask, Werkzeug, Jinja2, MarkupSafe, Click, ItsDangerous, Blinker | added by the build (`requirements.txt`) | BSD-3-Clause (Blinker: MIT) |
| Waitress | the same | Zope Public License 2.1 |
| NumPy, pySerial | the same | BSD-3-Clause |
| Pillow | the same | MIT-CMU |
| OpenBLAS, libgfortran, libc++, FreeType, libjpeg-turbo: what NumPy and Pillow are built on | the same (`requirements-android.txt`) | BSD-3-Clause; GPL-3.0 with GCC's runtime library exception; Apache-2.0 with LLVM's exception; the FreeType licence; the IJG and BSD licences |
| PySSTV | the same | MIT |
| [usb-serial-for-android](https://github.com/mik3y/usb-serial-for-android): the drivers for the cable's USB chip | `third_party/usb-serial-for-android` (a submodule) | MIT |
| [Codec 2](https://github.com/drowe67/codec2) 1.2.0, the parts that modes 1300 and 700C use | `app/src/main/cpp/codec2` | LGPL-2.1 (`COPYING` beside it) |
| [libwebp](https://github.com/webmproject/libwebp) | `third_party/libwebp` (a submodule) | BSD-3-Clause |
| The tides of New Zealand | `web/tides.json` in `app/src/main/python/tropotab` | worked out of tide tables and the Nautical Almanac of Toitū Te Whenua Land Information New Zealand, CC BY 4.0 |
| The coast, the lakes and the towns on the weather maps | `web/wx-coast.json`, the same | the North Island: Toitū Te Whenua Land Information New Zealand, CC BY 4.0. The rest: Natural Earth, public domain |
| DejaVu Sans Bold | `app/src/main/python/tropotab/web` | the Bitstream Vera licence, its changes public domain |

What the Weather tab shows from the internet isn't in the app: the tablet fetches it from who makes it. The storms of the sun's are
forecast by NOAA's Space Weather Prediction Center (public domain). The rain is RainViewer's, for personal use,
and New Zealand's in it MetService's; what is predicted with a key of your own is by Rainbow Weather (rainbow.ai). The wind, the air and the sea are
[weather data by Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0; free for non-commercial use), of ECMWF's, Météo-France's and other weather services' forecasts; what lies between their places
is worked out here. The algae are NOAA CoastWatch's, by the VIIRS satellites (public, free to use and pass on). The satellite's pictures are
the Japan Meteorological Agency's Himawari's: we acknowledge the use of imagery provided by services from NASA's Global Imagery Browse Services
(GIBS), part of NASA's Earth Science Data and Information System (ESDIS). The ducting maps are © William R. Hepburn, for personal hobby
use only ([README](README.md#the-weather)).

Codec 2 is in the app as part of `libtropotab.so`, which `app/src/main/cpp` builds from the sources here: change them, build the
app again, and it runs with yours.
