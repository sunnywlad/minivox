#!/usr/bin/env python3
"""Compare local language models on correcting a dictation.

    bench_correction.py --server LLAMA_SERVER MODEL.gguf [MODEL.gguf ...] [--json FILE]

MiniVox uses no such model: the one it had (docs/design.md) changed too little
to be worth its weight. This tells whether a newer one would. Each model corrects
the same French sentences, with the same prompt, in llama.cpp's llama-server. A
sentence counts only if the whole text is the expected one, spaces before French
marks aside.
"""

import argparse
import contextlib
import json
import os
import re
import socket
import subprocess
import time
import urllib.request

PROMPT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'correction_prompt.txt')
CONTEXT_TOKENS = 4096
START_TIMEOUT_SECONDS = 30
ANSWER_TIMEOUT_SECONDS = 120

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


class ModelError(RuntimeError):
    """The model could not be run; the message says why."""


def _free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def _wait_until_ready(server, url):
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise ModelError('llama-server stopped at startup')
        try:
            with urllib.request.urlopen(f'{url}/health', timeout=1):
                return
        except OSError:
            time.sleep(0.1)
    raise ModelError('llama-server is not ready')


def _ask(url, prompt, text):
    body = {
        'temperature': 0,
        'max_tokens': CONTEXT_TOKENS // 2,
        'chat_template_kwargs': {'enable_thinking': False},
        'messages': [
            {'role': 'system', 'content': prompt},
            {'role': 'user', 'content': f'<transcript>\n{text}\n</transcript>'}],
    }
    request = urllib.request.Request(f'{url}/v1/chat/completions', json.dumps(body).encode(),
                                     {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=ANSWER_TIMEOUT_SECONDS) as answer:
        return json.load(answer)['choices'][0]['message']['content'].strip()


@contextlib.contextmanager
def running_model(server_path, model_path, threads=4):
    """Run the model for the time of a ``with`` block; gives ``ask(text)``."""
    for path in (server_path, model_path):
        if not os.path.isfile(path):
            raise ModelError(f'{path} not found')
    with open(PROMPT_PATH, encoding='utf-8') as prompt_file:
        prompt = prompt_file.read().strip()
    port = _free_port()
    url = f'http://127.0.0.1:{port}'
    server = subprocess.Popen(
        [server_path, '-m', model_path, '-t', str(threads), '-c', str(CONTEXT_TOKENS),
         '-np', '1', '--host', '127.0.0.1', '--port', str(port)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        _wait_until_ready(server, url)
        yield lambda text: _ask(url, prompt, text)
    except (OSError, ValueError, KeyError) as error:
        raise ModelError(str(error)) from error
    finally:
        server.kill()
        server.wait()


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
    parser.add_argument('models', nargs='+')
    parser.add_argument('--server', required=True, help='path to llama-server')
    parser.add_argument('--json', help='also write the results to this file')
    args = parser.parse_args()
    results = []
    for model in args.models:
        try:
            result = measure(args.server, model)
        except ModelError as error:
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
