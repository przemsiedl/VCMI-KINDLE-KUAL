#!/usr/bin/env bash
# Build the pinned VCMI client, server and libraries in a fresh staging directory.
set -euo pipefail
repo=$(cd -- "$(dirname -- "$0")/.." && pwd)
upstream="$repo/vendor/vcmi"
pin=6901839ae9760dfcd1d5ff2c4aa4ef6968fee752
mode=${1:-build}
case "$mode" in build|--prepare-only) ;; *) echo "Usage: $0 [--prepare-only]" >&2; exit 2 ;; esac
jobs=${JOBS:-1}
[[ "$jobs" =~ ^[1-8]$ ]] || { echo "JOBS must be between 1 and 8" >&2; exit 2; }
git_at() { local dir=$1; shift; git -c safe.directory="$dir" -C "$dir" "$@"; }
[[ $(git_at "$upstream" rev-parse --show-toplevel) == "$upstream" ]] ||
  { echo "Initialize vendor/vcmi first (see README)." >&2; exit 1; }
[[ $(git_at "$upstream" rev-parse HEAD) == "$pin" ]] ||
  { echo "Unexpected upstream commit; expected $pin." >&2; exit 1; }
for nested in AI/FuzzyLite dependencies; do
  expected=$(git_at "$upstream" rev-parse "HEAD:$nested")
  [[ $(git_at "$upstream/$nested" rev-parse HEAD) == "$expected" ]] ||
    { echo "Initialize pinned submodule $nested first (see README)." >&2; exit 1; }
done
mkdir -p "$repo/build/armhf"
stage=$(mktemp -d "$repo/build/armhf/job.XXXXXXXX")
mkdir "$stage/source"
git_at "$upstream" archive HEAD | tar -xf - -C "$stage/source"
for nested in AI/FuzzyLite dependencies; do
  mkdir -p "$stage/source/$nested"
  git_at "$upstream/$nested" archive HEAD | tar -xf - -C "$stage/source/$nested"
done
for name in static-creature-previews fixed-hero-camera patterned-building-flags steady-battle-outlines; do
  applied="$repo/patches/vcmi-1.7.5/$name.patch"
  patch --batch --forward -d "$stage/source" -p1 < "$applied"
done
echo "Prepared pinned, patched source: $stage/source"
if [[ "$mode" == --prepare-only ]]; then exit 0; fi
for program in cmake ninja arm-linux-gnueabihf-gcc arm-linux-gnueabihf-g++ arm-linux-gnueabihf-strip; do
  command -v "$program" >/dev/null || { echo "Missing $program; use the Bookworm build image." >&2; exit 1; }
done
cmake -S "$stage/source" -B "$stage/cmake" -G Ninja \
  "-DCMAKE_TOOLCHAIN_FILE=$repo/build-scripts/armhf.cmake" -DCMAKE_INSTALL_PREFIX=/usr \
  -DBIN_DIR=games -DLIB_DIR=lib/arm-linux-gnueabihf/vcmi -DDATA_DIR=share/vcmi \
  -DCMAKE_BUILD_TYPE=Release '-DCMAKE_CXX_FLAGS_RELEASE=-O2 -g0 -DNDEBUG' \
  -DENABLE_LAUNCHER=OFF -DENABLE_EDITOR=OFF -DENABLE_TEST=OFF -DENABLE_GITVERSION=OFF \
  -DENABLE_VIDEO=OFF -DENABLE_MMAI=OFF -DENABLE_DISCORD=OFF -DENABLE_TRANSLATIONS=OFF
nice -n 10 cmake --build "$stage/cmake" --parallel "$jobs"
DESTDIR="$stage/install" cmake --install "$stage/cmake" --strip
arm-linux-gnueabihf-gcc -O2 -fPIC -shared "$repo/tools/local-network.c" \
  -o "$stage/install/usr/lib/arm-linux-gnueabihf/vcmi/libvcmi-local.so" -ldl
printf '\nARM client, server, libraries and upstream data staged under %s/install/usr\n' "$stage"
printf 'The tested Kindle runtime in extension/ has not been overwritten.\n'
