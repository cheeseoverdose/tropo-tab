#!/bin/bash
# try_recovery.sh ROM.zip RECOVERY.img TROPO-OS.zip - puts Tropo OS on the very LineageOS the tablet gets, with the very programs
# of its recovery: the system partition is that of the package, in a file; the recovery's own shell and tools (64-bit ARM, so
# on such a computer) run os/recovery/update-binary on it. Then LineageOS is updated over it as its installer does, and Tropo
# OS has to be there still. Needs root, brotli, cpio and setools' getfattr (attr).
set -eu
rom=$(realpath "$1") recovery=$(realpath "$2") ours=$(realpath "$3")
here=$(cd "$(dirname "$0")" && pwd)
W=${WORK:-$(mktemp -d)}
R=$W/recovery S=$W/seen/system
mkdir -p "$R" "$W/seen"

echo "--- the system partition, out of the package"
python3 "$here/unpack.py" "$rom" "$W/new.img"
cp --sparse=always "$W/new.img" "$W/system.img"

echo "--- the recovery's own programs"
python3 - "$recovery" "$W/ramdisk" <<'PY'
import gzip, struct, sys
d = open(sys.argv[1], "rb").read()
assert d[:8] == b"ANDROID!"
k, _, r, _, _, _, _, page = struct.unpack("<8I", d[8:40])
up = lambda n: (n + page - 1) // page * page
open(sys.argv[2], "wb").write(gzip.decompress(d[page + up(k):page + up(k) + r]))
PY
(cd "$R" && cpio -idm --quiet < "$W/ramdisk")
# As its init.rc leaves it
[ -e "$R/sbin" ] || ln -s /system/bin "$R/sbin"
mkdir -p "$R/mnt/system" "$R/tmp" "$R/proc" "$R/dev" "$R/sideload"
mount -t tmpfs -o size=1500m tmpfs "$R/tmp"
mount -t tmpfs -o dev tmpfs "$R/dev"
mount -t proc proc "$R/proc"
for n in "null 1 3" "zero 1 5" "random 1 8" "urandom 1 9"; do set -- $n; mknod -m 666 "$R/dev/$1" c "$2" "$3"; done
ln -s /proc/self/fd "$R/dev/fd"
dev=$(grep -v '^#' "$R/system/etc/recovery.fstab" | grep '[[:space:]]/system[[:space:]]' | sed 's/[[:space:]].*//')
echo "the system partition is $dev there"
loop=
done_() {
	umount -l "$R/mnt/system" "$W/seen" "$R/proc" "$R/dev" "$R/tmp" 2> /dev/null || true
	[ -z "$loop" ] || losetup -d "$loop" 2> /dev/null || true
}
trap done_ EXIT
there() {               # (the recovery's umount lets go of a loop device as well)
	losetup "$loop" > /dev/null 2>&1 || losetup "$loop" "$W/system.img"
}
flash() {               # the partition written anew, as LineageOS's installer does
	[ -z "$loop" ] || losetup -d "$loop" 2> /dev/null || true
	cp --sparse=always "$W/new.img" "$W/system.img"
	loop=$(losetup -f --show "$W/system.img")
	mkdir -p "$R$(dirname "$dev")"
	rm -f "$R$dev"
	mknod "$R$dev" b "$(stat -c %Hr "$loop")" "$(stat -c %Lr "$loop")"
}
inside() { chroot "$R" /system/bin/env -i PATH=/system/bin ANDROID_ROOT=/system "$@"; }
flash
inside /system/bin/uname -m

