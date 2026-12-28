#!/bin/sh
# build.sh - web/map-wasm.js out of map.c: needs clang and lld (Debian, Ubuntu: apt install clang lld)
set -e
cd "$(dirname "$0")"
out=../../app/src/main/python/tropotab/web/map-wasm.js
wasm=$(mktemp)
trap 'rm -f "$wasm"' EXIT
clang --target=wasm32 -O3 -msimd128 -mbulk-memory -ffast-math -Wall -Wextra -Wno-parentheses -nostdlib \
  -Wl,--no-entry -Wl,--strip-all -Wl,-z,stack-size=65536 -o "$wasm" map.c
python3 - "$wasm" "$out" map.c <<'END'
import base64, hashlib, sys
wasm, source = open(sys.argv[1], "rb").read(), open(sys.argv[3], "rb").read()
with open(sys.argv[2], "w") as f:
    f.write("// map-wasm.js - made by tools/map/build.sh out of tools/map/map.c, whose SHA-256 is\n// %s\n" % hashlib.sha256(source).hexdigest())
    f.write('"use strict";\nconst MAP_WASM = "%s";\n' % base64.b64encode(wasm).decode())
    f.write('if (typeof module !== "undefined") module.exports = MAP_WASM; // the tests\n')
print("%d bytes of it" % len(wasm))
END
