#!/bin/sh
# keystore.sh - the key that the releases of Tropo Tab are signed with, for the workflow (.github/workflows/build.yml).
#
# Android takes an update only when it is signed with the same key as what is installed. So there is one key, made by the
# workflow itself the first time it runs, and kept where only who may push to the repository can see it: in a release that is
# never published (a draft, "signing-key"), with its password. It isn't in the repository, nor in any log. app/signing.sha256
# says which key it is; a build with another one stops here rather than make an app that can't update the one you have.
#
#   tools/keystore.sh FOLDER        FOLDER/tropo-tab.jks and FOLDER/password
#
# Needs gh with a token that may write to the repository (GH_TOKEN), and keytool.
set -eu
folder=$1
here=$(cd "$(dirname "$0")/.." && pwd)
want=$(cat "$here/app/signing.sha256" 2>/dev/null || true)
mkdir -p "$folder"
umask 077
tag=signing-key
id=$(gh api "repos/$GITHUB_REPOSITORY/releases?per_page=100" --jq ".[] | select(.draft and .tag_name == \"$tag\") | .id" | head -1)
if [ -n "$id" ]; then
	for name in tropo-tab.jks password; do
		asset=$(gh api "repos/$GITHUB_REPOSITORY/releases/$id/assets" --jq ".[] | select(.name == \"$name\") | .id")
		gh api -H "Accept: application/octet-stream" "repos/$GITHUB_REPOSITORY/releases/assets/$asset" > "$folder/$name"
	done
elif [ -n "$want" ]; then
	echo "The signing key is gone from the draft release \"$tag\", and app/signing.sha256 wants it: put it back, or take that" \
		"file away for a new key (every tablet then has to have the app taken off before it takes a new one)" >&2
	exit 1
else
	head -c 24 /dev/urandom | base64 | tr -d '+/=\n' > "$folder/password"
	keytool -genkeypair -keystore "$folder/tropo-tab.jks" -storetype PKCS12 -storepass:file "$folder/password" -alias tropo-tab \
		-keyalg RSA -keysize 3072 -validity 20000 -dname "CN=Tropo Tab" > /dev/null 2>&1
	gh release create "$tag" "$folder/tropo-tab.jks" "$folder/password" --repo "$GITHUB_REPOSITORY" --draft --title "The signing key" \
		--notes "The key that Tropo Tab's releases are signed with, and its password. Leave this a draft: then only who may push to this repository can see it. Don't delete it: without it no new version updates an installed one. A copy somewhere safe is a good idea."
	echo "Made the signing key" >&2
fi
got=$(keytool -list -v -keystore "$folder/tropo-tab.jks" -storepass:file "$folder/password" -alias tropo-tab 2>/dev/null |
	sed -n 's/^.*SHA256: *//p' | head -1 | tr -d ': \r' | tr 'A-F' 'a-f')
[ ${#got} = 64 ] || { echo "The signing key doesn't open" >&2; exit 1; }
echo "The signing key's certificate, SHA-256: $got"
if [ -n "$want" ] && [ "$got" != "$want" ]; then
	echo "That isn't the key that app/signing.sha256 says: stopped" >&2
	exit 1
fi
