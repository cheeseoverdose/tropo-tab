#!/system/bin/sh
# own.sh - gives Tropo the tablet: what "adb shell dpm set-device-owner" does from a computer. At each start (tropo.rc), but
# it is done only once: Android keeps it. Tropo's page can give the tablet back, and take it again (tropo_own: Say.java).
TROPO=io.github.cheeseoverdose.tropotab
LOG=/data/local/tmp/tropo-os.log

[ "$(settings get global tropo_own)" = 0 ] && exit 0
n=0
while [ $n -lt 40 ]; do
	case "$(cmd device_policy list-owners 2>&1)" in *"$TROPO"*) exit 0 ;; esac
	out=$(cmd device_policy set-device-owner --user 0 $TROPO/tropo.tab.Owner 2>&1)
	echo "$(date '+%F %T') $out" >> $LOG
	case "$out" in Success*)
		# The first time only: Android's windows open and close at double speed, which this tablet needs; what opens over
		# Tropo turns with the tablet too; and plugged into a computer the tablet shows its files
		settings put global window_animation_scale 0.5
		settings put global transition_animation_scale 0.5
		settings put system accelerometer_rotation 1
		svc usb setScreenUnlockedFunctions mtp >> $LOG 2>&1
		exit 0 ;;
	esac
	n=$((n + 1))
	sleep 3
done
