"""The pill: a small mark on the screen while MiniVox works.

One drawing per state, and words only when something is wrong or answered. The
bars follow the voice, so a microphone that hears nothing shows it. It starts at
the bottom of the screen, and stays wherever it is dragged.
"""

import time

from PyQt5.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QWidget

from ui.i18n import tr
from ui.theme import ALERT, VOICE, WAIT, current_theme

HEIGHT, BARE_WIDTH = 40, 56
MARGIN = 8           # room around the pill for its shadow
ABOVE_SCREEN_BOTTOM = 72
ICON = 20
BAR_SHARES = (0.45, 0.85, 1.0, 0.6)
LATE_SECONDS = 5     # behind the voice by less, there is nothing to tell
PROBLEM_SECONDS = 5

STARTING, LISTENING, LATE, FINISHING, PROBLEM, NOTE = (
    'starting', 'listening', 'late', 'finishing', 'problem', 'note')


def pill_state(status):
    """``(state, words)`` shown for a status; state None hides the pill."""
    name, _, detail = status.partition(':')
    if name == 'note':
        return NOTE, detail
    if name == 'muted':
        return PROBLEM, tr('Microphone muted')
    if name == 'error':
        return PROBLEM, tr('Dictation stopped by an error')
    if name in ('listening', 'recording'):
        return (LATE if detail and int(detail) >= LATE_SECONDS else LISTENING), ''
    if name in ('draining', 'transcribing'):
        return FINISHING, ''
    return (STARTING, '') if name == 'starting' else (None, '')


