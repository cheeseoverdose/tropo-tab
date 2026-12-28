#!/bin/sh
# overlay.sh OUT.apk - the few of Android's own settings that Tropo OS changes (os/overlay), as Android wants them: an app with
# nothing in it but those. Signed with the releases' key where the workflow has it, else with this computer's debug key
set -eu
here=$(cd "$(dirname "$0")" && pwd)
tools=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -1)
sdk=$(ls -d "$ANDROID_HOME"/platforms/android-3[5-9]* | sort -V | head -1)
tmp=$(mktemp -d)
"$tools/aapt2" compile --dir "$here/overlay/res" -o "$tmp/res.zip"
"$tools/aapt2" link -o "$tmp/1.apk" -I "$sdk/android.jar" --manifest "$here/overlay/AndroidManifest.xml" "$tmp/res.zip"
"$tools/zipalign" -f 4 "$tmp/1.apk" "$tmp/2.apk"
if [ -n "${TAB_KEYSTORE:-}" ]; then
	"$tools/apksigner" sign --ks "$TAB_KEYSTORE" --ks-key-alias tropo-tab --ks-pass env:TAB_KEYSTORE_PASSWORD \
		--key-pass env:TAB_KEYSTORE_PASSWORD --out "$1" "$tmp/2.apk"
else
	# (Gradle makes it with the first debug build, in one of these)
	for k in "${ANDROID_USER_HOME:-/none}" "$HOME/.android" "${XDG_CONFIG_HOME:-$HOME/.config}/.android"; do
		[ -f "$k/debug.keystore" ] && key=$k/debug.keystore && break
	done
	"$tools/apksigner" sign --ks "${key:?no debug key yet: build something with Gradle first}" --ks-key-alias androiddebugkey --ks-pass pass:android --out "$1" "$tmp/2.apk"
fi
rm -rf "$tmp"
