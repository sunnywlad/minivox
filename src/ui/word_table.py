"""One of the user's lists of words, edited as a table and kept as a text file."""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QPushButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ui.i18n import tr
from vocabulary import read_lines, write_lines


class WordTable(QWidget):
    """One line per row; two columns stand for ``left = right``."""

    changed = pyqtSignal()

    def __init__(self, path, headers):
        super().__init__()
        self._path = path
        self._pairs = len(headers) == 2
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.verticalHeader().hide()
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.horizontalHeader().setVisible(self._pairs)
        self.table.setMinimumHeight(170)

        add, remove = QPushButton(tr('Add')), QPushButton(tr('Remove'))
        add.clicked.connect(self._add)
        remove.clicked.connect(self._remove)
        buttons = QHBoxLayout()
        buttons.addWidget(add)
        buttons.addWidget(remove)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.table)
        layout.addLayout(buttons)

        for line in read_lines(path):
            self._insert([part.strip() for part in line.split('=', 1)] if self._pairs else [line])
        self._saved = self.lines()
        self.table.cellChanged.connect(lambda *_: self.changed.emit())

    def _insert(self, cells):
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column in range(self.table.columnCount()):
            self.table.setItem(row, column,
                               QTableWidgetItem(cells[column] if column < len(cells) else ''))
        return row

    def _add(self):
        row = self._insert([])
        self.table.setCurrentCell(row, 0)
        self.table.editItem(self.table.item(row, 0))

    def _remove(self):
        for row in sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)
        self.changed.emit()

    def lines(self):
        """The rows as lines of the file, unfinished ones left out."""
        rows = [[self.table.item(row, column).text().strip()
                 for column in range(self.table.columnCount())]
                for row in range(self.table.rowCount())]
        return [' = '.join(cells) for cells in rows if all(cells)]

    @property
    def has_changed(self):
        return self.lines() != self._saved

    def save(self):
        if self.has_changed:
            write_lines(self._path, self.lines())
            self._saved = self.lines()
