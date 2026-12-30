"""Checks of the interface, with real Qt windows drawn off screen.

    venv/bin/python scripts/test_ui.py

Runs in a temporary folder: neither the settings, nor the word lists, nor the
clipboard, nor the keyboard of this computer are touched.
"""

import os
import sys
import tempfile
import types

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, os.path.join(REPO_ROOT, 'src'))

from PyQt5.QtCore import QObject, Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

import autostart  # noqa: E402
import main  # noqa: E402
import text_cleaner  # noqa: E402
from dictation_history import DictationHistory  # noqa: E402
from typed_text import CursorGuard, join_typed  # noqa: E402
from ui import status_window as pill  # noqa: E402
from ui.i18n import _FRENCH, set_language, tr  # noqa: E402
from ui.key_button import key_name  # noqa: E402
from ui.settings_window import SettingsWindow  # noqa: E402
from utils import ConfigManager  # noqa: E402


class _Screen:
    """Stands for the window being typed in."""

    def __init__(self):
        self.fragments = []

    def typewrite(self, text):
        self.fragments.append(text)

    @property
    def text(self):
        return join_typed(self.fragments)


class _App(main.MiniVoxApp):
    """The application without its microphone, keyboard, tray icon nor model."""

    def __init__(self, qt):
        QObject.__init__(self)
        self.app = qt
        self.result_thread = self.cleanup_thread = None
        self.settings_window = SettingsWindow()
        self.cursor = CursorGuard()
        self.history = DictationHistory()
        self.input_simulator = _Screen()
        self.clean_when_done = False
        self.late_correction = None
        self.on_screen, self.before_cleanup = '', None
        self.notes = []

    def show_note(self, note, seconds=None):
        self.notes.append(note)

    def dictate(self, *fragments):
        self.on_screen, self.before_cleanup = '', None
        self.result_thread = main.StreamingASRThread(None)
        for fragment in fragments:
            self.on_transcription_complete(fragment)
        self.history.end()

    def press_correct(self):
        self.clean_last_dictation()
        if self.cleanup_thread and self.cleanup_thread.isRunning():
            self.cleanup_thread.wait()
        self.app.processEvents()


def test_correction_in_place(qt):
    copied = []
    main.copy_to_clipboard = lambda text, _clipboard: copied.append(text)
    main.clean = lambda text, *_paths: text.replace('mais mais', 'mais')
    ConfigManager.set_config_value('masculine', 'post_processing', 'speaker_gender')
    app = _App(qt)
    app.input_simulator.fragments = ['Avant. ']
    app.dictate('Je suis', ' déçue. ', '\b\b mais mais content. ')
    app.press_correct()
    assert app.input_simulator.text == 'Avant. Je suis déçu mais content. '
    app.press_correct()
    assert app.input_simulator.text == 'Avant. Je suis déçue mais mais content. '
    app.press_correct()
    assert app.input_simulator.text == 'Avant. Je suis déçu mais content. '
    assert not copied

    # After a click, nothing on screen may change.
    app.cursor.user_acted()
    before = app.input_simulator.text
    app.press_correct()
    assert app.input_simulator.text == before
    assert copied == ['Je suis déçu mais content.'], copied

    # A click while dictating: the start is elsewhere, so nothing is erased.
    copied.clear()
    app.dictate('Un mais mais')
    app.cursor.user_acted()
    app.on_transcription_complete('\b\bdeux ')
    assert app.on_screen == 'deux '
    app.history.end()

    # The next dictation begins before the correction is ready: it is handed
    # over at the end, and that dictation is left alone.
    app.remember_dictation = app._play_completion_sound = lambda: None
    app.input_simulator.remaining_typing_seconds = lambda: 0
    app.dictate('Trois mais mais quatre')
    app.clean_last_dictation()
    app.dictate('La suite')
    dictating = types.SimpleNamespace(isRunning=lambda: True, wait=lambda: None)
    app.result_thread = dictating
    before = app.input_simulator.text
    app.cleanup_thread.wait()
    app.app.processEvents()
    assert not copied
    app.on_streaming_finished()
    assert copied == ['Trois mais quatre'] and app.input_simulator.text == before, copied
    app.on_streaming_finished()
    assert len(copied) == 1
    main.clean = text_cleaner.clean


