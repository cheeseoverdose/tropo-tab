# Tropo Tab

[Tropo Pi](https://github.com/cheeseoverdose/tropo-pi) on an Android tablet, with no Raspberry Pi: all of its page, and the
programs behind it, in one app. The Baofeng DM-32UV plugs into the tablet with its programming cable, or a LilyGO T-Beam Supreme,
T-Deck, T-Display P4 or T3-S3 with an ordinary USB cable ([which radio](#which-radio)), and the tablet gets its GPS from the radio. Made for a
Samsung Galaxy Tab A 8.0 (2017, SM-T380: 2 GB of memory, Android 7.1 to 9); it installs on any Android from 7.0 with a USB port
that takes devices.

> **Disclaimer:** provided as is, without warranty, and used entirely at your own risk: the authors take no responsibility for
> how it's used. Use it only where, and in the way, it is legal in your country or jurisdiction and under your licence. See
> [DISCLAIMER.md](DISCLAIMER.md).

**It runs on a real tablet, with [Tropo OS](os/README.md), since 28 December 2026, with a real DM-32UV on its cable.** What has been tried,
and on what, is [below](#what-has-been-tried).

**[Tropo OS](os/README.md)** makes a whole operating system of it, for the SM-T380 alone: Samsung's Android wiped, LineageOS in its
place, and the tablet starts straight into Tropo.

## What you need

- **The tablet**, with Chrome up to date in the Play Store: on Android 7 to 9 Chrome is also the part of Android that draws the
  app's pages.
- **The radio's programming cable**, the ordinary one (USB-A plug, two-pin Kenwood plug on the radio's end). For a T-Beam Supreme,
  a T-Deck, a T-Display P4 or a T3-S3 any USB cable that carries data.
- **A USB-C to USB-A adapter** (sold as "OTG"): the cable's plug doesn't fit the tablet, and the adapter is also what tells the
  tablet to power the cable. No driver and no root: the app has the drivers for the usual cable chips (CH340, PL2303, CP210x,
  FTDI) in it.
- The tablet has one USB port, so it can't charge while the radio is plugged in, unless the adapter is one that also takes a
  charger **and** the tablet agrees to it.

## Installing

1. On the tablet, open this repository's [Releases](../../releases) and fetch `tropo-tab.apk` from the newest one.
2. Open it. Android asks once whether that app (Chrome, My Files) may install apps: allow it, go back, **Install**.
3. Open **Tropo Tab**. The first start takes a minute or so, while it unpacks.
4. Plug the adapter into the tablet, the cable into the adapter, **then** the cable into the radio, and switch the radio on.
   Android asks whether Tropo Tab may use the cable: tick the box so it doesn't ask again, and **OK**.
5. **More > Tablet** has what Android lets it use (Bluetooth for the Kestrel, the microphone, the camera, files): allow what
   you want of it there.

Leave it on the home Wi-Fi for a while the first time: it fetches the radio's firmware, NZART's maps and band plans, the
satellites and the 3D map by itself.

Pulling out: the radio's end first, then the tablet's. The cable's data line is also the radio's PTT, and a cable that has lost
its power may hold it down.

Newer versions come from the app's own page: **More > Tablet > Updates**, over Wi-Fi. It checks what it fetched against the
sum that GitHub gives for it, and Android takes it only if it is signed with the same key as what is installed.

During 2027 Google means to have Android ask, all over the world, that the developer of every app is registered with it
([what it says](https://developer.android.com/developer-verification)); this app's isn't. Once that has reached you, an app
like this, and its updates, goes on after a setting made once on the tablet, Google's "advanced flow", with a day's wait.

## Which radio

**With no radio attached there is nothing of one on the tablet:** no radio tools, no radio settings, no APRS or mail under Messages, no sending of
pictures. What is left is what gets one attached, *Radio by Bluetooth* and *LilyGO firmware* under More. Plug a radio in, or let the T-Beam or
the T-Deck connect by Bluetooth, and all of its own comes back within seconds; it goes again 20 seconds after the plug is out, or a minute after Bluetooth has
lost it. What came by radio is kept meanwhile: a line under Tropo Chat shows it, and what hasn't been read yet shows by itself.

On the **Summary**, under the weather, is the radio that is attached, and a button for each one the tablet can go with, with what is inside it (with none
attached that is a row: *Radio, Not attached*, which opens):

| Button | The radio inside | What it shows |
|---|---|---|
| **Auto** | whichever is attached | that radio's pages and settings, and nothing of a radio while there is none |
| **DM-32UV** | 2 m and 70 cm, FM and DMR | all of the Pi's pages |
| **T-Beam Supreme** | SX1262, 865 MHz | APRS, packet radio, the 865 MHz link (messages, photos, files), mail, the GPS and maps, the weather, and a page with all of its settings. Not DMR data, SSTV, voice memos, satellites, firmware or codeplug, which are the DM-32UV's |
| **T-Deck** | SX1262, 865 or 433 MHz, as you bought it | the same as with a T-Beam Supreme, on the band of the radio inside it |
| **T-Display P4** | SX1262, 433 MHz | the same as with a T-Beam Supreme, on 70 cm |
| **T3-S3 relay** | SX1262, 865 MHz | the same as with a T-Beam Supreme, but for its GPS, which it hasn't got, and its tracks |
| **All** | | everything, always, with a radio or without |

A green dot is on the one that is attached. Auto follows a change of plug within a second or two. One that is picked shows its pages without being
there, until a radio is unplugged or Tropo starts again; All stays.

**Tropo goes onto a T-Beam, a T-Deck, a T-Display P4 or a T3-S3 from the tablet:** More > *LilyGO firmware*, with the radio on the tablet's cable. The
tablet fetches the newest image from [tropo-deck](https://github.com/cheeseoverdose/tropo-deck/releases)'s releases (the P4's is the one named
[Tropo P4](https://github.com/cheeseoverdose/tropo-deck/releases/tag/p4)), writes it by way of the program
that the chip has in its ROM, and reads it back. **The firmware of all five is kept on the tablet** (12 MB), for a place without internet: the newest
comes by itself on a Wi-Fi that costs nothing, within the hour, or by *Download* on that page on any. Away from the internet what is here is installed, and an
older one goes from the tablet only when the newer one has come whole. A radio that has Tropo on it already keeps its callsign, settings, tracks and messages; other
firmware is wiped with what it kept. Pressed while it sees no radio, *Install* says what to try for the one that is chosen, and what else is on the
USB port. It has been tried with pretend radios, and with the ROMs of both chips in Espressif's emulator.

**A T-Beam Supreme or a T-Deck gets its newer firmware by Bluetooth**, too, on the same page, while it is connected that way (below). Once more it needs the
cable first, for a firmware of 1 January 2027 or later: from then on its flash has room for two. The radio goes on working while the new one comes, which takes a
minute or a few; where the two lose each other it goes on from there once they are near again, with what is on the tablet and without internet. Then the radio
starts with it, and is connected again by itself: pairing, settings, tracks and messages are as they were. Until a tablet has found the new one alive, or it has
run for ten minutes, the old one comes back when the new one crashes or the radio is switched off. A T-Beam 1W and a T-Display P4 get theirs by the cable.

**The T-Beam Supreme** needs [Tropo Beam](https://github.com/cheeseoverdose/tropo-deck/blob/main/docs/tbeam-supreme.md) on it. It goes
in with an ordinary USB cable through the same adapter, comes off either end first, and takes its power from the tablet but doesn't
charge its battery from it unless its page says so. It is on another band than the others here: it talks to its own kind, and to a
T-Deck with the 868/915 MHz radio.

**A T-Beam Supreme or a T-Deck without its cable, by Bluetooth:** More > *Radio by Bluetooth* pairs the two, once: with the radio on the cable by one
press, else with the six digits that are on its own screen (on a T-Beam under Menu > *Bluetooth*, on a T-Deck under Settings > *Tablet or Pi* > *Pair a
tablet*). From then on they connect by themselves whenever the radio is near and no cable is in, and the tablet does all that it does over
the cable, but for power: new firmware too. What goes between them is encrypted. Up to four can be paired, and one is used at a time: the
one that was used last, or another of them when that one isn't about. With its screen off the tablet stays awake while it is connected,
as it does for a cable; one that is away it looks for every ten minutes. A T-Beam needs Tropo Beam 1.62 or later (of 29 December 2026), a
T-Deck Tropo Deck 1.77 or later (of 31 December 2026), and the T-Deck's is off until it is turned on there, which pairing does.

**Switch off** turns a T-Beam, a T-Deck or a P4 off from here, by the cable or by Bluetooth: it is on the radio's own page, and on *Radio by Bluetooth* while it
is connected there. It asks first, as only a button on the radio can switch it on again, and then says which one. The radio needs its firmware
of 1 January 2027 or later.

**The T-Deck** needs [Tropo Deck](https://github.com/cheeseoverdose/tropo-deck/blob/main/docs/t-deck.md) on it, a version from 31
December 2026 or later. LilyGO sells it with one of two radios inside, for 433 MHz or for 868 and 915 MHz, and nothing on it tells
which: it asks once, on its own screen, and if nobody has answered there the tablet does, on the Summary and at the top of the T-Deck's
page. With the 868/915 MHz radio it starts on 865 MHz, where a T-Beam Supreme is, and the two talk to each other; with the 433 MHz one
it is on 70 cm with the DM-32UVs and the P4. It goes by its cable or by Bluetooth, and charges its battery from the tablet, which nothing
can tell it not to: if it comes and goes on the cable, charge it on a charger first. What comes over its link while no tablet is
connected waits there for it.

**The T-Display P4** needs [Tropo P4](https://github.com/cheeseoverdose/tropo-deck/blob/t-display-p4/docs/t-display-p4.md) on it, a
version from 29 December 2026 or later. It has two USB-C sockets: the cable goes into the one farther from its headphone socket, which
is the one it is flashed by. It charges its battery from the tablet, and nothing can tell it not to: a full charge is about a quarter
of an SM-T380's own, by the sizes of the two batteries. With its battery switch off it doesn't charge, and runs from the tablet for as
long as the cable is in. Everything goes on working on the P4 itself meanwhile, and what comes over its link while it is off the cable
waits there for the tablet. **Tropo Tab before 1.60 keeps a P4 from running at all** while it is on the cable: its screen stays dark,
and it starts again once it is unplugged.

**The T3-S3 is a relay**, for a high place: two radios for 868 and 915 MHz that can't hear each other reach each other through it
([what it does, and where to put it](https://github.com/cheeseoverdose/tropo-deck/blob/main/docs/t3-s3-relay.md)). It is on the tablet's cable to
get [Tropo Relay](https://github.com/cheeseoverdose/tropo-deck/blob/main/docs/t3-s3-relay.md) put on it, and for its settings: where it stands, by one press
the place where the tablet is, its name, its channel, and the Wi-Fi that it brings along for Tropo Chat. Its aerial goes on before the cable does. A tablet
in the hills goes through it with its own T-Beam or T-Deck, and needs nothing set for that.

## What is where

The page is the Pi's, and [its README](https://github.com/cheeseoverdose/tropo-pi/blob/main/pi/README.md) is its manual. What
is different here:

| On the Pi | On the tablet |
|---|---|
| You open the Pi's page from your phone over its Wi-Fi | The page is in the app. **More > Tablet > Other devices** lets a phone or a computer on the same Wi-Fi in too, with a code |
| A programming cable in a USB socket | The same cable through the adapter |
| The radio's GPS, over the cable | The same; and while no radio says where you are, the tablet's own GPS, if there is one in it, or a phone's over the Wi-Fi: [below](#where-you-are) |
| A USB sound card and an APRS-K1 cable | The headset jack, with an APRS-K1 cable (four-pole plug): pictures and voice memos out through any radio with VOX, and SSTV in |
| **Messages > Tropo Chat**: one message board for every Tropo device on the same Wi-Fi | The same, with or without a radio. With the screen off it rests, but for while the tablet is on its charger, and catches up once it is looked at |
| **Messages > Send to everyone**: one message, by radio, for every T-Beam, T-Deck and P4 in range | The same, while one of them is connected by cable or Bluetooth. Not with a DM-32UV: its firmware has nothing like it yet, and doesn't show a message sent that way |
| Bluetooth for the Kestrel DROP | The tablet's own |
| A USB or Pi camera | The tablet's own, back or front; what it sees is on the Camera page for as long as that is open |
| Maps loaded from the T-Deck's card in a reader | The T-Deck's card in the tablet's slot: the sea-floor map whole, and the aerial photos as close in as the tablet has room for: always to zoom 13 (some 15 m to a dot), and each zoom after it, four times the one before, while 2.5 GB stay free. On the map they stay however close one goes, soft beyond what there is |
| The maps on the Pi's own card | On the tablet, or on a microSD card of the tablet's own that stays in its slot: [**GPS > Memory card**](#a-memory-card-for-the-biggest-maps). One tap moves the aerial photos, the 3D map and the sea floor there, and they are used straight from it. A card that was written on a computer, with the T-Deck's map builder and its `--out` on the card, is used as it is, so photos far too big for the tablet need no loading at all |
| The topo map: contour lines, DOC's tracks and huts, the streams near those | The whole of the land on it: every river, stream, canal and drain with its name along it (some 370,000 of them), the coast and 40,000 lakes, ponds and wide rivers as they lie, bush, mānuka, pines, scrub and mangroves with where each ends, and every road, the state highways by their numbers. DOC's tracks are all there (5,400 km of them, where the radio's map has 3,300), along DOC's own full lines, with their names; those it has closed are in pink and say so, and so do its huts. The contour lines are fine for 4 km round every one of them. The sea has its depths where they are known: the harbours' channels and flats, a colour for each step down to 1,000 m and more, depth lines every metre close in, in dashes where that is an estimate and not a survey, how deep the pinnacles' tops are, and the names of bays, reefs, rocks, points and marine reserves. **ⓘ** in the map's corner says what the colours are |
| Round it, and from far out, the whole world: the land in the satellites' colours, the coasts, lakes, great rivers and countries' borders | The same, from the same file (8 MB, in the app). The island's own detail is over it until a dot is 360 m |
| The 3D sea floor | It is the **3D map** here, as it has land in it too. The same map, fetched once over Wi-Fi (323 MB) and kept. It opens where you are, and goes with you until you drag it away; when the tablet doesn't know that, at Whitianga. **Places** goes to any of those it knows, and to the wrecks. In it is the ground of Hamilton by laser, from Ngāruawāhia to Tamahere and the airport, a height every metre, with the buildings and trees on it (387 MB more, by themselves as well). **Layers** has a switch for each thing that lies on the land: **Aerial photos**, those that are on the tablet, as sharp as they are; **LiDAR**, the ground as the laser measured it, whose light and shade bring out every bank, kerb and drain (without it the ground is as smooth as the map has it elsewhere); **Buildings**; and **Trees**. So a street can be looked at without its trees, or a gully without its bush. A tap says whether it is a building or a tree, and how tall. They are drawn as high as they are, however much the ground is stretched. Without the photos the ground is coloured by how high it is, trees are green and buildings pale, and with **Real colours** off as well all of it is in plain grey. Hamilton can be had [from much closer by](#hamilton-close-up). Round Slipper Island and the Aldermen, where nobody has surveyed, its depths down to about 23 m are from satellite and aerial photos and in whole metres: a narrow rock can come up much higher than they show. It is drawn in a way the tablet's chip can keep up with: each square of the ground painted once, and only shown while the map moves (`web/sea3d-light.js`). The foot of **Layers** says how fast that goes. **Tracks** has where you have been: whether that is on the map, the line behind you since the map was opened, with Clear, and the days that are kept, with Delete for one or for all. It has fewer numbers on it than the Pi's: a depth over 50 m, and a pinnacle or a reef whose top is deeper than 60, only when it is zoomed right in, to about a kilometre across |
| The Summary: the radio, GPS and what is new | It begins with what one wants to know before going out: the wind, the swell and the rain now, the tide, the day's fishing and the sun, for the place that Weather is set to. Each leads to its page. With no internet it has the last forecast for as long as that reaches, and what the tablet works out by itself |
| **More > Weather station** | **Weather**, on the bar: the Kestrel and more, [below](#the-weather); and beside it **Fishing**, [an almanac](#the-fishing-almanac) |
| | **Web**, on the bar: the tablet's own web browser. It opens over Tropo, with what was open in it; the tablet's Home button brings Tropo back where it has the tablet to itself. (With Tropo in front it goes to the Summary, from the 3D map too) |
| Updates itself from GitHub | The same, through Android's installer |
| A home station for mail | Works while the app runs. A Pi that is always on is the better home station |

Not here: the Pi's own hotspot (the tablet's settings have one, if it has any), flashing a NanoVNA, and the shack Pi's desktop
programs.

It keeps running with the screen off while the radio is plugged in, with a notice in the bar at the top; it stops by itself 15
minutes after you leave it with nothing plugged in and nothing to do. **Stop** on the notice, or in More > Tablet, stops it at
once. It says so when the battery is down to 15 % with the radio plugged in.

Where Tropo has the tablet to itself the screen goes off after 30 seconds without a touch, on every page but the GPS page and the 3D map, where it stays on. (Under More > Screen and sound it is another
time, and **Keep the screen on with a radio** under More > Tablet does that for all pages.) A star fix, a recording of the screen, and writing to a radio or a board keep it on as well while they last.
On any other tablet how long that is is Android's setting.

### A memory card for the biggest maps

The tablet has 16 GB, and has room for an overview of the aerial photos only. All of the North Island's, and closer ones of its cities, can be on a microSD card of the tablet's own, together with
the 3D map and the sea floor: any card, 16 GB or more, as it comes from the shop. In the tablet's slot, **GPS > Memory card > Keep the big maps on it** moves what the tablet has, and from then on
the card stays there.

The photos are best put on it on a computer first, with [the T-Deck's map builder](https://github.com/cheeseoverdose/tropo-deck/blob/main/docs/maps.md#a-card-for-tropo-tab)
and the tablet's card in the computer, as drive `E:` here. (Its first line has to say **map builder 9** or later.)

```
python tools\mappack\build_mappack.py --tab --out E:\
```

That is the island as the T-Deck's card has it, four metres to a dot, of which nothing is fetched a second time that this computer has already; one metre to a dot in the cities, in Cambridge,
Huntly and Ngāruawāhia, and within 5 km of them, the other towns and the country left as they are; and half a metre in Hamilton and within 5 km of it. Some 195,000 photos to
fetch, four and a half hours. With `--max-zoom 18` it is half a metre in all of those places: half a million more, twelve hours, 10 GB, and a card of 32 GB. That can be added later. It can be stopped and started
again. Where the photos don't go as close as one looks, the closest there are stand in. They are on the map under Aerial, and on the ground by laser in the 3D map. The map goes two steps closer on Aerial than on
Topo, until eight dots of the screen are a metre.

### Hamilton close up

**GPS > Hamilton close up** gets the town from close by: LINZ's aerial photos of December 2025, down to 6 cm to a dot, where the lines on a road are to be seen, for Aerial on the map and for the 3D
map; and for the 3D map its ground, buildings and trees by laser every half metre. It is Hamilton as Stats NZ draws the town, 128 km², and 6.1 GB, so it goes where the big maps are: on the memory card,
or in the tablet where that has the room.

**Get it** fetches it on Wi-Fi, the laser's part first and then the photos, from further off to close by; each shows on the maps as soon as it is there. **Stop** keeps what has come, and **Carry on** goes on from
there. It does so by itself after the Wi-Fi was gone, the tablet off or the card out. **Remove** takes it off again. With those photos Aerial goes in two steps closer still, until 32 dots of the screen are
a metre.

## Where you are

The maps, the 3D map, the tides, the distances and the satellites' passes go by the radio's GPS while the radio on the cable has a
position. When it hasn't, or none is plugged in, something else stands in for it. **GPS > Your position** says what, and how good it is:

- **The tablet's own GPS**, where there is a receiver in it. Of the SM-T380 some lists say there is and some say there isn't. The page
  says what it hears, and takes it for one once it has heard a satellite: give it some minutes outside, the first time. It is on only while
  Tropo is looked at and nothing better says where you are.
- **A phone's GPS**, over the Wi-Fi, once that is switched on there: from an iPhone with the app GPS2IP, from an Android phone with Share GPS or
  gpsdRelay, or from anything else that sends NMEA 0183 over a network, as many chartplotters and boat gateways do. Sent to the
  tablet's port 10110 (UDP or TCP), or fetched from the phone (TCP; on its hotspot it is found by itself).

If more than one has a position the radio's goes first; the same card changes that. It can keep a track of it too, with your days on
the GPS page. That is off unless you switch it on, as a radio keeps a track of its own and both would be in the same day.
None of this leaves the tablet, but for what you send by radio yourself.

**GPS > GPS status**, under the map, says how a GPS is doing, each second while it is open: whether it has a fix, how far off that may be, what it waits for
while it has none; where each satellite is in the sky, how strong it is, and which of them your position comes from. A tap on one says which it is. It has the
tablet's own GPS, the connected radio's and a phone's, each on a button of its own where there is more than one. A radio of LilyGO's needs its firmware from
2 January 2027 or later for the satellites. A DM-32UV shows them on its own screen: on its map, Menu > Satellites. Without any GPS the line isn't there.

The track that a T-Beam, a T-Deck, a T-Display P4 or the DM-32UV has recorded comes over by itself whenever it is connected, by its cable or by Bluetooth: the first time all of
it, then what is new. **GPS > Tracks from your radios** has each of them with its days, how long ago it was copied and whether it is recording now; a tap on a day shows it on the
map, and *Get them now* asks at once. A day can be saved as GPX, and it stays on the tablet when the radio has gone.

### By the stars

**More > Star fix** finds where you are with no GPS at all: the tablet photographs the stars, names them, and works out over which place on the Earth
it stands. What it goes by is the camera, the tilt chip and the time, and nothing else. You tap Start, lay the tablet down on something solid under a clear dark sky, and turn it
a quarter turn each time it beeps; it sees for itself when it lies still, looks, takes a photo again that was no good, and stops when it is sure enough.
The fix is kept with its photos, and goes on the GPS page's map with a circle that says how sure it is.

- **The stars** say which way the camera looked to a few thousandths of a degree. The star that is straight overhead then depends on **which way is down**, and that the tilt chip
  only knows to about a degree, which is 111 km. Turned on the spot, the tablet carries that error round with it, so it shows, and cancels.
- What turning can't show is an error that grows with the slope of what the tablet lies on. **High** and **Super high** ask for a book under one edge for a photo or two: the stars say by how much
  the tablet was really lifted, and so how true the chip is. That is kept, and every fix after it is better for it.
- **Down isn't quite down.** Hills draw a plumb line to them and deep sea lets it go, and the tilt chip feels that too: it moves a fix by 280 m at half the towns of New Zealand, by 180 m at Hamilton
  and by 730 m at Kaikōura. How much it leans is known, but it differs from place to place, and the place is what is looked for. So a rough place comes first, without it; by that the lean is looked up;
  and the place is put right, with the photos there are. A rough place that is a kilometre out does for that: the lean there is right to 16 m at half the places.
- **The maps of how it leans** are on the tablet, 20 MB of them (`assets/*.lean`; `tools/plumb.py` makes them, and `lean.py` gives the page the piece it wants). New Zealand's is all of LINZ's
  NZGeoid2016, with a point every 1.8 km. The whole world's is used everywhere else. It has one every 9 km, from the US National Geospatial-Intelligence Agency's EGM2008, and is within 18 m of all that
  EGM2008 knows at 19 of 20 places. How far that is from the truth differs, most in mountains where few have measured; a fix by it says that it is the coarser one, and is a little less sure of itself.
- **A second reading**, with the button under a fix that is done: all of it once more at the same spot, and the two averaged. Each finds for itself how far out the tilt chip is, so it does no harm
  if the tablet was in somebody's hand between them. If the two are further apart than they should be, the fix is that much less sure of itself.
- **The time**: each second it is out moves the place 370 m to the east or west. Android's own clock may be two seconds out, so it is compared with the internet's (NTP) whenever there is
  a network, and carried on from there by the clock that never jumps. Where it was never compared, the fix says so. The Earth itself runs a tenth to a third of a second behind the clocks in 2027 (46 m now, 114 m by
  November), as foretold by the IERS: that is in `web/starfix.js` until then.
- **The front camera** is the one to use: the tablet lies on its back, and you read the screen. The back one sees more stars, but the tablet then lies on its screen, and beeps say what to do.
- **Settings**, for who wants to do it by hand: how long each look is, how sensitive, for how long each photo is looked at in all, beeps or none, and by how much the clock is ahead, for a tablet that
  hasn't been on the internet since it was started and is held against a time signal instead.
- **Practice indoors** goes through all of it with the real camera and tilt chip, and a made-up sky over Whitianga in place of the ceiling.

| | Photos | Half of them within | 19 of 20 within |
|---|---|---|---|
| Low | 2, half a turn apart | 1.4 km | 3.5 km |
| Medium | 4 quarter turns | 1 km | 3 km |
| High | 4, and 2 lifted | 0.4 km | 0.8 km |
| Super high | 8, and 4 lifted | 0.25 km | 0.5 km |
| Super high, and a second reading | twice that | 0.2 km | 0.4 km |

Those are from 240 made-up nights each at the towns of New Zealand, with tilt chips as bad as they come, clocks a fifth of a second out, and gravity leaning as it does there, but the tablet's map of that a
little out as well (`tests/star_try.js` has a short run of it). They are not from a real sky yet. The camera is set by hand, for as long a look as it has up to two seconds, and many looks are laid on top of one another; one that can't be set by hand adds many short ones. Faults of
its chip that look like stars are told from them by staying where they are while the tablet turns. The sums are in `web/starfix.js`, the camera and the tilt chip in `Stars.java`, the rest in `starfix.py` and `web/tab-star.js`.

## The weather

**Weather**, on the bar beside GPS, has seven buttons, and two more, Solar and Ducting, for whoever switches them on under **More > Weather pages**:

| | What it shows | From |
|---|---|---|
| **Today** | all of it for one place at a glance: wind, swell and chop, current, tide, the water, rain and cloud, air pressure, the moon, and the sun's day as a ring of 24 hours with dawn, sunrise, sunset and dusk; each a button to where there is more of it; the week ahead by three hours, in rows; and a curve of the pressure | the same as below |
| **Tomorrow** | the same for tomorrow, from dawn to dusk: from how much to how much wind and which way it turns, the gusts, which hours have the least; swell, chop and current; all of the day's tides; how much rain and when; the sun, the moon; and the day hour by hour, in rows | the same as below |
| **Wind** | how strong it blows, in colours with their legend in knots and in km/h, and which way, by arrows all over the map: now, and hour by hour for five days; gusts too | the European weather centre's forecast, by way of [Open-Meteo](https://open-meteo.com/) (CC BY 4.0) |
| **Sea** | a map of the swell (its height, where it comes from, the interval), of the chop, of the current and where it goes, of the water's temperature: five days of each; and of how much algae is in the water, with how clear it is | Météo-France's and others' forecasts by way of [Open-Meteo](https://open-meteo.com/); the algae from [NOAA CoastWatch](https://coastwatch.noaa.gov/)'s satellites |
| **Tides** | the next high and low, the sea's height now and through the day ahead (a finger on the curve reads it off), springs or neaps; dawn, sunrise, sunset and dusk, the moon, and the highs and lows of any day | worked out on the tablet with no internet, for 269 places round New Zealand, from LINZ's tide tables (87 of them, 1.4 minutes and 3.3 cm off those on the whole) and its Nautical Almanac of 2026-27; sun and moon to a minute or two. Not for navigation |
| **Rain** | **Radar**: rain over Coromandel and the Bay of Plenty, the North Island or New Zealand, over a simple map: the last two hours and an hour ahead, moving smoothly. **Satellite**: cloud over the same, the last three hours, every half hour, by day and by night | MetService's radars, by way of [RainViewer](https://www.rainviewer.com/), carried on from there on the tablet with [Open-Meteo](https://open-meteo.com/)'s wind; Japan's Himawari, by NASA's [GIBS](https://www.earthdata.nasa.gov/gibs) |
| **Solar** | storms of the sun's, now and for three days ahead, with what they do to GPS and to HF radio. Not shown until it is switched on | [NOAA's Space Weather Prediction Center](https://www.swpc.noaa.gov/) |
| **Ducting** | how far VHF and UHF may carry, in forecast maps for six days and the past week's; a tap on the map is the next one. Not shown, and not fetched, until it is switched on | William R. Hepburn's [DX Info Centre](https://www.dxinfocentre.com/tropo_aus.html) |
| **Kestrel** | what the DROP by itself says of the weather to come: a headline, rain, wind, how sure it is and why; its readings now and of the last 24 hours; and the connection to it, to stop for the Kestrel's own app | the DROP, by the tablet's Bluetooth: no internet |

All of it is for one place. That is where you are; or one that you pick, for before you are there: from the list of places, on Today, Tomorrow, Tides or the Fishing page, which goes by the same one,
or **any spot on a map**. In the list are the places with tides that are nearest, and Hamilton; any other of them, and the towns that the map knows, are
found by name. *Choose on the map*, on Today and Tomorrow, opens the GPS page's map there, with its layers and your own points, and with the South Island,
which the GPS page hasn't got. A tap on it is the place: the wind and the swell there stand at the pin, all the rest in the tiles, and another tap is
another place. The air is taken right there, and so is the sea, where that isn't land; the tides are those of the nearest place that has some, and Today says
which, and how far off it is.

**A solar storm that GPS may feel**, grade 3 of 5 and up, comes up as a warning over whichever page is open, as soon as it is forecast, up to three days before: when it is to be
from and to, and how long is left until then. It stays there until it is closed. After that it comes again only for a storm that is worse, six hours sooner or more, or another one; the
Summary has a line on it until it is over. The tablet looks for storms every three hours while it is on the internet, whether Solar shows or not, and away from it the last forecast stands,
for three days. It says when that is from. Another device's browser has the line on the Summary, not the warning.

The satellite is fetched while it is looked at, and again every few minutes for as long as it is. The radar too; and while Tropo is in front on a Wi-Fi that costs nothing, every ten minutes
without being looked at, so that it is there when its page is opened. What was worked out of it is kept, a day at most: after a restart the page begins with that, says how old it is, and fetches only what is new.

**Where you are** is on the wind, the sea, the radar and the satellite: a blue dot, as on the other maps, that says "You". It goes by whichever GPS has a
position ([above](#where-you-are)). When none has one any more it is a ring, where you were last, and the page says how long ago that was.

**The wind and the sea are forecasts**, of models of the whole world that know it in squares of 8 or 9 km: not what is measured, and behind a hill, in a
bay or a channel it can be quite another. A slider goes through the five days, or they are played. Under the map is what there is at your place; a tap
on the map reads it off there. The tablet has the wind of 308 places on the near map, one every 20 km or so, of 374 on the North Island's and 360 on
New Zealand's, and the sea of those of them that have some; and works out what lies between. It is fetched when the page is opened, the wind anew after
three hours and the sea after six, the other two maps some minutes after the one that is looked at; and stays on the tablet. So open them before a trip:
the days ahead are there without internet too. Open-Meteo is free for what earns no money, up to 10,000 places a day.

**Nobody measures how far you can see under water.** What Today and Sea say of it is worked out from how much algae the satellites see, by a formula for
the open ocean (Morel and others, 2007): how deep a white disc could be seen. Close in, surf and rivers make it worse, so Today says when there has been
a swell of 2 m or 25 mm of rain in the last three days. The satellites can't tell a toxic algae from a harmless one either: there is a button to
[MPI's shellfish warnings](https://www.mpi.govt.nz/fishing-aquaculture/recreational-fishing/where-unsafe-to-collect-shellfish/shellfish-biotoxin-alerts).

**What the Kestrel says is a barometer's judgment, and nobody's forecast**: how fast the pressure falls or rises, how damp the air is, and whether it has
just turned (`foretell.py` has the rules, all of them). It sees some 12 hours ahead, and knows nothing of what no pressure tells, such as a sea breeze or a
shower in the hills. Held against a real record, every hour of 2013 at three airports of New York, for none of New Zealand was to be had: it rained within
12 hours after 14 of 100 hours of any kind, after 78 of 100 that it calls *Strong wind and rain are coming* or a gale, 56 of *Rain is on its way*, 31 of
*Rain may be on its way*, 6 of *Settled and dry* and 4 of *Getting better*. It begins an hour after the DROP's first reading and is of use after three. With its
screen off the tablet wakes for a reading every ten minutes, for as long as the DROP is about. Air in a house or a tent is warmer and drier than the weather's: it goes
best by a DROP that hangs outside in the shade. One that is carried up or down a hill is found out by how fast the pressure goes, and that is left out of it.

**What the radar shows is not all seen by a radar**, and it says so of every moment. MetService's radars look every 7½ minutes, but it
gives others a free picture only about once an hour, a quarter of an hour after it was taken. The tablet finds out which of RainViewer's times, one every ten minutes,
bring something new: those are the real ones, dots under the slider, at the time when they were taken. From one to the next it carries the rain along with the
wind that the forecast has some 1.5 to 3 km up (850 and 700 hPa, from [Open-Meteo](https://open-meteo.com/)), a little faster or slower where the pictures say so; that is called filled in.
After the last one it goes on with the wind of the next hour, for two hours at the most and one hour from now: a prediction, good for a
front that moves on, but it can't know of showers that form or die away. For the latest there is a button to MetService's own site.

That was held against MetService's own pictures on its site, one every 7½ minutes, on 31 December 2026, a day of showers in a westerly. A real one lies within 2 km of theirs. Between two
of them the rain was within 2 km of where it was, and half an hour after the last one within 4 km. Tropo used to look for the way in the pictures alone, and there it was up to 30 km out: an hour
apart they have few showers in common, and what looks alike in them sent the rain north one hour and east the next.

With a key from [Rainbow Weather](https://developer.rainbow.ai/) the map shows their prediction from now on instead, four hours of it, from
radar and satellite. A free account has 10,000 calls a month; a view of it takes 72, and is fetched anew at most every 25 minutes while it is open.
The key is pasted in on that page. It stays on the tablet, which fetches the prediction itself, and isn't shown to anybody again.

**The ducting maps are Mr Hepburn's, and free for personal hobby use only.** His
[licence](https://www.dxinfocentre.com/licence.htm) doesn't want them put up anywhere else, apps included. So Tropo Tab has none of them
in it, and this part is off until you switch it on, under **More > Weather pages**. Then your own tablet fetches them from his site for you, twice a day at the
most, as you would by opening his page; keeps what his page shows that day and nothing older; and shows them in its own window
alone, not to a phone or a computer that it lets in. If you make something of this app that others use, ask him first.

### The fishing almanac

**Fishing**, on the bar beside Weather, has how good a day is, one fish to five, and its best times, each with the wind and the swell then; a month at a time to pick a day from; what is
caught in that month on eight stretches of the Coromandel's and the Bay of Plenty's coast, each fish with a photo, its size and daily limits, where and how, how many come in along the
coast, and how heavy; and where nobody may fish. It is worked out on the tablet with no internet, but for the wind and the swell.

A time to fish is one when several of these fall together: first and last light, the moon overhead or underfoot, moonrise and moonset, and high or
low tide. Each counts for so much, most for the moon overhead and for the light, and fades out within an hour or two (`web/bites.js` has the numbers,
all of them); where they add up to enough the page has a time, and calls it fair, good or best.

A day has its one to five fish by where the moon is in its month first, which is what most calendars here go by: the three or four days either side of the new moon are the
best, and the two weeks round the full moon the slowest ([Geoff Thomas](https://nzherald.co.nz/lifestyle/igeoff-thomasi-fish-come-when-moons-line-up/BRWYJUAWUD6KJEIRQ2QDMDWMRI) in
the Herald, [Boating New Zealand](https://www.pressreader.com/new-zealand/boating-nz/20150701/283807147336837) of the calendars there are). Then by how its best hours fall in with first and last
light, and by how big its tides are, so that a day is as good on one coast as on the other. Over 2027 at Whitianga that makes 40 days of five fish and 38 of one. Calendars
from overseas often have the full moon among the best days too.

**How much to make of it:** the moon does make a difference, and a small one. In a University of Auckland study of 5,032 snapper trips
([the Herald's account](https://nzherald.co.nz/nz/oudoors-study-throws-light-on-moon-factor/W5XOTDS5DJB2G6SYPSUAMLH764)) it was real and very small, and in
[one of 1997](https://int-res.com/abstracts/meps/v151/p219-224) it told no more than 2 % of what made one catch better than another. The time of the year did more: late March and late November were best, August and
September worst, and the months of the snapper here go by that, but that it is never out of season: two fifths of what boats take in the Bay of Plenty come home between May and
September. So each time has the wind and the
swell beside it, in another colour from 20 knots or 2 m on.

**The sums were checked** in December 2026. Sunrise, sunset, first and last light, moonrise, moonset and the moon overhead and underfoot, for 2026 to
2029 at Whitianga, Tauranga and Waihau Bay, are all within 7 seconds of what NASA's planetary ephemeris (DE421) gives. The tides at Tauranga are within 2½ minutes and
8 cm of the tables that LINZ prints, for 2027 and for a month of 2028 that had no part in fitting them. Two days of fishing times that others have published
come out alike to a few minutes. What nobody can check that way is how much a fish cares.

**What one may keep** is MPI's: the [Fisheries (Recreational Management Controls) Notice (No. 2) 2026](https://www.mpi.govt.nz/dmsdocument/72810-Fisheries-Recreational-Management-Controls-Notice-No.2-2026),
in force since 1 November 2026, for the coast as far as Cape Runaway, and what is another past it. All fish count in the 20 a day but
[baitfish and eels](https://www.mpi.govt.nz/dmsdocument/7275/direct). The law goes by length and by number; it has no weights. `tests/test_fish.py` has the notice's numbers a second time, and compares. When a new
notice comes, both are to be changed, and the date that the page shows.

**How heavy a fish is**: what people kept in 2022-23 weighed on the whole, and what a fish of a given length weighs, are from
[Fisheries New Zealand's survey](https://www.mpi.govt.nz/dmsdocument/64284-FAR-202428-Mean-weight-estimates-for-recreational-fisheries-in-2022-23) (kingfish by length: their
[stock report](https://fs.fish.govt.nz/Doc/25202/39%20KIN%202022.pdf.ashx)); the heaviest are the [records](https://mbgfc.co.nz/records/) of Whitianga's club.

**Each fish goes by its most common name**, one that anybody fishing here would use; swordfish and hāpuku have a second beside it (broadbill, groper) because people say both. Each has a photograph, never a drawing: free ones of Wikimedia Commons, cut to the fish, and under the large one whose it is
and its licence. [THIRD-PARTY.md](THIRD-PARTY.md#the-photographs-of-the-fish) lists them all.

**What is caught where, and when** (`web/fish.json`) is put together by hand, and was gone through again on 30 December 2026. It is from

- the New Zealand Sport Fishing Council's [yearbooks](https://www.nzsportfishing.co.nz/nzsfc-yearbooks-previous-years/): what each club weighed and tagged in 2020-21 and from 2022-23 to 2025-26. The page
  has it by place: an average season, the leanest and the best. A club's boats go far: most southern bluefin tuna are from off Waihau Bay, whoever weighs them;
- Tauranga Sport Fishing Club's lists of all its catches, with the day and the place of each ([2025-26](https://www.tsfc.co.nz/wp-content/uploads/2026/07/Full-Catch-25-26.pdf),
  [2024-25](https://www.tsfc.co.nz/wp-content/uploads/2025/06/full-catch-24-25-1.pdf), 2022-23 and 2020-21): 1,167 of these nineteen fish, 994 of them with a place. The months of the game fish go by these first,
  and so does what there is at Mayor Island;
- Fisheries New Zealand's [count at the boat ramps](https://fs.fish.govt.nz/Doc/24707/FAR-2019-23-Aerial-access-survey-recreational-FMA1.pdf.ashx) on 47 days of 2017-18, what 12,324 people at six of them had brought home, and
  [another](https://fs.fish.govt.nz/Doc/24051/FAR-2016-30-Access-point-survey-Western-Bay-of-Plenty%20(1).pdf.ashx) of 2010 to 2012: which of them has the most snapper, kahawai, trevally, tarakihi and gurnard, and that none of the five is ever out of season;
- its reports on gamefish tagging ([to June 2025](https://fs.fish.govt.nz/Doc/26186/FAR-2025-53-New-Zealand-billfish-and-gamefish-tagging-2022-23-to-2024-25.pdf.ashx),
  [1975 to 2014](https://fs.fish.govt.nz/Doc/24040/FAR-2016-24-Gamefish-tagging-synthesis.pdf.ashx)), on
  [southern bluefin tuna](https://fs.fish.govt.nz/Doc/26187/FAR-2025-52-Recreational-harvest-southern-bluefin-tuna-New-Zealand-2024-25.pdf.ashx) and on
  [who fishes for what](https://fs.fish.govt.nz/Doc/16536/REC%202004_02%20Characterisation%20of%20recreational%20gamefisheries.pdf.ashx), and its [field guide](https://fs.fish.govt.nz/Doc/22896/AEBR_69.pdf.ashx) for how deep they live;
- the Mercury Bay Game Fishing Club's [catch of 2024-25](https://mbgfc.co.nz/wp-content/uploads/2026/03/LOWRES-MBGFC-2025-COMPLETE.pdf), what charter boats go for, and what people who fish there have written in NZ Fishing News, of
  [Tauranga](https://www.fishing.net.nz/fishing-destinations/new-zealand/bay-of-plenty-east-cape/fishing-the-bay-of-plenty-new-zealand/),
  [Mayor Island](https://www.fishing.net.nz/fishing-destinations/new-zealand/bay-of-plenty-east-cape/a-fishers-guide-to-mayor-island/),
  [White Island](https://www.fishing.net.nz/fishing-destinations/new-zealand/bay-of-plenty-east-cape/white-island-bay-of-plenty/) and
  [the top of the Coromandel](https://www.fishing.net.nz/fishing-destinations/new-zealand/coromandel-waikato/fishing-in-the-top-of-the-coromandel/).

It is a guide, not a count. A game fish is what a place is known for from about 20 a season at its clubs, there often from about five, and "at times" with fewer; the months are a judgement too, from when they were
caught. No public data has everybody's catches by the spot, and one year is not like the next: Whitianga's club had 6 yellowfin in 2023-24 and 242 in 2024-25. The places **closed to fishing** are those that were found for that coast in December 2026, among them the High Protection Areas at Cape Colville, the Aldermen
Islands and Slipper Island ([the Act](https://legislation.govt.nz/act/public/2025/54/en/latest/), in force since 25 October 2025). It is not every rule, and rules change: the page has a
button to MPI's. The nights of the moon are Ngāti Kahungunu's, from Elsdon Best (1922), as on
[Te Ara](https://teara.govt.nz/en/maramataka-the-lunar-calendar/page-2); other iwi have their own. The first of them is always the new moon's day and the sixteenth, Rākau-nui, the full
moon's; the rest are told evenly between those.

## Screenshots and recordings of the screen

The button at the top right of every page has both: **Screenshot**, and **Record the screen**, with your voice or without. While it records, the button is a red clock; a tap on it stops. A
recording goes on whatever is on the screen, the web browser and the 3D map too. Android asks each time whether the screen may be recorded, and no app can answer that for you. What was taken stays
in Tropo, where you can play it, delete it, or save it to Downloads, to attach it on a web page or copy it to a computer. Only the tablet itself gets to see it, not another device that has the panel
open. (Android's own menu, when you hold the power button, has a Screenshot of its own. No app can add to that menu.)

## Sounds

Everything that is tapped has its sound, by what it is: a button, the main button, a tab, a switch turned on or off, a fold-out, a slider that ticks its way along, a button that can't be used just now. The
pages on the bar each have a note of their own. What comes of it has one too: that something worked or didn't, was sent, saved, deleted or photographed, or that a long job is finished. So has what comes by
itself: a message by radio, one in Tropo Chat, an email and a voice memo each sound different; a radio, the Kestrel and the GPS are heard to come and go. With the screen off only messages and pictures are.
A solar storm that could disrupt GPS sounds a freight lift's buzzer, four times, as its warning comes up, and again each minute until that is closed.

**More > Sounds** turns the taps, the messages and results, or the warnings off, each by itself, sets how loud the first two are, and lets you listen to every one of them. Warnings have the tablet's volume
for alarms.

**None of it goes out on the air.** A radio's audio cable is in the headset jack (or on a USB sound card), and with VOX any sound that goes in there keys the radio. So with something plugged in there taps are
silent, and the rest comes out of the tablet's own speaker only: silence is played first, until Android says where it goes, and the sound itself only if that is the speaker. While something is being sent
through that cable nothing sounds at all, and what was still sounding is stopped before the sending begins. Android's own clicks and alarms, which it plays into a cable as well, are off in Tropo's
windows for the same reason, and on a tablet that is Tropo's they are off in the web browser too while a cable is in. While you record a memo it is silent as well. The sounds were made with [ElevenLabs](https://elevenlabs.io), then cut, tuned to one another and evened out by hand (`tools/sounds.py`). The solar storm's buzzer is that program's own, made from nothing.

## Claude

**More > Claude** has two things. **Open Claude** opens [claude.ai](https://claude.ai) in the tablet's web browser, where you sign in with your own account, as on any other device. Claude's own app comes
from Google Play, which a tablet with Tropo OS hasn't got; on a tablet that has it, that opens instead. Tropo sees nothing of either.

**Let Claude in** lets Claude work this tablet from your computer, for half an hour, an hour or three:

1. Put the computer and the tablet on the same Wi-Fi. The computer needs Chrome with [the Claude extension](https://support.claude.com/en/articles/12012173-get-started-with-claude-in-chrome), signed in to the account that you chat with.
2. Turn **Let Claude in** on. The tablet shows an address and a code. Open the address in Chrome, and type the code yourself.
3. In your chat with Claude, give it that address and say what you would like done. It doesn't need the code: the browser that you typed it in is let in, every tab of it.

Claude works in Tropo's own page there, by the same buttons as you. What it may do is less, and the tablet decides, whatever the page in the browser says (`claude.py`):

- It sees the pages, and your position on them. **Messages, mail and voice memos**, **pictures**, and **this tablet's screen** have a switch each, and are off to begin with. The screen is Tropo's own window
  only: while the web browser or Android's settings are in front there is no picture at all.
- Before anything is changed, a box comes up over whatever page is open on the tablet, with what Claude wants to do and all of what it would send. What goes on the air, deletes, writes to a radio, uses the
  camera or switches something off is asked about **every time**. Ordinary changes, such as a place put on the map, you can allow until it is out. No answer in a minute is a no.
- It can't get at the tablet's Wi-Fi, keys and passwords, or pairing a radio, and it can't answer its own questions, stay longer, or switch on more for itself. Stopping a radio that is sending needs no asking.
- A line over every page says that it is in, with **Stop** on it. Stopped, or with its time up, it is out at once, and the next time has a new code. The page lists what it did, and what you said to it.

It can have the tablet show the page that it is looking at, too. The window and the tablet talk over your own Wi-Fi, without encryption, as with **Other devices**, and nothing is opened to the internet. What Claude
looks at goes to Anthropic, as anything else does that you show it in a chat. A browser that was let in under **Other devices** is another matter: that can do everything that you can, so have Claude use its own window. Tropo isn't made by Anthropic.

## The tablet to itself

An Android tablet can be handed over to one app. Tropo Tab then is its home screen, there from the moment it starts, with nothing
else to get to; it has pages of its own for the Wi-Fi, the screen and sound, the clock and the power (under More), and puts its
updates in without asking. [Tropo OS](os/README.md) does this by itself. On another tablet, with Tropo Tab installed and every account
taken off it, a computer does it:

```
adb shell dpm set-device-owner io.github.cheeseoverdose.tropotab/tropo.tab.Owner
```

You can hold it by its edge. To Android a thumb that rests on the glass is a finger like any other: the next one is a second finger, which presses nothing on a page, and the screen isn't turned until the
thumb has gone. So a finger that has kept still at the edge for half a second, or anywhere for five, counts no more once another one comes down (`Grip.java`), on any tablet; and with Tropo OS, where Android still
hasn't turned the screen after a good second, Tropo does (`Tilt.java`).

**If the screen stops answering**, press Home four times, quickly: the tablet restarts 20 seconds later, unless a finger is felt after all. The SM-T380's touch screen can stop like that under
LineageOS 24.0 of 8 December 2026: its driver starts the chip again after one fault, and after a second it gives up until the tablet has really slept, or is started again. A Tropo OS put on since January 2027 starts the chip
again itself, a second after each fault and each time the screen goes off ([touch.sh](os/files/product/etc/tropo/touch.sh)): press the power button twice, should it ever still be needed. An older one gets that
[from a computer, with nothing erased](os/README.md#a-newer-tropo-os-over-the-one-that-is-there). Without it, Tropo lets the tablet sleep for a moment each time the screen has gone off, with a radio connected by
Bluetooth too (`PanelService.java`); on the charger, or with a radio's cable in, it can't.

This is for Android 9 and later: an older one keeps the screen, the sound and the clock to itself. **More > Tablet > Leave
Tropo OS** undoes it. If Tropo can't start three times running, the tablet's own home screen comes back by itself.

## How it works

`tropo-pi` is a submodule, and its Python runs as it is, unchanged, on [Chaquopy](https://chaquo.com/chaquopy/)'s CPython 3.11.
What Linux gives the Pi, and Android doesn't, has a stand-in in `app/src/main/python/tropotab`:

| The Pi's | Here |
|---|---|
| systemd's services | two processes of the app: the panel (with the mail and the timers), and the bridge that has the cable; a third while it listens for SSTV (`Programs.java`, `worker.py`) |
| `/dev/ttyUSB0` | Android's USB host mode with usb-serial-for-android (`UsbPort.java`, `serialport.py`) |
| nothing: the radio says where you are | the tablet's receiver, a phone's, and which of them it is (`Gps.java`, `position.py`, `web/tab-gps.js`); and whose each day of the tracks is (`tracks.py`, `web/tab-tracks.js`) |
| BlueZ, `bleak` | Android's Bluetooth LE behind the same calls (`Ble.java`, `bleak/`) |
| nothing: a T-Beam or a T-Deck has a cable | one without it, by Bluetooth, which the bridge opens as it does a cable (`BlePort.java`, `air.py`, `web/tab-air.js`) |
| ALSA, `aplay`, `arecord` | `Sound.java`, `sound.py` |
| nothing: a Pi makes no sounds of its own | the tablet's, kept out of a radio's cable (`Sfx.java`), for what is tapped (`web/sound.js`) and for what comes of it or by itself (`web/tab-sound.js`) |
| `ffmpeg`, `c2enc`, `c2dec`, `pdftoppm` | Android's decoders and PDF pages, the filters and Codec 2 in C (`Media.java`, `cpp/tropotab.c`, `proc.py`) |
| the camera programs | `Cam.java`, `camera.py` |
| nothing | the door: only the app's own window, or a device with the code, gets an answer (`door.py`); and another for Claude, with its own rules and the questions to you (`claude.py`, `web/tab-claude.js`) |

The page is the Pi's too: `page.py` puts "the tablet" where it says "the Pi" and gives its colours names, `web/panel.diff` writes most of its words anew and puts the pages
under More in three groups, and `web/tab.js` and `web/tab.css` add the tablet's own cards and [its look](#how-it-looks). To change the page's words:
`tools/page_diff.py take page.html` writes it out as the tablet has it, and once that is edited `tools/page_diff.py make page.html` makes the diff of it. `web/tab-unit.js` is the switch between the radios: whose each page is stands in a table
at its top, and another radio is a line there. `web/tab-weather.js` is the Weather tab, with `web/tab-today.js` for its first page and `web/tab-front.js` for what of it is on the Summary, `web/tab-field.js` for the maps of the wind and the sea
(`tab-wind.js` and `tab-sea.js` say what is on them), `web/tab-rain.js` for the radar and `web/tab-fish.js` for the almanac (`web/bites.js` has its sums); `weather.py` and `fields.py` are what it asks of the internet, `web/sunmoon.js` works out the sun and the moon, and
`web/tides.js` the tides, [Tropo Deck](https://github.com/cheeseoverdose/tropo-deck)'s in JavaScript; `tools/weather_data.js` makes the data
that comes with them. A change over there that `page.py` no longer finds, or under which a piece of the diff no longer fits, fails
`tests/test_words.py`; on the tablet such a piece is left out, and the Pi's words stand there.

The 3D map's page stays the Pi's as well, but for its drawing. The Pi leaves that to the chip of the phone that looks at it,
which works every dot of every picture out from the heights, the light and the lines; the tablet's (an Adreno 308) is a fraction of
one of those. So here `web/sea3d-light.js` takes the place of that part: it has the Pi's own program paint a square of the ground
once, light and colours and all, in small steps between pictures, and a picture is then only those paintings laid over a coarser
mesh, with the depth lines drawn from the heights. Colours changed in Layers paint them afresh. `tests/test_page.py` holds the two
pictures against each other. What is worked out of a square when it comes in is there twice: in the Pi's JavaScript, and in C for the
browser (`tools/sea3d/reader.c`, WebAssembly), which takes a fifth of the time and comes to the same. `tools/sea3d/build.sh` makes
`web/sea3d-wasm.js` of it; the tests say so when that has been forgotten.

Where the biggest maps are is `tropotab/shelf.py`'s affair. On a card they are in the folder that Android gives the app there, which it may write in without asking. Each is copied, read back from the card and held against what was
written, and only then taken off the tablet; a card that is too small or forgets what it is given is found out that way. With the card out its maps are gone and nothing fetches them a second time.

The ground by laser is more squares of that map, finer than its own. `tools/ground/make.py` makes them of LINZ's LiDAR (a height of the bare ground every metre), and they lie beside the map on
[its branch](https://github.com/cheeseoverdose/tropo-pi/tree/map-3d), in `ground/`. What stands on that ground is in packs of its own, a byte to a cell, of LINZ's other set of heights from the same flights (what the laser met first), less the ground. The tablet puts each into its square's picture as a chunk of its own, so that there is one file to ask for, and `web/sea3d-reader.js`, or the C beside it, adds it to the ground while it reads the square. `tropotab/ground.py` fetches them by the app's own list (`ground.json`: the commit, and every file's SHA-256) and gives them out in the
place of the map's where both have one, so the page sees one map; the Pi's stays as it is. `web/sea3d-ground.js` lays the photos on them: the web map's tiles under a square go side by side into one picture, and from that onto the
square's own cells while it is painted. To add another place: run the tool, push the folder to that branch, and make the list again (`make.py ground --list COMMIT`).

Which of what stands there is a building and which a tree LINZ's grids don't say, but the laser's own points do: each of them says what it lay on. `tools/ground/points.py` fetches those of Hamilton (November 2023, the
newest there are, 24 to a square metre, 42 GB) from OpenTopography and puts them on the map's grid, and `tools/ground/finer.py` makes two things of that and the heights of November 2025. One is a small file beside each
pack of what stands on the ground, a byte to a cell: a tree, a building, or a roof that a tree hangs over, and how high that is. The other is squares of half a metre to a cell, a level before the map's first. What has been
built, pulled down or grown between the two flights is as it was in 2025. Without the laser's ground (**LiDAR** off) a square's heights are run smoothly through those that the map has every 32 m, while it is read.

Hamilton close up is two lists in one (`closer.json`), and `tropotab/closer.py`'s affair. The half-metre squares lie on that same branch, in `closer/`. The photos are too much for a branch: they are in
[a release of their own](https://github.com/cheeseoverdose/tropo-tab/releases/tag/hamilton-photos) of this repository, which the workflow **Photos** makes on GitHub's computers, by hand only (`tools/photos/make.py`): LINZ's
photos, 5 cm to a dot, laid on the web map's grid and cut into the same files of tiles that the T-Deck's map builder makes, zooms 16 to 21. That release is marked as a try-out, so that it is never taken for the newest version
of the app. In the 3D map a part of a square gets a picture of its own where the photos have more than the square's picture can show: a quarter of it, a quarter of that, and once more.

The flat maps, on the GPS and the APRS page, are the Pi's `map.js` with their drawing taken over in the same way. It draws every name, every
photo and what is new of the ground afresh for each picture, on the page's own thread, and has the browser stroke a square's contour
lines one by one. `web/map-fast.js` leaves the pictures to the chip, which only lays squares and photos where they go. Two workers
(`web/map-worker.js`) make those meanwhile: a square in C (`tools/map/map.c`, a tenth of the time), a sea-floor tile as it lies on the
T-Deck's card made into a picture there and not by the panel in Python, and the names, tracks and pins by the Pi's own code, as one picture
that moves with the map until the next is there. The nearest come first, and until a square is there the same place from another zoom
stands in for it. `tests/test_map.py` holds the two maps against each other in every layer; a browser that can't do it has the Pi's.

What the topo map has here and the Pi's hasn't is in a file of its own, 21 MB, made on a computer. `tools/topo/fetch.py` gets it all from public map services: LINZ's coastline,
rivers, lakes and roads, and what grew where in the summer of 2023/24 from the Land Cover Database. `tools/topo/detail.py` leaves out the points that nobody would miss (a shore moves by 5 m at the
most), cuts the whole of it into cells of 8 km, and of 64 km for further out, and says how the file is laid out. It comes with the app as `assets/north-island.twd` and is read where it
lies in there (`tropotab/detail.py`): the workers ask for the cells a square is in and draw them in C. What two areas or two cells have in common is one line in both, so nothing shows
where they meet: a line round the bush is where the bush ends.

How deep the sea is has a file of the same kind to itself, `assets/sea-depths.twd`, because what it is made from may not all be sold (see [below](#licence)). `tools/topo/depths.py` lays LINZ's surveys by ship
and by laser over one another at every 8 m, with NIWA's estimates between them, and makes areas of so many metres out of that, and lines: whole ones where there was a survey, dashes where it
is an estimate or, round Slipper Island and the Aldermen, from satellite and aerial photos. The names of bays, reefs, rocks and points come with it, and the pinnacles that the 3D map lists, each with its depth. It is not for navigation, and the map says so.

DOC's tracks and huts are the third file, `assets/tracks.twd`. DOC publishes its tracks twice: a list that is kept up to date, with which are open, whose lines have a point every 90 m and are up to 10 m off;
and an older one with a point every 13 m. `tools/topo/tracks.py` takes which there are, and whether they are open, from the first, and how each goes from the second, where the two agree. Without the file the map
has the tracks of the radio's own map.

The contour lines are drawn from heights. The Pi's file of them, which is the one for the radio too, has one every 32 m within 2 km of the tracks on the radio's map and every 160 m elsewhere, because a radio has
room for no more. The tablet's own, `assets/heights.topo`, is of the same kind and from the same heights of LINZ's, with one every 32 m within 4 km of all of DOC's tracks: as much as there is on the screen beside a
track when it is looked at from close by.

`tests/test_topo.py` does all of it with an island that isn't there. To make the four files anew, the last with the radio's firmware beside it:

```
pip install numpy "shapely>=2.1" scipy contourpy rasterio pillow
python3 tools/topo/fetch.py mapdata && python3 tools/topo/detail.py mapdata app/src/main/assets/north-island.twd
git clone --depth 1 --branch map-3d https://github.com/cheeseoverdose/tropo-pi seafloor
python3 tools/topo/depths.py --fetch mapdata
python3 tools/topo/depths.py mapdata seafloor/coromandel-to-tauranga app/src/main/assets/sea-depths.twd
python3 tools/topo/tracks.py --fetch docdata && python3 tools/topo/tracks.py docdata app/src/main/assets/tracks.twd
make -C ../tropo/tests/host topoTool && python3 tools/topo/tracks.py --near docdata near.csv && ../tropo/tests/host/topoTool near >> near.csv
python3 ../tropo/tools/gen_topo.py --near near.csv --radius 4000 --out app/src/main/assets/heights.topo
```

To take a newer Tropo Pi: `git -C tropo-pi pull origin main`, run the tests, commit.

### How it looks

The colours are at the top of `web/tab.css`, each with a name for what it is for, and nothing else says a colour outright that has a use:

- **What is read, what is pressed and what is chosen look different.** A card holds what is read. A button has a face and an edge. A choice is made in a darker well, with what is chosen filled and
  ringed; tabs are one well for all of them, the open one filled and underlined. The one thing that matters most on a page is in green, and what can't be undone in red. What can't be pressed now has no face, only its outline, and is still readable.
- **Words stand out from what is behind them**: 4.5 to 1 everywhere, which is what the web's own rules ask, and 7 to 1 for most of it, which a screen in daylight needs. The smallest are 12.5 px.
- **What a finger presses is 44 px high at the least**, some 7 mm on the tablet, and most of it 48 or more.
- **Good, watch and bad** are green, amber and red that colour-blind eyes tell apart too, and never the only sign: a word stands with each.

`tests/test_look.py` measures all of that on every page, upright and on its side. The 3D map is a page of its own and has the same look from `web/sea3d.css`.

### Building

GitHub builds it on every push to `main` ([build.yml](.github/workflows/build.yml)), tries it, and publishes it as a release.
On a computer: a JDK 17, the Android SDK, Python 3.11, and

```
git clone --recurse-submodules https://github.com/cheeseoverdose/tropo-tab && cd tropo-tab
./gradlew :app:assembleDebug
```

The releases are signed with one key, which the workflow made for itself and keeps in a draft release, "signing-key", that only
those who may push here can see. Don't delete it, and keep a copy: an app signed with another key can't update the one that is
installed.

### Trying it without a tablet

```
cmake -S app/src/main/cpp -B build/native -G Ninja && cmake --build build/native
pip install --no-deps -r requirements.txt
make -C ../tropo/tests/host cpsSim navSim          # RadioFoundry's simulated radio, from a Tropo checkout
python3 tests/run_here.py --firmware ../tropo      # the page, at the address it prints
```

| Test | What it does |
|---|---|
| `tests/test_tab.py` | all of the app's Python running as on the tablet, with a pretend tablet and the simulated radio |
| `tests/pi_suite.py` | Tropo Pi's own tests, on the stand-ins |
| `tests/test_words.py` | that nothing on the page still says "the Pi" |
| `tests/test_page.py` | the page in Chrome, as a finger uses it: the bar, the camera, Tropo Chat with a pretend P4, a T-Deck's card loaded and both its maps then on the map, the 3D map against the Pi's picture of it, its reading in C against the Pi's |
| `tests/test_shelf.py` | the biggest maps on a memory card: moved, used from there, the card out and in again, one that is too small, one that forgets, one pulled out half way, and one written on a computer |
| `tests/test_ground.py` | the ground by laser in the 3D map: fetched, damaged on the way, fetched again, and put into the map, with a house on it; the map opening where you are and going with you; photos whose colours say where on Earth they are, each lying within a cell or two of there at every size of cell, and the closest ones within a tenth of a metre; and what is seen without photos |
| `tests/test_closer.py` | Hamilton close up, with a made-up town: fetched from a pretend GitHub that breaks off, is busy and damages a file, on from where it was; stopped and removed; and in both maps every dot of the closest photos where it belongs |
| `tests/test_look.py` | how all the pages look, measured, upright and on their side: every word against what is behind it, how large what one presses is, nothing wider than the screen, and the colours that say good, watch and bad as colour-blind eyes see them |
| `tests/test_map.py` | the flat maps as the tablet draws them against the Pi's own drawing, near and far in every layer; photos that go closer in one part than in the rest; dragged, pinched, the chip taken away and given back; and the C by itself, against the JavaScript and the Python it takes the place of |
| `tests/test_topo.py` | the topo map's streams, bush, roads and lakes, from what pretend map services give to what is seen: all of it there, no line where two cells meet, the names along the rivers; how deep the sea is, in the same way; DOC's two lists of tracks put together, and the tracks as drawn, open and closed; that the heights are fine round each of them; and the map without them |
| `tests/test_position.py` | where you are when no radio says: the tablet's own receiver, a phone's sentences over a network, and which goes first |
| `tests/test_weather.py` | the tides against LINZ's own tables, and all that is asked of NOAA, RainViewer, Rainbow Weather, NASA and the DX Info Centre, of pretend ones (`pretend_weather.py`) that answer as those do; and in `rain_try.js` how the radar's pictures are worked on |
| `tests/test_fields.py` | the same for the wind, the sea and the algae; and the sun and the moon against an almanac. `test_page.py` goes through the Weather tab itself with all of them: the colours, the arrows and the numbers are held against the weather that was pretended |
| `tests/test_foretell.py` | what the Kestrel by itself says of the weather: each of its judgments from readings that mean that; the air's own daily tide, a DROP carried up a hill, gaps |
| `tests/test_claude.py` | Claude let in, with a made-up one at the door: what it can't see or do, each of its questions with a yes, a no and no answer, and that nothing that comes that way can answer for you; every request that there is has its own words for whoever is asked. `test_page.py` has the box itself, under a finger |
| `tests/test_boards.py` | Tropo put on a T-Beam, a T-Deck, a T-Display P4 and a T3-S3: a pretend board with a flash, the first time, again, the wrong one, a cable that fails or is slow; the writing also by the ESP32-S3's and the ESP32-P4's own ROM, in Espressif's emulator |
| `tests/test_air.py` | a T-Beam and a T-Deck by Bluetooth, in Chrome with pretend ones: paired by one press and by their codes, away and back, the cable in and out, off, forgotten; both of them paired, and the one that is about used |
| `tests/test_tracks.py` | the tracks of a T-Deck, a T-Display P4 and a T-Beam, copied from pretend ones by cable and by Bluetooth: each with its own days, a day on the map, what is said while one is copied and once the radio has gone |
| `tests/test_unit.py` | the switch between the radios, in Chrome: each one's pages and no other's, plugged in, swapped and unplugged, nothing of a radio with none there, and a T-Beam Supreme's, a T-Deck's, a T-Display P4's and a relay's settings, and the first three's messages, through the page |
| `tests/on_device.py` | the app itself, on an emulator |
| `tests/on_own.py` | Tropo with the tablet to itself, on an emulator; with `--os`, Tropo OS from its first start; with `--kestrel` and `--tbeam`, those two by the emulator's Bluetooth; with `--turn`, turned and held by the edge of its glass, by fingers on the emulator's own |
| `tests/test_install.py` | Tropo OS's installer, against a pretend tablet |
| `tests/check_os.py`, `os/try_recovery.sh` | Tropo OS's package; put on the real LineageOS by its own recovery's programs |

## What has been tried

- **On a computer**: Tropo Pi's own tests on the stand-ins, and the app's own, with a pretend tablet and RadioFoundry's simulated
  radio on the cable: the radio's GPS copied, a codeplug backed up, edited and written, firmware installed, a picture sent out
  of the headset jack and received back, maps loaded from a T-Deck's card, an update of the app. And with a T-Beam Supreme, a T-Deck,
  a T-Display P4 and a relay on a T3-S3 on the cable: Tropo Pi's stand-ins for them, and the radios' own firmware run on a computer.
- **The app itself on Android emulators** with the tablet's screen (7.1, 8.1, 9, 11, 14 and 17; on 11 and 17 the same ARM code that the
  tablet runs), with the simulated radio over the network in the cable's place: all of that again but the headset jack and the
  update, with Tropo's newest build fetched from GitHub and installed on the simulated radio, and every page photographed in
  Android's own browser part, the 3D map too. `Build` does Android 9 and 11 for every version, and starts there the very
  file that goes to the tablet; the others when it is started by hand.
- **Claude let in**, on an emulator with Android 14: in by its code, its question on the page and a yes to that, and a picture of Tropo's own window but none of Android's settings.
- **Tropo with the tablet to itself**, on emulators with Android 9 and 17: taken, held against every button and other apps, its own
  pages, its own updates, restarted, ended over and over, and given back; on 17 also turned at every awkward moment, and held by the edge of its glass. [Tropo OS](os/README.md#what-has-been-tried) has its own list.

- **On a real SM-T380 from New Zealand** (28 December 2026), with Tropo OS: installed, started, on the Wi-Fi, its maps opened, a
  T-Deck's card read, and a DM-32UV on its programming cable, by an adapter: the tablet finds the radio and has its GPS. A day
  later the rain radar too, with a key of Rainbow Weather's. What came to light there is mended since: the card's maps were on the tablet
  but not shown, the 3D sea floor was too slow to use, and what the camera sees came in stripes.
- **A Kestrel DROP** that isn't there, on the air of an emulator with Android 17 (`tests/pretend_drop.py`): found within seconds, read, lost,
  found again, with the screen off too.
- **A T-Beam Supreme by Bluetooth**, on the same air (`tests/pretend_tbeam.py`): its firmware's own code on its own Bluetooth stack, built for a computer.
  Heard, a wrong code refused, paired, its settings read and changed, its track copied; its Bluetooth off and on, its power gone and back, with the screen off too; and
  GitHub's newest firmware sent to it, with a break in the middle.

**Not yet**: a memory card for the biggest maps in the real tablet (in a simulated one, with Android 14, it was: moved there in a minute, used, out and in again, and photos on it that a computer had written). Its sounds on the real tablet, and with a radio's audio cable in its headset jack: what keeps them out of it was tried on a pretended Android (`tests/sfx`), which behaves as badly as Android might. Star fix under a real sky, and how long a look the SM-T380's cameras allow. The Weather tab's wind, sea, algae, satellite and ducting maps from the real services, which can't be reached from where this was written:
they were built from what those say of themselves, and tried with pretend ones. Nor writing to a real radio (a codeplug, firmware), a real T-Beam Supreme or T-Deck (on the cable or by Bluetooth), T-Display P4 or T3-S3, the headset jack or a real Kestrel.
Back the codeplug up before the first one is written, and leave installing firmware to the Pi or RadioFoundry's web page
until that has been tried.

## Licence

MIT ([LICENSE](LICENSE)). What else is in the app, and under which licences: [THIRD-PARTY.md](THIRD-PARTY.md).

One of those doesn't let everything be done with it: the depths of the sea on the topo map (`app/src/main/assets/sea-depths.twd`) are partly made from grids that NIWA gives out for use without charge
and not for sale. An app that is sold has to be built without that file; the map does without it, and has everything else.
