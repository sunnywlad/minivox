"""Correct French spelling mistakes that cannot be heard: "sa marche", "les thé".

Grammalecte, a rule-based checker, finds them. A speech engine gets the sounds
right far more often than the letters, so only corrections that sound the same
are kept. That also rejects what the checker makes of foreign words ("pull
request" would become "poule").

Grammalecte runs in a process of its own, for one text at a time, so that its
70 MB are given back: ``python grammar.py FOLDER < text``. It takes 0.6 s on a
laptop, nearly all of it to load.
"""

import os
import re
import subprocess
import sys
import unicodedata

TIMEOUT_SECONDS = 5  # the user is waiting: later than that, the text stays as it is
_CAPITAL_RULE = 'majuscule_après_point'
_SOUNDS = [(re.compile(pattern), sound) for pattern, sound in (
    (r'ç|c(?=[eéèêiy])', 's'), (r'œ', 'e'), (r'(\w)\1', r'\1'),
    (r'(?<=[nm])es?\b', '3'),  # "une" is heard apart from "un"
    (r'(?<=\w)(?:ées?|és|er|ez)\b', 'é'),
    (r'\b(?:et|eh|ai|aie|aies|ait|aient|est|es|hé)\b', 'é'),
    (r'(?<=\w)(?:ais|ait|aient|aie|aies|ai)\b', 'è'),
    (r'(?<=\w\w)ent\b(?<!ment)', ''),
    (r'(?<=\w)(?:e?[sxtd]|e)\b', ''))]


class GrammarError(RuntimeError):
    """The checker is missing or failed."""


def sound(text):
    """A rough key: equal for two spellings French pronounces alike."""
    text = text.lower().replace('’', "'")
    for pattern, replacement in _SOUNDS:
        text = pattern.sub(replacement, text)
    text = unicodedata.normalize('NFD', text.replace('é', '1').replace('è', '2'))
    return ''.join(c for c in text if c.isalnum() or c == ' ')


def correct_line(line, find_errors):
    """``line`` with the corrections nobody could hear, last one first."""
    for error in sorted(find_errors(line), key=lambda error: -error['nStart']):
        start, end = error['nStart'], error['nEnd']
        written = line[start:end]
        if error['sType'] == 'maj' and error['sRuleId'] != _CAPITAL_RULE:
            continue
        for suggestion in error['aSuggestions'][:1]:
            if suggestion != written and written[:1].isalpha() and sound(suggestion) == sound(written):
                line = line[:start] + suggestion + line[end:]
    return line


def correct(text, folder):
    """``text`` corrected by the copy of Grammalecte in ``folder``."""
    try:
        done = subprocess.run([sys.executable, os.path.abspath(__file__), folder], input=text,
                              capture_output=True, encoding='utf-8', timeout=TIMEOUT_SECONDS,
                              env={**os.environ, 'PYTHONIOENCODING': 'utf-8'}, check=True)
    except (OSError, subprocess.SubprocessError) as error:
        raise GrammarError(str(error)) from error
    return done.stdout


def _main(folder):
    sys.path.insert(0, folder)
    from grammalecte.fr import gc_engine
    gc_engine.load('Python')
    gc_engine.gc_options.setOptions({'typo': False, 'apos': False, 'esp': False, 'nbsp': False})
    sys.stdout.write('\n'.join(correct_line(line, gc_engine.parse)
                               for line in sys.stdin.read().split('\n')))


if __name__ == '__main__':
    _main(sys.argv[1])
