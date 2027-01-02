# Tropo OS

A whole operating system for one tablet, the **Samsung Galaxy Tab A 8.0 of 2017 (SM-T380, Wi-Fi, 16 GB)**: switched on, it starts
into Tropo, and there is nothing else on it to get to. No Samsung, no Google, no home screen, no lock screen.

It is [LineageOS](https://lineageos.org) 24 (Android 17) in place of Samsung's Android 9, as
[CitizenEldon makes it for this tablet](https://github.com/CitizenEldon/lineageos-sm-t380), with Tropo put into it:

- [Tropo Tab](../README.md) in the system's own place, and the tablet its own: it is what starts, and Android keeps everything
  else out of the way.
- **Its own pages for the tablet**, under More: Wi-Fi and Bluetooth, screen and sound, the clock (from the internet, or from the
  radio's GPS away from it), battery, restart and switch off.
- The radio's cable is Tropo's as soon as it is plugged in, without Android asking.
- Tropo's updates go in by themselves when you press Update.
- Its own start-up picture. (Samsung's logo still comes first: that part of the tablet isn't touched.)

> **This is at your own risk**, and more so than the app: see [DISCLAIMER.md](../DISCLAIMER.md). A tablet can end up unable to start
> when something goes wrong half way. No warranty, from anybody.

## Before you decide

- **Everything on the tablet is erased.**
- **Samsung's Knox flag is set for good.** Samsung's own secure apps won't run on it again, not even with Samsung's Android back.
- It won't check at start-up whether its software was changed by somebody else, as a tablet does when it is new. There is no
  lock screen either: who holds the tablet has it.
- **It has been on one real tablet**, on 28 December 2026. What has been tried, and how, is [at the end](#what-has-been-tried).
- **The LineageOS under it is one person's**, tried on one tablet, bought in the United States. By its own
  [notes](https://github.com/CitizenEldon/lineageos-sm-t380/blob/main/docs/RELEASE-NOTES.md) screen, touch, Wi-Fi, Bluetooth, GPS,
  cameras, speaker, headphones, memory card and sleep work. Two things that Tropo needs were never tried there: **a USB device other
  than a drive** (the radio's cable), and **the microphone of a headset** (hearing a radio through the APRS-K1 cable; sending through
  it is only the headphones' side).
- Without Tropo OS there is always the app by itself, on Samsung's Android, with nothing erased.

## What the tablet has to be

The installer checks all of this before it writes anything:

| | Has to be | Where it says so |
|---|---|---|
| Model | **SM-T380** | Settings > About tablet |
| Bootloader | **T380DXS4CUD3** | the end of the build number, Settings > About tablet > Software information. [An older one](#an-older-version-of-samsungs-software) can be brought up to it |
| Android | 9 | the same page |
| Board revision | 5 | only a computer can ask it |
| Storage | 16 GB | |

To have only that looked at, with nothing changed on the tablet, start the installer (below) with `--check` at the end.

### An older version of Samsung's software

Samsung's own updates bring it up to T380DXS4CUD3: **Settings > Software update > Download and install**, one after another, until the
build number ends in that. If the tablet says that it is up to date before that, Samsung's
[Smart Switch](https://www.samsung.com/nz/apps/smart-switch/) on a Windows or Mac computer can update it too. There's no going back to an
older version afterwards; Tropo Tab, the app by itself, runs on all of them.

Where the tablet was sold decides where its updates end ([SamFrew's list](https://samfrew.com/devices/galaxy-tab-a-8-0-2017/sm-t380)).
T380DXS4CUD3 is the last one in New Zealand, Australia, North America, Singapore, Hong Kong and most of Europe. In Germany, Switzerland
and Luxembourg they end at Android 8.1, and in Latin America and South Korea at a newer version, which this LineageOS wasn't made for.

## Putting it on

First copy off what you want to keep, and **have Samsung's own software on the computer** ([the way back](#the-way-back)): should the
installation fail once the tablet is erased, it may be all that brings it back to life. Take the memory card out until it is done.

You need the tablet charged to half or more, its USB-C cable (one that carries data), a computer, and about half an hour. **A
Raspberry Pi is the easiest computer for it**: it needs no drivers. Any other Linux computer is as good. Windows works too, with two
drivers and Samsung's own Odin. Where the computer has black USB ports and blue ones, take a black one.

**On a Raspberry Pi** (or Debian, Ubuntu), in a terminal:

```
curl -fLO https://github.com/cheeseoverdose/tropo-tab/releases/latest/download/tropo-os-install.py
sudo python3 tropo-os-install.py --check
sudo python3 tropo-os-install.py
```

The first of the two only looks at the tablet, and the second puts Tropo OS on it. The Pi that Tropo Pi runs on will do: its bridge to
the radio, which talks to every serial port it finds, is paused until the installer ends. Where the system has an old Heimdall
(Debian 12's and Raspberry Pi OS Bookworm's is one of 2017), the installer makes the newer one that a tablet like this has been
written to with, and asks before it installs what that takes.

**On Windows**, with [Python](https://www.python.org/downloads/) there: fetch `tropo-os-install.py` from the newest
[release](../../../releases), open a command window in the folder it is in, and `python tropo-os-install.py`. Windows also needs
[Samsung's USB driver](https://developer.samsung.com/android-usb-driver), [Google's](https://developer.android.com/studio/run/win-usb)
and Odin; the installer says where each comes in.

It takes you through eleven steps, does the computer's part, and says what to press on the tablet. Until step 6 nothing on the tablet
has changed. Stopped, it goes on from where it was when it is started again.

### A newer Tropo OS over the one that is there

The app updates itself. The few things of Tropo's in the tablet's system don't, and seldom need to (January 2027: the touch screen that stopped answering). The newest goes over them from the same computer, in ten
minutes, and **nothing is erased**: fetch the newest `tropo-os-install.py` as above, into the same folder, and start it with `--again` at the end.

```
curl -fLO https://github.com/cheeseoverdose/tropo-tab/releases/latest/download/tropo-os-install.py
sudo python3 tropo-os-install.py --again
```

On Windows: `python tropo-os-install.py --again`. By hand it is step 9 below, and then "Reboot system now". In the recovery's menu, leave "Factory reset" alone: that would erase the tablet.

### What it does, to do it by hand

1. Fetches LineageOS and its recovery from [their own release](https://github.com/CitizenEldon/lineageos-sm-t380/releases/tag/24.0-20261208),
   and `tropo-os.zip` from here, and checks their SHA-256 ([base.json](base.json)).
2. With USB debugging on, checks the tablet: `adb shell getprop ro.product.model`, `ro.bootloader`, `ro.boot.revision`.
3. You take the Google and Samsung accounts off the tablet, and switch on **OEM unlocking** in Developer options. (Samsung hides
   that switch until the tablet has been online for up to seven days.)
4. `adb reboot download`: Download Mode. Its small text has to say FRP LOCK: OFF.
5. `heimdall flash --RECOVERY recovery.img --no-reboot`. On Windows Odin does this: `recovery.tar` under AP, "Auto Reboot" off. Should it
   break off half way, go into Download Mode again and write it once more, before Samsung's Android starts.
6. Straight from there into the new recovery: hold Power + Home + Volume Down until the screen goes black, then at once Volume Up in
   place of Volume Down. If Samsung's Android starts in between, it puts its own recovery back: write it again.
7. In the recovery: **Factory reset > Format data**. This erases the tablet.
8. **Apply update > Apply from ADB**, and `adb sideload lineage-24.0-20261208-UNOFFICIAL-gta2swifi.zip`. It ends with "Install completed
   with status 0" on the tablet; should it ask "Install anyway?" for this one, say No.
9. **Apply update > Apply from ADB** once more, and `adb sideload tropo-os.zip`. The recovery doesn't know who signed this one, and
   asks "Install anyway?": **Yes**. (Should it want the recovery restarted first: yes to that too.)
10. **Reboot system now.** The first start takes 5 to 15 minutes.

## Living with it

- **Home** brings Tropo back from whatever it opened. **Back** goes back within it. **Recents** does nothing. The **power button**
  held has Restart and Power off; so has More > Tablet.
- **If the screen stops answering**, press the power button twice. If that doesn't help, press Home four times, quickly: the tablet restarts. Should even that do nothing, hold Power and Volume Down for ten
  seconds. Unplug a radio's cable first. (The driver of the touch screen in LineageOS 24.0 of 8 December 2026 gives its chip up after a second fault. A Tropo OS put on since January 2027 starts the chip again itself, after each
  fault and each time the screen goes off: [touch.sh](files/product/etc/tropo/touch.sh). An older one needs [the newest over it](#a-newer-tropo-os-over-the-one-that-is-there) for that.)
- **Files** saved are in Downloads. Plugged into a computer the tablet shows them there (its USB is set to file transfer).
- **Android's own settings** are at the end of More > Tablet, for what has no page in Tropo: a hidden Wi-Fi, a hotspot, a limit to charging.
- **Tropo's updates**: More > Tablet > Updates. They bring the app; what is in the tablet's system stays as it was put on.
- **LineageOS's updates**: Android's settings > System > Updater. Tropo OS is made to stay when LineageOS is updated (tried on its
  files, not on a tablet). An update of LineageOS that is much newer than the one above can still break something: the app's updates
  matter more.
- **Leave Tropo OS**, at the end of More > Tablet: LineageOS's own home screen and apps are there, and Tropo is an app among
  them. The same button takes it again.
- **If Tropo ever can't start**, three times running, LineageOS's own home screen comes back by itself. Tropo has the tablet again once
  it has been opened from there and works.

## The way back

To Samsung's Android 9: [the guide of the LineageOS under it](https://github.com/CitizenEldon/lineageos-sm-t380/blob/main/docs/RETURN-TO-STOCK.md).
It needs Samsung's own software for the SM-T380 and the country it was sold in (New Zealand: XNZ), T380DXS4CUD3, which the program
[Bifrost](https://github.com/zacharee/Bifrost/releases) fetches from Samsung. Have it on the computer before you begin. The three letters
for your tablet are on it, in Samsung's Android: Settings > About tablet > Software information > Service provider software version.
Everything on the tablet is erased again, and the Knox flag stays set.

## How it is made

| | |
|---|---|
| [`files/`](files) | what goes into the system partition: what starts Tropo's having the tablet ([own.sh](files/product/etc/tropo/own.sh), which does what `adb shell dpm set-device-owner` does from a computer), what starts the touch screen's chip again ([touch.sh](files/product/etc/tropo/touch.sh), the one thing here that runs as root), what the helper may do, and what keeps it all over an update of LineageOS ([70-tropo.sh](files/addon.d/70-tropo.sh)) |
| [`helper/`](helper) | a small program of the system's: the first screen of a new tablet in place of Android's set-up wizard, and switching it off |
| [`overlay/`](overlay) | the few of Android's own settings that only the system can change |
| [`bootanimation.zip`](bootanimation.zip) | the start-up picture, which [picture.py](picture.py) draws |
| [`recovery/update-binary`](recovery/update-binary) | puts it on, in the recovery: it writes beside LineageOS's files, and takes out or over only its set-up wizard, its start-up picture, and the language and time zone it comes with (New Zealand's) |
| [`pack.py`](pack.py) | makes `tropo-os.zip` of all that and the app |
| [`install.py`](install.py) | the installer for the computer |

LineageOS itself isn't in this repository or its releases: it has parts that are Samsung's and Qualcomm's. It is fetched from where its
maker publishes it. Tropo having the tablet is in the app ([Owner.java](../app/src/main/java/tropo/tab/Owner.java)), and works on
Samsung's Android too.

## What has been tried

- **The installer**: every step of it on a computer, with a pretend tablet at the other end of the cable: the right one, wrong
  ones, one with an older bootloader, and stopped half way and gone on with. The same with the real Heimdall, on both of the Debians that
  a Raspberry Pi can have, and a pretend Download Mode that answers as Heimdall's source says Samsung's does: what arrives there is
  the recovery, whole, in the right place and nowhere else. (`tests/test_install.py`)
- **`tropo-os.zip`**: put on the very LineageOS that the tablet gets, by the very programs of its recovery, with the tablet's system
  partition as a file on a 64-bit ARM computer. All of it lands where it should, with the right labels, and nothing else of
  LineageOS is changed. It is still there after LineageOS's own updating tool has been over it. It refuses another tablet's
  LineageOS, a package that came damaged, and a tablet with no Android on it. (`os/try_recovery.sh`)
- **From the first start on**: Tropo OS's files in the system of an Android 17 emulator, started as a new tablet. Tropo is there by
  itself, with nothing asked and everything it uses allowed. Home, Back, Recents and other apps don't get past it. **Web** on its
  bar opens LineageOS's own browser (out of the tablet's LineageOS), and Home comes back from it. Its own pages
  set the brightness, the volumes, the clock, the time zone and which way up; an update of Tropo goes in by itself; restarted it is
  straight back; ended over and over, it lets LineageOS's home screen come back; and it gives the tablet back, takes it again, and
  switches it off. (`tests/on_own.py --os`)

- **On a real tablet**: an SM-T380 from New Zealand (Android 9, build T380DXS4CUD3, 28 December 2026), by the installer from a Raspberry Pi.
  All eleven steps went through, the tablet started into Tropo by itself, got onto the Wi-Fi, showed its maps, and has the GPS of a
  DM-32UV over its programming cable.

- **The touch screen's chip started again** (January 2027): with a pretend kernel, by this tablet's own shell and programs; and on the emulator, with the touch screen that has there: Tropo stays as it was, and feels the
  next finger. What it is for, a fault of the tablet's own chip, can't be made to happen.

**Not yet**: the touch screen's chip started again on a real tablet, the headset jack, a Kestrel, and the way back to Samsung's Android.

