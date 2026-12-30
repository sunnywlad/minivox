"""Checks of the interface, with real Qt windows drawn off screen.

    venv/bin/python scripts/test_ui.py

Runs in a temporary folder: neither the settings, nor the word lists, nor the
clipboard, nor the keyboard of this computer are touched.
"""

import os
import sys
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, os.path.join(REPO_ROOT, 'src'))

from PyQt5.QtCore import QObject, Qt  # noqa: E402
from PyQt5.QtWidgets import QApplication  # noqa: E402

import autostart  # noqa: E402
import main  # noqa: E402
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

    def remaining_typing_seconds(self):
        return 0

    @property
    def text(self):
        return join_typed(self.fragments)


class _App(main.MiniVoxApp):
    """The application without its microphone, keyboard, tray icon nor model."""

    def __init__(self, qt):
        QObject.__init__(self)
        self.app = qt
        self.result_thread = self.spelling_thread = None
        self.cursor = CursorGuard()
        self.history = DictationHistory()
        self.input_simulator = _Screen()
        self.on_screen = ''
        self.sounds = 0

    def list_recent_dictations(self):
        pass

    def _play_completion_sound(self):
        self.sounds += 1

    def dictate(self, *fragments):
        self.on_screen = ''
        self.result_thread = main.StreamingASRThread(None)
        for fragment in fragments:
            self.on_transcription_complete(fragment)

    def wait_for_spelling(self):
        self.spelling_thread.wait()
        self.app.processEvents()


def test_spelling_corrected_at_the_end(qt):
    real_correct = main.grammar.correct
    main.grammar.correct = lambda text, _folder: text.replace('les thé', 'les thés')
    os.makedirs(os.path.join('models', 'grammalecte'))
    ConfigManager.set_config_value('masculine', 'post_processing', 'speaker_gender')
    ConfigManager.set_config_value('fr', 'model_options', 'common', 'language')
    app = _App(qt)
    app.input_simulator.fragments = ['Avant. ']
    app.dictate('Je suis', ' déçue. ', '\b\b par les thé. ')
    app.finish_dictation()
    assert not app.sounds, 'the sound says the text is final'
    app.wait_for_spelling()
    assert app.input_simulator.text == 'Avant. Je suis déçu par les thés. '
    assert app.history.last == 'Je suis déçu par les thés.' and app.sounds == 1

    # After a click, nothing on screen may change; the tray menu has the correction.
    app.dictate('Tous les thé. ')
    app.finish_dictation()
    app.cursor.user_acted()
    before = app.input_simulator.text
    app.wait_for_spelling()
    assert app.input_simulator.text == before
    assert app.history.last == 'Tous les thés.' and app.sounds == 2

    # A click while dictating: the start is elsewhere, so nothing is erased.
    app.dictate('Un, les thé')
    app.cursor.user_acted()
    app.on_transcription_complete('\b\bdeux ')
    assert app.on_screen == 'deux '
    app.history.end()

    # The next dictation has begun: it is left alone.
    app.dictate('Voici les thé. ')
    app.finish_dictation()
    app.dictate('La suite')
    before = app.input_simulator.text
    app.wait_for_spelling()
    assert app.input_simulator.text == before and app.on_screen == 'La suite'
    assert app.history.last == 'Voici les thés.'
    app.history.end()

    # The checker fails, or the language has none: the text stays, the sound comes.
    def fail(_text, _folder):
        raise main.grammar.GrammarError('broken')
    main.grammar.correct = fail
    sounds, checked = app.sounds, app.spelling_thread
    app.dictate('Et les thé. ')
    app.finish_dictation()
    app.wait_for_spelling()
    assert app.on_screen == 'Et les thé. ' and app.sounds == sounds + 1
    assert app.spelling_thread is not checked
    checked = app.spelling_thread
    ConfigManager.set_config_value('en', 'model_options', 'common', 'language')
    app.dictate('Hello. ')
    app.finish_dictation()
    assert app.spelling_thread is checked and app.sounds == sounds + 2
    ConfigManager.set_config_value('fr', 'model_options', 'common', 'language')
    main.grammar.correct = real_correct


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
    checks = [test_spelling_corrected_at_the_end, test_pill, test_keys, test_settings,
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
