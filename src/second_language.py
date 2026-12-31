"""Hear a second language beside the dictated one, with TinyASR's own parts.

A 4 MB detector tells which of two languages is spoken, and a second model writes
the other one. Dictation decodes the same sound again and again, so both are spared:
the detector judges every stretch of sound once, and the model hears only the
passages it points at, once each when they are over.
"""

import ctypes

import numpy as np

from language_fusion import fuse
from parakeet_asr import SAMPLE_RATE
from utils import ConfigManager

STRETCH_SECONDS = 1.5  # what the detector hears at once: less is a guess
STEP_SECONDS = 0.5
MARGIN_SECONDS = 0.5   # sound added on both sides of a passage for the model
_CODE_BYTES = 32


class LanguageDetector:
    """tinylid, found in the TinyASR library."""

    def __init__(self, library, model_path, languages):
        self._lib = library
        self._lib.tinylid_load.restype = ctypes.c_void_p
        self._languages = ','.join(languages).encode()
        with open(model_path, 'rb') as f:
            data = f.read()
        self._model = ctypes.c_void_p(library.tinylid_load(data, ctypes.c_size_t(len(data))))
        if not self._model:
            raise RuntimeError(f'Not a language detector: {model_path}')

    def score(self, audio, language):
        """How sure it is of ``language``, 0 when it hears another one."""
        pcm = np.ascontiguousarray(audio, dtype=np.float32)
        code, sureness = ctypes.create_string_buffer(_CODE_BYTES), ctypes.c_float()
        self._lib.tinylid_detect(
            self._model, pcm.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),
            ctypes.c_size_t(len(pcm)), self._languages, code,
            ctypes.c_size_t(_CODE_BYTES), ctypes.byref(sureness))
        return sureness.value if code.value.decode() == language else 0.0


class SecondLanguage:
    """The model writing the second language, and the detector calling for it."""

    def __init__(self, model, detector, language):
        self.model = model
        self.detector = detector
        self.language = language

    def listener(self):
        """What one dictation needs: it remembers what the detector heard."""
        return SecondLanguageListener(self)


class SecondLanguageListener:
    def __init__(self, second):
        self._second = second
        self._scores = {}  # number of the stretch in the dictation -> detector score
        self._heard = {}   # (start, end) of a passage of the last window -> its words

    def complete(self, words, audio, starts_at=0.0):
        """``words`` with the second language's passages, for one decoded window.

        ``starts_at`` is where the window starts in the dictation, in seconds.
        """
        ends_at = starts_at + len(audio) / SAMPLE_RATE
        self._listen(audio, starts_at, ends_at)
        self._heard = {
            passage: self._heard[passage] if passage in self._heard
            else self._decode(audio, starts_at, *passage)
            for passage in self._passages(starts_at, ends_at)}
        heard = [dict(w, start=w['start'] - starts_at, end=w['end'] - starts_at)
                 for passage in self._heard.values() for w in passage]
        if not heard:
            return words
        return fuse(words, heard, lambda seconds: self._score(starts_at + seconds))

    def _passages(self, starts_at, ends_at):
        """``(start, end)`` in the dictation of what may be in the second language."""
        passages = []
        for n in self._stretches(starts_at, ends_at):
            if not self._scores[n]:
                continue
            start = max(starts_at, n * STEP_SECONDS - MARGIN_SECONDS)
            end = min(ends_at, n * STEP_SECONDS + STRETCH_SECONDS + MARGIN_SECONDS)
            if passages and start <= passages[-1][1]:
                passages[-1] = (passages[-1][0], end)
            else:
                passages.append((start, end))
        return passages

    def _decode(self, audio, starts_at, start, end):
        """The second model's words between two times, dated in the dictation."""
        sound = audio[int((start - starts_at) * SAMPLE_RATE):int((end - starts_at) * SAMPLE_RATE)]
        words = self._second.model.decode(sound, self._second.language, [], 0.0)
        ConfigManager.console_print(
            f'Second language, {start:.1f}-{end:.1f}s: {" ".join(w["text"] for w in words)!r}')
        return [dict(w, start=w['start'] + start, end=w['end'] + start) for w in words]

    @staticmethod
    def _stretches(starts_at, ends_at):
        """Numbers of the stretches lying whole between two times."""
        return range(int(np.ceil(starts_at / STEP_SECONDS)),
                     int(np.floor((ends_at - STRETCH_SECONDS) / STEP_SECONDS)) + 1)

    def _listen(self, audio, starts_at, ends_at):
        for n in self._stretches(starts_at, ends_at):
            if n not in self._scores:
                begin = int((n * STEP_SECONDS - starts_at) * SAMPLE_RATE)
                stretch = audio[begin:begin + int(STRETCH_SECONDS * SAMPLE_RATE)]
                self._scores[n] = self._second.detector.score(stretch, self._second.language)

    def _score(self, seconds):
        """Mean score of the stretches heard around a moment of the dictation."""
        last = int(seconds / STEP_SECONDS)
        around = [self._scores[n]
                  for n in range(last - int(STRETCH_SECONDS / STEP_SECONDS) + 1, last + 1)
                  if n in self._scores]
        return sum(around) / len(around) if around else 0.0
