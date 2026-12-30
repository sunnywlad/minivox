"""An on/off switch: a check box drawn so that "off" is visible too."""

from PyQt5.QtCore import QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QCheckBox

from ui.theme import current_theme

WIDTH, HEIGHT, GAP = 40, 22, 3


class Switch(QCheckBox):
    def __init__(self):
        super().__init__()
        self._theme = current_theme()
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        return QSize(WIDTH + 2, HEIGHT + 2)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        body = QRectF(1, 1, WIDTH, HEIGHT)
        border = self._theme.ink if self.hasFocus() else 'transparent'
        painter.setPen(QPen(QColor(border), 1.2))
        painter.setBrush(QColor(self._theme.accent if self.isChecked() else self._theme.line))
        painter.drawRoundedRect(body, HEIGHT / 2, HEIGHT / 2)
        size = HEIGHT - 2 * GAP
        left = body.right() - GAP - size if self.isChecked() else body.left() + GAP
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(self._theme.on_accent if self.isChecked() else self._theme.soft))
        painter.drawEllipse(QRectF(left, body.top() + GAP, size, size))
