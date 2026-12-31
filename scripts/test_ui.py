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

import yaml  # noqa: E402
from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, Qt  # noqa: E402
from PyQt5.QtGui import QMouseEvent  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402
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
from windows import WINDOWS  # noqa: E402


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
        self.result_thread = None
        self.cursor = CursorGuard()
        self.history = DictationHistory()
        self.input_simulator = _Screen()
        self.sounds = 0

    def list_recent_dictations(self):
        pass

    def _play_completion_sound(self):
        self.sounds += 1

    def dictate(self, *fragments):
        self.result_thread = main.StreamingASRThread(None)
        for fragment in fragments:
            self.on_transcription_complete(fragment)


def test_a_dictation_ends(qt):
    app = _App(qt)
    app.input_simulator.fragments = ['Avant. ']
    app.dictate('Un', ' deux. ', '\b\b et trois. ')
    assert app.input_simulator.text == 'Avant. Un deux et trois. '
    app.finish_dictation()
    assert app.history.entries == ['Un deux et trois.'] and app.sounds == 1

    # Nothing was said: no entry in the tray menu, but the sound still comes.
    app.finish_dictation()
    assert app.history.entries == ['Un deux et trois.'] and app.sounds == 2

    # A click while dictating: the start is elsewhere, so nothing is erased.
    app.dictate('Quatre. ')
    before = app.input_simulator.text
    app.cursor.user_acted()
    app.on_transcription_complete('\b\bCinq. ')
    assert app.input_simulator.text == before + 'Cinq. '

    # A click while the text is being typed counts for the next fragment.
    typewrite = app.input_simulator.typewrite
    app.input_simulator.typewrite = lambda text: (typewrite(text), app.cursor.user_acted())
    app.on_transcription_complete('Six. ')
    assert app.cursor.moved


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


def _mouse_events(start, end):
    """A press at one place of the screen, and a move to another."""
    return [QMouseEvent(kind, QPointF(), QPointF(at), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
            for kind, at in ((QEvent.MouseButtonPress, start), (QEvent.MouseMove, end))]


def test_pill_stays_where_it_is_dropped(qt):
    app = _App(qt)
    window = pill.StatusWindow()
    clicks = []
    window.closeSignal.connect(lambda: clicks.append(1))
    window.dropped.connect(app.keep_pill_position)
    window.updateStatus('listening')
    free = qt.primaryScreen().availableGeometry()
    assert window.pos() == free.topLeft() + QPoint(pill.FROM_LEFT, 0), 'its usual place'

    def drag_to(centre, end=lambda: QTest.mouseRelease(window, Qt.LeftButton)):
        start = window.pos() + QPoint(window.width() // 2, window.height() // 2)
        press, move = _mouse_events(start, centre)
        window.mousePressEvent(press)
        app.cursor.user_acted()  # the key listener hears the button too
        window.mouseMoveEvent(move)
        window.updateStatus('listening:9')  # a new state must not send it back
        end()

    # Far beyond the top left corner: it stops there, whole, and is not a click.
    drag_to(QPoint(-500, -500))
    assert window.pos() == free.topLeft() and not clicks
    assert not app.cursor.moved, 'dragging the pill does not move the text cursor'
    with open(os.path.join('src', 'config.yaml')) as f:
        saved = yaml.safe_load(f)['misc']['pill_position']
    assert saved == ConfigManager.get_config_value('misc', 'pill_position')

    # Words make it wider: it grows inside the screen. The next start finds it there.
    window.updateStatus('muted')
    assert window.pos() == free.topLeft()
    again = pill.StatusWindow(QPoint(*saved))
    again.updateStatus('starting')
    assert again.pos() == free.topLeft()

    # A dictation ending during the drag keeps the place too.
    window.updateStatus('listening')
    middle = free.center()
    drag_to(middle, end=lambda: window.updateStatus('idle'))
    assert ConfigManager.get_config_value('misc', 'pill_position') == [middle.x(), middle.y()]

    # A screen that is gone: back on the one that is left.
    lost = pill.StatusWindow(QPoint(90000, 90000))
    lost.updateStatus('starting')
    assert free.contains(lost.geometry())

    # A press without moving is still a click, and it does count as one.
    window.updateStatus('listening')
    app.cursor.user_acted()
    QTest.mouseClick(window, Qt.LeftButton)
    assert clicks == [1] and app.cursor.moved


def test_keys(_qt):
    assert key_name(Qt.Key_F9, Qt.NoModifier) == 'f9'
    assert key_name(Qt.Key_Space, Qt.ControlModifier | Qt.ShiftModifier) == 'ctrl+shift+space'
    assert key_name(Qt.Key_D, Qt.MetaModifier) == 'meta+d'
    assert key_name(Qt.Key_D, Qt.NoModifier) is None, 'the letter could not be typed any more'


def test_settings(qt):
    window = SettingsWindow()
    window.show()
    assert not window.has_changed(), window.new_values()
    assert not autostart.is_enabled()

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
    assert ('run.py' if WINDOWS else 'minivox.sh') in autostart.entry()

    if WINDOWS:  # an older folder is still the one that starts
        command = autostart.entry()
        autostart._set_run_value('"C:\\old\\pythonw.exe" "C:\\old\\run.py"')
        autostart.follow_folder()
        assert autostart.entry() == command

    window.show()
    assert not window.has_changed()
    window._autostart.setChecked(False)
    assert window.save()
    assert not autostart.is_enabled()


def test_second_language_is_offered_once_installed(_qt):
    path = ('model_options', 'common', 'second_language')
    ConfigManager.set_config_value('tinyasr', 'model_options', 'local', 'engine')
    os.makedirs(os.path.join('models', 'tinyasr-fr'))
    window = SettingsWindow()
    window.show()
    assert path not in window._readers, 'offered without its model'
    window.close()
    os.makedirs(os.path.join('models', 'tinyasr-en'))
    open(os.path.join('models', 'tinyasr-en', 'tinylid.bin'), 'w').close()
    window.show()
    assert window._readers[path]() == 'en' and not window.has_changed(), 'not on by default'

    ConfigManager.set_config_value(None, *path)  # "None" chosen, then saved
    ConfigManager.save_config()
    ConfigManager.reload_config()
    assert ConfigManager.get_config_value(*path) is None, 'the default came back'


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
    checks = [test_a_dictation_ends, test_pill, test_pill_stays_where_it_is_dropped,
              test_keys, test_settings,
              test_second_language_is_offered_once_installed, test_french_has_every_text]
    with tempfile.TemporaryDirectory() as folder:
        autostart.RUN_KEY = r'Software\MiniVox checks'  # not this computer's own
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
