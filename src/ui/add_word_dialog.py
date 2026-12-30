from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit

from ui.i18n import tr
from ui.theme import current_theme, stylesheet
from vocabulary import add_correction, add_term


class AddWordDialog(QDialog):
    """Teach a word: its spelling and, optionally, what is typed instead."""

    def __init__(self, terms_path, corrections_path, parent=None):
        super().__init__(parent, Qt.Dialog | Qt.WindowStaysOnTopHint)
        self._terms_path = terms_path
        self._corrections_path = corrections_path
        self.setStyleSheet(stylesheet(current_theme()))
        self.setWindowTitle(tr('Add a word'))

        self.word = QLineEdit()
        self.word.setPlaceholderText('Alyra')
        self.heard = QLineEdit()
        self.heard.setPlaceholderText(f"Alira ({tr('optional')})")

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)

        layout = QFormLayout(self)
        layout.addRow(tr('Word, spelled right'), self.word)
        layout.addRow(tr('Typed instead'), self.heard)
        layout.addRow(QLabel(tr('Used from the next dictation on.')))
        layout.addRow(buttons)

    def save(self):
        word, heard = self.word.text().strip(), self.heard.text().strip()
        if not word:
            self.word.setFocus()
            return
        add_term(self._terms_path, word)
        if heard:
            add_correction(self._corrections_path, heard, word)
        self.word.clear()
        self.heard.clear()
        self.accept()
