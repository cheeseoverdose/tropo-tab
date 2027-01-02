#!/bin/sh
# emulator.sh - an Android emulator with the Galaxy Tab A's screen, made and started, for tests/on_device.py. Comes back when
# Android is up. On a computer with KVM and the Android SDK (GitHub's machines have both).
#
#   tools/emulator.sh 28 x86        Android 9, as Samsung's last for the tablet; 25 is its first (7.1), 30 x86 also runs the tablet's
#                                   ARM code; 37 x86_64 is Tropo OS's (what more the emulator is told comes after these two)
#   KEYS=yes tools/emulator.sh ...  Home, Back and Recents under its screen, as the tablet has them, and no bar of Android's on it
set -eu
api=$1 abi=$2
shift 2
bin=$ANDROID_HOME/cmdline-tools/latest/bin
all=$("$bin/sdkmanager" --list 2> /dev/null | awk '{ print $1 }' | grep -E "^system-images;android-$api(\\.0)?;" | sort -u)
image=$(echo "$all" | grep -E ";google_apis;$abi$" | head -1)
[ -n "$image" ] || image=$(echo "$all" | grep -E ";default;$abi$" | head -1)
[ -n "$image" ] || { echo "There's no Android $api for $abi. There are:"; echo "$all"; exit 1; }
echo "$image"
[ -w /dev/kvm ] || {
	echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm4all.rules > /dev/null
	sudo udevadm control --reload-rules
	sudo udevadm trigger --name-match=kvm
	sleep 1
}
yes 2> /dev/null | "$bin/sdkmanager" --install emulator platform-tools "$image" > /dev/null || true
export ANDROID_AVD_HOME="${ANDROID_AVD_HOME:-$HOME/.android/avd}"          # (the two tools look in different places by themselves)
mkdir -p "$ANDROID_AVD_HOME"
ram=2048                        # as the tablet has; the newer Androids don't get by on that
[ "$api" -lt 31 ] || ram=4096
camera=emulated                 # (Android 9's makes the emulator itself fall over when it is opened: "Unknown format: 0x18")
[ "$api" != 28 ] || camera=none
card=128M                       # (Android 14's test puts the biggest maps on it)
[ "$api" != 34 ] || card=1400M
echo no | "$bin/avdmanager" create avd --force -n tab -k "$image" -c $card > /dev/null
cat >> "$ANDROID_AVD_HOME/tab.avd/config.ini" <<-END
	hw.lcd.width=800
	hw.lcd.height=1280
	hw.lcd.density=213
	hw.ramSize=$ram
	hw.cpu.ncore=4
	hw.camera.back=$camera
	hw.camera.front=$camera
	hw.audioInput=yes
	hw.audioOutput=yes
	hw.keyboard=yes
	hw.mainKeys=${KEYS:-no}
	disk.dataPartition.size=4096M
END
# (Tropo OS has a start-up picture of its own: that is to be seen)
case " $* " in *" -writable-system "*) ;; *) set -- "$@" -no-boot-anim ;; esac
# (the newer Androids' Bluetooth: the emulator's own pretend air, which tests/pretend_drop.py is on too)
[ "$api" -lt 33 ] || set -- "$@" -packet-streamer-endpoint default
gpu=swiftshader_indirect        # (this one makes the emulator itself fall over on the 3D sea floor, which only the newer Androids draw)
[ "$api" -lt 31 ] || gpu=swangle_indirect
nohup "$ANDROID_HOME/emulator/emulator" -avd tab -no-window -no-snapshot -gpu $gpu \
	-camera-back $camera -camera-front $camera "$@" > "${RUNNER_TEMP:-/tmp}/emulator.log" 2>&1 &
pid=$!
n=0
until [ "$(adb shell getprop sys.boot_completed 2> /dev/null | tr -d '\r')" = 1 ]; do
	n=$((n + 1))
	[ $n -lt 150 ] && kill -0 $pid 2> /dev/null || { tail -40 "${RUNNER_TEMP:-/tmp}/emulator.log"; exit 1; }
	sleep 2
done
sleep 5
adb shell input keyevent 82 || true
adb shell settings put system screen_off_timeout 1800000 || true
adb shell settings put global hide_error_dialogs 1 || true          # (its home screen is often too slow for Android's liking)
echo "Android $(adb shell getprop ro.build.version.release | tr -d '\r') ($(adb shell getprop ro.product.cpu.abilist | tr -d '\r')), up in $((n * 2)) s"
