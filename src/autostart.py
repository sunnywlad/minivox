"""Start MiniVox with the desktop session, through the freedesktop autostart folder."""

import os
import sys

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = '''[Desktop Entry]
Type=Application
Name=MiniVox
Exec="{launcher}"
Icon={icon}
Terminal=false
X-GNOME-Autostart-enabled=true
'''


def _entry_path():
    config = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    return os.path.join(config, 'autostart', 'minivox.desktop')


def is_supported():
    return sys.platform.startswith('linux')


def is_enabled():
    return os.path.exists(_entry_path())


def set_enabled(enabled):
    path = _entry_path()
    if enabled:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(ENTRY.format(launcher=os.path.join(APP_DIR, 'minivox.sh'),
                                 icon=os.path.join(APP_DIR, 'assets', 'logo.png')))
    elif os.path.exists(path):
        os.remove(path)
