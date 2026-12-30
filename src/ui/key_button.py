"""A button that takes the next key pressed as its value: "f9", "ctrl+shift+space"."""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QPushButton

from ui.i18n import tr

_MODIFIERS = ((Qt.ControlModifier, 'ctrl'), (Qt.ShiftModifier, 'shift'),
              (Qt.AltModifier, 'alt'), (Qt.MetaModifier, 'meta'))
_MODIFIER_KEYS = (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr,
                  Qt.Key_Super_L, Qt.Key_Super_R)
_NAMED_KEYS = {
    Qt.Key_Space: 'space', Qt.Key_Insert: 'insert', Qt.Key_Home: 'home', Qt.Key_End: 'end',
    Qt.Key_PageUp: 'page_up', Qt.Key_PageDown: 'page_down', Qt.Key_Pause: 'pause',
    Qt.Key_ScrollLock: 'scroll_lock', Qt.Key_Print: 'print_screen', Qt.Key_Menu: 'menu'}


def key_name(key, modifiers):
    """The settings' name for a key press, None if it cannot be a shortcut."""
    held = [name for flag, name in _MODIFIERS if modifiers & flag]
    if Qt.Key_F1 <= key <= Qt.Key_F24:
        name = f'f{key - Qt.Key_F1 + 1}'
    elif key in _NAMED_KEYS:
        name = _NAMED_KEYS[key]
    elif Qt.Key_A <= key <= Qt.Key_Z and held not in ([], ['shift']):
        name = chr(key).lower()  # alone, the letter could not be typed any more
    else:
        return None
    return '+'.join(held + [name])


class KeyButton(QPushButton):
    changed = pyqtSignal()

    def __init__(self, value, optional=False):
        super().__init__()
        self.value = value
        self.choosing = False
        self._optional = optional
        self.setMinimumWidth(130)
        self.clicked.connect(self._choose)
        self._refresh()

    def _refresh(self):
        self.setText(tr('Press a key...') if self.choosing
                     else (self.value or tr('None')).upper().replace('+', ' + '))

    def _choose(self):
        self.choosing = True
        self.setFocus()
        self._refresh()

    def _finish(self, value):
        self.choosing = False
        if value != self.value:
            self.value = value
            self.changed.emit()
        self._refresh()

    def event(self, event):
        # Before Qt takes Tab, Space or a shortcut for itself.
        if self.choosing and event.type() in (event.KeyPress, event.ShortcutOverride):
            event.accept()
            if event.type() == event.KeyPress:
                self._take(event.key(), event.modifiers())
            return True
        return super().event(event)

    def _take(self, key, modifiers):
        if key in _MODIFIER_KEYS:
            return
        if key == Qt.Key_Escape:
            self._finish(self.value)
        elif self._optional and key in (Qt.Key_Backspace, Qt.Key_Delete):
            self._finish(None)
        else:
            name = key_name(key, modifiers)
            if name:
                self._finish(name)

    def focusOutEvent(self, event):
        if self.choosing:
            self._finish(self.value)
        super().focusOutEvent(event)
