"""Headless harness for src/streaming_asr.py.

The GUI, the microphone and faster-whisper are all unavailable in a Linux/WSL
checkout, so this script stubs out PyQt5, sounddevice, webrtcvad and the
whisper_streaming backend, then pushes a synthetic int16 signal through the real
producer / consumer code.

It cannot judge transcription quality. What it does assert is the mechanical
contract the streaming rewrite has to honour:

1. the microphone stream is opened once per session and closed once, never in
   the middle of it;
2. the ASR object and its processor are built exactly once per session, and the
   model handed to them is the one instance the application already loaded;
3. every confirmed tuple the decoder returns is emitted exactly once, in order,
   with no gaps, even when decoding is far slower than capture;
4. every sample the producer queued reaches insert_audio_chunk: no lost audio;
5. finish()'s held-back tail is always emitted on stop, even with a backlog
   still pending;
6. the backlog warning fires once the pending audio passes
   backlog_warning_seconds;
7. stop() returns immediately and lets the backlog drain; abort() returns
   promptly and drops it;
8. the decode options carry a temperature *fallback ladder*, not a bare scalar,
   on both the streaming and the legacy path;
9. the injected backend still fits the genuine vendored whisper_streaming API,
   not merely the mock of it used by the threading checks above.

Run with the system Python (the project venv is Windows-only):

    python3 scripts/test_streaming_asr.py
"""

import os
import sys
import tempfile
import threading
import time
import types
import wave

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(REPO_ROOT, 'src')


# ----------------------------------------------------------------------
# Stub: PyQt5.QtCore
# ----------------------------------------------------------------------

class _BoundSignal:
    """Minimal signal. Slots are called inline, on the emitting thread."""

    def __init__(self):
        self._slots = []

    def connect(self, slot):
        self._slots.append(slot)

    def emit(self, *args):
        for slot in list(self._slots):
            slot(*args)


class pyqtSignal:
    """Descriptor handing out one _BoundSignal per instance, like PyQt does."""

    def __init__(self, *types_):
        self._name = None

    def __set_name__(self, owner, name):
        self._name = name

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        signals = obj.__dict__.setdefault('_stub_signals', {})
        return signals.setdefault(self._name, _BoundSignal())


class QThread:
    """threading.Thread wearing a QThread face."""

    def __init__(self):
        self._stub_thread = None

    def start(self):
        self._stub_thread = threading.Thread(target=self.run, daemon=True)
        self._stub_thread.start()

    def run(self):
        pass

    def isRunning(self):
        return self._stub_thread is not None and self._stub_thread.is_alive()

    def wait(self, msecs=None):
        if self._stub_thread is None:
            return True
        self._stub_thread.join(None if msecs is None else msecs / 1000.0)
        return not self._stub_thread.is_alive()


class QMutex:
    def __init__(self):
        self._lock = threading.RLock()

    def lock(self):
        self._lock.acquire()

    def unlock(self):
        self._lock.release()


def _install_pyqt_stub():
    qtcore = types.ModuleType('PyQt5.QtCore')
    qtcore.QThread = QThread
    qtcore.QMutex = QMutex
    qtcore.pyqtSignal = pyqtSignal
    pyqt5 = types.ModuleType('PyQt5')
    pyqt5.QtCore = qtcore
    sys.modules['PyQt5'] = pyqt5
    sys.modules['PyQt5.QtCore'] = qtcore


# ----------------------------------------------------------------------
# Stub: webrtcvad
# ----------------------------------------------------------------------

SPEECH_THRESHOLD = 1000


class _StubVad:
    """Deterministic stand-in: a loud frame means speech."""

    def __init__(self, aggressiveness=2):
        self.aggressiveness = aggressiveness

    def is_speech(self, frame_bytes, sample_rate):
        frame = np.frombuffer(frame_bytes, dtype=np.int16)
        return bool(np.abs(frame).max() > SPEECH_THRESHOLD)


def _install_webrtcvad_stub():
    module = types.ModuleType('webrtcvad')
    module.Vad = _StubVad
    sys.modules['webrtcvad'] = module


# ----------------------------------------------------------------------
# Stub: sounddevice
# ----------------------------------------------------------------------

class _Mic:
    """Scripted microphone shared by the stub InputStream."""

    signal = np.zeros(0, dtype=np.int16)
    speed = 30.0
    opens = 0
    closes = 0
    exhausted = threading.Event()

    @classmethod
    def load(cls, signal, speed=30.0):
        cls.signal = signal
        cls.speed = speed
        cls.opens = 0
        cls.closes = 0
        cls.exhausted = threading.Event()
        cls.wake_up = 0.0


class _StubInputStream:
    def __init__(self, **kwargs):
        self.samplerate = kwargs['samplerate']
        self.blocksize = kwargs['blocksize']
        self.callback = kwargs['callback']
        self._stop = threading.Event()
        self._thread = None

    def __enter__(self):
        _Mic.opens += 1
        self._thread = threading.Thread(target=self._feed, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc_info):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        _Mic.closes += 1
        return False

    def _feed(self):
        signal = _Mic.signal
        period = (self.blocksize / float(self.samplerate)) / _Mic.speed
        index = 0
        time.sleep(_Mic.wake_up)
        while not self._stop.is_set() and index < len(signal):
            block = signal[index:index + self.blocksize]
            index += self.blocksize
            if len(block) < self.blocksize:
                block = np.concatenate(
                    [block, np.zeros(self.blocksize - len(block), dtype=np.int16)])
            self.callback(block.reshape(-1, 1), self.blocksize, None, None)
            time.sleep(period)
        _Mic.exhausted.set()


def _install_sounddevice_stub():
    module = types.ModuleType('sounddevice')
    module.InputStream = _StubInputStream
    sys.modules['sounddevice'] = module


# ----------------------------------------------------------------------
# Stub: the heavy imports transcription.py pulls in
#
# transcription.py itself is NOT stubbed: the harness exercises the real
# decode_temperatures and post_process_transcription.
# ----------------------------------------------------------------------

class _StubWhisperModel:
    """Stands in for faster_whisper.WhisperModel. Never actually decodes."""

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs

    def transcribe(self, *args, **kwargs):  # pragma: no cover - never reached
        raise AssertionError('the streaming path must not call the model directly')


def _install_heavy_import_stubs():
    faster_whisper = types.ModuleType('faster_whisper')
    faster_whisper.WhisperModel = _StubWhisperModel
    sys.modules['faster_whisper'] = faster_whisper

    if 'soundfile' not in sys.modules:
        soundfile = types.ModuleType('soundfile')
        soundfile.write = lambda *a, **k: None
        sys.modules['soundfile'] = soundfile

    openai = types.ModuleType('openai')
    openai.OpenAI = lambda *a, **k: None
    sys.modules['openai'] = openai


# ----------------------------------------------------------------------
# Stub: vendor.whisper_online
#
# FasterWhisperASR is replaced by a stand-in with upstream's ASRBase shape, so
# InjectedFasterWhisperASR is exercised for real (its load_model override, its
# decode options) without a model on disk. OnlineASRProcessor is replaced by a
# scripted fake returning known confirmed tuples.
# ----------------------------------------------------------------------

DECODE_DELAY = [0.0]


class _MockFasterWhisperASR:
    """Same constructor contract as upstream ASRBase / FasterWhisperASR."""

    sep = ""
    instances = []

    def __init__(self, lan, modelsize=None, cache_dir=None, model_dir=None, logfile=None):
        self.logfile = logfile
        self.transcribe_kargs = {}
        self.original_language = None if lan == 'auto' else lan
        self.model = self.load_model(modelsize, cache_dir, model_dir)
        _MockFasterWhisperASR.instances.append(self)

    def load_model(self, modelsize=None, cache_dir=None, model_dir=None):
        raise AssertionError('the subclass must override load_model')

    def ts_words(self, segments):
        return []

    def segments_end_ts(self, res):
        return []


class _MockHypBuffer:
    """The two fields streaming_asr._force_flush_tail reads and rewrites."""

    def __init__(self):
        self.buffer = []
        self.commited_in_buffer = []
        self.last_commited_time = 0
        self.last_commited_word = None