install() {             # what the recovery does with a package: update-binary out of it, started with where to say things
	there
	cp "$1" "$R/sideload/package.zip"
	inside /system/bin/sh -c 'rm -f /tmp/update-binary; unzip -p /sideload/package.zip META-INF/com/google/android/update-binary > /tmp/update-binary && chmod 755 /tmp/update-binary && /tmp/update-binary 3 9 /sideload/package.zip 9>&1; echo $? > /tmp/status' |
		sed 's/^ui_print //; /^ui_print$/d; /^progress /d; s/^/    /'
	echo "    status $(cat "$R/tmp/status")"
	return "$(cat "$R/tmp/status")"
}
refuses() {             # ... and it must say no
	if install "$1"; then echo "it took it all the same"; exit 1; fi
}
look() {                # everything of Tropo OS in the partition, as it should be
	there
	mount -o ro "$loop" "$W/seen"
	rm -rf "$W/ours"; mkdir "$W/ours"; unzip -q -o "$ours" -d "$W/ours"
	(cd "$S" && sha256sum --quiet -c "$W/ours/sums")
	(cd "$W/ours/system" && find . -type f) | while read -r f; do
		m=$(stat -c '%a %u:%g' "$S/$f")
		# (LineageOS's own tool leaves what is in addon.d so that it can be run)
		case "$f $m" in *" 644 0:0" | "./addon.d/"*" 755 0:0") ;; *) echo "$f is $m"; exit 1 ;; esac
		l=$(getfattr -n security.selinux --only-values "$S/$f" 2> /dev/null | tr -d '\0')
		# (what LineageOS's own tool puts back in addon.d has none here: on the tablet its kernel gives it the folder's)
		case "$f $l" in *" u:object_r:system_file:s0" | "./addon.d/"*" ") ;; *) echo "$f has another label: $l"; exit 1 ;; esac
	done
	(cd "$W/ours/system" && find . -type d) | while read -r f; do
		[ "$(stat -c '%a %u:%g' "$S/$f")" = "755 0:0" ] || { echo "$f is $(stat -c '%a %u:%g' "$S/$f")"; exit 1; }
		[ "$(getfattr -n security.selinux --only-values "$S/$f" 2> /dev/null | tr -d '\0')" = u:object_r:system_file:s0 ] || { echo "$f has another label"; exit 1; }
	done
	for f in product/app/TropoTab product/priv-app/TropoHelper product/overlay/TropoOverlay.apk; do
		[ "$(($(date +%s) - $(stat -c %Y "$S/$f")))" -lt 172800 ] || { echo "$f is from $(stat -c %y "$S/$f")"; exit 1; }
	done
	[ ! -e "$S/system_ext/priv-app/LineageSetupWizard" ]
	[ "$(stat -c '%a %u:%g' "$S/build.prop")" = "$1" ]
	grep -qx 'ro.product.locale=en-NZ' "$S/build.prop"
	[ "$(grep -c '^persist.sys.timezone=Pacific/Auckland$' "$S/build.prop")" = 1 ]
	echo "    all of it is there; $(df -m --output=avail "$W/seen" | tail -1 | tr -d ' ') MB free in the partition"
	# What isn't Tropo OS's is as LineageOS has it
	umount "$W/seen"
	mkdir -p "$W/was"; mount -o loop,ro "$W/new.img" "$W/was"; mount -o ro "$loop" "$W/seen"
	diff -rq --no-dereference "$W/was" "$W/seen" 2> /dev/null | grep -v "^Only in $W/seen" > "$W/differs" || true
	sed "s#$W/##g; s/^/    changed: /" "$W/differs"
	[ "$(wc -l < "$W/differs")" -le 3 ]
	umount "$W/was" "$W/seen"
}

echo "--- what Tropo needs this LineageOS to have"
mount -o ro "$loop" "$W/seen"; was=$(stat -c '%a %u:%g' "$S/build.prop")
python3 - "$S" <<'PY'
import glob, os, sys, xml.etree.ElementTree as E
has, not_ = {}, {}
for part in ("", "vendor/", "product/", "system_ext/", "odm/", "vendor/odm/"):
    for d in ("permissions", "sysconfig"):
        for f in glob.glob(os.path.join(sys.argv[1], part + "etc", d, "**", "*.xml"), recursive=True):
            for e in E.parse(f).getroot():
                if e.tag in ("feature", "unavailable-feature"):
                    (has if e.tag == "feature" else not_).setdefault(e.get("name"), f[len(sys.argv[1]) + 1:])
# A tablet that may have an owner at all; the radio's cable; the Kestrel; the rest of what Tropo works with
want = ["android.software.device_admin", "android.hardware.usb.host", "android.hardware.bluetooth_le", "android.hardware.wifi",
        "android.hardware.microphone", "android.hardware.camera", "android.software.webview"]
for w in want:
    print("    %-34s %s" % (w, has.get(w, "MISSING")) + (", but taken away by " + not_[w] if w in not_ else ""))
sys.exit(any(w not in has or w in not_ for w in want))
PY
umount "$W/seen"
echo "--- Tropo OS on it"; install "$ours"; look "$was"
echo "--- once more over itself"; install "$ours"; look "$was"

