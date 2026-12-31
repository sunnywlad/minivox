"""Start MiniVox with the desktop session: freedesktop folder, or Windows registry."""

import os
import sys

from windows import WINDOWS

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = '''[Desktop Entry]
Type=Application
Name=MiniVox
Exec="{launcher}"
Icon={icon}
Terminal=false
X-GNOME-Autostart-enabled=true
'''
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = 'MiniVox'


def _entry_path():
    config = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
    return os.path.join(config, 'autostart', 'minivox.desktop')


def is_supported():
    return WINDOWS or sys.platform.startswith('linux')


def entry():
    """What the system will run or read at the next session; None when it is off."""
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                return winreg.QueryValueEx(key, RUN_NAME)[0]
        except FileNotFoundError:
            return None
    try:
        with open(_entry_path(), encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return None


def is_enabled():
    return entry() is not None


def follow_folder():
    """On Windows, a new version comes in a new folder: start that one from now on."""
    if WINDOWS and entry() not in (None, _run_command()):
        set_enabled(True)


def set_enabled(enabled):
    if WINDOWS:
        _set_run_value(_run_command() if enabled else None)
        return
    path = _entry_path()
    if enabled:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(ENTRY.format(launcher=os.path.join(APP_DIR, 'minivox.sh'),
                                 icon=os.path.join(APP_DIR, 'assets', 'logo.png')))
    elif os.path.exists(path):
        os.remove(path)


def _run_command():
    """run.py with the Python running now, in its version without a console."""
    python = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    return f'"{python}" "{os.path.join(APP_DIR, "run.py")}"'


def _set_run_value(command):
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if command is not None:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, command)
        elif is_enabled():
            winreg.DeleteValue(key, RUN_NAME)
