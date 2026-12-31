#!/bin/sh
# Use dist/MiniVox-Setup.exe as a user would. For a machine without MiniVox only:
# it ends by uninstalling it.
set -eu
cd "$(dirname "$0")/../.."
export MSYS_NO_PATHCONV=1

app=$(cygpath -u "$LOCALAPPDATA")/Programs/MiniVox
shortcut=$(cygpath -u "$APPDATA")/Microsoft/Windows/'Start Menu'/Programs/MiniVox.lnk
[ ! -e "$app" ] || { echo 'MiniVox is installed here: not touched.' >&2; exit 1; }

install() { dist/MiniVox-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART; }

install
[ -f "$shortcut" ]
[ -f "$app/LICENSE.tinyasr" ]
explorer.exe "$(cygpath -w "$shortcut")" || true  # it always exits with 1
for _ in $(seq 40); do grep -q F9 "$app/minivox.log" 2> /dev/null && break; sleep 1; done
cat "$app/minivox.log"
grep -q F9 "$app/minivox.log"
taskkill /F /IM pythonw.exe
sleep 2

echo '# kept' >> "$app/src/config.yaml"
echo Alyra > "$app/hotwords.txt"
install
grep -q '# kept' "$app/src/config.yaml"
grep -q Alyra "$app/hotwords.txt"
echo 'A new version keeps the settings and the words.'

"$app/unins000.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
for _ in $(seq 20); do [ -e "$app" ] || break; sleep 1; done
[ ! -e "$app" ] && [ ! -e "$shortcut" ]
echo 'Uninstalled, nothing left.'
