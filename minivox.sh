#!/bin/bash
cd "$(dirname "$0")"
if pgrep -f "[m]inivox/venv/bin/python src/main.py" >/dev/null; then
  notify-send "MiniVox" "Already running / Déjà en cours d'exécution"
  exit 0
fi
# dotool types through a keyboard layout of its own: give it GNOME's first one,
# such as fr+oss, unless it is already set.
if [ -z "$DOTOOL_XKB_LAYOUT" ]; then
  layout=$(gsettings get org.gnome.desktop.input-sources sources 2>/dev/null |
    grep -o "'xkb', '[^']*'" | head -1 | cut -d"'" -f4)
  export DOTOOL_XKB_LAYOUT=${layout%%+*}
  [ "$layout" != "${layout#*+}" ] && export DOTOOL_XKB_VARIANT=${layout#*+}
fi
[ -n "$DOTOOL_XKB_LAYOUT" ] || unset DOTOOL_XKB_LAYOUT
# venv/bin/python directly rather than `source venv/bin/activate`: activate
# hard-codes the venv's absolute path and breaks once the folder moves.
export PYTHONUNBUFFERED=1
exec venv/bin/python run.py
