"""Tell whether the user is typing in a terminal, through GNOME accessibility.

Wayland hides the focused window from other programs; the accessibility bus does
tell. Run as a script: the bindings (python3-gi, gir1.2-atspi-2.0) belong to the
system's Python, not to this application's environment.
"""

import os
import subprocess
import sys
import threading
from pathlib import Path

SYSTEM_PYTHON = '/usr/bin/python3'
TIMEOUT_SECONDS = 1.5
UNHURRIED_TIMEOUT_SECONDS = 15

# Terminals that draw their own window: the accessibility bus never lists them.
# Names as the kernel gives them, 15 characters at most.
_SILENT_TERMINALS = frozenset((
    'kitty', 'alacritty', 'foot', 'footclient', 'wezterm-gui', 'konsole', 'xterm'))
TERMINALS = _SILENT_TERMINALS | {
    'ptyxis', 'gnome-terminal-server', 'gnome-terminal', 'kgx', 'ghostty', 'wezterm',
    'tilix', 'terminator'}


# What had the focus when the dictation started, None while unknown.
_at_start = None


def look_ahead():
    """Ask in the background, as a dictation starts: a machine short of memory
    may be too slow to answer by the time a line break is spoken."""
    global _at_start
    _at_start = None

    def ask():
        global _at_start
        _at_start = focused_app(UNHURRIED_TIMEOUT_SECONDS)
    threading.Thread(target=ask, daemon=True).start()


def typing_in_a_terminal():
    """True in a terminal, and whenever it cannot be ruled out."""
    app = focused_app()
    late = app is None
    if late:
        app = _at_start
    # When nobody claims the focus, it is an application the bus does not list,
    # such as Firefox, or one of the silent terminals if one is running.
    terminal = (app is None or app in TERMINALS
                or not app and not _SILENT_TERMINALS.isdisjoint(_running_programs()))
    print(f"Line break: focus on {'?' if app is None else app or 'an unlisted application'}"
          f"{' when the dictation started' if late and app is not None else ''}, "
          f"taken for {'a terminal' if terminal else 'another window'}.")
    return terminal


def focused_app(timeout=TIMEOUT_SECONDS):
    """The focused application's name in lower case; '' when none claims the
    focus, None when the question could not be answered."""
    try:
        answer = subprocess.run([SYSTEM_PYTHON, '-I', __file__], capture_output=True,
                                text=True, timeout=timeout, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'Focused window unknown: {type(error).__name__}, {timeout} s allowed.')
        return None
    return answer.stdout.strip().lower()


def _running_programs():
    names = set()
    for comm in Path('/proc').glob('[0-9]*/comm'):
        try:
            names.add(comm.read_text().strip().lower())
        except OSError:
            continue  # it has just ended
    return names


def _ask_accessibility_bus():
    """The focused application's name, '' when none claims the focus.

    Raises when an application did not answer and no other has the focus: it may
    be the one. The application that runs this script is skipped: it is waiting
    for the answer, so it could not reply, and it never has the focus here.
    """
    import gi
    gi.require_version('Atspi', '2.0')
    from gi.repository import Atspi, GLib
    desktop = Atspi.get_desktop(0)
    unanswered = None
    for app_index in range(desktop.get_child_count()):
        try:
            app = desktop.get_child_at_index(app_index)
            if app and app.get_process_id() == os.getppid():
                continue
            for index in range(app.get_child_count() if app else 0):
                window = app.get_child_at_index(index)
                if window and window.get_state_set().contains(Atspi.StateType.ACTIVE):
                    return app.get_name()
        except GLib.Error as error:
            unanswered = error
    if unanswered:
        raise unanswered
    return ''


if __name__ == '__main__':
    sys.stdout.write(_ask_accessibility_bus() or '')
