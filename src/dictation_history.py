"""The last dictations, in memory only, so a lost text can be pasted again."""

import os
import subprocess
from collections import deque

from typed_text import join_typed


class DictationHistory:
    """Collects typed fragments into whole dictations, newest first."""

    def __init__(self, limit=10):
        self._entries = deque(maxlen=limit)
        self._current = []

    def add(self, fragment):
        self._current.append(fragment)

    def end(self):
        """Close the current dictation; True if it held any text."""
        text = join_typed(self._current).strip()
        self._current = []
        if text:
            self._entries.appendleft(text)
        return bool(text)

    def replace(self, text, corrected):
        """Keep ``corrected`` instead of ``text``, if it is still there."""
        if text in self._entries:
            self._entries[self._entries.index(text)] = corrected

    @property
    def entries(self):
        return list(self._entries)

    @property
    def last(self):
        return self._entries[0] if self._entries else ''


def copy_to_clipboard(text, qt_clipboard):
    """Copy ``text``. On Wayland, Qt may only do so from a focused window."""
    if os.environ.get('WAYLAND_DISPLAY'):
        try:
            subprocess.run(['wl-copy'], input=text, text=True, check=True, timeout=5)
            return
        except (OSError, subprocess.SubprocessError):
            pass  # wl-clipboard is optional
    qt_clipboard.setText(text)
