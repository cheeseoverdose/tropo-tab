#!/bin/bash
# look.sh - what is in the LineageOS image that Tropo OS goes on (for whoever works on this; nothing is changed)
set -u
rom=$1
python3 os/unpack.py "$rom" /tmp/system.img
sudo mkdir -p /mnt/s && sudo mount -o loop,ro /tmp/system.img /mnt/s
here=$PWD
S=/mnt/s/system
echo "=== policy by its source"
for f in $S/etc/selinux/plat_sepolicy.cil $S/system_ext/etc/selinux/system_ext_sepolicy.cil $S/product/etc/selinux/product_sepolicy.cil $S/vendor/etc/selinux/vendor_sepolicy.cil; do
  echo "--- $f"
  sudo grep -nE '^\(allow (init|init_[0-9]+|init_[0-9]+_0) (shell|su|shell_[0-9_]+|su_[0-9_]+) ' $f
  sudo grep -nE '^\((typepermissive|permissive)' $f
  sudo grep -nE '^\(allow (shell|shell_[0-9_]+) (device_policy_service|settings_service|package_service|activity_service|alarm_service|shell_exec|toolbox_exec|system_file|shell_data_file|servicemanager|system_server|content_service|system_file_type|service_manager_type)' $f | head -40
  sudo grep -nE '^\(allow shell .*property_service' $f | head -60
  sudo grep -nE 'typeattributeset base_typeattr_[0-9]+ .*\(shell' $f | head
done
echo "=== property contexts"; sudo grep -nE "^(persist\.sys\.(locale|timezone)|ro\.product\.locale|debug\.|log\.tag|persist\.log|ro\.config|service\.bootanim|persist\.sys\.usb)" $S/etc/selinux/plat_property_contexts
echo "=== recovery"; mkdir -p /tmp/r && cd /tmp/r && python3 - "$here/recovery.img" <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
ks, ka, rs, ra, ss, sa, ta, ps = struct.unpack("<8I", d[8:40])
up = lambda n: (n + ps - 1) // ps * ps
open("/tmp/ramdisk.x", "wb").write(d[ps + up(ks):ps + up(ks) + rs])
PY
zcat /tmp/ramdisk.x | sudo cpio -idm 2>&1 | tail -1
sudo ls system/bin | tr '\n' ' ' | fold -w 200; echo; sudo find . -path ./system/lib64 -prune -o -type f -print | grep -vE "/res/images|/lib/" | head -120
sudo find . -name "*.rc" | while read f; do echo "--- $f"; sudo cat "$f"; done
sudo strings -n 6 system/bin/recovery | grep -iE "install anyway|signature|/sbin|update-binary|sideload|unverified|verify|erase|format data" | head -60
echo "=== backuptool"; unzip -p "$here/$rom" install/bin/backuptool.sh | sed -n 110,260p; echo ----; unzip -p "$here/$rom" install/bin/backuptool.functions
echo "=== images there are"; yes 2>/dev/null | "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --list 2>/dev/null | grep -E "system-images;android-(3[5-9]|4)" | awk '{print $1, $3}' | head -80
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --version; "$ANDROID_HOME/emulator/emulator" -version 2>/dev/null | head -1
