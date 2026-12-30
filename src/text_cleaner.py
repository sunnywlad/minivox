"""Correct a dictation with a small local language model, on demand.

The model (Talksify 0.8B, Apache-2.0) runs in llama.cpp's ``llama-server``,
started for one text and stopped right after: its 850 MB are never held while
nobody uses them. It only punctuates and drops false starts; it does not
rephrase.
"""

import contextlib
import json
import os
import socket
import subprocess
import time
import urllib.request

PROMPT_PATH = os.path.join('assets', 'cleanup_prompt.txt')
START_TIMEOUT_SECONDS = 30
ANSWER_TIMEOUT_SECONDS = 120
CONTEXT_TOKENS = 4096
# Below this share of the words, the model has summarised instead of cleaning.
MIN_KEPT_WORDS = 0.7


class CleaningError(RuntimeError):
    """The text could not be cleaned; the message says why."""


def _free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


def _wait_until_ready(server, url):
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise CleaningError('llama-server stopped at startup')
        try:
            with urllib.request.urlopen(f'{url}/health', timeout=1):
                return
        except OSError:
            time.sleep(0.1)
    raise CleaningError('llama-server is not ready')


def _ask(url, prompt, text):
    request = urllib.request.Request(
        f'{url}/v1/chat/completions',
        json.dumps({
            'temperature': 0,
            'max_tokens': CONTEXT_TOKENS // 2,
            'chat_template_kwargs': {'enable_thinking': False},
            'messages': [
                {'role': 'system', 'content': prompt},
                {'role': 'user', 'content': f'<transcript>\n{text}\n</transcript>'}],
        }).encode(),
        {'Content-Type': 'application/json'})
    with urllib.request.urlopen(request, timeout=ANSWER_TIMEOUT_SECONDS) as answer:
        choice = json.load(answer)['choices'][0]
    if choice.get('finish_reason') == 'length':
        raise CleaningError('the text is too long')
    return choice['message']['content'].strip()


def keeps_the_content(original, cleaned):
    """False when so much is gone that the original is the safer text."""
    return len(cleaned.split()) >= MIN_KEPT_WORDS * len(original.split())


@contextlib.contextmanager
def running_model(server_path, model_path, threads=4):
    """Run the model for the time of a ``with`` block; gives ``ask(text)``."""
    for path in (server_path, model_path):
        if not path or not os.path.isfile(path):
            raise CleaningError(f'{path or "cleanup model"} not found')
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
        raise CleaningError(str(error)) from error
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def clean(text, server_path, model_path, threads=4):
    """The cleaned text; raises CleaningError rather than return a bad one.

    Lines are cleaned one by one: the model would join them.
    """
    with running_model(server_path, model_path, threads) as ask:
        cleaned = '\n'.join(ask(line) if line.strip() else line for line in text.split('\n'))
    if not keeps_the_content(text, cleaned):
        raise CleaningError('the model dropped too much; the text was left as it is')
    return cleaned
