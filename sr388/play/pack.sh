#!/usr/bin/env bash
# Collect the page that plays the room: pack.sh sr388.ips OUTDIR [START, a number of STARTS in room.py]. Needs player/build/core.wasm (player/build.sh).
# The core and the patch go in as base64 text, because the page's host refuses binary files.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$2"
cp "$here/index.html" "$here/../../player/core.js" "$2/"
sed -i "s/data-start=\"0\"/data-start=\"${3:-0}\"/" "$2/index.html"
python3 - "$here/../../player/build/core.wasm" "$1" "$2" <<'P'
import base64, sys, zlib
wasm, ips, out = sys.argv[1:]
open(out + "/core.txt", "wb").write(base64.b64encode(zlib.compress(open(wasm, "rb").read(), 9)))
open(out + "/patch.txt", "wb").write(base64.b64encode(open(ips, "rb").read()))
P
