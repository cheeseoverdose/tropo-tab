#!/bin/sh
# build.sh - web/sea3d-wasm.js out of reader.c: needs clang and lld (Debian, Ubuntu: apt install clang lld)
set -e
cd "$(dirname "$0")"
out=../../app/src/main/python/tropotab/web/sea3d-wasm.js
wasm=$(mktemp)
trap 'rm -f "$wasm"' EXIT
clang --target=wasm32 -O3 -msimd128 -mbulk-memory -ffast-math -Wall -Wextra -nostdlib \
  -Wl,--no-entry -Wl,--strip-all -Wl,-z,stack-size=65536 -o "$wasm" reader.c
python3 - "$wasm" "$out" reader.c <<'END'
import base64, hashlib, sys
wasm, source = open(sys.argv[1], "rb").read(), open(sys.argv[3], "rb").read()
with open(sys.argv[2], "w") as f:
    f.write("// sea3d-wasm.js - made by tools/sea3d/build.sh out of tools/sea3d/reader.c, whose SHA-256 is\n// %s\n" % hashlib.sha256(source).hexdigest())
    f.write('"use strict";\nconst SEA3D_WASM = "%s";\n' % base64.b64encode(wasm).decode())
    f.write('if (typeof module !== "undefined") module.exports = SEA3D_WASM; // the tests\n')
print("%d bytes of it" % len(wasm))
END
