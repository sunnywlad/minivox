"""What MiniVox asks of Windows itself."""

import ctypes
import os
import sys

WINDOWS = sys.platform == 'win32'

# Programs, in lower case, where "à la ligne" is not the usual Shift+Enter.
TERMINALS = frozenset((
    'windowsterminal.exe', 'cmd.exe', 'powershell.exe', 'pwsh.exe', 'mintty.exe',
    'alacritty.exe', 'wezterm-gui.exe'))
DOCUMENTS = frozenset((  # Enter sends nothing there, and makes a real paragraph
    'winword.exe', 'outlook.exe', 'olk.exe', 'onenote.exe', 'powerpnt.exe', 'notepad.exe',
    'wordpad.exe', 'soffice.bin', 'notepad++.exe'))
SPREADSHEETS = frozenset(('excel.exe',))

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PATH_CHARS = 32768


def foreground_program():
    """The program of the window being typed in, such as 'winword.exe'; '' if unknown."""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    kernel32.OpenProcess.restype = ctypes.c_void_p
    pid = ctypes.c_uint32()
    user32.GetWindowThreadProcessId(
        ctypes.c_void_p(user32.GetForegroundWindow()), ctypes.byref(pid))
    process = ctypes.c_void_p(
        kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid))
    if not process:
        return ''
    path, size = ctypes.create_unicode_buffer(_PATH_CHARS), ctypes.c_uint32(_PATH_CHARS)
    found = kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
    kernel32.CloseHandle(process)
    return os.path.basename(path.value).lower() if found else ''


def character_key(char):
    """The pynput key typing ``char`` itself, whatever the layout and Caps Lock.

    pynput presses the key of the keyboard that bears the character when there is
    one: with Caps Lock on, "a" would come out as "A".
    """
    from pynput._util.win32 import KEYBDINPUT
    from pynput.keyboard import KeyCode

    class Character(KeyCode):
        def _parameters(self, is_press):
            if ord(self.char) > 0xFFFF:
                raise ValueError(self.char)  # pynput then sends it in two halves
            return {'wVk': 0, 'wScan': ord(self.char),
                    'dwFlags': KEYBDINPUT.UNICODE | (0 if is_press else KEYBDINPUT.KEYUP)}
    return Character.from_char(char)


def newline_key(program, terminal_key, elsewhere_key):
    """The key that breaks a line in ``program`` without sending a message."""
    if program in TERMINALS:
        return terminal_key
    if program in DOCUMENTS:
        return 'enter'
    if program in SPREADSHEETS:
        return 'alt+enter'  # Enter would leave the cell
    return elsewhere_key