echo "--- LineageOS updated over it"
mkdir -p "$R/tmp/install/bin"
for f in backuptool.sh backuptool.functions; do unzip -p "$rom" install/bin/$f > "$R/tmp/install/bin/$f"; chmod 755 "$R/tmp/install/bin/$f"; done
there
inside /tmp/install/bin/backuptool.sh backup "$dev" ext4
flash
inside /tmp/install/bin/backuptool.sh restore "$dev" ext4
look "$was"

echo "--- the touch screen's chip started again, by the tablet's own shell and programs, with a pretend kernel"
G=$R/tmp/g D=$G/sys/bus/i2c/drivers/t380_fts8
mkdir -p "$D" "$G/sys/bus/i2c/devices/3-0049" "$G/sys/power" "$G/dev" "$G/bin"
echo t380-fts8 > "$G/sys/bus/i2c/devices/3-0049/name"
touch "$D/bind" "$D/unbind" "$D/3-0049"
mknod -m 666 "$G/dev/kmsg" c 1 11; mknod -m 666 "$R/dev/kmsg" c 1 11 2> /dev/null || true
printf '#!/system/bin/sh\ncat "/tmp/g/$1" 2> /dev/null\n' > "$G/bin/getprop"
printf '#!/system/bin/sh\necho "$2" > "/tmp/g/$1"\n' > "$G/bin/setprop"
chmod 755 "$G/bin/"*
cp "$W/ours/system/product/etc/tropo/touch.sh" "$G/touch.sh"
(while [ -e "$D" ]; do
	if [ -s "$D/unbind" ]; then : > "$D/unbind"; rm -f "$D/3-0049"; echo unbind >> "$G/did"; fi
	if [ -s "$D/bind" ]; then : > "$D/bind"; touch "$D/3-0049"; echo bind >> "$G/did"; fi
	sleep 0.01
done) &
chip() { inside /system/bin/env PATH=/tmp/g/bin:/system/bin ROOT=/tmp/g /system/bin/sh /tmp/g/touch.sh "$@"; }
chip; cat "$G/debug.tropo.touch"; tr '\n' ' ' < "$G/did"; echo
grep -q 'started again (screen off), try [0-9]*; 1 times' "$G/debug.tropo.touch"
chip watch &
sleep 2
for n in 1 2; do
	echo 't380_fts8 3-0049: touch IRQ stopped after controller/transfer error: -5' > /dev/kmsg
	for i in $(seq 1 100); do grep -q "(fault $n)" "$G/debug.tropo.touch" && break; sleep 0.1; done
	cat "$G/debug.tropo.touch" "$G/debug.tropo.touch.faults"
	grep -q "(fault $n)" "$G/debug.tropo.touch"
done
[ -e "$D/3-0049" ]
pkill -f '/tmp/g/touch.sh' || true; pkill -x dmesg || true
rm -rf "$G"

echo "--- and what it must refuse: another tablet's LineageOS, a package that came damaged, no Android at all"
there; mount "$loop" "$W/seen"; sed -i 's/^ro.lineage.device=.*/ro.lineage.device=gta4lwifi/' "$S/build.prop"; umount "$W/seen"
refuses "$ours"
flash
python3 - "$ours" "$W/bad.zip" <<'PY'
import sys, zipfile
a, b = zipfile.ZipFile(sys.argv[1]), zipfile.ZipFile(sys.argv[2], "w", zipfile.ZIP_DEFLATED)
for i in a.infolist():
    d = a.read(i)
    b.writestr(i, d[:-1] + bytes([d[-1] ^ 1]) if i.filename.endswith("own.sh") else d)
b.close()
PY
refuses "$W/bad.zip"
there; mount -o ro "$loop" "$W/seen"; [ ! -e "$S/product/app/TropoTab" ]; umount "$W/seen"
losetup -d "$loop" 2> /dev/null || true; loop=; truncate -s 0 "$W/system.img"; truncate -s 100M "$W/system.img"; mkfs.ext4 -q "$W/system.img"
loop=$(losetup -f --show "$W/system.img"); rm -f "$R$dev"; mknod "$R$dev" b "$(stat -c %Hr "$loop")" "$(stat -c %Lr "$loop")"
refuses "$ours"
echo "Tropo OS goes on this LineageOS, and stays over an update"
