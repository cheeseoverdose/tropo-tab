#!/bin/bash
# look.sh - what is in the LineageOS image that Tropo OS goes on (for whoever works on this; nothing is changed)
set -u
rom=$1
echo "=== the package"; unzip -l "$rom" | head -60
echo "=== metadata"; unzip -p "$rom" META-INF/com/android/metadata
echo "=== updater-script"; unzip -p "$rom" META-INF/com/google/android/updater-script | head -60
python3 os/unpack.py "$rom" /tmp/system.img
dumpe2fs -h /tmp/system.img 2>/dev/null | grep -E "features|Block (count|size)|Free (blocks|inodes)|Inode size|Reserved"
sudo mkdir -p /mnt/s && sudo mount -o loop,ro /tmp/system.img /mnt/s && df -h /mnt/s | tail -1
cd /mnt/s
echo "=== top"; sudo ls -la . | head -60
echo "=== links"; sudo find . -maxdepth 2 -type l -printf '%p -> %l\n' | head -40
echo "=== apps"; for d in system/app system/priv-app system/product/app system/product/priv-app system/system_ext/app system/system_ext/priv-app system/product/overlay system/vendor/overlay system/vendor/app; do echo "-- $d"; sudo du -sm "$d"/* 2>/dev/null | sort -rn | head -80; done
echo "=== props"; sudo cat system/build.prop | grep -vE '^#|^$' | head -120
for f in system/product/etc/build.prop system/system_ext/etc/build.prop system/vendor/build.prop system/vendor/default.prop system/odm/etc/build.prop; do echo "-- $f"; sudo cat $f 2>/dev/null | grep -vE '^#|^$' | head -90; done
echo "=== permissions"; sudo ls system/etc/permissions system/product/etc/permissions system/system_ext/etc/permissions system/etc/default-permissions system/product/etc/default-permissions system/system_ext/etc/default-permissions system/etc/sysconfig system/product/etc/sysconfig system/system_ext/etc/sysconfig 2>/dev/null
echo "=== init"; sudo ls system/etc/init system/product/etc/init system/system_ext/etc/init system/vendor/etc/init system/etc/init/hw 2>/dev/null
echo "=== addon.d"; sudo ls -la system/addon.d system/bin/backuptool* system/bin/*backuptool* 2>/dev/null
echo "=== media"; sudo ls -la system/media system/product/media 2>/dev/null
echo "=== sepolicy"; sudo ls -la system/etc/selinux system/vendor/etc/selinux system/system_ext/etc/selinux system/product/etc/selinux 2>/dev/null
echo "=== shell policy"; for f in system/etc/selinux/plat_sepolicy.cil system/system_ext/etc/selinux/system_ext_sepolicy.cil; do sudo grep -nE '^\((allow|typetransition|typeattributeset) (init|init_[0-9_]+|shell|shell_[0-9_]+) ' $f 2>/dev/null | grep -E "shell|process" | head -40; done
echo "=== contexts"; sudo find system/priv-app system/app system/etc/permissions system/etc/init system/addon.d system/media system/product/overlay -maxdepth 1 -print0 2>/dev/null | head -z -n 400 | sudo xargs -0 -n 60 ls -dZ 2>/dev/null | awk '{print $1}' | sort | uniq -c
sudo ls -laZ system/priv-app | head -8; sudo ls -laZ system/media 2>/dev/null | head; sudo ls -laZ system/addon.d | head -5
echo "=== webview"; sudo find . -iname "*webview*" -maxdepth 6 | head; 
echo "=== kernel modules/usb"; sudo find . -name "*.ko" | head
echo "=== toybox"; sudo ls system/bin | tr '\n' ' ' | head -c 6000
