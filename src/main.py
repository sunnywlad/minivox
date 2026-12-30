import os
import sys
import threading

import sounddevice
import soundfile
from PyQt5.QtCore import QObject, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QAction, QMessageBox

import grammar
from agreement import Agreement
from dictation_history import DictationHistory, copy_to_clipboard
from key_listener import KeyListener
from result_thread import ResultThread
from streaming_asr import StreamingASRThread
from text_cleaner import CleaningError, clean
from ui.add_word_dialog import AddWordDialog
from ui.front import open_in_front
from ui.i18n import set_language, tr
from ui.settings_window import SettingsWindow
from ui.status_window import StatusWindow
from transcription import create_local_model
from typed_text import CursorGuard, join_typed, retype, split_erasures
from focused_app import look_ahead
from input_simulation import InputSimulator
from utils import ConfigManager


LOGO_PATH = os.path.join('assets', 'logo.png')
CHIME_PATH = os.path.join('assets', 'chime.wav')
CHIME_VOLUME = 0.18
NOTE_SECONDS = 4
HISTORY_LABEL_CHARS = 60


class CleanupThread(QThread):
    """Corrects a text away from the interface."""

    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, text, options):
        super().__init__()
        self.text = text
        self._options = options

    def run(self):
        try:
            text = clean(self.text,self._options.get('cleanup_server'),
                         self._options.get('cleanup_model'))
            grammar_dir = self._options.get('grammar_dir')
            if grammar_dir and os.path.isdir(grammar_dir):
                text = grammar.correct(text, grammar_dir)
            agreement = Agreement.from_config(self._options)
            self.done.emit(agreement.apply(text) if agreement else text)
        except (CleaningError, grammar.GrammarError) as error:
            self.failed.emit(str(error))