class StatusWindow(QWidget):
    closeSignal = pyqtSignal()  # a click on the pill ends the dictation
    dropped = pyqtSignal(QPoint, float)  # its new centre, and when the drag began (monotonic)

    def __init__(self, centre=None):
        """``centre``: the QPoint where it was dropped last; None for the usual place."""
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus)
        self.setWindowTitle('MiniVox')
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._font = QFont(self.font())
        self._font.setPixelSize(14)
        self._font.setWeight(QFont.Medium)
        self._theme = current_theme()
        self._state, self._words = None, ''
        self._level = 0.0
        self._centre = centre
        self._pressed = None  # (mouse, centre, time) when the button went down
        self._dragged = False
        self._problem_timer = QTimer(self, singleShot=True)
        self._problem_timer.timeout.connect(lambda: self._show(None, ''))

    @pyqtSlot(str)
    def updateStatus(self, status):
        state, words = pill_state(status)
        if state is None and self._state == PROBLEM:
            self._problem_timer.start(PROBLEM_SECONDS * 1000)  # time to read it
            return
        self._problem_timer.stop()
        self._show(state, words)

    @pyqtSlot(float)
    def updateLevel(self, level):
        """How loud the voice is, 0 to 1."""
        self._level = max(level, self._level * 0.6)  # rises at once, falls gently
        if self._state == LISTENING:
            self.update()

    def _show(self, state, words):
        if state is None:
            self._state = None
            self._release()  # the dictation may end during a drag
            self.hide()
            return
        if not self.isVisible():
            self._theme = current_theme()
            self._level = 0.0
        self._state, self._words = state, words
        width = BARE_WIDTH
        if words:
            width = QFontMetrics(self._font).horizontalAdvance(words) + ICON + 9 + 2 * 16
        self.setFixedSize(QSize(width + 2 * MARGIN, HEIGHT + 2 * MARGIN))
        self._place()
        self.show()
        self.update()

    def _place(self):
        """Move to the chosen place, or as near as the screen allows."""
        if self._centre is None:
            screen = QApplication.primaryScreen().geometry()
            self.move(screen.x() + (screen.width() - self.width()) // 2,
                      screen.y() + screen.height() - self.height() - ABOVE_SCREEN_BOTTOM)
            return
        # The screen it was dropped on may be gone since.
        screen = QApplication.screenAt(self._centre) or QApplication.primaryScreen()
        free = screen.availableGeometry()
        corner = self._centre - self._half()
        self.move(max(free.left(), min(corner.x(), free.right() + 1 - self.width())),
                  max(free.top(), min(corner.y(), free.bottom() + 1 - self.height())))

    def _half(self):
        return QPoint(self.width() // 2, self.height() // 2)

    def mousePressEvent(self, event):
        self._pressed = event.globalPos(), self.pos() + self._half(), time.monotonic()

    def mouseMoveEvent(self, event):
        if self._pressed is None:
            return
        mouse, centre, _ = self._pressed
        travel = event.globalPos() - mouse
        if self._dragged or travel.manhattanLength() >= QApplication.startDragDistance():
            self._dragged = True
            self._centre = centre + travel
            self._place()
            self._centre = self.pos() + self._half()

    def mouseReleaseEvent(self, _event):
        if self._pressed and not self._dragged:
            self.closeSignal.emit()
        self._release()

    def _release(self):
        if self._dragged:
            self.dropped.emit(self._centre, self._pressed[2])
        self._pressed, self._dragged = None, False

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        body = QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        painter.setPen(Qt.NoPen)
        for spread in range(MARGIN, 0, -2):  # a soft shadow, slightly below
            painter.setBrush(QColor(0, 0, 0, 10))
            painter.drawRoundedRect(body.adjusted(-spread / 2, 0, spread / 2, spread),
                                    HEIGHT / 2 + spread / 2, HEIGHT / 2 + spread / 2)
        painter.setBrush(QColor(self._theme.pill))
        painter.setPen(QPen(QColor(self._theme.line), 1))
        painter.drawRoundedRect(body, HEIGHT / 2, HEIGHT / 2)

        left = body.x() + (16 if self._words else (body.width() - ICON) / 2)
        painter.save()
        painter.translate(left, body.y() + (HEIGHT - ICON) / 2)
        self._draw_icon(painter)
        painter.restore()
        if self._words:
            painter.setFont(self._font)
            painter.setPen(QColor(self._theme.ink))
            painter.drawText(body.adjusted(16 + ICON + 9, 0, 0, 0),
                             Qt.AlignVCenter | Qt.AlignLeft, self._words)

    def _draw_icon(self, painter):
        if self._state == STARTING:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(WAIT))
            painter.drawEllipse(QPointF(ICON / 2, ICON / 2), 4.5, 4.5)
        elif self._state == LISTENING:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(VOICE))
            for index, share in enumerate(BAR_SHARES):
                height = 4 + (ICON - 4) * share * min(1.0, self._level)
                painter.drawRoundedRect(QRectF(index * 5 + 1, (ICON - height) / 2, 3, height),
                                        1.5, 1.5)
        else:
            colour, lines = _ICONS[self._state]
            painter.scale(ICON / 24, ICON / 24)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(colour), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.drawPath(lines)


def _strokes(*lines):
    """A path made of open lines, each a sequence of points on a 24 x 24 grid."""
    path = QPainterPath()
    for first, *others in lines:
        path.moveTo(*first)
        for point in others:
            path.lineTo(*point)
    return path


def _clock():
    path = _strokes(((12, 7), (12, 12), (15, 14)))
    path.addEllipse(QPointF(12, 12), 9, 9)
    return path


def _muted_microphone():
    path = _strokes(((12, 18), (12, 21)), ((4, 3), (20, 21)))
    path.addRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
    path.arcMoveTo(QRectF(5, 4, 14, 14), 180)
    path.arcTo(QRectF(5, 4, 14, 14), 180, 180)
    return path


_ICONS = {
    LATE: (WAIT, _clock()),
    FINISHING: (VOICE, _strokes(((4, 20), (5, 16), (16, 5), (19, 8), (8, 19), (4, 20)),
                                ((13, 20), (20, 20)))),
    PROBLEM: (ALERT, _muted_microphone()),
    NOTE: (VOICE, _strokes(((4, 13), (9, 18), (20, 6)))),
}
