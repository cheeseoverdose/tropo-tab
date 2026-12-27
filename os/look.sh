#!/bin/bash
# look.sh - what is in the LineageOS image that Tropo OS goes on (for whoever works on this; nothing is changed)
set -u
rom=$1
python3 os/unpack.py "$rom" /tmp/system.img
sudo mkdir -p /mnt/s && sudo mount -o loop,ro /tmp/system.img /mnt/s
here=$PWD
S=/mnt/s/system
show() { echo "=== $1"; sudo cat "$1" 2>/dev/null; echo; }
sudo apt-get install -y -qq setools selinux-utils attr > /dev/null 2>&1
echo "=== labels"; for f in $S/product/app $S/product/priv-app $S/product/overlay $S/product/media/bootanimation.zip $S/product/etc/init $S/product/etc/permissions $S/product/etc/sysconfig $S/product/etc/default-permissions $S/product/etc/init/init.openssh.rc $S/addon.d $S/addon.d/50-lineage.sh $S/product/app/webview/webview.apk $S/bin/sh $S/build.prop $S/product/etc/build.prop $S/product/overlay/Launcher3Overlay.apk $S/system_ext/priv-app/LineageSetupWizard; do printf '%s ' "$f"; sudo getfattr -n security.selinux --only-values "$f" 2>/dev/null; sudo stat -c ' %a %u:%g' "$f"; done
P=$S/vendor/etc/selinux/precompiled_sepolicy
sudo cp "$P" /tmp/policy; sudo chmod 644 /tmp/policy
echo "=== policy"; seinfo /tmp/policy | head -30
echo "--- init to shell / su"; sesearch -A -s init -t shell -c process /tmp/policy; sesearch -A -s init -t su -c process /tmp/policy; seinfo --permissive /tmp/policy
echo "--- shell and services"; for t in device_policy_service settings_service package_service activity_service alarm_service; do sesearch -A -s shell -t $t -c service_manager /tmp/policy; done
echo "--- shell reads system files, writes shell_data_file"; sesearch -A -s shell -t system_file -c file /tmp/policy; sesearch -A -s shell -t shell_data_file -c file /tmp/policy; sesearch -A -s shell -t shell_exec -c file /tmp/policy
echo "--- shell sets properties"; sesearch -A -s shell -c property_service /tmp/policy
echo "--- apps"; sesearch -A -s untrusted_app_27 -t app_data_file -c file /tmp/policy | head; sesearch -A -s untrusted_app_27 -t usb_device /tmp/policy
sudo grep -vE '^#|^$' $S/etc/selinux/plat_seapp_contexts | tail -40
show $S/bin/dpm
for f in $S/product/etc/init/init.openssh.rc $S/etc/init/t380-usb-adbd-lifecycle.rc $S/etc/init/t380-zram.rc $S/system_ext/etc/init/init.lineage-system_ext.rc $S/system_ext/etc/init/adb_root.rc $S/addon.d/50-lineage.sh $S/product/etc/sysconfig/lineage-component-overrides.xml $S/product/etc/sysconfig/lineage-sysconfig.xml $S/product/etc/sysconfig/preinstalled-packages-org.lineageos.jelly.xml $S/product/etc/default-permissions/com.android.deskclock_default-permissions.xml $S/system_ext/etc/permissions/LineageSetupWizard.xml $S/product/etc/sysconfig/com.android.deskclock_allowlist.xml; do show "$f"; done
echo "=== vendor permissions"; sudo ls $S/vendor/etc/permissions $S/vendor/etc/sysconfig 2>/dev/null
echo "=== vendor init"; for f in $(sudo ls $S/vendor/etc/init/hw); do echo "--- $f"; sudo grep -nE "usb|console|adb" $S/vendor/etc/init/hw/$f | head -60; done
echo "=== kernel config"; unzip -p "$rom" boot.img > /tmp/boot.img; python3 - <<'PY'
import gzip, re, zlib
d = open("/tmp/boot.img", "rb").read()
i = d.find(b"IKCFG_ST")
print("config in the kernel image as it is:", i)
# (the kernel itself may be packed: each gzip stream tried)
for m in re.finditer(b"\x1f\x8b\x08", d):
    try:
        k = zlib.decompressobj(31).decompress(d[m.start():])
    except Exception as e:
        continue
    print("gzip at", m.start(), len(k))
    j = k.find(b"IKCFG_ST")
    if j >= 0:
        c = zlib.decompressobj(31).decompress(k[j + 8:]).decode()
        for l in c.splitlines():
            if re.search(r"USB_(SERIAL|ACM|HOST|DEVICEFS|OTG|EHCI|XHCI|STORAGE|HUB|DWC|CHIPIDEA|MSM|CI13|PHY)|SND_USB|ANDROID_BINDER|USERFAULTFD|USB_ANNOUNCE", l) and not l.startswith("# "):
                print(" ", l)
        break
