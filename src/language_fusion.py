"""Put the passages heard by a second-language model into the words of the first.

Each TinyASR model knows its own languages only. On a foreign passage the French
model writes nothing, or something close ("sowns" for "sounds"). Both models hear
the same sound, and this module chooses between their words.

Words are ``{'text', 'start', 'end'}`` dicts, in seconds, as TinyASR returns them.
A second-language passage is kept in two cases:

* the first model wrote nothing there, and the detector leans to the second language.
  It need not be sure: refusing the passage would lose what was said;
* both wrote, the detector is sure of one word at least, and most words of both sides
  are *supported*: the other model heard nearly the same word at the same time, or
  the detector is sure of the language. Likeness alone is not enough: names and
  jargon ("Hermes", "smart contract") are alike in both languages.
"""

from difflib import SequenceMatcher

from vocabulary import PUNCTUATION, bare_word

MIN_WORDS = 3      # to replace words of the first model
HOLE_WORDS = 2     # to fill a hole
PASSAGE_GAP = 0.6  # seconds of silence that end a passage
SAME_TIME = 0.4    # seconds between the two models' times for one word
SAME_WORD = 0.7    # likeness of two spellings of one word
SURE = 0.5         # detector score above which a word is in the second language
LEANING = 0.1      # enough in a hole: a real short sentence had 0.3, an invented one 0.01
SHARE = 2 / 3      # share of supported words, on each side
EDGE = 0.15        # seconds of overlap forgiven beside a hole


def fuse(first, second, score):
    """The words of ``first``, with passages of ``second`` in place of what they cover.

    ``score(seconds)`` is how sure the detector is of the second language there.
    """
    words = list(first)
    for passage in _passages_to_keep(first, second, score):
        start, end = passage[0]['start'], passage[-1]['end']
        # The models may time one word apart: it would be written twice at the edge.
        gone = _overlapped(words, start, end) + [
            w for w in words if any(_alike(w, p) for p in passage)]
        rest = [w for w in words if w not in gone]
        before = [w for w in rest if _middle(w) < (start + end) / 2]
        after = rest[len(before):]
        before, after = _without_lone_quotes(before, gone, after)
        words = before + _fitted(passage, before, after) + after
    return words


def _passages_to_keep(first, second, score):
    def confirmed(word, others):
        return score(_middle(word)) >= SURE or any(_alike(word, o) for o in others)

    def supported(word):
        """The detector rises late: a word it half hears counts where ``first`` is silent."""
        return confirmed(word, first) or (score(_middle(word)) > 0 and not any(
            w['start'] < word['end'] and word['start'] < w['end'] for w in first))

    def replaceable(word):
        return confirmed(word, second)

    kept = []
    for passage in _passages(second):
        best = max(score(_middle(w)) for w in passage)
        if not _overlapped(first, passage[0]['start'], passage[-1]['end']):
            if len(passage) >= HOLE_WORDS and best >= LEANING:
                kept.append(passage)
            continue
        passage = _trimmed(passage, supported)
        if len(passage) < MIN_WORDS or best < SURE:
            continue
        replaced = _overlapped(first, passage[0]['start'], passage[-1]['end'])
        if min(_share(passage, supported), _share(replaced, replaceable)) >= SHARE:
            kept.append(passage)
    return kept


def _passages(words):
    """Split words where the speaker stopped."""
    passages = []
    for word in words:
        if passages and word['start'] - passages[-1][-1]['end'] < PASSAGE_GAP:
            passages[-1].append(word)
        else:
            passages.append([word])
    return passages


def _trimmed(passage, supported):
    """The passage without its unsupported first and last words."""
    kept = [i for i, w in enumerate(passage) if supported(w)]
    return passage[kept[0]:kept[-1] + 1] if kept else []


def _share(words, supported):
    return sum(map(supported, words)) / len(words) if words else 1.0


def _overlapped(words, start, end):
    return [w for w in words if w['end'] > start + EDGE and w['start'] < end - EDGE]


def _middle(word):
    return (word['start'] + word['end']) / 2


def _alike(a, b):
    near = a['start'] - SAME_TIME <= b['end'] and b['start'] - SAME_TIME <= a['end']
    return near and SequenceMatcher(
        None, bare_word(a['text']), bare_word(b['text'])).ratio() >= SAME_WORD


def _without_lone_quotes(before, gone, after):
    """Drop the quote whose other half went away with the replaced words."""
    lost = ''.join(w['text'] for w in gone)
    if lost.count('«') > lost.count('»'):
        after = _without_first(after, '»')
    elif lost.count('»') > lost.count('«'):
        before = _without_first(before[::-1], '«')[::-1]
    return before, after


def _without_first(words, quote):
    for i, word in enumerate(words):
        if quote in word['text']:
            text = word['text'].replace(quote, '').strip()
            return words[:i] + ([dict(word, text=text)] if text else []) + words[i + 1:]
    return words


def _fitted(passage, before, after):
    """The passage with the capital and the closing mark that its place calls for."""
    passage = [dict(w) for w in passage]
    first, last = passage[0], passage[-1]
    opens_sentence = not before or before[-1]['text'].rstrip('» ')[-1:] in tuple('.!?')
    if not opens_sentence and first['text'].split("'")[0] != 'I':
        first['text'] = first['text'][:1].lower() + first['text'][1:]
    if last['text'].endswith('...'):  # the model's way to say that its sound was cut
        last['text'] = last['text'][:-2]
    if after and after[0]['text'].lstrip('« ')[:1].islower():
        last['text'] = last['text'].rstrip(PUNCTUATION + ' ')
    return passage
