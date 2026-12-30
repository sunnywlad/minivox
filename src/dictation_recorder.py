"""Keep a dictation on disk, sound and text, to build a benchmark from real use."""

import os
import wave
from datetime import datetime

from typed_text import join_typed


class DictationRecorder:
    """Write one dictation as ``<date>.wav`` and ``<date>.txt``.

    The sound is what the microphone delivered, silences included, so that the
    silence gate can be measured as well as the recognizer. The text is what the
    application typed; correcting it by hand turns the pair into a reference.
    """

    def __init__(self, folder, sample_rate):
        os.makedirs(folder, mode=0o700, exist_ok=True)
        self._base = os.path.join(folder, f'{datetime.now():%Y-%m-%d_%H-%M-%S-%f}')
        self._texts = []
        self._wave = wave.open(self._base + '.wav', 'wb')
        self._wave.setnchannels(1)
        self._wave.setsampwidth(2)
        self._wave.setframerate(sample_rate)

    @classmethod
    def from_config(cls, recording_options, sample_rate):
        """The recorder the settings ask for, or None when recording is off."""
        folder = recording_options.get('save_dictations_dir')
        return cls(os.path.expanduser(folder), sample_rate) if folder else None

    def add_sound(self, raw):
        """Append raw 16-bit mono audio."""
        self._wave.writeframesraw(raw)

    def add_text(self, text):
        """Append one block of typed text."""
        self._texts.append(text)

    def close(self):
        """Finish both files."""
        self._wave.close()
        with open(self._base + '.txt', 'w', encoding='utf-8') as text_file:
            text_file.write(join_typed(self._texts).strip() + '\n')
