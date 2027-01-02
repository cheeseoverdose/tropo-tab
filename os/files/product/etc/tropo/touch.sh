#!/system/bin/sh
# touch.sh - starts the chip of the touch screen again: each time the screen goes off, and as soon as its driver has given it up.
# (tropo.rc starts it, as root, which only that may do.)
#
# Samsung's own driver starts the chip again with each screen that goes off, and after every fault. The one in this tablet's
# LineageOS (drivers/input/touchscreen/t380_fts8.c, 8 December 2026) does so after a fault once, and after the next one no more
# until the tablet has really slept; and it doesn't notice a chip that has simply stopped. Nothing on the screen can be pressed
# then, and the power button changes nothing (2 January 2027). Taken from its driver and given back, the chip is switched off
# and on, and both begin anew: a third of a second. With another driver, or a better one, this does no harm.
#
#   touch.sh            now
#   touch.sh watch      whenever the kernel's log has a fault of it
#   ROOT=/some/place    another place than /, for the tests

D=$ROOT/sys/bus/i2c/drivers/t380_fts8
SAYS=debug.tropo.touch

# again WHY MARK: no (1) where that is being done already, or there is no such chip. The mark goes into the kernel's log, between
# the old and the new: what is before it there is over
again() {
	(
		flock -n 9 || exit 1
		it=
		for d in "$ROOT"/sys/bus/i2c/devices/*; do	# (by its name: the charger has the same number, on another bus)
			case "$(cat "$d/name" 2> /dev/null)" in t380-fts8 | t380_fts8) it=${d##*/} ;; esac
		done
		[ -n "$it" ] || { setprop $SAYS "no such chip"; exit 1; }
		{ echo "tropo_touch 15000000000" > "$ROOT/sys/power/wake_lock"; } 2> /dev/null	# (not asleep half way; 15 s at most)
		[ -e "$D/$it" ] && echo "$it" > "$D/unbind"
		echo "tropo_touch: $2" >> "$ROOT/dev/kmsg"
		n=0
		while [ $n -lt 10 ]; do
			n=$((n + 1))
			if [ $n = 1 ]; then sleep 0.1; else sleep 0.5; fi
			echo "$it" > "$D/bind"
			[ -e "$D/$it" ] && break
		done 2> /dev/null
		times=$(($(getprop $SAYS.n) + 1))
		setprop $SAYS.n $times
		if [ -e "$D/$it" ]; then
			setprop $SAYS "$(date +%T) started again ($1), try $n; $times times"
		else
			setprop $SAYS "$(date +%T) doesn't start again ($1)"
		fi
		{ echo tropo_touch > "$ROOT/sys/power/wake_unlock"; } 2> /dev/null
		exit 0
	) 9> "$ROOT/dev/tropo-touch.lock"
}

[ -d "$D" ] || { setprop $SAYS "no such driver"; exit 0; }
[ "$1" = watch ] || { again "screen off" off; exit 0; }

now() {
	read -r s rest < /proc/uptime
	s=${s%.*}
}

while :; do
	dmesg -w | grep --line-buffered -e "t380_fts8 .*touch IRQ stopped" -e "t380_fts8 .*touch recovery failed" -e "tropo_touch: " | {
		skip= last=-100 wait=1 n=0
		while read -r line; do
			case "$line" in *"tropo_touch: "*) [ "${line##*tropo_touch: }" = "$skip" ] && skip=; continue ;; esac
			[ -n "$skip" ] && continue
			now				# After a second; where it goes on so (a charger that disturbs it, say), after 2, 4, and then 5
			if [ $((s - last)) -lt 15 ]; then wait=$((wait * 2)); else wait=1; fi
			[ $wait -gt 5 ] && wait=5
			n=$((n + 1)) m=fault-$s-$n
			setprop $SAYS.faults "$n, the last at $(date +%T) (${line##*: })"	# (the driver's number for it, -5 mostly)
			sleep $wait
			again "fault $n" "$m" && skip=$m
			now
			last=$s
		done
	}
	sleep 30
done
