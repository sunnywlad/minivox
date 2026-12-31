# Functions to fetch TinyASR's models. Sourced by install.sh and build.sh, from the
# application's folder, on Linux and in Git Bash on Windows.

TINYASR_COMMIT=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
TINYASR_MODELS=https://raw.githubusercontent.com/dkaraush/tinyasr/$TINYASR_COMMIT/models

# check FILE SHA256
check() { echo "$2  $1" | sha256sum --check --status > /dev/null 2>&1; }

# fetch URL FILE SHA256: download, unpack a .gz, and keep the file only if it is
# the expected one. A file already right is left alone.
fetch() {
  check "$2" "$3" && return
  echo "  $(basename "$2")"
  curl -fL --progress-bar "$1" -o "$2.part"
  case $1 in *.gz) gunzip < "$2.part" > "$2.plain" && rm "$2.part" ;;
             *) mv "$2.part" "$2.plain" ;; esac
  check "$2.plain" "$3" || { rm "$2.plain"; echo "Unexpected content: $1" >&2; exit 1; }
  mv "$2.plain" "$2"
}

# fetch_models: French, and English as a second language. The library, tinyasr.dll
# or libtinyasr.so, must already be in models/tinyasr-fr.
fetch_models() {
  mkdir -p models/tinyasr-fr models/tinyasr-en
  fetch "$TINYASR_MODELS/fr-de.tzf.gz" models/tinyasr-fr/model.tzf \
    18d414e8063fc51930fde88790432d1072043f8a23962c494371471d3cdbb4dc
  fetch "$TINYASR_MODELS/silero_vad.onnx.gz" models/tinyasr-fr/silero_vad.onnx \
    f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31
  fetch "$TINYASR_MODELS/en-ru-uk.tzf.gz" models/tinyasr-en/model.tzf \
    78ab8bfdf294829dcc804ec9403283bb9ce4e69483ea59812c49ea5934b7ee69
  fetch "$TINYASR_MODELS/tinylid.bin.gz" models/tinyasr-en/tinylid.bin \
    fd4535843d26625a3267b5ca269e145007c62188da718672930bb409653e64bc
  for shared in models/tinyasr-fr/*tinyasr.* models/tinyasr-fr/silero_vad.onnx; do
    ln -sf "../tinyasr-fr/$(basename "$shared")" models/tinyasr-en/  # Git Bash copies it
  done
}
