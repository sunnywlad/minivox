"""Punctuation said by its name: "virgule" is the sign, "une virgule" is a word."""

import re

from vocabulary import PUNCTUATION, bare_word, phrase_key

# spoken name -> what is typed; French puts a space before the high signs
SIGNS = {
    'virgule': ',', 'vergule': ',', 'point': '.', 'point virgule': ' ;', 'point-virgule': ' ;',
    'deux points': ' :', 'deux-points': ' :', '2 points': ' :',
    "point d'interrogation": ' ?', "point d'exclamation": ' !',
    'comma': ',', 'period': '.', 'full stop': '.', 'semicolon': ';', 'colon': ':',
    'question mark': '?', 'exclamation mark': '!', 'exclamation point': '!',
}

# After these, the name of a sign is only a word: "la virgule", "à quel point", "the
# point". Adjectives may stand in between: "un petit point".
_DETERMINERS = frozenset(
    'le la les un une des du de au aux ce cet cette ces mon ton son ma ta sa mes tes ses '
    'notre votre leur nos vos leurs quel quels quelle quelles chaque aucun aucune à par mot '
    'the an this that these those my your his her its our their some any no every each what '
    'which another of to'.split())
_ADJECTIVES = frozenset(
    'petit petite gros grosse grand grande bon bonne mauvais mauvaise premier première second '
    'seconde deuxième troisième dernier dernière autre même seul seule simple nouveau nouvelle '
    'vrai vraie good great small big key first last third other same whole long short trial '
    'time'.split())

# The same after one name only: "a" is a verb in French, and "deux" already counts.
_COUNTING = frozenset(
    'a ai jai as avons avez ont avoir voir faire sur reste restent encore'.split())
_ENGLISH = ('comma', 'period', 'full stop', 'semicolon', 'colon', 'question mark',
            'exclamation mark', 'exclamation point')
_AFTER_ONE_NAME = {**dict.fromkeys(map(phrase_key, _ENGLISH), frozenset('a')),
                   **dict.fromkeys(map(phrase_key, ('deux points', '2 points')), _COUNTING),
                   phrase_key('point'): frozenset(('good', 'great', 'fair', 'valid'))}

# Ordinary phrases as well: signs only when a pause or a mark follows them.
NEED_A_PAUSE = frozenset(map(phrase_key, ('deux points', '2 points', 'period', 'colon')))

# "point par point", "point de départ"
_POINT, _POINT_GOES_ON = phrase_key('point'), frozenset(('par', 'de'))


# Said in one breath, the comma sticks to the word before: "du lait-virgule".
_STUCK_COMMA = re.compile(r'(?<!point)-(?=v[ie]rgule\b)', re.IGNORECASE)


def unstick(text):
    return _STUCK_COMMA.sub(' ', text)


def is_mark(token):
    return not token.strip(PUNCTUATION + ' ')


def announces_a_word(token, announced):
    """Whether a sign named right after ``token`` is only a word: "d'une virgule".

    ``announced`` tells the same of the word before ``token``.
    """
    *elided, word = map(bare_word, re.split("['’]", token))
    return word in _DETERMINERS or word in _ADJECTIVES and (announced or bool(elided))


def follows_its_determiner(name, last_word, announced):
    return announced or last_word in _AFTER_ONE_NAME.get(name, ())


def goes_on_as_a_word(name, following):
    """Whether the tokens after ``name`` make it a word; none means a pause."""
    if not following:
        return False
    if name in NEED_A_PAUSE:
        return not is_mark(following[0])
    return name == _POINT and bare_word(following[0]) in _POINT_GOES_ON
