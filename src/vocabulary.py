"""The user's words: terms to listen for, and corrections of what is typed.

Two plain-text files, one entry per line, re-read at every dictation:

* terms (``hotwords.txt``): ``Alyra``. A trailing ``:score`` is Parakeet's.
* corrections (``corrections.txt``): ``heard = written``. A separate file, since
  other tools read the terms as they are.
"""

import os

PUNCTUATION = '.,?!;:…'


def bare_word(word):
    """A word reduced to what matching compares."""
    return ''.join(ch for ch in word.lower() if ch.isalnum())


def phrase_key(phrase):
    return tuple(bare_word(word) for word in phrase.split())


def read_lines(path):
    if not path or not os.path.isfile(path):
        return []
    with open(path, encoding='utf-8') as f:
        return [line.strip() for line in f if line.strip()]


def _append_line(path, line):
    """Add ``line`` unless the file already holds it."""
    if line in read_lines(path):
        return
    ends_open = False
    if os.path.isfile(path) and os.path.getsize(path):
        with open(path, 'rb') as f:
            f.seek(-1, os.SEEK_END)
            ends_open = f.read(1) != b'\n'
    with open(path, 'a', encoding='utf-8') as f:
        f.write(('\n' if ends_open else '') + line + '\n')


def write_lines(path, lines):
    """Replace the whole file, or leave it as it was if that fails."""
    draft = f'{path}.new'
    with open(draft, 'w', encoding='utf-8') as f:
        f.writelines(line + '\n' for line in lines)
    os.replace(draft, path)


def add_term(path, term):
    _append_line(path, ' '.join(term.split()))


def add_correction(path, heard, written):
    _append_line(path, f"{' '.join(heard.split())} = {' '.join(written.split())}")


class Vocabulary:
    """Terms to bias decoding with, then the spelling to type them with."""

    def __init__(self, terms=(), corrections=()):
        self.terms = [term.split(' :')[0].strip() for term in terms]
        self._spellings = {phrase_key(term): term for term in self.terms}
        for line in corrections:
            heard, equals, written = line.partition('=')
            if equals and phrase_key(heard) and written.strip():
                self._spellings[phrase_key(heard)] = written.strip()
        self._longest = max(map(len, self._spellings), default=0)

    @classmethod
    def from_files(cls, terms_path, corrections_path):
        return cls(read_lines(terms_path), read_lines(corrections_path))

    def respell(self, words):
        """Spell every known phrase in ``words``, a list of (start, end, text)."""
        out, i = [], 0
        while i < len(words):
            size = next((n for n in range(min(self._longest, len(words) - i), 0, -1)
                         if tuple(bare_word(w[2]) for w in words[i:i + n]) in self._spellings), 0)
            if size:
                out.extend(self._spell(words[i:i + size]))
            else:
                out.append(words[i])
            i += size or 1
        return out

    def _spell(self, words):
        """Same word count: each keeps its timing. Otherwise one merged word."""
        written = self._spellings[tuple(bare_word(w[2]) for w in words)]
        parts = written.split()
        if len(parts) != len(words):
            head, tail = words[0][2], words[-1][2]
            words = [(words[0][0], words[-1][1], self._before(head) + 'x' + self._after(tail))]
            parts = [written]
        return [(start, end, self._before(text) + part + self._after(text))
                for (start, end, text), part in zip(words, parts)]

    @staticmethod
    def _before(text):
        return text[:next(i for i, ch in enumerate(text) if ch.isalnum())]

    @staticmethod
    def _after(text):
        return text[len(text) - next(i for i, ch in enumerate(reversed(text)) if ch.isalnum()):]
