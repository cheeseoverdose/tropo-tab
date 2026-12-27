# fit.sh - what Tropo OS changes in LineageOS's own files, as it is put on and again after an update of LineageOS has put
# them back. Sourced in the recovery, with the system folder to fit: fit /mnt/system/system

fit() {
	# No set-up wizard: Tropo OS's own first screen is in its place
	rm -rf "$1/system_ext/priv-app/LineageSetupWizard"
	# New Zealand's English and time, until Tropo's pages say otherwise. (Written into the file there is, so that it stays
	# whose it was)
	sed -e 's/^ro\.product\.locale=.*/ro.product.locale=en-NZ/' -e '/^persist\.sys\.timezone=/d' "$1/build.prop" > /tmp/tropo-build.prop &&
		echo "persist.sys.timezone=Pacific/Auckland" >> /tmp/tropo-build.prop &&
		grep -q "^ro\.build\.version\.sdk=" /tmp/tropo-build.prop &&
		cat /tmp/tropo-build.prop > "$1/build.prop"
	rm -f /tmp/tropo-build.prop
}
