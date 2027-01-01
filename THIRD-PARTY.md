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
| The world round the flat maps | `tropo-pi/pi/maps/world.map`, Tropo Pi's own file | coasts, lakes, rivers and borders: Natural Earth, public domain; New Zealand's coast and larger lakes: Toitū Te Whenua Land Information New Zealand, CC BY 4.0; the colour of the land: NASA's Blue Marble: Next Generation (Reto Stöckli, NASA Earth Observatory) |
| The coast, the lakes and the towns on the weather maps | `web/wx-coast.json`, the same | the North Island: Toitū Te Whenua Land Information New Zealand, CC BY 4.0. The rest: Natural Earth, public domain |
| The topo map's coast, rivers, streams, lakes and roads | `app/src/main/assets/north-island.twd` | NZ Coastline, NZ River Name Lines and Polygons, NZ Lake Polygons (Topo 1:50k) and NZ Roads (Addressing), as they were on 30 December 2026: Toitū Te Whenua Land Information New Zealand, CC BY 4.0. Simplified, cut to the North Island and packed |
| The topo map's bush, forestry and scrub | the same | the New Zealand Land Cover Database, version 6.0 (the land as it was in the summer of 2023/24): Manaaki Whenua – Landcare Research, CC BY 4.0, by way of Eagle Technology's copy on ArcGIS Online. Its classes put together into six, simplified and packed |
| The topo map's tracks and huts | `app/src/main/assets/tracks.twd` | DOC Tracks and DOC Huts, as they were on 23 and 30 December 2026, the tracks' lines from DOC's own full ones of 7 July 2026: Crown Copyright: Department of Conservation Te Papa Atawhai 2026, CC BY 4.0. Their names written out, cut to the North Island and packed |
| The heights that the topo map's contour lines are drawn from | `app/src/main/assets/heights.topo` | the New Zealand Contour-Interpolated 8m DEM: Toitū Te Whenua Land Information New Zealand, CC BY 4.0, by way of its open data on AWS ([nz-elevation](https://nz-elevation.s3.ap-southeast-2.amazonaws.com/catalog.json)). A height every 32 m within 4 km of a track or a hut of DOC's, every 160 m elsewhere, packed |
| How deep the sea is on the topo map | `app/src/main/assets/sea-depths.twd` | **Not for sale, and not for navigation.** Surveyed: Toitū Te Whenua Land Information New Zealand's ship surveys HS6, HS15, HS39, HS71 and HS79, the Auckland Explosives Dumping Ground survey and the Great Mercury Island laser trial, by way of [Tropo Pi's 3D sea floor](https://github.com/cheeseoverdose/tropo-pi/tree/map-3d), and its coastal laser surveys of 2024 to 2026, by way of its open data on AWS ([nz-coastal](https://nz-coastal.s3.ap-southeast-2.amazonaws.com/catalog.json)): CC BY 4.0. Between them, estimates: content provided by NIWA, its Bay of Plenty bathymetry (Lamarche et al. 2018) and Hauraki Gulf bathymetry grids, under the NIWA Open Data Licence BY-NN-NC-SA 1.0: credit NIWA, no commercial use, and what is made from them is passed on under the same licence, as this file is. Round Slipper Island and the Aldermen, down to about 23 m: worked out from Copernicus Sentinel-2 photos (contains modified Copernicus Sentinel data 2017 to 2026; free to use and pass on with that line), with the finer detail and the islands' own shape from the Waikato aerial photos of 2012 to 2026 (Waikato Regional Aerial Photography Service, NIWA and CoLAB) and LiDAR of 2021 (Waikato Regional Council), both CC BY 4.0 from LINZ's open data on AWS, by way of the same 3D sea floor, whose README says how. Further out: the Global Multi-Resolution Topography synthesis 4.5.1 (Ryan et al. 2009), CC BY 4.0. Put on one datum, evened out, bent to meet each other, made into areas and lines and packed |
| The names of bays, reefs, rocks, islands and points | the same | the New Zealand Gazetteer: Toitū Te Whenua Land Information New Zealand, CC BY 4.0. The pinnacles' names: Tropo Pi's 3D sea floor |
| Hamilton's ground, buildings and trees in the 3D map | not in the app: the tablet fetches it from [Tropo Pi's map branch](https://github.com/cheeseoverdose/tropo-pi/tree/map-3d/ground) | Waikato - Hamilton LiDAR 1m DEM (2025) and 1m DSM (2025). Sourced from the LINZ Data Service and licensed by Hamilton City Council for reuse under CC BY 4.0. Put on the map's grid and packed; how is told there. Its names and its waters' outlines: Toitū Te Whenua Land Information New Zealand, CC BY 4.0 |
| Which of that is a building and which a tree, and the same of Hamilton every half metre | not in the app: the tablet fetches it from [Tropo Pi's map branch](https://github.com/cheeseoverdose/tropo-pi/tree/map-3d) | The laser's own points: Hamilton, Waikato, New Zealand 2023, flown on 10 November 2023 by Woolpert NZ Ltd for Hamilton City Council, distributed by [OpenTopography](https://opentopography.org) and Toitū Te Whenua Land Information New Zealand, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changed: put on the map's grid and laid together with the heights of November 2025 (the row before this one) by `tools/ground/points.py` and `tools/ground/finer.py`. Where the town ends: Stats NZ, urban areas 2026, CC BY 4.0 |
| Hamilton's aerial photos from close by | not in the app: the tablet fetches them from [a release of this repository](https://github.com/cheeseoverdose/tropo-tab/releases/tag/hamilton-photos) | Hamilton 0.05m Urban Aerial Photos (2025), flown on 13 and 14 December 2025 by Woolpert. Sourced from the LINZ Data Service and licensed by Hamilton City Council for re-use under the [Creative Commons Attribution 4.0 International licence](https://creativecommons.org/licenses/by/4.0/). Changed: fitted to the web map's grid, cut into tiles and compressed, by `tools/photos/make.py` |
| The stars that Star fix knows | `web/stars.json`, the same | the Yale Bright Star Catalogue (Hoffleit and Warren, 5th edition), down to magnitude 5.6, by way of [YaleBrightStarCatalog](https://github.com/brettonw/YaleBrightStarCatalog) (MIT, Bretton Wade) |
| How gravity leans in New Zealand, for Star fix | `app/src/main/assets/new-zealand.lean` | the slope of NZGeoid2016: Toitū Te Whenua Land Information New Zealand, CC BY 4.0, by way of [PROJ-data](https://github.com/OSGeo/PROJ-data). Worked out every minute of arc, as it has it, by `tools/plumb.py` |
| ... and in the rest of the world | `app/src/main/assets/world.lean` | the slope of EGM2008, the Earth Gravitational Model 2008 of the US National Geospatial-Intelligence Agency (public domain), by way of the same. Worked out every 5 minutes of arc by `tools/plumb.py` |
| The photographs of the fish | `web/fish`, the same | [each its own](#the-photographs-of-the-fish) |
| The sounds | `app/src/main/res/raw` | made with [ElevenLabs](https://elevenlabs.io)' sound effects model on a paid plan, cut and tuned by `tools/sounds.py`. Its terms let them be used, changed and passed on as part of something, such as this app, but **not sold or passed on by themselves**: they aren't under this repository's licence |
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

## The photographs of the fish

All of them are from Wikimedia Commons, as they were there on 30 December 2026. They were made smaller and most were cut to the fish; where one isn't twice as wide as it is high, its
ground was carried on to either side. Those under a "SA" licence may be passed on, as they are here too, under that same licence.

| Fish | Its page | By | Licence |
|---|---|---|---|
| Snapper | [Pagrus auratus.jpg](https://commons.wikimedia.org/wiki/File:Pagrus_auratus.jpg) | Brian Gratwicke | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) |
| Kingfish | [Yellowtail Amberjack (14730832137).jpg](https://commons.wikimedia.org/wiki/File:Yellowtail_Amberjack_%2814730832137%29.jpg) | Elias Levy | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) |
| Kahawai | [Arripis trutta NZ.jpg](https://commons.wikimedia.org/wiki/File:Arripis_trutta_NZ.jpg) | zoology | [CC0](https://creativecommons.org/publicdomain/zero/1.0/) |
| Trevally | [Pseudocaranx dentex (White trevally).jpg](https://commons.wikimedia.org/wiki/File:Pseudocaranx_dentex_%28White_trevally%29.jpg) | Ian Skipworth | public domain |
| Tarakihi | [Nemadactylus macropterus (Tarakihi).jpg](https://commons.wikimedia.org/wiki/File:Nemadactylus_macropterus_%28Tarakihi%29.jpg) | Ian Skipworth | public domain |
| Gurnard | [Gurnard.jpg](https://commons.wikimedia.org/wiki/File:Gurnard.jpg) | Max Finger | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| John Dory | [Saint Pierre (Zeus faber) (Ifremer 00779-89108 - 49009).jpg](https://commons.wikimedia.org/wiki/File:Saint_Pierre_%28Zeus_faber%29_%28Ifremer_00779-89108_-_49009%29.jpg) | Isabelle Cheret, IFREMER | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Hāpuku and bass | [Hapuka.jpg](https://commons.wikimedia.org/wiki/File:Hapuka.jpg) | Nholtzha | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| Bluenose | [Hyperoglyphe antarctica.jpg](https://commons.wikimedia.org/wiki/File:Hyperoglyphe_antarctica.jpg) | NOAA | public domain |
| Striped marlin | [Stripe marlin right off the coast of Carrillo.jpg](https://commons.wikimedia.org/wiki/File:Stripe_marlin_right_off_the_coast_of_Carrillo.jpg) | Jackiemora01 | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| Blue marlin | [Atlantic blue marlin.jpg](https://commons.wikimedia.org/wiki/File:Atlantic_blue_marlin.jpg) | NOAA | public domain |
| Spearfish | [Spearfish.jpg](https://commons.wikimedia.org/wiki/File:Spearfish.jpg) | Nholtzha | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| Swordfish | [Swordfish natural environment.jpg](https://commons.wikimedia.org/wiki/File:Swordfish_natural_environment.jpg) | NOAA | public domain |
| Yellowfin tuna | [Al mcglashan tuna.jpg](https://commons.wikimedia.org/wiki/File:Al_mcglashan_tuna.jpg) | Almcglashan | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| Bigeye tuna | [Thunnus obesus (bigeye tuna).jpg](https://commons.wikimedia.org/wiki/File:Thunnus_obesus_%28bigeye_tuna%29.jpg) | Allen Shimada, NOAA | public domain |
| Southern bluefin tuna | [CSIRO ScienceImage 2323 Tagging Bluefin Tuna.jpg](https://commons.wikimedia.org/wiki/File:CSIRO_ScienceImage_2323_Tagging_Bluefin_Tuna.jpg) | CSIRO | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| Albacore tuna | [Hooked albacore tuna.jpg](https://commons.wikimedia.org/wiki/File:Hooked_albacore_tuna.jpg) | NOAA FishWatch | public domain |
| Skipjack tuna | [Listao.jpg](https://commons.wikimedia.org/wiki/File:Listao.jpg) | Karg se | [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) |
| Mahimahi | [Dolphinfish (Coryphaena hippurus).jpg](https://commons.wikimedia.org/wiki/File:Dolphinfish_%28Coryphaena_hippurus%29.jpg) | Brandi Noble, NOAA | public domain |
