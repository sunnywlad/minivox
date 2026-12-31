"""The settings: three pages for everyone, and one that nobody should need."""

import copy
import os

from dotenv import set_key
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QListWidget, QMessageBox, QPushButton, QScrollArea, QStackedWidget,
                             QVBoxLayout, QWidget)

import autostart
from microphones import list_microphones, system_microphone
from tinyasr_asr import DETECTOR_FILE
from ui.i18n import LANGUAGES, tr
from ui.key_button import KeyButton
from ui.switch import Switch
from ui.theme import current_theme, stylesheet
from ui.word_table import WordTable
from utils import ConfigManager

SPEECH_LANGUAGES = {'fr': 'Français', 'en': 'English', 'es': 'Español', 'de': 'Deutsch',
                    'it': 'Italiano', 'pt': 'Português', 'nl': 'Nederlands'}
HOLD, TOGGLE = 'hold_to_record', 'continuous'
TINYASR_PREFIX = 'tinyasr-'
API_KEY = ('model_options', 'api', 'api_key')

# On the simple pages, or set by dragging the pill; the rest goes to the advanced one.
SIMPLE_OPTIONS = {
    ('recording_options', 'activation_key'), ('recording_options', 'recording_mode'),
    ('recording_options', 'sound_device'), ('model_options', 'common', 'language'),
    ('model_options', 'common', 'second_language'),
    ('misc', 'noise_on_completion'), ('misc', 'hide_status_window'), ('misc', 'pill_position'),
    ('misc', 'interface_language'), ('post_processing', 'spoken_commands'),
    ('post_processing', 'speaker_gender')}


def _options(schema, path=()):
    """``(path, description of the option)`` for every option of the schema."""
    for name, node in schema.items():
        if 'value' in node:
            yield path + (name,), node
        else:
            yield from _options(node, path + (name,))


def _label(text, role=None):
    label = QLabel(text)
    label.setWordWrap(True)
    if role:
        label.setProperty('role', role)
    return label


def _choice(items, value):
    """A drop-down list over ``(value, text)`` pairs; an unknown value is kept."""
    box = QComboBox()
    for item, text in items:
        box.addItem(text, item)
    if box.findData(value) < 0:
        box.addItem(str(value), value)
    box.setCurrentIndex(box.findData(value))
    return box


class _Page(QScrollArea):
    """A scrolled column of titled cards."""

    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        self._column = QVBoxLayout(content)
        self._column.setContentsMargins(24, 20, 24, 20)
        self._column.setSpacing(10)
        self._column.addStretch(1)
        self.setWidget(content)

    def add(self, widget):
        self._column.insertWidget(self._column.count() - 1, widget)
        return widget

    def add_card(self, rows):
        """``rows`` of ``(name, help or None, widget)``, separated by lines."""
        card = QFrame()
        card.setProperty('role', 'card')
        column = QVBoxLayout(card)
        column.setContentsMargins(16, 6, 16, 6)
        column.setSpacing(0)
        for index, (name, explanation, widget) in enumerate(rows):
            if index:
                line = QFrame()
                line.setProperty('role', 'line')
                line.setFixedHeight(1)
                column.addWidget(line)
            words = QVBoxLayout()
            words.setSpacing(1)
            words.addWidget(_label(name))
            if explanation:
                words.addWidget(_label(explanation, 'soft'))
            row = QHBoxLayout()
            row.setContentsMargins(0, 9, 0, 9)
            row.setSpacing(16)
            row.addLayout(words, 1)
            row.addWidget(widget)
            column.addLayout(row)
        return self.add(card)