class MiniVoxApp(QObject):
    # Keys are heard on another thread; the signal brings the request here.
    cleanupRequested = pyqtSignal()

    def __init__(self):
        """
        Initialize the application, opening settings window if no configuration file is found.
        """
        super().__init__()
        self.restarting = False
        # GNOME finds the name and icon to show through these two.
        self.app = QApplication(['minivox'] + sys.argv[1:])
        self.app.setApplicationName('minivox')
        # It lives in the tray: closing a window must not end it.
        self.app.setQuitOnLastWindowClosed(False)
        self.app.setWindowIcon(QIcon(LOGO_PATH))

        ConfigManager.initialize()
        set_language(ConfigManager.get_config_value('misc', 'interface_language'))

        self.settings_window = SettingsWindow()
        self.settings_window.settings_closed.connect(self.on_settings_closed)
        self.settings_window.settings_saved.connect(self.restart_app)

        if ConfigManager.config_file_exists():
            self.initialize_components()
        else:
            print('No valid configuration file found. Opening settings window...')
            self.settings_window.show()

    def initialize_components(self):
        """
        Initialize the components of the application.
        """
        self.input_simulator = InputSimulator()

        self.key_listener = KeyListener()
        self.key_listener.add_callback("on_activate", self.on_activation)
        self.key_listener.add_callback("on_deactivate", self.on_deactivation)
        self.key_listener.add_callback("on_cleanup", self.cleanupRequested.emit)
        self.cleanupRequested.connect(self.clean_last_dictation)
        self.cursor = CursorGuard(watching=self.key_listener.hears_only_the_user)
        self.key_listener.add_callback("on_user_action", self.cursor.user_acted)
        self.history = DictationHistory()
        self.cleanup_thread = None
        self.clean_when_done = False
        self.late_correction = None  # what F8 found while the next dictation was running
        self.on_screen = ''  # the dictated text that surely ends at the cursor
        self.before_cleanup = None  # what F8 replaced there, to bring it back

        model_options = ConfigManager.get_config_section('model_options')
        model_path = model_options.get('local', {}).get('model_path')
        self.local_model = create_local_model() if not model_options.get('use_api') else None

        self.result_thread = None

        if not ConfigManager.get_config_value('misc', 'hide_status_window'):
            self.status_window = StatusWindow()
            self.status_window.closeSignal.connect(self.stop_result_thread)

        self.create_tray_icon()
        self.key_listener.start()
        activation_key = ConfigManager.get_config_value('recording_options', 'activation_key')
        self.show_note(tr('Ready: {key}', key=activation_key.upper()), NOTE_SECONDS)

    def create_tray_icon(self):
        """
        Create the system tray icon and its context menu.
        """
        self.tray_icon = QSystemTrayIcon(QIcon(LOGO_PATH), self.app)

        tray_menu = QMenu()

        settings_action = QAction(tr('Settings'), self.app)
        settings_action.triggered.connect(lambda: open_in_front(self.settings_window))
        tray_menu.addAction(settings_action)

        self.add_word_dialog = AddWordDialog(
            ConfigManager.get_config_value('model_options', 'local', 'parakeet_hotwords_file'),
            ConfigManager.get_config_value('model_options', 'local', 'corrections_file'))
        add_word_action = QAction(tr('Add a word...'), self.app)
        add_word_action.triggered.connect(lambda: open_in_front(self.add_word_dialog))
        tray_menu.addAction(add_word_action)

        self.history_menu = tray_menu.addMenu(tr('Copy a recent dictation'))
        self.history_menu.setEnabled(False)

        if ConfigManager.get_config_value('post_processing', 'cleanup_model'):
            cleanup_action = QAction(tr('Correct the last dictation'), self.app)
            cleanup_action.triggered.connect(self.clean_last_dictation)
            tray_menu.addAction(cleanup_action)

        exit_action = QAction(tr('Quit'), self.app)
        exit_action.triggered.connect(self.exit_app)
        tray_menu.addAction(exit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

    def remember_dictation(self):
        """Close the current dictation and list it in the tray menu."""
        if not self.history.end():
            return
        self.history_menu.clear()
        for text in self.history.entries:
            label = text if len(text) <= HISTORY_LABEL_CHARS else text[:HISTORY_LABEL_CHARS] + '…'
            action = self.history_menu.addAction(label.replace('&', '&&').replace('\n', ' '))
            action.triggered.connect(
                lambda _checked, text=text: copy_to_clipboard(text, self.app.clipboard()))
        self.history_menu.setEnabled(True)

    def show_note(self, note, seconds=None):
        """Say something in the status window, unless a dictation is using it."""
        ConfigManager.console_print(note)
        if (ConfigManager.get_config_value('misc', 'hide_status_window')
                or (self.result_thread and self.result_thread.isRunning())):
            return
        self.status_window.updateStatus(f'note:{note}')
        if seconds:
            QTimer.singleShot(int(seconds * 1000), self._close_note)

    def _close_note(self):
        if not (self.result_thread and self.result_thread.isRunning()):
            self.status_window.updateStatus('idle')

    def clean_last_dictation(self):
        """Correct the last dictation where it was typed, or undo that.

        During a dictation, end it first. If the user typed or clicked since,
        the corrected text is copied instead, ready to paste.
        """
        if self.settings_window.choosing_key or (
                self.cleanup_thread and self.cleanup_thread.isRunning()):
            return
        if self.result_thread and self.result_thread.isRunning():
            if isinstance(self.result_thread, StreamingASRThread):
                self.clean_when_done = True
                self.stop_result_thread()
            return
        if self.before_cleanup is not None and self.cursor.can_erase:
            self.replace_on_screen(self.before_cleanup)
            self.show_note(tr('Switched back'), NOTE_SECONDS)
            return
        if not self.history.last:
            self.show_note(tr('Nothing to correct'), NOTE_SECONDS)
            return
        self.cleanup_thread = CleanupThread(
            self.history.last, ConfigManager.get_config_section('post_processing'))
        self.cleanup_thread.done.connect(self.on_cleaned)
        self.cleanup_thread.failed.connect(
            lambda reason: self.show_note(tr('Not corrected: {reason}', reason=reason), NOTE_SECONDS))
        self.show_note(tr('Correcting...'))
        self.cleanup_thread.start()

    def on_cleaned(self, text):
        """Put the corrected text in place, or in the clipboard if that is unsafe."""
        original = self.cleanup_thread.text
        if text == original:
            self.show_note(tr('Nothing to correct'), NOTE_SECONDS)
        elif self.result_thread and self.result_thread.isRunning():
            self.late_correction = text  # a new dictation has begun: wait for its end
        elif self.cursor.can_erase and self.on_screen.strip() == original:
            trailing = self.on_screen[len(self.on_screen.rstrip()):]
            self.replace_on_screen(text + trailing)
            self.show_note(tr('Corrected'), NOTE_SECONDS)
        else:
            self.offer_to_paste(text)

    def offer_to_paste(self, text):
        """Hand over a corrected text that cannot be put in place."""
        copy_to_clipboard(text, self.app.clipboard())
        self.show_note(tr('Corrected, ready to paste'), NOTE_SECONDS)

    def replace_on_screen(self, text):
        """Rewrite the dictated text that ends at the cursor."""
        self.before_cleanup = self.on_screen
        self.input_simulator.typewrite(retype(self.on_screen, text))
        self.cursor.text_typed()
        self.on_screen = text

    def cleanup(self):
        if self.result_thread and self.result_thread.isRunning():
            if isinstance(self.result_thread, StreamingASRThread):
                # Hard shutdown: drop the backlog instead of transcribing it.
                self.result_thread.abort()
            else:
                self.result_thread.stop()
        if self.key_listener:
            self.key_listener.stop()
        if self.input_simulator:
            self.input_simulator.cleanup()

    def exit_app(self):
        """
        Exit the application.
        """
        self.cleanup()
        QApplication.quit()

    def restart_app(self):
        """Restart the application to apply the new settings."""
        self.restarting = True
        self.exit_app()

    def on_settings_closed(self):
        """
        If settings is closed without saving on first run, initialize the components with default values.
        """
        if not os.path.exists(os.path.join('src', 'config.yaml')):
            QMessageBox.information(
                self.settings_window,
                'Using Default Values',
                'Settings closed without saving. Default values are being used.'
            )
            self.initialize_components()

    def on_activation(self):
        """
        Called when the activation key combination is pressed.
        """
        if self.settings_window.choosing_key:
            return
        if self.result_thread and self.result_thread.isRunning():
            recording_mode = ConfigManager.get_config_value('recording_options', 'recording_mode')
            if recording_mode == 'press_to_toggle':
                self.result_thread.stop_recording()
            elif recording_mode == 'continuous':
                self.stop_result_thread()
            return

        self.start_result_thread()

    def on_deactivation(self):
        """
        Called when the activation key combination is released.
        """
        if ConfigManager.get_config_value('recording_options', 'recording_mode') == 'hold_to_record':
            if self.result_thread and self.result_thread.isRunning():
                self.result_thread.stop_recording()

    def start_result_thread(self):
        """
        Start the result thread to record audio and transcribe it.

        In continuous and hold_to_record modes with use_streaming true this
        starts a streaming session: one microphone stream stays open until the
        activation key is pressed again, or released, feeding a single LocalAgreement decoder that types out
        text as soon as two successive decodes agree on it. With use_streaming
        false, and in every other mode, the legacy record-then-transcribe
        thread is used instead.
        """
        if self.result_thread and self.result_thread.isRunning():
            return
        self.on_screen, self.before_cleanup = '', None
        if ConfigManager.get_config_value('post_processing', 'newline_key'):
            look_ahead()

        recording_mode = ConfigManager.get_config_value('recording_options', 'recording_mode')
        use_live_text = (recording_mode in ('continuous', 'hold_to_record')
                         and ConfigManager.get_config_value('recording_options', 'use_streaming'))
        if use_live_text:
            self.result_thread = StreamingASRThread(self.local_model, self.cursor)
            self.result_thread.sessionFinished.connect(self.on_streaming_finished)
        else:
            self.result_thread = ResultThread(self.local_model)
        if not ConfigManager.get_config_value('misc', 'hide_status_window'):
            self.result_thread.statusSignal.connect(self.status_window.updateStatus)
            if use_live_text:
                self.result_thread.levelSignal.connect(self.status_window.updateLevel)
        self.result_thread.resultSignal.connect(self.on_transcription_complete)
        self.result_thread.start()

    def stop_result_thread(self):
        """
        Stop the result thread.

        For a streaming session this returns immediately: the microphone closes
        at once, then the consumer keeps typing out what was already captured,
        finishing with the tail LocalAgreement was still holding back.
        """
        if self.result_thread and self.result_thread.isRunning():
            self.result_thread.stop()

    def _play_completion_sound(self):
        """Play a soft chime once transcription and UI cleanup are complete."""
        if not ConfigManager.get_config_value('misc', 'noise_on_completion'):
            return
        def _play():
            try:
                sound, rate = soundfile.read(CHIME_PATH)
                sounddevice.play(sound * CHIME_VOLUME, rate, blocking=True)
            except Exception as exc:
                ConfigManager.console_print(f'Could not play completion sound: {exc}')

        threading.Thread(target=_play, name='ww-completion-sound', daemon=True).start()

    def on_streaming_finished(self):
        """Play the completion sound after the status card closes and queued typing finishes."""
        self.remember_dictation()
        if self.late_correction:
            self.result_thread.wait()  # the note shows only once it has ended
            self.offer_to_paste(self.late_correction)
            self.late_correction = None
        if self.clean_when_done:
            self.clean_when_done = False
            self.result_thread.wait()
            self.clean_last_dictation()
        QApplication.processEvents()
        delay_ms = int(self.input_simulator.remaining_typing_seconds() * 1000)

        def _play_if_still_idle():
            if self.result_thread and self.result_thread.isRunning():
                return
            self._play_completion_sound()

        if delay_ms > 0:
            QTimer.singleShot(delay_ms, _play_if_still_idle)
        else:
            _play_if_still_idle()

    def on_transcription_complete(self, result):
        """
        When the transcription is complete, type the result and start listening for the activation key again.
        """
        if self.cursor.moved:  # what was typed may not end at the cursor any more
            self.on_screen = ''
            _, result = split_erasures(result)
        self.on_screen = join_typed([self.on_screen, result])
        self.input_simulator.typewrite(result)
        self.cursor.text_typed()
        self.history.add(result)

        if isinstance(self.result_thread, StreamingASRThread):
            # Mid-stream chunks stay silent; on_streaming_finished plays once after drain.
            return

        self.remember_dictation()
        self._play_completion_sound()

        if ConfigManager.get_config_value('recording_options', 'recording_mode') == 'continuous':
            self.start_result_thread()
        else:
            self.key_listener.start()

    def run(self):
        """
        Start the application.
        """
        status = self.app.exec_()
        if self.restarting:
            os.execv(sys.executable, [sys.executable] + sys.argv)
        sys.exit(status)


if __name__ == '__main__':
    app = MiniVoxApp()
    app.run()
