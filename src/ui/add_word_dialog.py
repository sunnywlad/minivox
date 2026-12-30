from PyQt5.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit

from vocabulary import add_correction, add_term


class AddWordDialog(QDialog):
    """Teach a word: its spelling and, optionally, what is typed instead."""

    def __init__(self, terms_path, corrections_path, parent=None):
        super().__init__(parent)
        self._terms_path = terms_path
        self._corrections_path = corrections_path
        self.setWindowTitle('WhisperWriter: add a word')

        self.word = QLineEdit()
        self.word.setPlaceholderText('Alyra')
        self.heard = QLineEdit()
        self.heard.setPlaceholderText('Alira (optional)')

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)

        layout = QFormLayout(self)
        layout.addRow('Word, spelled right', self.word)
        layout.addRow('Typed instead', self.heard)
        layout.addRow(QLabel('Used from the next dictation on.'))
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
