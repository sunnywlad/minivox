"""Where a sentence starts, told from everyday words.

A capital does not say much by itself: a name has one anywhere. Only words that are
never names are trusted to start a sentence, or to lose the capital they were given.
"""

# "I" is left out: it has a capital everywhere.
_NEVER_NAMES = frozenset(
    "je tu il elle on nous vous ils elles ce ça cela c'est ceci là le la les l'un un une des "
    "mon ma mes ton ta tes son sa ses notre nos votre vos leur leurs cette ces "
    "et mais ou donc car or ni puis ensuite alors après avant enfin maintenant aussi sinon "
    "si quand comme comment pourquoi où qui que quel quelle quels quelles est-ce "
    "pour par dans avec sans sur en à de du au aux chez oui non voilà voici merci ah oh eh bon bref "
    "j'ai j'avais j'aimerais il y tout tous toutes "
    "the a an and but or so then now if when while how why where what which who "
    "you he she it we they this that these those my your his her its our their "
    "in on at for from with without yes no there here it's that's let's".split())

# A sentence does not stop on these: the speaker is looking for the next word.
UNFINISHED = frozenset(
    "le la les un une des du de et je il on ce que qui dans pour avec mais donc "
    "tu elle nous vous ils elles à au aux en par sur sans ou si est c'est très "
    "the a an of to and but or so i you he she it we they in on at for with is".split())


def _first_word(text):
    words = text.split(maxsplit=1)
    return words[0].rstrip('.,;:?!…').replace('’', "'") if words else ''


def _never_a_name(word):
    word = word.lower()
    return word in _NEVER_NAMES or word.startswith(("j'", "c'", "qu'", "est-ce"))


def without_capital(text):
    """``text`` as it reads inside a sentence; names keep their capital."""
    if not _never_a_name(_first_word(text)):
        return text
    space = text[:len(text) - len(text.lstrip())]
    return space + text.lstrip()[:1].lower() + text.lstrip()[1:]


def lacks_full_stop(before, after):
    """Whether a pause between the two texts ended a sentence nobody closed."""
    word = _first_word(after)
    if not after[:1].isspace() or not word[:1].isupper() or not _never_a_name(word):
        return False
    last = before.split()[-1:]
    return bool(last) and last[0][-1].isalnum() and last[0].lower() not in UNFINISHED