PY
echo "=== resources"; tools=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1); sudo cp $S/framework/framework-res.apk /tmp/fr.apk; sudo chmod 644 /tmp/fr.apk
$tools/aapt2 dump resources /tmp/fr.apk > /tmp/fr.txt 2>/dev/null
grep -A2 -E "bool/config_(disableUsbPermissionDialogs|showNavigationBar|disableLockscreenByDefault|enableAppWidgetService|allowTheaterModeWakeFromLidSwitch|supportsMultiWindow|enableAutoPowerModes|automatic_brightness_available|dreamsSupported)|integer/config_(deviceHardwareKeys|deviceHardwareWakeKeys|longPressOnHomeBehavior|longPressOnPowerBehavior|doubleTapOnHomeBehavior|lidKeyboardAccessibility|defaultNightMode|screenBrightnessSetting(Default|Minimum|Maximum))|array/config_(autoTimeSourcesPriority|autoTimeZoneSourcesPriority)" /tmp/fr.txt
for o in $S/product/overlay/*.apk $S/vendor/overlay/*.apk $S/product/overlay/*/*.apk; do sudo cp "$o" /tmp/o.apk; sudo chmod 644 /tmp/o.apk; echo "--- $o"; $tools/aapt2 dump xmltree --file AndroidManifest.xml /tmp/o.apk 2>/dev/null | grep -E "targetPackage|isStatic|priority|package=" | head -5; $tools/aapt2 dump resources /tmp/o.apk 2>/dev/null | grep -E "^ +resource|^ +\(" | head -20; done 2>/dev/null | head -150
echo "=== set-up wizard"; sudo cp $S/system_ext/priv-app/LineageSetupWizard/*.apk /tmp/w.apk; sudo chmod 644 /tmp/w.apk; $tools/aapt2 dump xmltree --file AndroidManifest.xml /tmp/w.apk | grep -E "E: (activity|activity-alias|receiver|service|intent-filter|action|category|provider)|A: .*(name|priority|enabled|package)" | head -120
echo "=== boot animation"; sudo cp $S/product/media/bootanimation.zip /tmp/b.zip; sudo chmod 644 /tmp/b.zip; unzip -l /tmp/b.zip | tail -3; unzip -p /tmp/b.zip desc.txt
echo "=== recovery"; mkdir -p /tmp/r && cd /tmp/r && python3 - "$here/recovery.img" <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
assert d[:8] == b"ANDROID!"
ks, ka, rs, ra, ss, sa, ta, ps, hv, osv = struct.unpack("<10I", d[8:48])
print("kernel", ks, "ramdisk", rs, "second", ss, "page", ps, "header", hv, "cmdline", d[64:64 + 512].split(b"\0")[0].decode())
up = lambda n: (n + ps - 1) // ps * ps
r = d[ps + up(ks):ps + up(ks) + rs]
open("/tmp/ramdisk.x", "wb").write(r)
print("ramdisk magic", r[:6].hex())
PY
file /tmp/ramdisk.x
case "$(head -c 4 /tmp/ramdisk.x | xxd -p)" in 1f8b*) zcat /tmp/ramdisk.x;; 02214c18) lz4 -dc /tmp/ramdisk.x;; 04224d18) lz4 -dc /tmp/ramdisk.x;; fd377a58) xz -dc /tmp/ramdisk.x;; 5d0000*) xz --format=lzma -dc /tmp/ramdisk.x;; *) cat /tmp/ramdisk.x;; esac | sudo cpio -idm 2>&1 | tail -1
sudo ls -la . | head -60; sudo ls -la sbin 2>/dev/null | head; sudo ls system/bin | tr '\n' ' '; echo; sudo cat prop.default default.prop 2>/dev/null | grep -vE '^#|^$' | head -100; sudo cat system/etc/recovery.fstab etc/recovery.fstab 2>/dev/null
sudo file system/bin/sh system/bin/toybox system/bin/recovery | head
echo "=== backuptool"; unzip -p "$here/$rom" install/bin/backuptool.sh; echo ----; unzip -p "$here/$rom" install/bin/backuptool.functions
