"""Tell whether the user is typing in a terminal, through GNOME accessibility.

Wayland hides the focused window from other programs; the accessibility bus does
tell. Only terminals are asked: after questions to every application, background
programs of GNOME were found frozen, using a whole processor core each. Run as a
script: the bindings (python3-gi) belong to the system's Python, not to this
application's environment.
"""

import subprocess
import sys
import threading
from pathlib import Path

SYSTEM_PYTHON = '/usr/bin/python3'
TIMEOUT_SECONDS = 1.5
UNHURRIED_TIMEOUT_SECONDS = 15

# Program names as the kernel gives them, 15 characters at most.
TERMINALS = frozenset((
    'ptyxis', 'gnome-terminal-', 'kgx', 'ghostty', 'tilix', 'terminator'))
# Terminals that draw their own window: the accessibility bus never lists them.
SILENT_TERMINALS = frozenset((
    'kitty', 'alacritty', 'foot', 'footclient', 'wezterm-gui', 'konsole', 'xterm'))

ACCESSIBLE = 'org.a11y.atspi.Accessible'
ACTIVE_STATE = 1 << 1  # ATSPI_STATE_ACTIVE


# The terminal that had the focus when the dictation started, None while unknown.
_at_start = None


def look_ahead():
    """Ask in the background, as a dictation starts: a machine short of memory
    may be too slow to answer by the time a line break is spoken."""
    global _at_start
    _at_start = None
    if sys.platform == 'win32':
        return  # Windows answers at once, see windows.py

    def ask():
        global _at_start
        _at_start = focused_terminal(UNHURRIED_TIMEOUT_SECONDS)
    threading.Thread(target=ask, daemon=True).start()


def typing_in_a_terminal():
    """True in a terminal, and whenever it cannot be ruled out."""
    name = focused_terminal()
    late = name is None
    if late:
        name = _at_start
    # When no listed terminal has the focus, a silent one that is running may.
    terminal = (name is None or name != ''
                or not SILENT_TERMINALS.isdisjoint(_running_programs()))
    print(f"Line break: focus on {'?' if name is None else name or 'no known terminal'}"
          f"{' when the dictation started' if late and name is not None else ''}, "
          f"taken for {'a terminal' if terminal else 'another window'}.")
    return terminal


def focused_terminal(timeout=TIMEOUT_SECONDS):
    """The name of the terminal that has the focus; '' when none does, None when
    the question could not be answered."""
    try:
        answer = subprocess.run([SYSTEM_PYTHON, '-I', __file__], capture_output=True,
                                text=True, timeout=timeout, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'Focused window unknown: {type(error).__name__}, {timeout} s allowed.')
        return None
    return answer.stdout.strip()


def _program_name(pid):
    """'' when the process has just ended."""
    try:
        return Path(f'/proc/{pid}/comm').read_text().strip().lower()
    except OSError:
        return ''


def _running_programs():
    return {_program_name(entry.name) for entry in Path('/proc').glob('[0-9]*')}


def _ask_accessibility_bus():
    """The name of the listed terminal whose window is active, '' when none is.

    Raises when a terminal does not answer: it may be the one.
    """
    from gi.repository import Gio, GLib

    def call(bus, name, path, interface, method, arguments=None):
        return bus.call_sync(name, path, interface, method, arguments, None,
                             Gio.DBusCallFlags.NONE, -1, None).unpack()[0]

    session = Gio.bus_get_sync(Gio.BusType.SESSION)
    address = call(session, 'org.a11y.Bus', '/org/a11y/bus', 'org.a11y.Bus', 'GetAddress')
    bus = Gio.DBusConnection.new_for_address_sync(
        address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT
        | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
    for owner, root in call(bus, 'org.a11y.atspi.Registry', '/org/a11y/atspi/accessible/root',
                            ACCESSIBLE, 'GetChildren'):
        # The bus itself answers this one, not the application.
        program = _program_name(call(
            bus, 'org.freedesktop.DBus', '/org/freedesktop/DBus', 'org.freedesktop.DBus',
            'GetConnectionUnixProcessID', GLib.Variant('(s)', (owner,))))
        if program not in TERMINALS:
            continue
        for window in call(bus, owner, root, ACCESSIBLE, 'GetChildren'):
            if call(bus, *window, ACCESSIBLE, 'GetState')[0] & ACTIVE_STATE:
                return program
    return ''


if __name__ == '__main__':
    sys.stdout.write(_ask_accessibility_bus())