def test_pill(_qt):
    set_language('fr')
    assert pill.pill_state('listening') == (pill.LISTENING, '')
    assert pill.pill_state('listening:3') == (pill.LISTENING, '')
    assert pill.pill_state('listening:9') == (pill.LATE, '')
    assert pill.pill_state('muted') == (pill.PROBLEM, 'Micro muet')
    assert pill.pill_state('idle') == (None, '')
    window = pill.StatusWindow()
    window.updateStatus('starting')
    assert window.isVisible() and window.width() == pill.BARE_WIDTH + 2 * pill.MARGIN
    for status in ('listening', 'listening:9', 'draining', 'muted', 'note:Prêt'):
        window.updateStatus(status)
        window.updateLevel(0.7)
        window.grab()
    window.updateStatus('idle')
    assert not window.isVisible()
    window.updateStatus('muted')
    window.updateStatus('idle')
    assert window.isVisible(), 'a problem must stay long enough to be read'
    window.updateStatus('starting')
    window.updateStatus('idle')
    assert not window.isVisible()


def test_keys(_qt):
    assert key_name(Qt.Key_F9, Qt.NoModifier) == 'f9'
    assert key_name(Qt.Key_Space, Qt.ControlModifier | Qt.ShiftModifier) == 'ctrl+shift+space'
    assert key_name(Qt.Key_D, Qt.MetaModifier) == 'meta+d'
    assert key_name(Qt.Key_D, Qt.NoModifier) is None, 'the letter could not be typed any more'


def test_settings(qt):
    window = SettingsWindow()
    window.show()
    assert not window.has_changed(), window.new_values()
    assert not os.path.exists(autostart._entry_path())

    window._keys[0]._finish('f10')
    window._tables[0]._insert(['Alyra'])
    window._tables[1]._insert(['alira', 'Alyra'])
    window._tables[1]._insert(['half a row', ''])
    window._autostart.setChecked(True)
    assert window.has_changed() and window._save_button.isEnabled()
    saved = []
    window.settings_saved.connect(lambda: saved.append(True))
    assert window.save() and saved
    assert not os.path.exists(os.path.join('src', 'config.yaml.tmp'))
    qt.processEvents()
    ConfigManager.reload_config()
    assert ConfigManager.get_config_value('recording_options', 'activation_key') == 'f10'
    assert open('hotwords.txt', encoding='utf-8').read() == 'Merion\nAlyra\n'
    assert open('corrections.txt', encoding='utf-8').read() == 'alira = Alyra\n'
    assert 'minivox.sh' in open(autostart._entry_path()).read()

    window.show()
    assert not window.has_changed()
    window._autostart.setChecked(False)
    assert window.save()
    assert not os.path.exists(autostart._entry_path())


def test_french_has_every_text(_qt):
    """A text shown through tr() and missing in French would stay in English."""
    import re
    missing = set()
    for folder in ('src', os.path.join('src', 'ui')):
        for name in os.listdir(os.path.join(REPO_ROOT, folder)):
            if name.endswith('.py'):
                with open(os.path.join(REPO_ROOT, folder, name), encoding='utf-8') as f:
                    for quote, text in re.findall(r"\btr\(\s*(['\"])((?:(?!\1).)+)\1", f.read()):
                        missing.update({text} - set(_FRENCH))
    assert not missing, missing
    set_language('en')
    assert tr('Settings') == 'Settings'


def run():
    checks = [test_correction_in_place, test_pill, test_keys, test_settings,
              test_french_has_every_text]
    with tempfile.TemporaryDirectory() as folder:
        os.environ['XDG_CONFIG_HOME'] = os.path.join(folder, 'config')
        os.chdir(folder)
        os.mkdir('src')
        os.symlink(os.path.join(REPO_ROOT, 'assets'), 'assets')
        with open('hotwords.txt', 'w', encoding='utf-8') as f:
            f.write('Merion\n')
        qt = QApplication([])
        ConfigManager.initialize()
        ConfigManager.set_config_value(False, 'misc', 'print_to_terminal')
        ConfigManager.save_config()
        failures = 0
        for check in checks:
            try:
                check(qt)
                print(f'  ok  {check.__name__}')
            except Exception:  # noqa: BLE001 - report every check
                failures += 1
                print(f'  FAIL {check.__name__}')
                import traceback
                traceback.print_exc()
        os.chdir(REPO_ROOT)
    print(f'{failures} of {len(checks)} checks failed.' if failures
          else f'All {len(checks)} checks passed.')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(run())
