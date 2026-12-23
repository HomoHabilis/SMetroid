#!/usr/bin/env bash
# Fetch the snes9x core (shipped inside the stable-retro source package), patch it and
# build engine/build/libsmcore.so. Needs curl, g++, make. No ROM is needed to build.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="$here/build"
src="$out/snes"
URL=https://files.pythonhosted.org/packages/f3/1f/77cdce888ee6d62ef36e104c5350143887695abbc02399059b2a151b6e8e/stable_retro-1.0.2.tar.gz
SHA=${SM_CORE_SHA:-9470a591173bd726e488935cf84e14671e66be8e8042f8b36a898290bdf5c467}
mkdir -p "$out"
if [ ! -d "$src" ]; then
  tgz="${SM_CORE_TGZ:-$out/stable_retro.tar.gz}"
  [ -f "$tgz" ] || curl -fL --retry 3 -o "$tgz" "$URL"
  echo "$SHA  $tgz" | sha256sum -c -
  mkdir -p "$out/x"
  tar xzf "$tgz" -C "$out/x" --wildcards '*/cores/snes/*'
  mv "$out"/x/*/cores/snes "$src"
  rm -rf "$out/x"
  patch -d "$src" -p1 < "$here/core.patch"
fi
make -C "$here" -j"$(nproc)"
