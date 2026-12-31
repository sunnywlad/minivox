#!/bin/sh
# Install MiniVox on Linux (x86-64): a Python environment, the French speech
# model and an entry in the applications menu. Nothing needs root.
set -eu
cd "$(dirname "$0")"

RELEASE=https://github.com/sunnywlad/minivox/releases/download/tinyasr-c2e03f2
TINYASR=https://raw.githubusercontent.com/dkaraush/tinyasr/c2e03f26442ab2e4b9e14c3919a85eede2f86d84/models

PYTHON=${PYTHON:-python3}
unpacking=$(mktemp -d "${TMPDIR:-/var/tmp}/minivox.XXXXXX")
trap 'rm -rf "$unpacking"' EXIT

say() { printf '\n%s\n' "$1"; }

# check FILE SHA256
check() { echo "$2  $1" | sha256sum --check --status > /dev/null 2>&1; }

# fetch URL FILE SHA256: download, unpack a .gz, and keep the file only if it is
# the expected one. A file already right is left alone.
fetch() {
  check "$2" "$3" && return
  echo "  $(basename "$2")"
  curl -fL --progress-bar "$1" -o "$unpacking/file"
  case $1 in *.gz) gunzip < "$unpacking/file" > "$unpacking/plain" ;;
             *) mv "$unpacking/file" "$unpacking/plain" ;; esac
  check "$unpacking/plain" "$3" || { echo "Unexpected content: $1" >&2; exit 1; }
  mv "$unpacking/plain" "$2"
}

say 'Python environment'
[ -x venv/bin/python ] || "$PYTHON" -m venv venv
venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt || {
  echo 'One package is built on the spot and needs a compiler. On Debian or Ubuntu:' >&2
  echo '  sudo apt install gcc python3-dev python3-venv    then run this again.' >&2
  exit 1
}

say 'Speech model'
mkdir -p models/tinyasr-fr
fetch "$RELEASE/libtinyasr.so" models/tinyasr-fr/libtinyasr.so \
  d44bc69f937ab50d4bf07cab79f7cd479e1b1c1495c225edcab1b72afd124702
fetch "$TINYASR/fr-de.tzf.gz" models/tinyasr-fr/model.tzf \
  18d414e8063fc51930fde88790432d1072043f8a23962c494371471d3cdbb4dc
fetch "$TINYASR/silero_vad.onnx.gz" models/tinyasr-fr/silero_vad.onnx \
  f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31

say 'English model, for a second language'
mkdir -p models/tinyasr-en
fetch "$TINYASR/en-ru-uk.tzf.gz" models/tinyasr-en/model.tzf \
  78ab8bfdf294829dcc804ec9403283bb9ce4e69483ea59812c49ea5934b7ee69
fetch "$TINYASR/tinylid.bin.gz" models/tinyasr-en/tinylid.bin \
  fd4535843d26625a3267b5ca269e145007c62188da718672930bb409653e64bc
ln -sf ../tinyasr-fr/libtinyasr.so ../tinyasr-fr/silero_vad.onnx models/tinyasr-en/

say 'Applications menu'
applications=${XDG_DATA_HOME:-$HOME/.local/share}/applications
mkdir -p "$applications"
cat > "$applications/minivox.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=MiniVox
Comment=Local voice dictation
Comment[fr]=Dictée vocale locale
Exec="$PWD/minivox.sh"
Icon=$PWD/assets/logo.png
Terminal=false
Categories=Utility;
ENTRY

missing=''
command -v dotool > /dev/null ||
  missing="$missing
  - dotool, which types the text: https://git.sr.ht/~geb/dotool"
venv/bin/python -c 'import sounddevice' 2> /dev/null ||
  missing="$missing
  - PortAudio, which reads the microphone: sudo apt install libportaudio2"
id -nG | grep -qw input ||
  missing="$missing
  - the right to hear the dictation key: sudo usermod -aG input $(id -un), then log in again"
if [ -n "$missing" ]; then
  say "Still needed:$missing"
else
  say 'Ready: open MiniVox from the applications menu, then press F9 to dictate.'
fi
