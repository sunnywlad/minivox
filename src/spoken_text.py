"""Turn spoken commands and snippets into what they stand for, as text streams.

Confirmed text arrives in fragments, and a command can straddle two of them, so
words that may begin a phrase are held until the next fragment settles it.
Doubled small words ("dans une une page") are dropped on the way, and so is a
closing quote that nothing opened.
"""

import re

from sentences import without_capital
from spoken_signs import (NEED_A_PAUSE, SIGNS, announces_a_word, follows_its_determiner,
                          goes_on_as_a_word, is_mark, unstick)
from vocabulary import PUNCTUATION, phrase_key, read_lines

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
    **SIGNS,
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
_STARTS_SENTENCE = ('\n', '\n\n', '.', ' ?', ' !', '?', '!')
_INSIDE_SENTENCE = (',', ' ;', ' :', ';', ':')

# Words nobody doubles on purpose. "nous nous", "vous vous", "en en" are French.
_NEVER_DOUBLED = frozenset(
    'le la les un une des du de et je il on ce que qui dans pour avec mais donc'.split())

_TOKEN = re.compile(r'\s*[^\s]+')
_TRAILING_MARK = re.compile(rf'^(.*?[^{PUNCTUATION}\s])([{PUNCTUATION}]+)$', re.S)
# With a mark on both sides of the closing quote, only the second one is kept.
_QUOTE = re.compile(rf'«|\.?»(?=[{PUNCTUATION}])|»')


class SpokenText:
    """A filter over streamed text: ``feed`` fragments, then ``release``."""

    def __init__(self, phrases):
        self._phrases = {phrase_key(spoken): written for spoken, written in phrases.items()}
        self._signs = {key for spoken, written in SIGNS.items()
                       if self._phrases.get(key := phrase_key(spoken)) == written}
        self._longest = max(map(len, self._phrases), default=0)
        self._held = []
        self._last_word = None   # key of the last typed word, None after a mark
        self._announced = True   # a sign named now is only a word
        self._quoting = False    # the model opened a quote
        self._glue = False
        self._capital = None     # the next word: True gains one, False loses it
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
        """What is still held: the speaker paused, or the dictation is over."""
        return self._filter('', final=True)

    def feed(self, text):
        """The part of ``text`` that can be typed now."""
        return self._filter(_QUOTE.sub(self._quote, text), final=False)

    def _quote(self, found):
        """A quote written by the model, unless it closes nothing."""
        opened, self._quoting = self._quoting, found[0] == '«'
        return found[0] if opened or self._quoting else ''

    def _filter(self, text, final):
        tokens = self._held
        for raw in _TOKEN.findall(unstick(text) if self._signs else text):
            if tokens and not raw[0].isspace() and not is_mark(raw):
                raw = tokens.pop() + raw  # the end of a word split in two
            marked = _TRAILING_MARK.match(raw)
            tokens.extend(marked.groups() if marked else (raw,))
        self._held = []

        out, i = [], 0
        while i < len(tokens):
            mark = tokens[i] if is_mark(tokens[i]) else ''
            if mark and self._after:
                left = self._mark_after(self._after, mark)
                if left:
                    self._after = None  # settled; a dropped mark may precede another
                out.append(left)
                i += 1
                continue
            start = i + bool(mark)
            size, phrase = self._match(tokens, start)
            end = start + size
            if not final and self._may_change(tokens, start, end, phrase):
                self._held = tokens[i:]
                break
            if size and not self._only_mentioned(phrase, mark, tokens[start:end], tokens[end:]):
                out.append(self._command(mark, phrase))
                i = end
            else:
                end = max(end, i + 1)
                out.extend(map(self._word, tokens[i:end]))
                i = end
        return ''.join(out)

    def _match(self, tokens, start):
        for size in range(min(self._longest, len(tokens) - start), 0, -1):
            phrase = phrase_key(' '.join(tokens[start:start + size]))
            if phrase in self._phrases:
                return size, phrase
        return 0, None

    def _may_change(self, tokens, start, end, phrase):
        """Whether the next fragment may tell something else about these tokens."""
        if phrase in NEED_A_PAUSE and phrase in self._signs and end == len(tokens):
            return True
        rest = phrase_key(' '.join(tokens[start:]))
        return bool(rest) and any(longer[:len(rest)] == rest and len(longer) > len(rest)
                                  for longer in self._phrases)

    def _only_mentioned(self, phrase, mark, spoken, following):
        """A command that is part of the sentence, or quoted."""
        if phrase in self._signs:
            return (not mark and follows_its_determiner(phrase, self._last_word, self._announced)
                    or goes_on_as_a_word(phrase, following)
                    or any(quote in token for token in spoken for quote in '«»'))
        return not mark and self._phrases[phrase] in LINES.values() and (
            self._last_word in _TALKING_ABOUT_LINES or self._after == _OPENING_QUOTE)

    @staticmethod
    def _mark_after(written, mark):
        """What remains of the mark the model put after a command."""
        if written in _CLOSING:
            return ''.join(sign for sign in mark if sign in '.?!')
        if written in MARKS.values() or written in LINES.values():
            return ''
        return '' if written.endswith(mark) else mark

    def _command(self, mark, phrase):
        written = self._phrases[phrase]
        if written in MARKS.values():
            mark = ''  # the model ends a sentence before a command
        self._last_word = None
        self._announced = written == _OPENING_QUOTE or written in LINES.values()
        self._after = written
        text = mark + (written.lstrip(' ') if self._glue else written)
        self._glue = written in _GLUED_TO_NEXT
        self._capital = (True if written in _STARTS_SENTENCE
                         else False if written in _INSIDE_SENTENCE else None)
        return text

    def _word(self, token):
        word = phrase_key(token)
        if not word or not word[0]:
            self._last_word = None
            self._announced = False
            return token
        if word[0] == self._last_word and word[0] in _NEVER_DOUBLED:
            return ''
        self._last_word = word[0]
        self._announced = announces_a_word(token, self._announced)
        self._after = None
        if self._glue:
            token = token.lstrip()
        if self._capital:
            space = token[:len(token) - len(token.lstrip())]
            token = space + token.lstrip()[:1].upper() + token.lstrip()[1:]
        elif self._capital is False:
            token = without_capital(token)
        self._glue, self._capital = False, None
        return token