class _MockOnlineASRProcessor:
    """Scripted LocalAgreement stand-in.

    Default mode: process_iter() hands back a fresh 'text-N' every call, except
    every third call which returns the empty tuple, so the consumer's "nothing
    confirmed this pass" path is exercised too. That numbering is what lets the
    test prove exactly-once, in-order delivery without knowing how many passes
    ran.

    HOLD_TAIL mode (opt-in, for the tail-flush tests): each utterance (a run of
    decodes on real signal, ended by silence) leaves exactly one word held in
    ``transcript_buffer.buffer``. It is confirmed only when the *next* utterance
    begins; a settle pass on silence never confirms it. So the final word of the
    last utterance stays invisible until the wall-clock backstop forces it out.
    TRIM_AT_UTTERANCE simulates a mid-session ``chunk_completed_segment``
    shrinking the rolling buffer when that utterance's first decode runs.
    """

    TAIL_TEXT = 'the-held-back-tail'
    HOLD_TAIL = False
    TRIM_AT_UTTERANCE = None
    instances = []

    def __init__(self, asr, tokenizer=None, buffer_trimming=None, logfile=None):
        self.asr = asr
        self.tokenizer = tokenizer
        self.buffer_trimming = buffer_trimming
        self.inserted_samples = 0
        self.init_calls = 0
        self.iter_calls = 0
        self.finish_calls = 0
        self._lock = threading.Lock()
        # Surface the real OnlineASRProcessor exposes and that the force-flush
        # reaches into.
        self.audio_buffer = np.zeros(0, dtype=np.float32)
        self.buffer_time_offset = 0
        self.commited = []
        self.transcript_buffer = _MockHypBuffer()
        self._new_audio = False
        self._in_speech = False
        self._utterance = 0
        _MockOnlineASRProcessor.instances.append(self)

    def init(self, offset=None):
        self.init_calls += 1

    def insert_audio_chunk(self, audio):
        assert audio.dtype == np.float32, f'expected float32, got {audio.dtype}'
        if len(audio):
            assert np.abs(audio).max() <= 1.0, 'audio must be normalised to [-1, 1]'
        with self._lock:
            self.inserted_samples += len(audio)
            self.audio_buffer = np.append(self.audio_buffer, audio)
            # Only actual signal re-arms the held tail. Trailing silence frames
            # (all zeros, forwarded by the VAD gate after speech stops) must
            # leave the tail stuck, which is the real-world stall this models.
            if len(audio) and float(np.abs(audio).max()) > 1e-4:
                self._new_audio = True

    def chunk_at(self, time_):
        cut = max(0, int((time_ - self.buffer_time_offset) * 16000))
        self.audio_buffer = self.audio_buffer[cut:]
        self.buffer_time_offset = time_

    def to_flush(self, sents, sep=None, offset=0):
        if sep is None:
            sep = getattr(self.asr, 'sep', '')
        text = sep.join(s[2] for s in sents)
        if not sents:
            return (None, None, '')
        return (offset + sents[0][0], offset + sents[-1][1], text)

    def process_iter(self):
        time.sleep(DECODE_DELAY[0])
        with self._lock:
            self.iter_calls += 1
            n = self.iter_calls

        if not _MockOnlineASRProcessor.HOLD_TAIL:
            if n % 3 == 0:
                return (None, None, '')
            return (float(n), float(n) + 1.0, f'text-{n}')

        # --- HOLD_TAIL -------------------------------------------------------
        with self._lock:
            fresh = self._new_audio
            self._new_audio = False

        tb = self.transcript_buffer

        if not fresh:
            # Silence, incl. the settle pass: no spontaneous agreement, so the
            # held word stays invisible. The wall-clock backstop must rescue it.
            self._in_speech = False
            return (None, None, '')

        if self._in_speech:
            # Same utterance continuing: keep refining the one held word, commit
            # nothing.
            return (None, None, '')

        # A new utterance begins. The previous utterance's held word now gets
        # its confirming decode; a brand-new held word takes its place.
        self._in_speech = True
        self._utterance += 1

        confirmed = list(tb.buffer)
        tb.buffer = []
        if confirmed:
            self.commited.extend(confirmed)
            tb.commited_in_buffer.extend(confirmed)

        seq = self._utterance
        tb.buffer = [(float(seq), float(seq) + 1.0, f'w{seq}')]

        if _MockOnlineASRProcessor.TRIM_AT_UTTERANCE == seq:
            keep = len(self.audio_buffer) // 4
            self.audio_buffer = (self.audio_buffer[-keep:] if keep
                                 else self.audio_buffer[:0])

        return self.to_flush(confirmed)

    def finish(self):
        with self._lock:
            self.finish_calls += 1
        tb = self.transcript_buffer
        if _MockOnlineASRProcessor.HOLD_TAIL and tb.buffer:
            tail = self.to_flush(list(tb.buffer))
            tb.buffer = []
            return tail
        return (0.0, 1.0, self.TAIL_TEXT)


def _install_vendor_stub():
    whisper_online = types.ModuleType('vendor.whisper_online')
    whisper_online.FasterWhisperASR = _MockFasterWhisperASR
    whisper_online.OnlineASRProcessor = _MockOnlineASRProcessor
    whisper_online.HypothesisBuffer = _MockHypBuffer
    vendor = types.ModuleType('vendor')
    vendor.whisper_online = whisper_online
    sys.modules['vendor'] = vendor
    sys.modules['vendor.whisper_online'] = whisper_online


# ----------------------------------------------------------------------
# Signal building
# ----------------------------------------------------------------------

