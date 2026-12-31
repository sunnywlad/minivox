"""Text already typed in someone's window, and when it may still be revised.

A fragment to type may begin with ``ERASE`` characters: each one takes back the
last character typed. That is how a sentence closed during a pause is reopened.
"""

import time

ERASE = '\b'

_LEADING_MARKS = ' .,;:…'


def retype(typed, wanted):
    """The fragment that turns ``typed``, just before the cursor, into ``wanted``."""
    common = 0
    for before, after in zip(typed, wanted):
        if before != after:
            break
        common += 1
    return ERASE * (len(typed) - common) + wanted[common:]


def split_erasures(fragment):
    """``(characters to take back, text to type)``."""
    text = fragment.lstrip(ERASE)
    return len(fragment) - len(text), text


def join_typed(fragments):
    """What the window shows once every fragment has been typed."""
    shown = ''
    for fragment in fragments:
        erased, text = split_erasures(fragment)
        shown = shown[:len(shown) - erased] + text
    return shown


def as_new_sentence(text):
    """``text`` as it should read somewhere else than after what precedes it."""
    text = text.lstrip(_LEADING_MARKS)
    return text[:1].upper() + text[1:]


class CursorGuard:
    """Knows whether the user pressed or clicked anything since the last typing.

    Nothing may be erased once they did: the cursor may be elsewhere. The keys
    MiniVox types itself do not count. ``watching`` is False when the input
    backend cannot tell the two apart; nothing is ever erased then.
    """

    def __init__(self, watching=True):
        self.watching = watching
        self._first_act = None  # time.monotonic() of the first one since the last typing

    def user_acted(self):
        if self._first_act is None:
            self._first_act = time.monotonic()

    def text_typed(self):
        self._first_act = None

    def forget_since(self, moment):
        """What the user did from ``moment`` on did not concern the text."""
        if self._first_act is not None and self._first_act >= moment:
            self._first_act = None

    @property
    def moved(self):
        """The user did something: what was typed may not precede the cursor."""
        return self._first_act is not None

    @property
    def can_erase(self):
        return self.watching and not self.moved