class SettingsWindow(QWidget):
    settings_closed = pyqtSignal()
    settings_saved = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle('MiniVox')
        self.resize(760, 620)
        self._readers = {}   # path of an option -> function giving its new value
        self._keys = []
        self._tables = []
        self._autostart = None
        self._body = None
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)

    # ------------------------------------------------------------------
    # Life of the window
    # ------------------------------------------------------------------

    def showEvent(self, event):
        """Read everything again: files and devices may have changed since."""
        if self._body is None:
            self._build()
        super().showEvent(event)

    def closeEvent(self, event):
        if self.has_changed():
            answer = self._ask_to_save()
            if answer == 'cancel':
                event.ignore()
                return
            if answer == 'save':
                event.accept() if self.save() else event.ignore()
                return
        self._forget()
        event.accept()
        self.settings_closed.emit()

    def _ask_to_save(self):
        box = QMessageBox(self)
        box.setWindowTitle('MiniVox')
        box.setText(tr('Save your changes?'))
        box.setInformativeText(tr('MiniVox restarts to apply them.'))
        save = box.addButton(tr('Save'), QMessageBox.AcceptRole)
        discard = box.addButton(tr('Discard'), QMessageBox.DestructiveRole)
        box.addButton(tr('Cancel'), QMessageBox.RejectRole)
        box.exec_()
        return {save: 'save', discard: 'discard'}.get(box.clickedButton(), 'cancel')

    def _forget(self):
        self._column.removeWidget(self._body)
        self._body.deleteLater()
        self._body = None

    @property
    def choosing_key(self):
        """True while a key pressed is meant for the settings, not for dictating."""
        return self._body is not None and any(button.choosing for button in self._keys)

    # ------------------------------------------------------------------
    # Values
    # ------------------------------------------------------------------

    def new_values(self):
        """``{path: value}`` of the options changed here; ValueError on a bad one."""
        values = {path: read() for path, read in self._readers.items()}
        return {path: value for path, value in values.items()
                if value != self._current(path)}

    @staticmethod
    def _current(path):
        if path == API_KEY:
            return os.getenv('OPENAI_API_KEY') or None
        return ConfigManager.get_config_value(*path)

    def has_changed(self):
        try:
            changed = bool(self.new_values())
        except ValueError:
            changed = True
        return (changed or any(table.has_changed for table in self._tables)
                or bool(self._autostart and self._autostart.isChecked() != autostart.is_enabled()))

    def save(self):
        """Write what changed and restart; False if an option is not valid."""
        try:
            values = self.new_values()
        except ValueError as error:
            QMessageBox.warning(self, 'MiniVox', str(error))
            return False
        for table in self._tables:
            table.save()
        if self._autostart:
            autostart.set_enabled(self._autostart.isChecked())
        if API_KEY in values:
            api_key = values.pop(API_KEY) or ''
            set_key('.env', 'OPENAI_API_KEY', api_key)
            os.environ['OPENAI_API_KEY'] = api_key
        for path, value in values.items():
            ConfigManager.set_config_value(value, *path)
        if values or not ConfigManager.config_file_exists():
            ConfigManager.save_config()
        self._forget()
        self.hide()
        self.settings_saved.emit()
        return True

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------

    def _build(self):
        self._readers, self._keys, self._tables = {}, [], []
        self.setStyleSheet(stylesheet(current_theme()))
        self._body = QWidget()
        self._save_button = QPushButton(tr('Save'))
        self._save_button.setProperty('role', 'main')
        self._save_button.clicked.connect(self.save)
        cancel = QPushButton(tr('Cancel'))
        cancel.clicked.connect(self._cancel)

        names, pages = QListWidget(), QStackedWidget()
        names.setFixedWidth(150)
        for name, page in (('General', self._general()), ('Writing', self._writing()),
                           ('My words', self._words()), ('Advanced', self._advanced())):
            names.addItem(tr(name))
            pages.addWidget(page)
        names.currentRowChanged.connect(pages.setCurrentIndex)
        names.setCurrentRow(0)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(24, 8, 24, 16)
        buttons.addWidget(_label(tr('MiniVox restarts to apply them.'), 'soft'), 1)
        buttons.addWidget(cancel)
        buttons.addWidget(self._save_button)
        right = QVBoxLayout()
        right.addWidget(pages, 1)
        right.addLayout(buttons)
        row = QHBoxLayout(self._body)
        row.setContentsMargins(12, 16, 0, 0)
        row.addWidget(names)
        row.addLayout(right, 1)
        self._column.addWidget(self._body)
        self._refresh()

    def _cancel(self):
        self._forget()
        self.hide()
        self.settings_closed.emit()

    def _refresh(self):
        self._save_button.setEnabled(
            self.has_changed() or not ConfigManager.config_file_exists())

    def _general(self):
        page = _Page()
        page.add(_label(tr('General'), 'title'))
        page.add_card([
            (tr('Key to dictate'), None, self._key('recording_options', 'activation_key')),
            (tr('Way to dictate'), None, self._list(
                [(TOGGLE, tr('One press starts, another stops')),
                 (HOLD, tr('Hold the key while speaking'))],
                'recording_options', 'recording_mode')),
            (tr('Language spoken'), None, self._speech_language()),
            *self._second_language_rows(),
            (tr('Microphone'), None, self._microphone())])
        rows = [
            (tr('Sound at the end'), None, self._switch('misc', 'noise_on_completion')),
            (tr('Show the pill'), None,
             self._switch('misc', 'hide_status_window', inverted=True))]
        if autostart.is_supported():
            self._autostart = self._watched(Switch(), 'toggled')
            self._autostart.setChecked(autostart.is_enabled())
            rows.append((tr('Start with the computer'), None, self._autostart))
        rows.append((tr('Interface language'), None, self._list(
            [(None, tr('Same as the system'))] + list(LANGUAGES.items()),
            'misc', 'interface_language')))
        page.add_card(rows)
        return page

    def _writing(self):
        page = _Page()
        page.add(_label(tr('Writing'), 'title'))
        page.add_card([
            (tr('Spoken commands'), tr('Punctuation by name, "à la ligne", quotes'),
             self._switch('post_processing', 'spoken_commands')),
            (tr('Agreement when I speak about myself'),
             tr('French only: "je suis content" or "contente"'),
             self._list([(None, tr('As heard')), ('masculine', tr('Masculine')),
                         ('feminine', tr('Feminine'))], 'post_processing', 'speaker_gender'))])
        return page

    def _words(self):
        page = _Page()
        local = ConfigManager.get_config_section('model_options', 'local')
        snippets = ConfigManager.get_config_value('post_processing', 'snippets_file')
        for title, explanation, path, headers in (
                ('Words to recognise', 'Names and terms the engine would misspell.',
                 local.get('parakeet_hotwords_file'), ['Word']),
                ('Corrections', 'What is heard, then what to write.',
                 local.get('corrections_file'), ['Heard', 'Written']),
                ('Ready-made texts', 'A short phrase you say, then the long text it writes.',
                 snippets, ['Said', 'Written'])):
            if not path:
                continue
            page.add(_label(tr(title), 'title'))
            page.add(_label(tr(explanation), 'soft'))
            table = page.add(WordTable(path, [tr(header) for header in headers]))
            table.changed.connect(self._refresh_later)
            self._tables.append(table)
        return page

    def _advanced(self):
        page = _Page()
        page.add(_label(tr('Advanced'), 'title'))
        page.add(_label(
            tr('Technical options, named as in config.yaml. Nobody should need them.'), 'soft'))
        sections = {}
        for path, option in _options(ConfigManager.get_schema()):
            if path not in SIMPLE_OPTIONS:
                sections.setdefault(path[:-1], []).append((path, option))
        for section, options in sections.items():
            toggle = QPushButton(f"{' / '.join(section)}  ({len(options)})")
            toggle.setCheckable(True)
            page.add(toggle)
            card = page.add_card([(path[-1], option.get('description'),
                                   self._advanced_widget(path, option))
                                  for path, option in options])
            card.hide()
            toggle.toggled.connect(card.setVisible)
        return page

    # ------------------------------------------------------------------
    # Widgets bound to an option
    # ------------------------------------------------------------------

    def _refresh_later(self, *_):
        if self._body is not None and self._column.count():
            self._refresh()

    def _watched(self, widget, signal):
        getattr(widget, signal).connect(self._refresh_later)
        return widget

    def _key(self, *path):
        button = self._watched(KeyButton(self._current(path)), 'changed')
        self._keys.append(button)
        self._readers[path] = lambda: button.value
        return button

    def _switch(self, *path, inverted=False):
        box = Switch()
        box.setChecked(bool(self._current(path)) != inverted)
        self._readers[path] = lambda: box.isChecked() != inverted
        return self._watched(box, 'toggled')

    def _list(self, items, *path):
        box = _choice(items, self._current(path))
        box.setMinimumWidth(190)
        self._readers[path] = box.currentData
        return self._watched(box, 'currentIndexChanged')

    def _microphone(self):
        system = system_microphone()
        current = self._current(('recording_options', 'sound_device'))
        # Both follow the system: do not turn one into the other unasked.
        system = None if current is None else system
        return self._list([(system, tr('System microphone'))] + list_microphones(),
                          'recording_options', 'sound_device')

    def _speech_language(self):
        """TinyASR has one model per language: offer those that are installed."""
        if self._current(('model_options', 'local', 'engine')) != 'tinyasr':
            return self._list([(None, tr('Detect'))] + list(SPEECH_LANGUAGES.items()),
                              'model_options', 'common', 'language')
        folder_path = ('model_options', 'local', 'tinyasr_model_dir')
        parent, codes = self._tinyasr_languages()
        box = self._list([(code, SPEECH_LANGUAGES.get(code, code)) for code in codes],
                         'model_options', 'common', 'language')
        if len(codes) > 1:
            self._readers[folder_path] = lambda: (
                os.path.join(parent, TINYASR_PREFIX + box.currentData())
                if box.currentData() else self._current(folder_path))
        return box

    def _tinyasr_languages(self):
        """The folder of the TinyASR models, and the languages installed there."""
        current = self._current(('model_options', 'local', 'tinyasr_model_dir'))
        parent = os.path.dirname(current or '') or 'models'
        names = os.listdir(parent) if os.path.isdir(parent) else []
        return parent, sorted(name[len(TINYASR_PREFIX):] for name in names
                              if name.startswith(TINYASR_PREFIX))

    def _second_language_rows(self):
        """One row, or none without a model able to listen beside the first."""
        if self._current(('model_options', 'local', 'engine')) != 'tinyasr':
            return []
        parent, codes = self._tinyasr_languages()
        codes = [code for code in codes if os.path.isfile(
            os.path.join(parent, TINYASR_PREFIX + code, DETECTOR_FILE))]
        if not codes:
            return []
        return [(tr('Second language'), tr('For sentences that mix two languages'), self._list(
            [(None, tr('None'))] + [(code, SPEECH_LANGUAGES.get(code, code)) for code in codes],
            'model_options', 'common', 'second_language'))]

    def _advanced_widget(self, path, option):
        if option['type'] == 'bool':
            return self._switch(*path)
        if 'options' in option:
            return self._list([(value, str(value)) for value in option['options']], *path)
        value = self._current(path)
        edit = QLineEdit('' if value is None else str(value))
        edit.setFixedWidth(230)
        if path == API_KEY:
            edit.setEchoMode(QLineEdit.Password)
        convert = {'int': int, 'float': float}.get(option['type'], str)

        def read():
            text = edit.text().strip()
            if text == ('' if value is None else str(value)):
                return value  # untouched: keep its exact type
            try:
                return convert(text) if text else None
            except ValueError:
                raise ValueError(tr('{name} must be a number.', name=path[-1])) from None

        self._readers.setdefault(path, read)
        return self._watched(edit, 'textChanged')
