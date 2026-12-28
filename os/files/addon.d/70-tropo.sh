#!/sbin/sh
#
# ADDOND_VERSION=2
#
# /system/addon.d/70-tropo.sh - Tropo OS stays when LineageOS is updated: LineageOS's installer runs this before it writes
# the whole system anew, and after. (The list is os/pack.py's.)

. /tmp/backuptool.functions

list_files() {
cat <<LIST
@FILES@
LIST
}

case "$1" in
	backup)
		list_files | while read -r FILE; do backup_file "$S/$FILE"; done
		;;
	restore)
		list_files | while read -r FILE; do restore_file "$S/$FILE"; done
		;;
	post-restore)
		list_files | while read -r FILE; do
			[ -f "$S/$FILE" ] || continue
			chown 0:0 "$S/$FILE"
			chmod 644 "$S/$FILE"
			d=${FILE%/*}
			while [ "$d" != product ]; do
				chown 0:0 "$S/$d"
				chmod 755 "$S/$d"
				chcon u:object_r:system_file:s0 "$S/$d"
				d=${d%/*}
			done
		done
		[ -f "$S/product/etc/tropo/fit.sh" ] && . "$S/product/etc/tropo/fit.sh" && fit "$S"
		;;
esac
