"""Name the application whose window has the focus, through GNOME accessibility.

Wayland hides the focused window from other programs; the accessibility bus does
tell. Run as a script: the bindings (python3-gi, gir1.2-atspi-2.0) belong to the
system's Python, not to this application's environment.
"""

import subprocess
import sys

SYSTEM_PYTHON = '/usr/bin/python3'
TIMEOUT_SECONDS = 1.5

TERMINALS = frozenset((
    'ptyxis', 'gnome-terminal-server', 'gnome-terminal', 'kgx', 'konsole', 'kitty',
    'alacritty', 'ghostty', 'foot', 'wezterm', 'tilix', 'terminator', 'xterm'))


def focused_app():
    """The focused application's name in lower case, '' when unknown."""
    try:
        answer = subprocess.run([SYSTEM_PYTHON, '-I', __file__], capture_output=True,
                                text=True, timeout=TIMEOUT_SECONDS, check=True)
    except (OSError, subprocess.SubprocessError):
        return ''
    return answer.stdout.strip().lower()


def _ask_accessibility_bus():
    import gi
    gi.require_version('Atspi', '2.0')
    from gi.repository import Atspi, GLib
    desktop = Atspi.get_desktop(0)
    for app_index in range(desktop.get_child_count()):
        try:
            app = desktop.get_child_at_index(app_index)
            for index in range(app.get_child_count() if app else 0):
                window = app.get_child_at_index(index)
                if window and window.get_state_set().contains(Atspi.StateType.ACTIVE):
                    return app.get_name()
        except GLib.Error:
            continue  # an application that does not answer
    return ''


if __name__ == '__main__':
    sys.stdout.write(_ask_accessibility_bus() or '')
