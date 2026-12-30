"""Turn spoken commands and snippets into what they stand for, as text streams.

Confirmed text arrives in fragments, and a command can straddle two of them, so
words that may begin a phrase are held until the next fragment settles it.
Doubled small words ("dans une une page") are dropped on the way.
"""

import re

from vocabulary import phrase_key, read_lines

# spoken phrase -> what is typed
MARKS = {
    'ouvre les guillemets': ' «', 'ouvrez les guillemets': ' «',
    'ouvrir les guillemets': ' «',
    'ferme les guillemets': ' »', 'fermez les guillemets': ' »',
    'fermer les guillemets': ' »',
    'ouvre la parenthèse': ' (', 'ouvrez la parenthèse': ' (',
    'ouvre une parenthèse': ' (', 'ouvrez une parenthèse': ' (',
    'ouvre parenthèse': ' (', 'ouvrir la parenthèse': ' (',
    'ferme la parenthèse': ')', 'fermez la parenthèse': ')',
    'ferme parenthèse': ')', 'fermer la parenthèse': ')',
    "point d'interrogation": ' ?', "point d'exclamation": ' !',
}
LINES = {'à la ligne': '\n', 'nouvelle ligne': '\n', 'nouveau paragraphe': '\n\n'}

# After these words, the line commands are only being talked about: "le retour à
# la ligne", "une nouvelle ligne". A pause or a mark in between makes a command.
_TALKING_ABOUT_LINES = frozenset(
    'aller passer revenir retourner retour retours dire mot mots commande '
    'le la les un une des de du ce cette chaque'.split())

_OPENING_QUOTE = ' «'
_CLOSING = (' »', ')')
_GLUED_TO_NEXT = (' (', '\n', '\n\n')
_STARTS_SENTENCE = ('\n', '\n\n', ' ?', ' !')

# Words nobody doubles on purpose. "nous nous", "vous vous", "en en" are French.
_NEVER_DOUBLED = frozenset(
    'le la les un une des du de et je il on ce que qui dans pour avec mais donc'.split())

_TOKEN = re.compile(r'\s*[^\s]+')
_TRAILING_MARK = re.compile(r'^(.*?[^.,;])([.,;]+)$', re.S)


class SpokenText:
    """A filter over streamed text: ``feed`` fragments, then ``release``."""

    def __init__(self, phrases):
        self._phrases = {phrase_key(spoken): written for spoken, written in phrases.items()}
        self._longest = max(map(len, self._phrases), default=0)
        self._held = []
        self._last_word = None   # key of the last typed word, None after a mark
        self._glue = False
        self._capital = False
        self._after = None       # last command typed, until its closing mark is settled

    @classmethod
    def from_config(cls, post_processing):
        """Commands and snippets as set by the user; lines need a newline key."""
        phrases = {}
        if post_processing.get('spoken_commands'):
            phrases.update(MARKS)
            if post_processing.get('newline_key'):
                phrases.update(LINES)
        for line in read_lines(post_processing.get('snippets_file')):
            spoken, equals, written = line.partition('=')
            if equals and phrase_key(spoken) and written.strip():
                phrases[spoken] = ' ' + written.strip()
        return cls(phrases)

    @property
    def holding(self):
        return bool(self._held)

    def closing(self, mark):
        """What is left of ``mark`` if the text ends here; none after a line break."""
        return self._mark_after(self._after, mark) if mark and self._after else mark

    def release(self):
        """What is still held, typed as it was spoken."""
        return self._filter('', final=True)

    def feed(self, text):
        """The part of ``text`` that can be typed now."""
        return self._filter(text, final=False)

    def _filter(self, text, final):
        tokens = self._held
        for raw in _TOKEN.findall(text):
            if tokens and not raw[0].isspace() and raw.strip('.,;'):
                raw = tokens.pop() + raw  # the end of a word split in two
            marked = _TRAILING_MARK.match(raw)
            tokens.extend(marked.groups() if marked else (raw,))
        self._held = []

        out, i = [], 0
        while i < len(tokens):
            mark = tokens[i] if not tokens[i].strip('.,; ') else ''
            if mark and self._after:
                out.append(self._mark_after(self._after, mark))
                self._after = None
                i += 1
                continue
            start = i + bool(mark)
            size, written = self._match(tokens, start)
            if size and not mark and self._only_mentioned(written):
                out.extend(map(self._word, tokens[i:i + size]))
                i += size
            elif size:
                i = start + size
                out.append(self._command(mark, written))
            elif not final and self._may_begin(tokens, start):
                self._held = tokens[i:]
                break
            else:
                out.append(self._word(tokens[i]))
                i += 1
        return ''.join(out)

    def _match(self, tokens, start):
        for size in range(min(self._longest, len(tokens) - start), 0, -1):
            written = self._phrases.get(phrase_key(' '.join(tokens[start:start + size])))
            if written is not None:
                return size, written
        return 0, None

    def _only_mentioned(self, written):
        """A line command that is part of the sentence, or quoted."""
        return written in LINES.values() and (
            self._last_word in _TALKING_ABOUT_LINES or self._after == _OPENING_QUOTE)

    def _may_begin(self, tokens, start):
        rest = phrase_key(' '.join(tokens[start:]))
        return bool(rest) and any(phrase[:len(rest)] == rest and len(phrase) > len(rest)
                                  for phrase in self._phrases)

    @staticmethod
    def _mark_after(written, mark):
        """What remains of the mark the model put after a command."""
        if written in _CLOSING:
            return '.' if '.' in mark else ''
        if written in MARKS.values() or written in LINES.values():
            return ''
        return '' if written.endswith(mark) else mark

    def _command(self, mark, written):
        if written in MARKS.values():
            mark = ''  # the model ends a sentence before a command
        self._last_word = None
        self._after = written
        text = mark + (written.lstrip(' ') if self._glue else written)
        self._glue = written in _GLUED_TO_NEXT
        self._capital = written in _STARTS_SENTENCE
        return text

    def _word(self, token):
        word = phrase_key(token)
        if not word or not word[0]:
            self._last_word = None
            return token
        if word[0] == self._last_word and word[0] in _NEVER_DOUBLED:
            return ''
        self._last_word = word[0]
        self._after = None
        if self._glue:
            token = token.lstrip()
        if self._capital:
            space = token[:len(token) - len(token.lstrip())]
            token = space + token.lstrip()[:1].upper() + token.lstrip()[1:]
        self._glue = self._capital = False
        return token