def build_signal(burst_durations_ms, sample_rate, silence_ms, lead_in_ms=300,
                 amplitude=6000):
    """Build speech bursts separated by silence long enough to close the gate."""
    silence = np.zeros(int(sample_rate * silence_ms / 1000), dtype=np.int16)
    parts = [np.zeros(int(sample_rate * lead_in_ms / 1000), dtype=np.int16)]

    half_period = max(1, sample_rate // 400)  # ~200 Hz square wave
    for duration_ms in burst_durations_ms:
        count = int(sample_rate * duration_ms / 1000)
        ramp = np.arange(count)
        burst = np.where((ramp // half_period) % 2 == 0,
                         amplitude, -amplitude).astype(np.int16)
        parts.append(burst)
        parts.append(silence)

    return np.concatenate(parts)


# ----------------------------------------------------------------------
# Harness plumbing
# ----------------------------------------------------------------------

LOG = []
CONSOLE = []


def _load_real_vendored_module():
    """Import src/vendor/whisper_online.py under a private name.

    The stub below replaces `vendor.whisper_online` for the threading tests, but
    one check has to run against the genuine upstream classes: that is the only
    way to catch the vendored API drifting away from what InjectedFasterWhisperASR
    assumes. Loading it here, before the stub is installed, keeps both available.
    """
    import importlib.util

    path = os.path.join(SRC_DIR, 'vendor', 'whisper_online.py')
    spec = importlib.util.spec_from_file_location('real_whisper_online', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _install_stubs_and_import():
    _install_pyqt_stub()
    _install_webrtcvad_stub()
    _install_sounddevice_stub()
    _install_heavy_import_stubs()
    real_vendor = _load_real_vendored_module()
    _install_vendor_stub()

    sys.path.insert(0, SRC_DIR)
    from utils import ConfigManager
    ConfigManager.initialize(schema_path=os.path.join(SRC_DIR, 'config_schema.yaml'))

    # Capture console output so the backlog warning can be asserted on.
    def _recording_console_print(cls, message):
        CONSOLE.append(str(message))

    ConfigManager.console_print = classmethod(_recording_console_print)

    import streaming_asr
    import transcription
    return ConfigManager, streaming_asr, transcription, real_vendor


def configure(config_manager, overrides=None):
    """Set the recording/model options this harness depends on.

    :param overrides: {(section, key, ...): value} applied over the defaults.
    """
    defaults = {
        ('recording_options', 'sample_rate'): 16000,
        ('recording_options', 'silence_duration'): 300,
        ('recording_options', 'min_chunk_seconds'): 0.5,
        ('recording_options', 'buffer_trimming_seconds'): 12,
        ('recording_options', 'backlog_warning_seconds'): 15,
        ('recording_options', 'tail_flush_seconds'): 4,
        ('recording_options', 'sound_device'): None,
        ('recording_options', 'save_dictations_dir'): None,
        ('model_options', 'common', 'language'): 'fr',
        ('model_options', 'common', 'temperature'): 0.0,
        ('model_options', 'common', 'initial_prompt'): 'Hermes, Anthropic, Solidity.',
        ('model_options', 'local', 'beam_size'): 1,
        ('model_options', 'local', 'condition_on_previous_text'): False,
        ('post_processing', 'remove_trailing_period'): False,
        ('post_processing', 'add_trailing_space'): True,
        ('post_processing', 'remove_capitalization'): False,
    }
    defaults.update(overrides or {})
    for keys, value in defaults.items():
        config_manager.set_config_value(value, *keys)


def reset_state():
    LOG.clear()
    CONSOLE.clear()
    _MockFasterWhisperASR.instances.clear()
    _MockOnlineASRProcessor.instances.clear()
    _MockOnlineASRProcessor.HOLD_TAIL = False
    _MockOnlineASRProcessor.TRIM_AT_UTTERANCE = None
    DECODE_DELAY[0] = 0.0


def make_thread(streaming_asr, model):
    """A StreamingASRThread that records what its producer queued."""

    class _CountingThread(streaming_asr.StreamingASRThread):
        pushed_samples = 0

        def _push(self, frame):
            self.pushed_samples += len(frame)
            super()._push(frame)

    thread = _CountingThread(model)
    thread.resultSignal.connect(LOG.append)
    return thread


def assert_contiguous_texts(emitted, tail_text):
    """The emitted list must be text-1, text-2, ... with no gap and no repeat."""
    assert emitted, 'nothing was emitted at all'
    assert emitted[-1].strip() == tail_text, (
        f'the finish() tail must come last, got {emitted[-1]!r}')

    body = [text.strip() for text in emitted[:-1]]
    assert len(set(body)) == len(body), f'a confirmed block was emitted twice: {body}'

    numbers = []
    for text in body:
        assert text.startswith('text-'), f'unexpected emitted text {text!r}'
        numbers.append(int(text.split('-')[1]))
    assert numbers == sorted(numbers), f'confirmed text came out of order: {numbers}'

    # process_iter returns the empty tuple every third call; those must not be
    # emitted, and every other call must be.
    expected = [n for n in range(1, max(numbers) + 1) if n % 3 != 0]
    assert numbers == expected, (
        f'confirmed blocks were dropped or duplicated: got {numbers}, want {expected}')


# ----------------------------------------------------------------------
# Tests
# ----------------------------------------------------------------------

def test_slow_decode_emits_every_confirmation_in_order(config_manager, streaming_asr):
    """Audio keeps arriving while decoding lags. Nothing is lost or reordered."""
    reset_state()
    configure(config_manager)

    model = _StubWhisperModel()
    # ~12 s of speech played at 8x, decoded at 0.3 s a pass: the decoder lags
    # behind the microphone for the whole session, not only at the drain.
    _Mic.load(build_signal([1000] * 10, 16000, silence_ms=500), speed=8.0)
    DECODE_DELAY[0] = 0.3

    thread = make_thread(streaming_asr, model)
    thread.start()
    assert _Mic.exhausted.wait(timeout=30), 'the stub microphone never drained'

    started = time.time()
    thread.stop()
    stop_elapsed = time.time() - started
    assert stop_elapsed < 0.1, f'stop() blocked for {stop_elapsed:.2f}s'

    assert thread.wait(30000), 'the consumer never finished draining'

    processor = _MockOnlineASRProcessor.instances[0]
    assert_contiguous_texts(LOG, _MockOnlineASRProcessor.TAIL_TEXT)
    assert processor.finish_calls == 1, (
        f'finish() must run exactly once, ran {processor.finish_calls}')
    assert processor.inserted_samples == thread.pushed_samples + len(streaming_asr.FINAL_SILENCE), (
        f'lost audio: producer queued {thread.pushed_samples} samples, '
        f'{processor.inserted_samples} reached the decoder')
    assert _Mic.opens == 1 and _Mic.closes == 1, (
        f'the microphone must open and close once, got {_Mic.opens}/{_Mic.closes}')
    print(f'  ok  in-order, exactly-once: {len(LOG) - 1} confirmed blocks + tail; '
          f'{processor.inserted_samples} samples fed, none lost')


def test_asr_built_once_with_the_injected_model(config_manager, streaming_asr):
    """One ASR, one processor, and the model is the instance we passed in."""
    reset_state()
    configure(config_manager)

    model = _StubWhisperModel()
    _Mic.load(build_signal([400] * 3, 16000, silence_ms=500), speed=40.0)

    thread = make_thread(streaming_asr, model)
    thread.start()
    assert _Mic.exhausted.wait(timeout=30)
    thread.stop()
    assert thread.wait(30000)

    assert len(_MockFasterWhisperASR.instances) == 1, (
        f'the ASR was built {len(_MockFasterWhisperASR.instances)} times, want 1')
    assert len(_MockOnlineASRProcessor.instances) == 1, (
        f'the processor was built {len(_MockOnlineASRProcessor.instances)} times, want 1')

    asr = _MockFasterWhisperASR.instances[0]
    assert asr.model is model, 'the injected model was not the one used'
    assert asr.original_language == 'fr', f'language not wired: {asr.original_language}'
    assert 'Hermes' in asr._user_prompt, 'the vocabulary prompt was not wired'

    processor = _MockOnlineASRProcessor.instances[0]
    assert processor.buffer_trimming == ('segment', 12), (
        f'buffer trimming not wired: {processor.buffer_trimming}')
    assert processor.tokenizer is None, 'segment trimming must not need a tokenizer'
    print('  ok  one ASR, one processor, injected model, prompt and language wired')


def test_streaming_decode_options_use_the_temperature_ladder(config_manager,
                                                             streaming_asr):
    """The repetition-loop guard: a fallback ladder, never a bare scalar."""
    reset_state()
    configure(config_manager)

    options = streaming_asr.InjectedFasterWhisperASR._build_decode_options()
    temperature = options['temperature']
    assert isinstance(temperature, list) and len(temperature) > 1, (
        f'temperature must be a fallback ladder, got {temperature!r}')
    assert temperature == [0.0, 0.4, 0.8], f'unexpected ladder {temperature!r}'
    assert options['best_of'] == 1, (
        f"best_of must default to 1, got {options['best_of']!r}")
    assert options['compression_ratio_threshold'] == 2.4
    assert options['log_prob_threshold'] == -1.0
    print(f'  ok  streaming decode ladder {temperature}, best_of=1')


def test_legacy_path_temperature_ladder(transcription):
    """The same guard on the legacy ResultThread path."""
    assert transcription.decode_temperatures(0.0) == [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    assert transcription.decode_temperatures(None) == [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    ladder = transcription.decode_temperatures(0.2)
    assert ladder[0] == 0.2 and ladder[-1] <= 1.0 and len(ladder) > 1, ladder
    assert transcription.decode_temperatures([0.0, 0.5]) == [0.0, 0.5]
    print('  ok  legacy path widens a scalar temperature into a ladder')


def test_backlog_warning_fires(config_manager, streaming_asr):
    """Pending audio past the threshold warns, and the status says so."""
    reset_state()
    configure(config_manager, {('recording_options', 'backlog_warning_seconds'): 2})

    statuses = []
    model = _StubWhisperModel()
    _Mic.load(build_signal([2000] * 4, 16000, silence_ms=500), speed=40.0)
    DECODE_DELAY[0] = 1.0  # a decoder far slower than the microphone

    thread = make_thread(streaming_asr, model)
    thread.statusSignal.connect(statuses.append)
    thread.start()
    assert _Mic.exhausted.wait(timeout=30)
    # Keep the microphone nominally open while the decoder works through the
    # pile, so the lag is reported as a 'listening' state and not only as a
    # drain after the stop.
    deadline = time.time() + 15
    while time.time() < deadline and not any(s.startswith('listening:') for s in statuses):
        time.sleep(0.05)
    thread.stop()
    assert thread.wait(60000)

    warnings = [line for line in CONSOLE if line.startswith('WARNING:')]
    assert warnings, f'no backlog warning was printed; console was {CONSOLE[-5:]}'
    behind = [s for s in statuses if s.startswith('listening:')]
    assert behind, f'the status never reported a lag; statuses were {statuses}'
    assert 'listening' in statuses, 'the session never reported plain listening'
    assert any(s.split(':')[0] == 'draining' for s in statuses), (
        f'the stop phase never reported draining; statuses were {statuses}')
    assert statuses[-1] == 'idle', f'the session must end idle, got {statuses[-1]}'
    print(f'  ok  backlog warning fired; status reached {sorted(set(behind))[-1]!r}')


def test_finish_tail_emitted_even_with_a_backlog(config_manager, streaming_asr):
    """Stop with work still queued: the tail must still be typed."""
    reset_state()
    configure(config_manager)

    model = _StubWhisperModel()
    _Mic.load(build_signal([1500] * 3, 16000, silence_ms=400), speed=50.0)
    DECODE_DELAY[0] = 0.4

    thread = make_thread(streaming_asr, model)
    thread.start()
    # Stop while the mic is still feeding, so a real backlog exists.
    time.sleep(0.6)
    thread.stop()
    assert thread.wait(60000), 'the drain never completed'

    processor = _MockOnlineASRProcessor.instances[0]
    assert LOG, 'nothing was emitted'
    assert LOG[-1].strip() == _MockOnlineASRProcessor.TAIL_TEXT, (
        f'the tail was not emitted last: {LOG[-3:]}')
    assert processor.finish_calls == 1
    assert processor.inserted_samples == thread.pushed_samples + len(streaming_asr.FINAL_SILENCE), (
        'audio captured before the stop was dropped instead of decoded')
    assert thread.pending_seconds() == 0.0, (
        f'{thread.pending_seconds():.2f}s still counted as pending after the drain')
    print('  ok  stop() drains the backlog and emits the finish() tail')


def test_abort_returns_promptly_and_drops_the_backlog(config_manager, streaming_asr):
    """App exit must not wait for a slow decoder to work through the queue."""
    reset_state()
    configure(config_manager)

    model = _StubWhisperModel()
    _Mic.load(build_signal([3000] * 3, 16000, silence_ms=400), speed=60.0)
    DECODE_DELAY[0] = 0.5

    thread = make_thread(streaming_asr, model)
    thread.start()
    time.sleep(1.0)
    emitted_before = len(LOG)

    started = time.time()
    thread.abort(wait_ms=5000)
    elapsed = time.time() - started
    assert elapsed < 4.0, f'abort() took {elapsed:.2f}s'
    assert not thread.isRunning(), 'the thread was still running after abort()'

    processor = _MockOnlineASRProcessor.instances[0]
    assert processor.finish_calls == 0, 'abort() must not flush the tail'
    assert len(LOG) - emitted_before <= 1, 'abort() kept draining the backlog'
    assert _Mic.closes == 1, 'the microphone was left open after abort()'
    print(f'  ok  abort() returned in {elapsed:.2f}s, backlog dropped, mic closed')


def _load_streaming_asr_against_real_vendor(real_vendor):
    """Load a second copy of streaming_asr bound to the genuine vendored module.

    The copy the other tests use was imported while `vendor.whisper_online` was
    stubbed, so its base class is the mock. Rather than mutate that module, this
    swaps the real module into sys.modules just long enough to execute a fresh
    copy, then puts the stub back.
    """
    import importlib.util

    stub = sys.modules['vendor.whisper_online']
    sys.modules['vendor.whisper_online'] = real_vendor
    sys.modules['vendor'].whisper_online = real_vendor
    try:
        path = os.path.join(SRC_DIR, 'streaming_asr.py')
        spec = importlib.util.spec_from_file_location('streaming_asr_real', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.modules['vendor.whisper_online'] = stub
        sys.modules['vendor'].whisper_online = stub


def test_subclass_fits_the_real_vendored_api(config_manager, _stubbed_streaming_asr,
                                             real_vendor):
    """Drive the genuine upstream OnlineASRProcessor with our injected backend.

    Everything else here runs against a mock of whisper_streaming. This check is
    what proves the mock is not lying: if a future re-vendor changes the
    constructor, the load_model signature or the transcribe contract, this fails
    rather than the application failing on the user's machine.
    """
    reset_state()
    configure(config_manager)

    class _RecordingModel:
        def __init__(self):
            self.calls = []

        def transcribe(self, audio, **kwargs):
            self.calls.append(kwargs)
            return iter([]), None

    injected = _load_streaming_asr_against_real_vendor(
        real_vendor).InjectedFasterWhisperASR
    assert injected.__mro__[1] is real_vendor.FasterWhisperASR, (
        'InjectedFasterWhisperASR no longer subclasses the vendored backend')

    model = _RecordingModel()
    asr = injected(model=model, lan='fr', initial_prompt='Hermes, Anthropic, Solidity.')
    assert asr.model is model, 'the vendored ASRBase loaded a model of its own'
    assert asr.original_language == 'fr'

    online = real_vendor.OnlineASRProcessor(asr, tokenizer=None,
                                            buffer_trimming=('segment', 12))
    online.init()
    for _ in range(2):
        online.insert_audio_chunk(np.zeros(16000, dtype=np.float32))
        confirmed = online.process_iter()
        assert isinstance(confirmed, tuple) and len(confirmed) == 3, confirmed
    tail = online.finish()
    assert isinstance(tail, tuple) and len(tail) == 3, tail

    assert model.calls, 'the processor never reached the backend'
    kwargs = model.calls[0]
    assert kwargs['word_timestamps'] is True, 'ts_words() needs word timestamps'
    assert isinstance(kwargs['temperature'], list) and len(kwargs['temperature']) > 1
    assert kwargs['language'] == 'fr'
    assert 'Hermes' in kwargs['initial_prompt']
    print('  ok  real upstream processor drives the injected backend end to end')


def test_buffer_cap_on_the_real_processor(config_manager, _stubbed_streaming_asr,
                                          real_vendor):
    """The rolling buffer never stays above max_buffer_seconds.

    Driven against the genuine upstream OnlineASRProcessor, since the cap
    reaches into its commited / transcript_buffer / chunk_at internals. Three
    cases: a confirmed word to cut at; only pending words (forced out first);
    nothing recognised at all (oldest audio dropped).
    """
    reset_state()
    configure(config_manager)
    module = _load_streaming_asr_against_real_vendor(real_vendor)
    cap = module.StreamingASRThread._enforce_buffer_cap
    sr = 16000
    max_samples = 12 * sr

    class _Asr:
        sep = ''

    def fresh(buffer_seconds):
        online = module.NormalizedOnlineASRProcessor(_Asr(), tokenizer=None,
                                                     buffer_trimming=('segment', 5))
        online.init()
        online.insert_audio_chunk(np.zeros(int(buffer_seconds * sr), dtype=np.float32))
        return online

    # Under the ceiling: untouched.
    online = fresh(10)
    assert cap(online, max_samples) is None
    assert len(online.audio_buffer) == 10 * sr

    # 1. A confirmed word near the end: cut right after it, nothing forced.
    online = fresh(20)
    online.commited = [(0.0, 0.5, ' un'), (9.5, 10.0, ' mot')]
    online.transcript_buffer.commited_in_buffer = list(online.commited)
    forced = cap(online, max_samples)
    assert forced is None, f'nothing should be forced, got {forced!r}'
    assert online.buffer_time_offset == 10.0
    assert len(online.audio_buffer) == 10 * sr

    # 2. Only pending words: they are forced out, then the cut lands on one of
    # them, keeping up to half the ceiling (6 s) as context.
    online = fresh(20)
    online.transcript_buffer.buffer = [(14.0, 14.5, ' en'), (15.0, 16.0, ' attente')]
    forced = cap(online, max_samples)
    assert forced and forced[2] == ' en attente', f'unexpected forced {forced!r}'
    assert online.transcript_buffer.buffer == []
    assert online.buffer_time_offset == 14.5
    assert len(online.audio_buffer) == 5.5 * sr

    # 3. Nothing recognised at all: keep the newest half of the ceiling.
    online = fresh(20)
    forced = cap(online, max_samples)
    assert not (forced and forced[2]), f'nothing to force, got {forced!r}'
    assert len(online.audio_buffer) == 6 * sr, len(online.audio_buffer) / sr

    # 4. The regression seen live: the pending hypothesis re-starts on the last
    # typed word after a trim. It must not be typed twice.
    online = fresh(20)
    online.buffer_time_offset = 5.0
    online.commited = [(3.0, 3.6, ' quelque'), (3.6, 4.2, ' chose.')]
    online.transcript_buffer.buffer = [(5.0, 5.4, ' chose.'), (6.0, 6.5, ' Je'),
                                       (6.5, 7.0, ' veux')]
    forced = cap(online, max_samples)
    assert forced and forced[2] == ' Je veux', f'overlap not dropped: {forced!r}'
    print('  ok  buffer cap: cut at confirmed word, force pending, drop silence, '
          'no re-typed overlap')


def test_agreement_ignores_case_and_punctuation(config_manager, _stubbed_streaming_asr,
                                                real_vendor):
    """Two decodes that differ only by punctuation or case must agree, once.

    Upstream compares words exactly, so "une." (window edge) never agreed with
    "une", and "le" / "Le" slipped past the re-decode check: both were typed
    twice in the Parakeet benchmark ("une. une tokenomique", "le Le Wagon").
    """
    reset_state()
    configure(config_manager)
    module = _load_streaming_asr_against_real_vendor(real_vendor)

    buf = module.NormalizedHypothesisBuffer()
    buf.insert([(0.0, 0.4, ' inventer'), (0.5, 0.8, ' une.')], 0)
    assert buf.flush() == [], 'the first decode alone must not commit'
    buf.insert([(0.0, 0.4, ' inventer'), (0.5, 0.8, ' une'), (0.9, 1.5, ' tokenomique')], 0)
    committed = [w[2] for w in buf.flush()]
    assert committed == [' inventer', ' une'], f'punctuation blocked agreement: {committed!r}'

    # A later decode re-hears the committed tail with different case: dropped.
    buf.insert([(0.5, 0.8, ' Une'), (0.9, 1.5, ' tokenomique')], 0)
    assert [w[2] for w in buf.new] == [' tokenomique'], (
        f're-decoded word not dropped: {buf.new!r}')

    online = module.NormalizedOnlineASRProcessor(
        type('A', (), {'sep': ''})(), tokenizer=None, buffer_trimming=('segment', 5))
    assert isinstance(online.transcript_buffer, module.NormalizedHypothesisBuffer), (
        'init() must install the normalised buffer')
    print('  ok  LocalAgreement ignores case/punctuation; no re-typed "une. une"')


def test_redecoding_neither_doubles_words_nor_loses_marks(real_vendor):
    """The three seams seen while replaying real dictation."""
    module = _load_streaming_asr_against_real_vendor(real_vendor)

    def typed(*passes):
        buffer, out = module.NormalizedHypothesisBuffer(), []
        for words in passes:
            buffer.insert(words, 0)
            out += buffer.flush()
        return ''.join(t for *_, t in out), ''.join(t for *_, t in buffer.complete())

    # A decode moves "pendant" across a pause, 2 s later than first dated.
    early, late = (2.3, 2.7, ' pendant'), (4.3, 4.7, ' pendant')
    une = (5.0, 5.1, ' une')
    assert typed([early], [early], [late, une], [late, une]) == (' pendant une', '')

    # The full stop is typed with the word that follows it, or at the end.
    end, dot, more = (1.0, 1.4, ' fin'), (1.0, 1.4, ' fin.'), (2.0, 2.2, ' Et')
    assert typed([dot], [dot]) == (' fin', '.')
    assert typed([end], [end], [dot, more], [dot, more]) == (' fin. Et', '')
    # Heard further, the sentence was going on after all: no stop.
    assert typed([dot], [dot], [end, (2.0, 2.2, ' et')], [end, (2.0, 2.2, ' et')]) == (' fin et', '')
    # The model closed the sentence, then heard it go on in lower case: no stop.
    assert typed([dot], [dot], [dot, (2.0, 2.2, ' et')], [dot, (2.0, 2.2, ' et')]) == (' fin et', '')
    # A stop proposed once every word is typed still counts.
    assert typed([end], [end], [dot]) == (' fin', '.')
    # A word really said twice is typed twice.
    tres = [(1.0, 1.2, ' très'), (1.3, 1.5, ' très')]
    assert typed(tres[:1], tres[:1], tres, tres) == (' très très', '')

    print('  ok  no doubled word across a pause, marks typed with the next word')


def test_vocabulary():
    """Terms, corrections, and adding one from the tray."""
    import tempfile
    from vocabulary import Vocabulary, add_correction, add_term
    vocabulary = Vocabulary(['Le Wagon', 'MRN :1.0', 'été'],
                            ['readmi = readme', 'claude co = Claude Code', 'whisper writer = WhisperWriter', 'bad line'])
    assert vocabulary.terms == ['Le Wagon', 'MRN', 'été']

    def spell(*texts):
        return ''.join(t for *_, t in vocabulary.respell([(i, i + 1, t) for i, t in enumerate(texts)]))

    assert spell(' le', ' wagon,', ' mrn', ' «Readmi».', ' le') == ' Le Wagon, MRN «readme». le'
    assert spell(' Whisper', ' writer.', ' claude', ' co') == ' WhisperWriter. Claude Code'
    words = [(0, 1, ' le')]
    assert Vocabulary().respell(words) == words

    with tempfile.TemporaryDirectory() as folder:
        terms, corrections = os.path.join(folder, 't.txt'), os.path.join(folder, 'c.txt')
        with open(terms, 'w', encoding='utf-8') as f:
            f.write('Alyra')  # no newline at the end
        add_term(terms, ' Merion ')
        add_term(terms, 'Merion')
        add_correction(corrections, 'mérion', 'Merion')
        with open(terms, encoding='utf-8') as f:
            assert f.read() == 'Alyra\nMerion\n'
        added = Vocabulary.from_files(terms, corrections)
        assert added.respell([(0, 1, ' Mérion')]) == [(0, 1, ' Merion')]
    print('  ok  vocabulary: terms, corrections, additions')


def _timed(text, start=0.0, step=0.3):
    """Words of ``text`` one after the other, as TinyASR returns them; "_" is a silence."""
    return [{'text': word, 'start': start + i * step, 'end': start + (i + 0.9) * step}
            for i, word in enumerate(text.split()) if word != '_']


def test_two_languages_are_fused():
    """The second model's words are kept in holes, or where the detector agrees."""
    from language_fusion import fuse

    def fused(first, second, score=lambda seconds: 0.9):
        return ' '.join(w['text'] for w in fuse(_timed(first), _timed(second), score))

    # A hole in the French; the capital and the full stop follow the place.
    assert fused('il a dit _ _ _ _ et voilà', '_ _ _ That sounds good.') \
        == 'il a dit that sounds good et voilà'
    assert fused('Il part. _ _ _ _ Oui.', '_ _ We will see.') == 'Il part. We will see. Oui.'
    assert fused('il dit _ _ _ _ puis', "_ _ I'm not sure") == "il dit I'm not sure puis"
    assert fused('Bon _ _ _ Et après', '_ see you tomorrow...') == 'Bon see you tomorrow. Et après'

    # Nothing in French: a doubtful detector is enough, or the words would be lost.
    assert fused('', "this didn't, this did", lambda s: 0.3) == "this didn't, this did"

    # Both wrote: nearly the same words, and a detector that hears some English.
    doubtful = '_ _ «That sowns good to me » et'
    assert fused('il dit ' + doubtful[4:], '_ _ That sounds good to me.',
                 lambda s: 0.6 if s < 1 else 0.2) \
        == 'il dit that sounds good to me et', 'a quote is left alone, or words are lost'

    # French stays: no English heard for sure, words unlike, or too few of them.
    assert fused('Claude Code Codex et Hermes', 'Clude code codex _ eermes', lambda s: 0.2) \
        == 'Claude Code Codex et Hermes'
    assert fused('tout est extérieur au plan', '_ _ exterior or plan', lambda s: 0) \
        == 'tout est extérieur au plan'
    assert fused('je vais au marché demain', 'The moment towns with is', lambda s: 0.2) \
        == 'je vais au marché demain'
    assert fused('il a _ _ _ dit', '_ _ _ okay') == 'il a dit'
    assert fused('il a _ _ _ _ dit', '_ _ thank you very', lambda s: 0.01) == 'il a dit'

    # The detector is not sure yet of the first words, which the French model skipped.
    assert fused('et _ _ je suis over', '_ I think we should over',
                 lambda s: 0.3 if s < 0.9 else 0.8) == 'et I think we should over'

    # A word that both models time apart is written once.
    first = _timed('doesn\'t matter ici')
    second = [dict(w, start=w['start'] + 0.2, end=w['end'] + 0.2) for w in _timed("it doesn't matter")]
    assert [w['text'] for w in fuse(first, second, lambda s: 0.9)].count("doesn't") == 1
    print('  ok  two languages: holes, doubtful words, French left alone')


def test_second_model_runs_only_when_called_for():
    """Each stretch of sound is judged once; plain French never wakes the second model."""
    from second_language import SAMPLE_RATE, SecondLanguage
    judged, decoded = [], []

    class Detector:
        def score(self, audio, _language):
            judged.append(len(audio))
            return float(audio.max())

    class Model:
        def decode(self, audio, *_):
            decoded.append(len(audio))
            return _timed('we will see', start=2.0)

    second = SecondLanguage(Model(), Detector(), 'en')
    listener, french = second.listener(), _timed('On verra.')
    sound = np.zeros(4 * SAMPLE_RATE, dtype=np.float32)
    assert listener.complete(french, sound) is french
    assert judged == [24000] * 6 and not decoded, (judged, decoded)
    listener.complete(french, sound[SAMPLE_RATE // 4:], starts_at=0.25)  # the window slid
    assert len(judged) == 6, 'a stretch already heard was judged again'

    sound[2 * SAMPLE_RATE:] = 0.9
    silent = SecondLanguage(types.SimpleNamespace(decode=lambda *_: decoded.append(0) or []),
                            Detector(), 'en').listener()
    assert silent.complete(french, sound) is silent.complete(french, sound) is french
    assert decoded == [0], 'a passage without words was decoded again'
    decoded.clear()
    words = second.listener().complete(french, sound)
    assert ' '.join(w['text'] for w in words) == 'On verra. we will see' and len(decoded) == 1
    assert second.listener().complete(french, sound[:SAMPLE_RATE]) is french, 'too short to judge'
    print('  ok  second model: called by the detector only, each sound judged once')


def test_parakeet_word_timing_rules(config_manager, streaming_asr):
    """ts_words: pad offset, TDT durations, late punctuation, window-edge stop."""
    reset_state()
    configure(config_manager)
    import parakeet_asr

    pad = parakeet_asr.PAD_SECONDS

    class _Result:
        def __init__(self, toks):
            self.tokens = [t for t, _, _ in toks]
            self.timestamps = [s + pad for _, s, _ in toks]
            self.durations = [d for _, _, d in toks]

    asr = parakeet_asr.ParakeetASR(recognizer=None)
    asr._window_seconds = 10.0
    words = asr.ts_words(_Result([
        ('\u2581Vo', 1.00, 0.30), ('il', 1.30, 0.20), ('à', 1.50, 0.20),
        ('.', 6.00, 0.00),                         # "." emitted seconds later
        ('\u2581Qu', 7.00, 0.10), ("'est", 7.10, 0.20),
        ('\u2581fin', 9.60, 0.30), ('.', 9.95, 0.00),   # cut by the window edge
    ]))
    assert words[0] == (1.0, 1.7, ' Voilà.'), f'pad, duration or late "." wrong: {words[0]!r}'
    assert words[1][2] == " Qu'est"
    assert words[-1][2] == ' fin', f'window-edge punctuation kept: {words[-1]!r}'
    # French "?" arrives as its own word-start token: it must stick to the word.
    words = asr.ts_words(_Result([('\u2581peut', 2.0, 0.3), ('\u2581?', 4.0, 0.0),
                                  ('\u2581Diff', 5.0, 0.3), ('icile', 5.3, 0.3),
                                  ('\u2581?', 9.9, 0.0)]))
    assert [w[2] for w in words] == [' peut ?', ' Difficile'], f'"?" handling: {words!r}'
    assert words[0][1] == 2.3, 'a "?" must not move the word end'
    assert not parakeet_asr.is_parakeet(_StubWhisperModel())
    print('  ok  Parakeet words: pad offset, TDT end, late "." ignored, edge "." dropped')


def test_fragment_spacing_is_left_to_the_model(config_manager, streaming_asr):
    """Fragments are typed verbatim; only the session's edges are adjusted.

    faster-whisper attaches a leading space to each word and whisper_streaming
    joins words with "", so consecutive fragments already concatenate correctly,
    including across a split inside a word. Stripping each fragment and adding a
    trailing space, as the legacy whole-utterance post-processing does, would
    insert a space in the middle of "l'agent".
    """
    reset_state()
    configure(config_manager)

    thread = make_thread(streaming_asr, _StubWhisperModel())
    thread._emit_confirmed((0.0, 1.0, " l'"))
    thread._emit_confirmed((1.0, 2.0, 'agent'))
    thread._emit_confirmed((2.0, 3.0, ' Hermes'))
    thread._emit_confirmed((3.0, 4.0, ''))          # nothing confirmed: no emit
    thread._emit_confirmed((4.0, 5.0, ' arrive'), final=True)

    typed = ''.join(LOG)
    assert typed == "l'agent Hermes arrive ", f'bad spacing: {typed!r}'
    assert LOG[0] == "l'", f'the first fragment must be left-trimmed: {LOG[0]!r}'
    assert LOG[1] == 'agent', f'a mid-word split must not gain a space: {LOG[1]!r}'
    assert LOG[-1].endswith(' '), 'the session must end with the configured space'
    print(f'  ok  fragments concatenate verbatim: {typed!r}')


def test_spoken_commands():
    """Commands and snippets survive any cut between fragments."""
    from spoken_text import LINES, MARKS, SpokenText
    phrases = {**MARKS, **LINES, 'ma signature': ' W. B.'}
    cases = [
        ("J'avais dit. Ouvre les guillemets je fais et rien. Ferme les guillemets. Pour",
         "J'avais dit « je fais et rien ». Pour"),
        ("C'est vrai. Point d'interrogation, oui", "C'est vrai ? Oui"),
        ('Bonjour. À la ligne. je continue à la maison',
         'Bonjour.\nJe continue à la maison'),
        ('le retour à la ligne, puis aller à la ligne. À la ligne. Fin',
         'le retour à la ligne, puis aller à la ligne.\nFin'),
        ('une nouvelle ligne et une phrase nouvelle ligne fin',
         'une nouvelle ligne et une phrase\nFin'),
        ('dis ouvre les guillemets à la ligne ferme les guillemets à la ligne fin',
         'dis « à la ligne »\nFin'),
        ('un mot ouvre la parenthèse entre nous ferme la parenthèse. Fin',
         'un mot (entre nous). Fin'),
        ('un mot. Ouvre une parenthèse, entre nous. Ferme parenthèse. Fin',
         'un mot (entre nous). Fin'),
        ('Est-ce que tu peux ouvrir une parenthèse et la fermer ?',
         'Est-ce que tu peux ouvrir une parenthèse et la fermer ?'),
        ('Cordialement, ma signature.', 'Cordialement, W. B.'),
        ('dans une Une page, et nous nous voyons avec. Avec toi',
         'dans une page, et nous nous voyons avec. Avec toi'),
        ('le truc, point virgule. Ah, ça marche', 'le truc ; ah, ça marche'),
        ('la phrase. Virgule, Je veux la continuer', 'la phrase, je veux la continuer'),
        ('aux produits virgule Alyra et le reste', 'aux produits, Alyra et le reste'),
        ("tu m'as envoyé. Point. Ensuite, tu peux", "tu m'as envoyé. Ensuite, tu peux"),
        ('je viens point ensuite je pars', 'je viens. Ensuite je pars'),
        ('deux compétences deux points. Est-ce bien', 'deux compétences : est-ce bien'),
        ("à voir deux points et j'ai deux points. Fin", "à voir deux points et j'ai deux points. Fin"),
        ('un point avec toi, à quel point, un petit point de tout, point par point',
         'un point avec toi, à quel point, un petit point de tout, point par point'),
        ("la virgule, au lieu d'une virgule, l'autre virgule et pas de virgule ici",
         "la virgule, au lieu d'une virgule, l'autre virgule et pas de virgule ici"),
        ("mettre un point d'interrogation", "mettre un point d'interrogation"),
        ('Point important, il le dit', 'Point important, il le dit'),
        ('I like it comma but you know. Question mark. Yes', 'I like it, but you know? Yes'),
        ('it works period. The end', 'it works. The end'),
        ('remove the comma and a question mark, the trial period. Good point',
         'remove the comma and a question mark, the trial period. Good point'),
        ('du pain-vergule du lait-virgule et un point-virgule', 'du pain, du lait, et un point-virgule'),
        ('une chose deux points: la confiance', 'une chose : la confiance'),
        ("tu viens demain? Point d'interrogation? Je dois", 'tu viens demain ? Je dois'),
        ('est-ce vrai? Il a dit: oui! Voilà', 'est-ce vrai? Il a dit: oui! Voilà'),
        ('version 3.5, puis index.md. Il ferme la porte',
         'version 3.5, puis index.md. Il ferme la porte'),
    ]
    for spoken, typed in cases:
        for cut in range(len(spoken)):
            if cut and spoken[cut] not in ' .:?':
                continue
            if spoken[cut] == '.' and spoken[cut + 1:cut + 2].strip():
                continue  # inside "3.5", never a word boundary
            if cut and spoken[cut - 1] in ' .,:?!':
                continue  # the loop types a mark along with the next word
            text = SpokenText(phrases)
            got = text.feed(spoken[:cut]) + text.feed(spoken[cut:]) + text.release()
            assert got == typed, f'cut at {cut}: {got!r}, want {typed!r}'

    # A pause settles what the next word would have.
    for spoken, typed in (('il manque un détail deux points', 'il manque un détail :'),
                          ("j'ai deux points", "j'ai deux points"), ('la fin point', 'la fin.')):
        text = SpokenText(phrases)
        assert text.feed(spoken) != typed or typed == spoken
        text = SpokenText(phrases)
        assert text.feed(spoken) + text.release() == typed, spoken
    # Quotes the model wrote: one that closes nothing goes, the others stay.
    for heard, typed in ((' en compte.» Donc', ' en compte. Donc'), (' compte.», pas', ' compte, pas'),
                         (' «mais», bon.»', ' «mais», bon.'), (' «virgule» ici', ' «virgule» ici')):
        assert SpokenText(phrases).feed(heard) == typed, heard

    text = SpokenText(phrases)
    assert text.feed(' me conviens virgule.»') + text.feed(', pas') == ' me conviens, pas'

    text = SpokenText(phrases)
    assert text.feed(' il ferme') == ' il' and text.holding
    assert text.release() == ' ferme' and not text.holding
    print('  ok  spoken commands, snippets and doubled words, however cut')


def test_dictation_history():
    from dictation_history import DictationHistory
    history = DictationHistory(limit=2)
    assert not history.end() and history.entries == []
    for fragments in (['un ', 'deux '], ['trois '], ['quatre ']):
        for fragment in fragments:
            history.add(fragment)
        assert history.end()
    assert history.entries == ['quatre', 'trois']
    print('  ok  the last dictations are kept, newest first')


def test_a_pause_closes_the_sentence(config_manager, streaming_asr):
    """Closed on screen during a pause, reopened only where it was typed."""
    from spoken_text import LINES, SpokenText
    from typed_text import CursorGuard, join_typed

    def dictate(mark, following, click=False, watching=True, final=False, period=True,
                begins=' La fin'):
        configure(config_manager, {
            ('post_processing', 'remove_trailing_period'): not period})
        cursor, typed = CursorGuard(watching), []
        thread = streaming_asr.StreamingASRThread(None, cursor)
        thread.resultSignal.connect(lambda text: (typed.append(text), cursor.text_typed()))
        thread._spoken = SpokenText(LINES)
        thread._emit_confirmed((0, 1, begins))
        thread._close_sentence(types.SimpleNamespace(
            transcript_buffer=types.SimpleNamespace(closing_mark=mark)))
        paused = join_typed(typed)
        if click:
            cursor.user_acted()
            typed.clear()
        thread._emit_confirmed((1, 2, following), final=final)
        return paused, join_typed(typed)

    assert dictate('.', '. Quand') == ('La fin. ', 'La fin. Quand')
    assert dictate('.', ' et') == ('La fin. ', 'La fin et')
    assert dictate('.', ', puis') == ('La fin. ', 'La fin, puis')
    assert dictate('', ' de') == ('La fin ', 'La fin de')
    assert dictate(None, ' de') == ('La fin', 'La fin de')
    # The model ended the sentence without a mark; a name or a hesitation did not.
    assert dictate('', ' Là, on') == ('La fin ', 'La fin. Là, on')
    assert dictate('', ' Hermes') == ('La fin ', 'La fin Hermes')
    assert dictate('', ' Je', begins=' Je pense que') == ('Je pense que ', 'Je pense que Je')
    assert dictate('', ' Là', watching=False) == ('La fin', 'La fin. Là')
    # The user went elsewhere: nothing erased, a sentence of its own.
    assert dictate('.', '. quand', click=True) == ('La fin. ', 'Quand')
    assert dictate('', ' de', click=True) == ('La fin ', 'De')
    # The dictation ends during the pause.
    assert dictate('.', '.', final=True) == ('La fin. ', 'La fin. ')
    assert dictate('.', '.', final=True, click=True) == ('La fin. ', '')
    assert dictate('.', '. Et', final=True) == ('La fin. ', 'La fin. Et ')
    # Clicks cannot be told from typing: the mark waits for the next word.
    assert dictate('.', '. Quand', watching=False) == ('La fin', 'La fin. Quand')
    assert dictate('.', '', watching=False, final=True) == ('La fin', 'La fin ')
    assert dictate('.', '. Quand', period=False) == ('La fin ', 'La fin. Quand')
    # A line break needs neither a mark nor a space after it.
    line = ' La fin à la ligne'
    assert dictate('.', '. quand', begins=line) == ('La fin\n', 'La fin\nQuand')
    assert dictate('.', '.', final=True, begins=line) == ('La fin\n', 'La fin\n')
    assert dictate('', '', final=True, begins=line) == ('La fin\n', 'La fin\n')
    configure(config_manager)

    # Sound without a word counts as a pause, but not while one is held back.
    def wordless(mark, commited):
        return streaming_asr.StreamingASRThread._wordless_seconds(types.SimpleNamespace(
            transcript_buffer=types.SimpleNamespace(closing_mark=mark), commited=commited,
            buffer_time_offset=10.0, audio_buffer=[0.0] * (3 * streaming_asr.SAMPLE_RATE)))
    assert wordless('.', [(10.0, 10.5, ' fin')]) == 2.5
    assert wordless(None, [(10.0, 10.5, ' fin')]) == 0
    assert wordless('', []) == 0
    print('  ok  a pause types the mark, the next words may take it back')


def test_words_agree_with_the_speaker():
    from agreement import FEMININE, MASCULINE, Agreement
    path = os.path.join(REPO_ROOT, 'assets', 'agreements_fr.txt')
    man, woman = (Agreement.from_file(gender, path) for gender in (MASCULINE, FEMININE))
    for heard, for_a_man, for_a_woman in (
            ("Je suis un peu déçue, mais je suis content d'être allée au bout.",
             "Je suis un peu déçu, mais je suis content d'être allé au bout.",
             "Je suis un peu déçue, mais je suis contente d'être allée au bout."),
            ("Je m'en suis aperçu, fatiguée et perdu.",
             "Je m'en suis aperçu, fatigué et perdu.",
             "Je m'en suis aperçue, fatiguée et perdue."),
            ("Mon frère est parti et je suis resté seule.",
             "Mon frère est parti et je suis resté seul.",
             "Mon frère est parti et je suis restée seule."),
            ("Je voudrais être sûr.", "Je voudrais être sûr.", "Je voudrais être sûre.")):
        assert man.apply(heard) == for_a_man, man.apply(heard)
        assert woman.apply(heard) == for_a_woman, woman.apply(heard)
    for untouched in ("Elle est arrivée, il est content.", "Je me suis dit que c'est fini.",
                      "Je me suis lavé les mains.", "Je suis sur Paris.", "Je suis au bureau.",
                      "Je suis d'accord avec l'idée.", "Je suis triste.",
                      "Je suis un bébé.", "Je suis une fusée."):
        assert man.apply(untouched) == woman.apply(untouched) == untouched, untouched
    # While dictating, only what is not typed yet may change.
    assert woman.continue_text('Je suis', ' déçu.') == ' déçue.'
    assert woman.continue_text('Je suis déçu', ' de toi') == ' de toi'
    print('  ok  the words about the speaker agree, the others are left alone')


def test_only_the_user_moves_the_cursor():
    from key_listener import InputEvent, KeyChord, KeyCode, KeyListener
    acted = []
    listener = KeyListener.__new__(KeyListener)
    listener.active_backend = object()
    listener.callbacks = {'on_activate': [], 'on_deactivate': [],
                          'on_user_action': [lambda: acted.append(True)]}
    listener.key_chord = KeyChord({KeyCode.F9})
    for key, counts in ((KeyCode.F9, False), (KeyCode.F8, True), (KeyCode.CTRL_LEFT, False),
                        (KeyCode.VOLUME_UP, False), (KeyCode.A, True), (KeyCode.TAB, True),
                        (KeyCode.META_LEFT, True), (KeyCode.MOUSE_LEFT, True),
                        (KeyCode.TOUCHPAD_TAP, True)):
        acted.clear()
        listener.on_input_event((key, InputEvent.KEY_PRESS))
        listener.on_input_event((key, InputEvent.KEY_RELEASE))
        assert bool(acted) == counts, key


def test_a_tap_is_a_short_still_touch():
    from key_listener import TapDetector
    detector = TapDetector(span=1000)
    assert detector.touch(True, 0.0) is False
    assert detector.touch(False, 0.1) is True, 'a tap'
    detector.touch(True, 1.0)
    assert detector.touch(False, 2.0) is False, 'a finger resting'
    detector.touch(True, 3.0)
    detector.move('x', 100)
    detector.move('x', 400)
    assert detector.touch(False, 3.1) is False, 'a quick stroke moves the pointer'


def test_the_keyboard_is_listened_to_once():
    from key_listener import KeyListener
    calls = []
    listener = KeyListener.__new__(KeyListener)
    listener.listening = False
    listener.active_backend = types.SimpleNamespace(
        start=lambda: calls.append('start'), stop=lambda: calls.append('stop'))
    listener.start()
    listener.start()
    listener.stop()
    listener.start()
    assert calls == ['start', 'stop', 'start'], calls


def test_a_line_break_is_a_key(config_manager):
    """dotool reads one command per line: a raw break would be a command."""
    import io
    import focused_app
    import windows
    from input_simulation import InputSimulator
    for program, key in (('winword.exe', 'enter'), ('excel.exe', 'alt+enter'),
                         ('windowsterminal.exe', 'ctrl+j'), ('ms-teams.exe', 'shift+enter'),
                         ('', 'shift+enter')):
        assert windows.newline_key(program, 'ctrl+j', 'shift+enter') == key, program
    windows.WINDOWS = False  # what follows is Linux's way, checked everywhere
    config_manager.set_config_value('ctrl+j', 'post_processing', 'newline_key')
    config_manager.set_config_value('shift+enter', 'post_processing', 'newline_key_elsewhere')
    # None: no answer. '': no listed terminal has the focus.
    for name, running, key in (('ptyxis', set(), 'ctrl+j'), (None, set(), 'ctrl+j'),
                               ('', {'firefox', 'ptyxis'}, 'shift+enter'),
                               ('', {'firefox', 'kitty'}, 'ctrl+j')):
        focused_app.focused_terminal = lambda name=name: name
        focused_app._running_programs = lambda running=running: running
        assert InputSimulator._newline_key() == key, (name, running, key)
    # No answer in time: what had the focus when the dictation started decides.
    focused_app._running_programs = set
    for at_start, key in (('', 'shift+enter'), ('ptyxis', 'ctrl+j')):
        focused_app.focused_terminal = lambda *timeout, at_start=at_start: at_start
        focused_app.look_ahead()
        deadline = time.monotonic() + 2
        while focused_app._at_start is None and time.monotonic() < deadline:
            time.sleep(0.01)
        focused_app.focused_terminal = lambda: None
        assert InputSimulator._newline_key() == key, (at_start, key)
    focused_app.focused_terminal = lambda: 'ptyxis'
    simulator = InputSimulator.__new__(InputSimulator)
    simulator.input_method, simulator._dotool_done_at = 'dotool', 0.0
    simulator.dotool_process = types.SimpleNamespace(stdin=io.StringIO())
    simulator.typewrite('un\n\nkey enter')
    commands = simulator.dotool_process.stdin.getvalue().splitlines()[1:]
    assert commands == ['type un', 'key ctrl+j', 'key ctrl+j', 'type key enter'], commands
    simulator.dotool_process.stdin.truncate(0)
    simulator.typewrite('\b\b et')
    commands = simulator.dotool_process.stdin.getvalue().strip('\0').splitlines()[1:]
    assert commands == ['keyhold 2', 'key backspace', 'key backspace', 'keyhold 8',
                        'type  et'], commands
    print('  ok  a line break presses the chosen key, an erasure presses backspace')


def test_nothing_is_skipped_when_the_microphone_wakes_up_late(config_manager,
                                                              streaming_asr):
    """Speech from the very first frame: only a prompt microphone may skip some."""
    usual_skip = streaming_asr.KEY_CLICK_SKIP_SECONDS
    prompt_skip = 0.6  # wide enough for a busy machine to still count as prompt
    pushed = {}
    for wake_up in (0.0, 0.3):
        streaming_asr.KEY_CLICK_SKIP_SECONDS = usual_skip if wake_up else prompt_skip
        reset_state()
        configure(config_manager)
        _Mic.load(build_signal([1200], 16000, 600, lead_in_ms=0), speed=1.0)
        _Mic.wake_up = wake_up
        thread = make_thread(streaming_asr, _StubWhisperModel())
        statuses = []
        thread.statusSignal.connect(statuses.append)
        thread.start()
        assert _Mic.exhausted.wait(10), 'the microphone never finished'
        thread.stop()
        assert thread.wait(10000), 'the thread did not finish'
        assert statuses[:2] == ['starting', 'listening'], statuses
        pushed[wake_up] = thread.pushed_samples
    streaming_asr.KEY_CLICK_SKIP_SECONDS = usual_skip
    assert pushed[0.3] - pushed[0.0] == int(prompt_skip * 16000), pushed
    print('  ok  a microphone waking up late loses nothing more to the click skip')


def test_a_microphone_without_sound_is_reported(config_manager, streaming_asr):
    """Muted, it delivers only zeros; lost, nothing at all."""
    def statuses_of(signal, stop):
        reset_state()
        configure(config_manager)
        _Mic.load(signal, speed=30.0)
        thread, seen = make_thread(streaming_asr, _StubWhisperModel()), []
        thread.statusSignal.connect(seen.append)
        thread.start()
        if stop:
            assert _Mic.exhausted.wait(timeout=15)
            thread.stop()
        assert thread.wait(15000), 'the dictation did not end'
        return seen

    silence = np.zeros(3 * 16000, dtype=np.int16)
    voice = build_signal([1500], 16000, silence_ms=400)
    assert 'muted' in statuses_of(silence, stop=True)
    assert 'muted' not in statuses_of(voice, stop=True)
    seen = statuses_of(np.concatenate([silence, voice]), stop=True)
    assert any(s.startswith(('listening', 'draining')) for s in seen[seen.index('muted'):]), seen

    limit = streaming_asr.AUDIO_STALL_SECONDS
    streaming_asr.AUDIO_STALL_SECONDS = 0.2
    try:
        seen = statuses_of(np.zeros(0, dtype=np.int16), stop=False)
    finally:
        streaming_asr.AUDIO_STALL_SECONDS = limit
    assert seen[-2:] == ['muted', 'idle'], seen

    # One that cannot be opened at all must not look like a normal end.
    opened = streaming_asr.sd.InputStream

    def unplugged(*_args, **_kwargs):
        raise OSError('no such device')
    streaming_asr.sd.InputStream = unplugged
    try:
        seen = statuses_of(voice, stop=False)
    finally:
        streaming_asr.sd.InputStream = opened
    assert seen[-2:] == ['error', 'idle'], seen
    print('  ok  a muted or lost microphone is said, a lost one ends the dictation')



def test_dictations_are_kept_only_on_request(config_manager, streaming_asr):
    """The kept sound is the whole session; the kept text is what was typed."""
    signal = build_signal([900, 900], 16000, 600)
    with tempfile.TemporaryDirectory() as folder:
        for target in (None, folder):
            reset_state()
            configure(config_manager,
                      {('recording_options', 'save_dictations_dir'): target})
            _Mic.load(signal, speed=4.0)
            thread = make_thread(streaming_asr, _StubWhisperModel())
            thread.start()
            assert _Mic.exhausted.wait(10), 'the microphone never finished'
            time.sleep(0.5)
            thread.stop()
            assert thread.wait(10000), 'the thread did not finish'
            if target is None:
                assert not os.listdir(folder), 'a dictation was kept without asking'
        config_manager.set_config_value(None, 'recording_options', 'save_dictations_dir')
        sound, text = (next(name for name in os.listdir(folder) if name.endswith(kind))
                       for kind in ('.wav', '.txt'))
        with wave.open(os.path.join(folder, sound)) as kept:
            assert abs(kept.getnframes() - len(signal)) <= 480, kept.getnframes()
        with open(os.path.join(folder, text), encoding='utf-8') as kept:
            assert kept.read().strip() == ''.join(LOG).strip()
    print('  ok  sound and text kept when asked, nothing otherwise')


def _wait_for(predicate, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def test_stuck_tail_is_force_flushed_when_idle(config_manager, streaming_asr):
    """Speak, then go quiet WITHOUT pressing stop: the tail must still appear.

    LocalAgreement holds the last word until a second decode agrees with it.
    At a natural pause that second decode never comes, so before this fix the
    word stayed invisible until finish() (F9). The wall-clock backstop must
    force it out within tail_flush_seconds.
    """
    reset_state()
    configure(config_manager, {
        ('recording_options', 'tail_flush_seconds'): 2,
        ('recording_options', 'min_chunk_seconds'): 0.2,
        ('recording_options', 'silence_duration'): 600,
    })
    _MockOnlineASRProcessor.HOLD_TAIL = True

    model = _StubWhisperModel()
    _Mic.load(build_signal([1200], 16000, silence_ms=900), speed=3.0)

    thread = make_thread(streaming_asr, model)
    thread.start()
    assert _Mic.exhausted.wait(timeout=15), 'the stub microphone never drained'

    # Deliberately no stop()/finish(): only the backstop can deliver the tail.
    flushed = _wait_for(lambda: bool(LOG), timeout=6)
    thread.abort()

    processor = _MockOnlineASRProcessor.instances[0]
    assert flushed, (
        f'the held tail was never force-flushed while idle; console tail '
        f'{CONSOLE[-5:]}')
    assert [s.strip() for s in LOG] == ['w1'], f'unexpected forced tail {LOG!r}'
    assert processor.finish_calls == 0, 'the backstop must not end the session'
    assert any('Tail-flush' in line for line in CONSOLE), (
        'the force-flush was not logged')
    print(f'  ok  idle tail force-flushed without stop(): {LOG!r}')


def test_stuck_tail_flushes_again_after_a_midsession_trim(config_manager,
                                                          streaming_asr):
    """The latching-`settled` regression: a trim must not disable later flushes.

    The single settle pass assumed an unchanged buffer and latched `settled`
    after running once. A mid-session segment completion trims the buffer, the
    assumption breaks, and every later tail stayed stuck until F9. After the
    fix `settled` re-arms on a trim and the backstop still fires regardless.
    """
    reset_state()
    configure(config_manager, {
        ('recording_options', 'tail_flush_seconds'): 2,
        ('recording_options', 'min_chunk_seconds'): 0.2,
        ('recording_options', 'silence_duration'): 600,
    })
    _MockOnlineASRProcessor.HOLD_TAIL = True
    # The 2nd utterance's first decode completes a segment and trims the buffer.
    _MockOnlineASRProcessor.TRIM_AT_UTTERANCE = 2

    model = _StubWhisperModel()
    _Mic.load(build_signal([1200, 1200], 16000, silence_ms=900), speed=3.0)

    thread = make_thread(streaming_asr, model)
    thread.start()
    assert _Mic.exhausted.wait(timeout=15), 'the stub microphone never drained'

    # 'w2' is the tail left unconfirmed *after* the trim. If `settled` stayed
    # latched and the backstop were absent, it would never be emitted.
    flushed = _wait_for(lambda: any(s.strip() == 'w2' for s in LOG), timeout=8)
    thread.abort()

    processor = _MockOnlineASRProcessor.instances[0]
    assert flushed, (
        f'the post-trim tail never flushed; LOG={LOG!r} console={CONSOLE[-6:]}')
    assert [s.strip() for s in LOG][:2] == ['w1', 'w2'], (
        f'confirmed then forced text is wrong: {LOG!r}')
    assert processor.finish_calls == 0, 'the backstop must not end the session'
    print(f'  ok  tail still flushes after a mid-session trim: {LOG!r}')


def main():
    """Run every check, or only those whose name contains one of the arguments."""
    (config_manager, streaming_asr, transcription,
     real_vendor) = _install_stubs_and_import()

    tests = [
        ('subclass fits the real vendored whisper_streaming API',
         lambda: test_subclass_fits_the_real_vendored_api(
             config_manager, streaming_asr, real_vendor)),
        ('slow decode emits every confirmation in order',
         lambda: test_slow_decode_emits_every_confirmation_in_order(
             config_manager, streaming_asr)),
        ('ASR built once with the injected model',
         lambda: test_asr_built_once_with_the_injected_model(
             config_manager, streaming_asr)),
        ('streaming decode uses the temperature ladder',
         lambda: test_streaming_decode_options_use_the_temperature_ladder(
             config_manager, streaming_asr)),
        ('legacy path uses the temperature ladder',
         lambda: test_legacy_path_temperature_ladder(transcription)),
        ('fragment spacing is left to the model',
         lambda: test_fragment_spacing_is_left_to_the_model(
             config_manager, streaming_asr)),
        ('backlog warning fires',
         lambda: test_backlog_warning_fires(config_manager, streaming_asr)),
        ('finish() tail emitted even with a backlog',
         lambda: test_finish_tail_emitted_even_with_a_backlog(
             config_manager, streaming_asr)),
        ('abort() returns promptly and drops the backlog',
         lambda: test_abort_returns_promptly_and_drops_the_backlog(
             config_manager, streaming_asr)),
        ('a stuck tail is force-flushed when the session goes idle',
         lambda: test_stuck_tail_is_force_flushed_when_idle(
             config_manager, streaming_asr)),
        ('the rolling buffer is capped at max_buffer_seconds',
         lambda: test_buffer_cap_on_the_real_processor(
             config_manager, streaming_asr, real_vendor)),
        ('LocalAgreement ignores case and punctuation',
         lambda: test_agreement_ignores_case_and_punctuation(
             config_manager, streaming_asr, real_vendor)),
        ('re-decoding neither doubles words nor loses marks',
         lambda: test_redecoding_neither_doubles_words_nor_loses_marks(real_vendor)),
        ('vocabulary', test_vocabulary),
        ('two languages are fused', test_two_languages_are_fused),
        ('the second model runs only when called for',
         test_second_model_runs_only_when_called_for),
        ('spoken commands', test_spoken_commands),
        ('dictation history', test_dictation_history),
        ('a pause closes the sentence',
         lambda: test_a_pause_closes_the_sentence(config_manager, streaming_asr)),
        ('words agree with the speaker', test_words_agree_with_the_speaker),
        ('only the user moves the cursor', test_only_the_user_moves_the_cursor),
        ('a tap is a short still touch', test_a_tap_is_a_short_still_touch),
        ('the keyboard is listened to once', test_the_keyboard_is_listened_to_once),
        ('a line break is a key', lambda: test_a_line_break_is_a_key(config_manager)),
        ('nothing is skipped when the microphone wakes up late',
         lambda: test_nothing_is_skipped_when_the_microphone_wakes_up_late(
             config_manager, streaming_asr)),
        ('a microphone without sound is reported',
         lambda: test_a_microphone_without_sound_is_reported(config_manager, streaming_asr)),
        ('dictations are kept only on request',
         lambda: test_dictations_are_kept_only_on_request(
             config_manager, streaming_asr)),
        ('Parakeet word timing rules',
         lambda: test_parakeet_word_timing_rules(config_manager, streaming_asr)),
        ('a stuck tail still flushes after a mid-session trim',
         lambda: test_stuck_tail_flushes_again_after_a_midsession_trim(
             config_manager, streaming_asr)),
    ]

    wanted = sys.argv[1:]
    tests = [(name, test) for name, test in tests
             if not wanted or any(word in name for word in wanted)]

    failures = 0
    for name, test in tests:
        print(f'- {name}')
        try:
            test()
        except AssertionError as error:
            failures += 1
            print(f'  FAIL  {error}')
        except Exception as error:  # noqa: BLE001 - the harness reports, never raises
            failures += 1
            print(f'  ERROR {type(error).__name__}: {error}')
            import traceback
            traceback.print_exc()

    print()
    if failures:
        print(f'{failures} of {len(tests)} checks failed.')
        return 1
    print(f'All {len(tests)} checks passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
