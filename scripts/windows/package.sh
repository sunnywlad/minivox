#!/bin/sh
# Make dist/MiniVox-Setup.exe, which installs MiniVox on Windows with nothing else
# needed. Usage, in Git Bash on Windows, with Python 3.11 and Inno Setup 6, after
# scripts/tinyasr/build.sh: scripts/windows/package.sh
set -eu
cd "$(dirname "$0")/../.."
. scripts/tinyasr/models.sh

version=$(sed -n 's/^## \[MiniVox \(.*\)\].*/\1/p' CHANGELOG.md | head -n 1)
[ -n "$version" ]
out=dist/MiniVox
rm -rf "$out"
mkdir -p "$out/python" "$out/models"

fetch https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip dist/python.zip \
  009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b
python -m zipfile -e dist/python.zip "$out/python"
# This file alone says where that Python looks for modules.
printf '%s\n' python311.zip . 'Lib\site-packages' '..\src' > "$out/python/python311._pth"
python -m pip install --quiet --target "$out/python/Lib/site-packages" -r requirements.txt

git archive HEAD assets src run.py LICENSE | tar -x -C "$out"
cp -rL models/tinyasr-fr models/tinyasr-en "$out/models/"
cp scripts/windows/THIRD-PARTY.txt "$out/"
fetch "https://raw.githubusercontent.com/dkaraush/tinyasr/$TINYASR_COMMIT/LICENSE" \
  "$out/LICENSE.tinyasr" cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30

MSYS_NO_PATHCONV=1 "/c/Program Files (x86)/Inno Setup 6/ISCC.exe" /Qp "/DVersion=$version" \
  'scripts\windows\installer.iss'
ls -l dist/MiniVox-Setup.exe
