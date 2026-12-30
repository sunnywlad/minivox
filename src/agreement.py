"""Make French words agree with the speaker: "je suis déçu" or "je suis déçue".

A speech engine cannot hear the difference and picks one at random. Only words
that surely describe the speaker are touched: those following "je suis", "je me
sens", "j'étais"... Anyone else in the sentence keeps their agreement.
"""

import os
import re

WORDS_PATH = os.path.join('assets', 'agreements_fr.txt')
MASCULINE, FEMININE = 'masculine', 'feminine'

_SPEAKER = re.compile(
    r"\b(?:je\s+(?:ne\s+)?|j['’]|je\s+n['’])"
    r"(?P<reflexive>me\s+|m['’](?:en\s+)?)?"
    r"(?:suis|serais?|étais|ai\s+été|avais\s+été|aurais\s+été|(?:re)?deviens|devenais|"
    r"reste|restais|sens|sentais|sentirais|"
    r"\w+\s+(?:pas\s+)?(?:m['’])?être)\b", re.IGNORECASE)
# "content d'être allé", "ravi de m'être inscrit": still the speaker.
_INFINITIVE = re.compile(r"\s+(?:de\s+|d['’])(?:m['’])?(?:être|avoir\s+été)\b", re.IGNORECASE)
_WORD = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
# "déçu et fatigué", "arrivé, fatigué mais content": the list goes on.
_JOINS = re.compile(r"\s*(?:,\s*(?:et|ou|mais|puis)?|\s(?:et|ou|mais|puis))\s+", re.IGNORECASE)

_SKIPPED = frozenset(
    'pas plus jamais très trop peu assez si tellement vraiment plutôt encore déjà toujours '
    'du bien mal tout toute aussi donc quand même moins presque enfin rien point juste '
    'super hyper toujours souvent parfois vite trop'.split())
_MAX_SKIPPED = 4
# "un peu fatigué", but "un bébé" is a noun.
_A_LITTLE = re.compile(r"\s*un\s+peu\b", re.IGNORECASE)
# "je me suis dit", "je me suis demandé": nothing to agree with.
_INVARIABLE_REFLEXIVES = frozenset(
    'dit demandé parlé permis imposé juré rappelé fait plu rendu acheté offert imaginé '
    'promis posé donné figuré menti nui suffi succédé'.split())
# "je suis resté seul": a second word that agrees, with nothing in between.
_AFTER_A_PARTICIPLE = frozenset(
    'seul seule premier première dernier dernière déçu déçue surpris surprise content contente '
    'convaincu convaincue perdu perdue'.split())
_ARTICLES = frozenset("le la les l un une des du mon ma mes ce cette ces".split())
_NOT_PARTICIPLES = frozenset('été côté'.split())


class Agreement:
    """Rewrites the speaker's adjectives and participles in one gender."""

    def __init__(self, gender, pairs):
        self._feminine = gender == FEMININE
        self._forms = {(m if self._feminine else f): (f if self._feminine else m)
                       for m, f in pairs}

    @classmethod
    def from_config(cls, post_processing):
        """The rule for the speaker's gender, None when it is not set."""
        gender = post_processing.get('speaker_gender')
        return cls.from_file(gender) if gender in (MASCULINE, FEMININE) else None

    @classmethod
    def from_file(cls, gender, path=WORDS_PATH):
        with open(path, encoding='utf-8') as f:
            return cls(gender, [line.split() for line in f if not line.startswith('#')])

    def continue_text(self, before, text):
        """``text`` as it should follow ``before``, which is already typed."""
        agreed = self.apply(before + text)
        return agreed[len(before):] if agreed.startswith(before + text[:1]) else text

    def apply(self, text):
        position = 0
        while (speaker := _SPEAKER.search(text, position)):
            position = speaker.end()
            reflexive = bool(speaker['reflexive'])
            while (found := self._described(text, position)):
                word = found[0]
                if not self._agrees(word, reflexive, text[found.end():]):
                    break
                agreed = self._agreed(word)
                text = text[:found.start()] + agreed + text[found.end():]
                position = found.start() + len(agreed)
                go_on = _JOINS.match(text, position) or _INFINITIVE.match(text, position)
                if go_on:
                    position = go_on.end()
                    continue
                following = self._described(text, position)
                if not following or following[0].lower() not in _AFTER_A_PARTICIPLE:
                    break
        return text

    @staticmethod
    def _described(text, position):
        """The next word that is not an adverb, if only spaces lead to it."""
        for _ in range(_MAX_SKIPPED + 1):
            a_little = _A_LITTLE.match(text, position)
            if a_little:
                position = a_little.end()
            word = _WORD.match(text, position + len(text[position:]) - len(text[position:].lstrip()))
            if not word:
                return None
            if word[0].lower() not in _SKIPPED and not word[0].lower().endswith('ement'):
                return word
            position = word.end()
        return None

    def _agrees(self, word, reflexive, following):
        """Whether ``word`` is an adjective or participle about the speaker."""
        word = word.lower()
        if word in _NOT_PARTICIPLES or following.startswith(' prenante'):
            return False
        if reflexive:
            after = _WORD.search(following)
            if word in _INVARIABLE_REFLEXIVES or (after and after[0].lower() in _ARTICLES):
                return False
        return (word in self._forms or word in self._forms.values()
                or word.endswith(('é', 'ée')))

    def _agreed(self, word):
        form = self._forms.get(word.lower())
        if form is None:
            if self._feminine and word.endswith('é'):
                return word + 'e'
            if not self._feminine and word.endswith('ée'):
                return word[:-1]
            return word
        return form.capitalize() if word[0].isupper() else form
