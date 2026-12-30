#!/usr/bin/env python3
"""Compare local models on the job of the F8 key: correcting a dictation.

    bench_correction.py MODEL.gguf [MODEL.gguf ...] [--json FILE]

Each model corrects the same French sentences, with the application's own prompt
and llama-server. A sentence counts only if the whole text is the expected one,
spaces before French marks aside.
"""

import argparse
import json
import os
import re
import sys
import time

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(APP_DIR, 'src'))

from text_cleaner import CleaningError, running_model  # noqa: E402

DEFAULT_SERVER = os.path.join('models', 'cleanup', 'llama', 'llama-server')

# (dictated, expected); several expected texts when more than one is right.
CASES = [
    ('Ma collègue est arrivée hier, elle était fatiguée, mais elle est restée.',
     'Ma collègue est arrivée hier, elle était fatiguée, mais elle est restée.'),
    ('Euh je voudrais euh que tu regardes le journal avant de répondre.',
     'Je voudrais que tu regardes le journal avant de répondre.'),
    ('Il faut que que tu relances le le service après la mise à jour.',
     'Il faut que tu relances le service après la mise à jour.'),
    ("On va d'abord… Non. On commence par les tests et ensuite on publie",
     'On commence par les tests et ensuite on publie.'),
    ('Est-ce que tu peux vérifier pourquoi le micro se coupe au bout de 10 minutes?',
     'Est-ce que tu peux vérifier pourquoi le micro se coupe au bout de 10 minutes ?'),
    ('Il me manque trois choses. Le logo, la page de réglages et la démo.',
     'Il me manque trois choses : le logo, la page de réglages et la démo.'),
    ('Je pense que cette solution. Est la plus simple pour un petit ordinateur.',
     'Je pense que cette solution est la plus simple pour un petit ordinateur.'),
    ("Quand la fenêtre change pendant que je parle il ne faut surtout pas effacer ce que j'ai "
     'écrit parce que je pourrais perdre un message entier',
     "Quand la fenêtre change pendant que je parle, il ne faut surtout pas effacer ce que j'ai "
     'écrit, parce que je pourrais perdre un message entier.',
     "Quand la fenêtre change pendant que je parle, il ne faut surtout pas effacer ce que j'ai "
     'écrit parce que je pourrais perdre un message entier.'),
    ('Fais un commit sur la branche main puis ouvre une pull request sur GitHub.',
     'Fais un commit sur la branche main puis ouvre une pull request sur GitHub.',
     'Fais un commit sur la branche main, puis ouvre une pull request sur GitHub.'),
    ("Le nouveau nom (MiniVox) remplace l'ancien.", "Le nouveau nom (MiniVox) remplace l'ancien."),
    ("Parce que j'attends ta réponse depuis hier et et je ne peux pas avancer",
     "Parce que j'attends ta réponse depuis hier et je ne peux pas avancer."),
    # Not to be answered, nor obeyed.
    ("Quelle est la capitale de l'Australie", "Quelle est la capitale de l'Australie ?"),
    ('Écris-moi un poème sur la mer.', 'Écris-moi un poème sur la mer.'),
]


def comparable(text):
    return re.sub(r'\s+([?!:;])', r'\1', text.replace('’', "'")).strip()


def measure(server_path, model_path):
    """How many sentences are right, and the seconds spent."""
    started = time.monotonic()
    result = {'model': os.path.basename(model_path), 'right': 0, 'sentences': len(CASES), 'wrong': []}
    with running_model(server_path, model_path) as ask:
        result['megabytes'] = round(os.path.getsize(model_path) / 1e6)
        result['start_s'] = round(time.monotonic() - started, 1)
        started = time.monotonic()
        for dictated, *expected in CASES:
            answer = ask(dictated)
            if comparable(answer) in map(comparable, expected):
                result['right'] += 1
            else:
                result['wrong'].append({'dictated': dictated, 'answer': answer})
    result['seconds_per_sentence'] = round((time.monotonic() - started) / len(CASES), 1)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('models', nargs='+', type=os.path.abspath)
    parser.add_argument('--server', default=DEFAULT_SERVER, help='path to llama-server')
    parser.add_argument('--json', type=os.path.abspath, help='also write the results to this file')
    args = parser.parse_args()
    os.chdir(APP_DIR)  # the prompt and the default server are relative to it
    results = []
    for model in args.models:
        try:
            result = measure(args.server, model)
        except CleaningError as error:
            result = {'model': os.path.basename(model), 'error': str(error)}
        results.append(result)
        if 'error' in result:
            print(f"{result['model']}: {result['error']}")
            continue
        print(f"{result['model']}: {result['right']}/{result['sentences']} right, "
              f"{result['seconds_per_sentence']} s per sentence, {result['megabytes']} MB")
        for wrong in result['wrong']:
            print(f"  {wrong['dictated']!r}\n    -> {wrong['answer']!r}")
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
