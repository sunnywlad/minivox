#!/bin/sh
# Build TinyASR's library and fetch its models into models/. Needs git, curl and
# cargo, on Linux or in Git Bash on Windows. Usage: scripts/tinyasr/build.sh
set -eu
cd "$(dirname "$0")/../.."
. scripts/tinyasr/models.sh

work=$(mktemp -d "${TMPDIR:-/var/tmp}/tinyasr.XXXXXX")
trap 'rm -rf "$work"' EXIT

# Files as published: with Windows line ends the patch would not apply.
git -c core.autocrlf=false clone -q --filter=blob:none --no-checkout \
  -c core.autocrlf=false https://github.com/dkaraush/tinyasr "$work"
git -C "$work" sparse-checkout set src include
git -C "$work" checkout -q "$TINYASR_COMMIT"
patch -d "$work" -p1 < scripts/tinyasr/exact-phrases.patch
(cd "$work" && cargo rustc --release --features c-api --crate-type cdylib)

mkdir -p models/tinyasr-fr
for library in libtinyasr.so tinyasr.dll; do
  [ ! -f "$work/target/release/$library" ] || cp "$work/target/release/$library" models/tinyasr-fr/
done
fetch_models
echo "TinyASR ready in models/"
