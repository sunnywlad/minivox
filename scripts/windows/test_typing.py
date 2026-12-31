"""Type in a real window of Windows, as a dictation does, and listen to the keyboard.

    python scripts/windows/test_typing.py

It takes the focus for a few seconds: do not touch the keyboard meanwhile.
"""

import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, 'src'))
os.chdir(REPO_ROOT)

from PyQt5.QtTest import QTest  # noqa: E402
from PyQt5.QtWidgets import QApplication, QPlainTextEdit  # noqa: E402

import windows  # noqa: E402
from input_simulation import InputSimulator  # noqa: E402
from key_listener import KeyListener  # noqa: E402
from microphones import list_microphones  # noqa: E402
from typed_text import CursorGuard  # noqa: E402
from ui.front import open_in_front  # noqa: E402
from ui.theme import current_theme  # noqa: E402
from utils import ConfigManager  # noqa: E402

qt = QApplication([])
ConfigManager.initialize()
page = QPlainTextEdit()
open_in_front(page)
QTest.qWait(1000)
print('Focus on', windows.foreground_program(), '- microphones:', list_microphones())
print('Colours:', current_theme())
assert windows.foreground_program().startswith('python'), 'the window did not get the focus'

listener = KeyListener()
cursor = CursorGuard(watching=listener.hears_only_the_user)
listener.add_callback('on_user_action', cursor.user_acted)
listener.start()
QTest.qWait(500)

from pynput.keyboard import Controller, Key  # noqa: E402

keyboard = InputSimulator()
Controller().tap(Key.caps_lock)  # it must change nothing
keyboard.typewrite("Ça marche : « l'œuvre » d'Éloïse 🙂, 100 % à 9 h… Really? ")
keyboard.typewrite('\b\b!\nDeux.')
Controller().tap(Key.caps_lock)
QTest.qWait(500)
typed = page.toPlainText().replace('\u2028', '\n')  # Shift+Enter breaks a line this way
print(repr(typed))
listener.stop()
assert typed == "Ça marche : « l'œuvre » d'Éloïse 🙂, 100 % à 9 h… Really!\nDeux."
assert cursor.can_erase, 'MiniVox took its own typing for the user\'s'
print('Typing works.')
