"""Telegram TinyASR backend (Rust library, int4, CPU).

Why a third engine: Parakeet is accurate but holds over 1 GB of RAM and spends
most of a 4-core laptop re-decoding the rolling buffer. TinyASR's French model
is a 37 MB file, runs in about 130 MB and decodes roughly three times faster.

Only its *full-context* pass is used, called on each window by the LocalAgreement
loop in ``streaming_asr``. Its own live session was measured and rejected: it
dropped the first words of some sentences ("J'aime aussi utiliser" typed as
"Aussi utiliser").

The library is loaded with ctypes; see the README to build ``libtinyasr.so``.
"""

import ctypes
import json
import os

import numpy as np

from parakeet_asr import SAMPLE_RATE, SentenceEnds, strip_edge_punctuation
from utils import ConfigManager
from vocabulary import Vocabulary

DEFAULT_MODEL_DIR = os.path.join('models', 'tinyasr-fr')
LIBRARY_VERSION = 10
_ERROR_BYTES = 512


class TinyModel:
    """The native library and one loaded model."""

    def __init__(self, model_dir, threads):
        lib = ctypes.CDLL(os.path.abspath(os.path.join(model_dir, 'libtinyasr.so')))
        if lib.tinyasr_version() != LIBRARY_VERSION:
            raise RuntimeError(f'libtinyasr.so must be API version {LIBRARY_VERSION}.')
        lib.tinyasr_load_file.restype = ctypes.c_void_p
        lib.tinyasr_file_new.restype = ctypes.c_void_p
        lib.tinyasr_file_next.restype = ctypes.c_char_p
        self._lib = lib
        self._error = ctypes.create_string_buffer(_ERROR_BYTES)
        self._models = ctypes.c_void_p(lib.tinyasr_load_file(
            os.path.join(model_dir, 'model.tzf').encode(),
            os.path.join(model_dir, 'silero_vad.onnx').encode(),
            self._error, ctypes.c_size_t(_ERROR_BYTES)))
        if not self._models:
            raise RuntimeError(f'TinyASR: {self._error.value.decode()}')
        lib.tinyasr_set_threads(self._models, ctypes.c_uint32(threads))

    def decode(self, audio, language, terms, bias):
        """Decode one window; returns ``[{'text', 'start', 'end'}, ...]``."""
        lib = self._lib
        run = ctypes.c_void_p(lib.tinyasr_file_new(
            self._models, language.encode(), ctypes.c_uint32(0),
            self._error, ctypes.c_size_t(_ERROR_BYTES)))
        if not run:
            raise RuntimeError(f'TinyASR: {self._error.value.decode()}')
        try:
            if terms:
                lib.tinyasr_file_set_phrases(run, '\n'.join(terms).encode(),
                                             ctypes.c_float(bias))
            pcm = np.ascontiguousarray(audio, dtype=np.float32)
            lib.tinyasr_file_push(run, pcm.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
                                  ctypes.c_size_t(len(pcm)))
            lib.tinyasr_file_finish(run)
            words = []
            while (piece := lib.tinyasr_file_next(run)) is not None:
                words.extend(json.loads(piece))
            return words
        finally:
            lib.tinyasr_file_free(run)


def create_tiny_model():
    """Load the TinyASR model described by model_options.local."""
    local_options = ConfigManager.get_config_section('model_options', 'local') or {}
    model_dir = local_options.get('tinyasr_model_dir') or DEFAULT_MODEL_DIR
    if not os.path.isdir(model_dir):
        raise FileNotFoundError(f'TinyASR model not found in {model_dir!r}; see the README.')
    return TinyModel(model_dir, local_options.get('cpu_threads') or 2)


class TinyASR(SentenceEnds):
    """TinyASR behind the backend interface OnlineASRProcessor expects."""

    sep = ''

    def __init__(self, model, language='fr', vocabulary=None, bias=2.0):
        self.model = model
        self.language = language
        self.vocabulary = vocabulary or Vocabulary([])
        self.bias = bias
        self._window_seconds = 0.0

    @classmethod
    def from_config(cls, model):
        local_options = ConfigManager.get_config_section('model_options', 'local') or {}
        common_options = ConfigManager.get_config_section('model_options', 'common') or {}
        return cls(model, common_options.get('language') or 'fr',
                   Vocabulary.from_files(local_options.get('parakeet_hotwords_file'),
                                         local_options.get('corrections_file')),
                   float(local_options.get('tinyasr_hotwords_score') or 2.0))

    def transcribe(self, audio, init_prompt=''):
        """Decode one window. ``init_prompt`` is accepted and ignored."""
        self._window_seconds = len(audio) / float(SAMPLE_RATE)
        return self.model.decode(audio, self.language, self.vocabulary.terms, self.bias)

    def transcribe_text(self, audio):
        """Whole-utterance transcription, for the non-streaming modes."""
        return ''.join(text for _, _, text in self._words(self.transcribe(audio))).strip()

    def _words(self, result):
        words = [(w['start'], w['end'], ('' if w.get('join') else ' ') + w['text'])
                 for w in result if any(ch.isalnum() for ch in w['text'])]
        return self.vocabulary.respell(words)

    def ts_words(self, result):
        """``(start, end, ' word')`` triples, window-edge punctuation dropped."""
        return strip_edge_punctuation(self._words(result), self._window_seconds)
