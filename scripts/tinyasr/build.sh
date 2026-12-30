#!/bin/sh
# Build libtinyasr.so and fetch the French model into models/tinyasr-fr.
# Needs git, curl and cargo. Usage: scripts/tinyasr/build.sh
set -eu
COMMIT=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
REPO=https://github.com/dkaraush/tinyasr

here=$(cd "$(dirname "$0")" && pwd)
target=$(cd "$here/../.." && pwd)/models/tinyasr-fr
work=$(mktemp -d "${TMPDIR:-/var/tmp}/tinyasr.XXXXXX")
trap 'rm -rf "$work"' EXIT

git clone -q --filter=blob:none --no-checkout "$REPO" "$work"
git -C "$work" sparse-checkout set src include
git -C "$work" checkout -q "$COMMIT"
patch -d "$work" -p1 < "$here/exact-phrases.patch"
(cd "$work" && cargo rustc --release --features c-api --crate-type cdylib)

mkdir -p "$target"
for file in fr-de.tzf:model.tzf silero_vad.onnx:silero_vad.onnx; do
  curl -sSfL "https://raw.githubusercontent.com/dkaraush/tinyasr/$COMMIT/models/${file%%:*}.gz" |
    gunzip > "$target/${file##*:}"
done
cp "$work/target/release/libtinyasr.so" "$target/"
echo "TinyASR ready in $target"
