#!/usr/bin/env python3
"""Compare speech engines and settings on dictations kept on disk.

    bench.py ref FOLDER                   create <date>.ref.txt files to correct by hand
    bench.py run FOLDER [--engine E ...] [--set section.key=value ...]

Each file is replayed through the application's own ``StreamingASRThread``: its
producer (silence gate) and its consumer loop run unchanged, against a fake
microphone and a simulated clock that only advances with the sound and with the
real duration of each decode. Nothing is opened, typed or written to the config.
"""

import argparse
import glob
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import time
import types
import unicodedata
import wave

import numpy as np

SRC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src')

PENDING_MARK = '# TO CHECK'
PENDING_LINE = f'{PENDING_MARK}: correct the text below to what you said, then delete this line.\n'

# Below this many referenced files a bootstrap over files means nothing.
MIN_FILES_FOR_VERDICT = 5
BOOTSTRAP_ROUNDS = 5000


# ----------------------------------------------------------------------
# Dictations and references
# ----------------------------------------------------------------------

def sound_files(folder):
    return sorted(glob.glob(os.path.join(glob.escape(folder), '*.wav')))


def has_sound(wav_path):
    """False for a recording shorter than one 30 ms frame."""
    with wave.open(wav_path) as w:
        return w.getnframes() >= 0.03 * w.getframerate()


def reference_path(wav_path):
    return os.path.splitext(wav_path)[0] + '.ref.txt'


def read_reference(wav_path):
    """The hand-corrected text, or None while there is none."""
    try:
        with open(reference_path(wav_path), encoding='utf-8-sig') as f:
            text = f.read()
    except FileNotFoundError:
        return None
    return None if text.startswith(PENDING_MARK) else text


def create_references(folder):
    """Copy each typed .txt to a .ref.txt still marked as unchecked."""
    created = 0
    for wav_path in sound_files(folder):
        typed = os.path.splitext(wav_path)[0] + '.txt'
        target = reference_path(wav_path)
        if os.path.exists(target) or not os.path.exists(typed):
            continue
        with open(typed, encoding='utf-8') as source, open(target, 'x', encoding='utf-8') as copy:
            copy.write(PENDING_LINE + source.read())
        created += 1
    pending = sum(os.path.exists(reference_path(w)) and read_reference(w) is None
                  for w in sound_files(folder))
    print(f'{created} reference(s) created, {pending} waiting for correction in {folder}.')
    print(f'Listen, correct each *.ref.txt, then delete its "{PENDING_MARK}" line.')


# ----------------------------------------------------------------------
# Word error rate
# ----------------------------------------------------------------------

def words_of(text):
    """Words as compared: case and punctuation ignored, "l'agent" is "l agent"."""
    text = unicodedata.normalize('NFC', text).casefold()
    return re.findall(r'\d+(?:[.,]\d+)+|[^\W_]+', text)


def score(reference, hypothesis):
    """``(errors, reference words, fate of the first word)`` by edit distance.

    The fate is 'ok', 'wrong' (replaced) or 'lost' (deleted).
    """
    ref, hyp = words_of(reference), words_of(hypothesis)
    costs = np.zeros((len(ref) + 1, len(hyp) + 1), dtype=np.int32)
    costs[:, 0] = np.arange(len(ref) + 1)
    costs[0, :] = np.arange(len(hyp) + 1)
    for i, expected in enumerate(ref, 1):
        for j, got in enumerate(hyp, 1):
            costs[i, j] = min(costs[i - 1, j - 1] + (expected != got),
                              costs[i - 1, j] + 1, costs[i, j - 1] + 1)
    fate = None
    i, j = len(ref), len(hyp)
    while i:  # walk back to see what became of the first reference word
        if j and costs[i, j] == costs[i - 1, j - 1] + (ref[i - 1] != hyp[j - 1]):
            step = 'ok' if ref[i - 1] == hyp[j - 1] else 'wrong'
            i, j = i - 1, j - 1
        elif costs[i, j] == costs[i - 1, j] + 1:
            step = 'lost'
            i -= 1
        else:
            j -= 1
            continue
        if i == 0:
            fate = step
    return int(costs[-1, -1]), len(ref), fate


# ----------------------------------------------------------------------
# Replay (runs in the worker process, one per variant)
# ----------------------------------------------------------------------

class Clock:
    now = 0.0

    def time(self):
        return self.now


class TimedQueue:
    """The audio queue, delivering each item when the simulated clock reaches it."""

    def __init__(self, clock, items):
        self.clock = clock
        self.items = list(items)  # (arrival time, item), in order
        self.next = 0

    def empty(self):
        return self.next >= len(self.items) or self.items[self.next][0] > self.clock.now

    def get_nowait(self):
        if self.empty():
            raise queue.Empty
        self.next += 1
        return self.items[self.next - 1][1]

    def get(self, timeout):
        deadline = self.clock.now + timeout
        if self.next < len(self.items) and self.items[self.next][0] <= deadline:
            self.clock.now = max(self.clock.now, self.items[self.next][0])
        else:
            self.clock.now = deadline
        return self.get_nowait()


def read_sound(path, rate):
    with wave.open(path) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (rate, 1, 2):
            raise ValueError(f'{path}: expected {rate} Hz, mono, 16-bit.')
        return np.frombuffer(w.readframes(w.getnframes()), np.int16)


def run_gate(sa, model, pcm):
    """Run the application's producer over the whole file.

    Returns the forwarded frames as ``(position in the file, frame, is speech)``
    and the time each one reached the queue.
    """
    thread = sa.StreamingASRThread(model)
    total = len(pcm) // sa.FRAME_SIZE
    heard, forwarded, verdicts = [0], [], {}

    def add_sound(_raw):
        heard[0] += 1
        if heard[0] == total:
            thread._stop_producer.set()

    class Microphone:
        def __init__(self, callback, **_options):
            self.callback = callback

        def __enter__(self):
            self.callback(pcm, len(pcm), None, None)

        def __exit__(self, *_error):
            return False

    class Vad:
        def __init__(self, mode):
            self.vad = real_vad(mode)

        def is_speech(self, raw, rate):
            verdicts[heard[0] - 1] = self.vad.is_speech(raw, rate)
            return verdicts[heard[0] - 1]

    real_vad = sa.webrtcvad.Vad
    real_modules = sa.sd, sa.webrtcvad
    sa.sd = types.SimpleNamespace(InputStream=Microphone)
    sa.webrtcvad = types.SimpleNamespace(Vad=Vad)
    try:
        thread._recorder = types.SimpleNamespace(add_sound=add_sound)
        thread._push = lambda frame: forwarded.append((heard[0] - 1, frame))
        thread._produce()
    finally:
        sa.sd, sa.webrtcvad = real_modules
    if heard[0] != total:
        raise RuntimeError('The producer stopped before the end of the file.')

    # Frames pushed at the same instant are the lead-in held back until speech
    # started, followed by the current frame: they were spoken just before it.
    frames, arrivals = [], []
    for k, (at, frame) in enumerate(forwarded):
        later = 0
        while k + later + 1 < len(forwarded) and forwarded[k + later + 1][0] == at:
            later += 1
        position = at - later
        frames.append((position, frame, verdicts.get(position, False)))
        arrivals.append((at + 1) * sa.FRAME_SIZE / sa.SAMPLE_RATE)
    return frames, arrivals


def replay(sa, model, path):
    """Dictate one file through the application's loop and measure it."""
    from typed_text import join_typed
    pcm = read_sound(path, sa.SAMPLE_RATE)
    duration = len(pcm) / sa.SAMPLE_RATE
    clock = Clock()
    real_time, real_processor = sa.time, sa.NormalizedOnlineASRProcessor
    sa.time = clock
    busy, processors, texts, lags, finished, statuses = [0.0], [], [], [], [], []
    try:
        frames, arrivals = run_gate(sa, model, pcm)

        class TimedProcessor(real_processor):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.tail = []
                processors.append(self)

            def process_iter(self):
                started = time.perf_counter()
                try:
                    return super().process_iter()
                finally:
                    elapsed = time.perf_counter() - started
                    busy[0] += elapsed
                    clock.now += elapsed

            def finish(self):
                self.tail = list(self.transcript_buffer.complete())
                return super().finish()

        sa.NormalizedOnlineASRProcessor = TimedProcessor
        thread = sa.StreamingASRThread(model)
        thread._audio_queue = TimedQueue(
            clock, [(at, frame) for at, (_, frame, _) in zip(arrivals, frames)]
            + [(duration, sa._END_OF_STREAM)])
        thread._produce = lambda: None  # the gate already ran

        seen = [0]

        def typed(text):
            texts.append(text)
            online = processors[0]
            words = online.commited[seen[0]:]
            seen[0] = len(online.commited)
            for _, end, _ in words or online.tail:
                # Word times count only forwarded audio: find the frame back.
                k = min(len(frames) - 1, max(0, int(end * sa.SAMPLE_RATE / sa.FRAME_SIZE) - 1))
                lags.append(clock.now - (frames[k][0] + 1) * sa.FRAME_SIZE / sa.SAMPLE_RATE)

        thread.resultSignal.connect(typed)
        thread.statusSignal.connect(statuses.append)
        thread.sessionFinished.connect(lambda: finished.append(True))
        thread.run()
    finally:
        sa.time, sa.NormalizedOnlineASRProcessor = real_time, real_processor
    if not finished or 'error' in statuses:
        raise RuntimeError(f'{path}: the dictation loop failed (see the traceback above).')

    silent = sum(not speech for _, _, speech in frames)
    return {'file': os.path.basename(path), 'sound_s': duration, 'compute_s': busy[0],
            'silence_s': silent * sa.FRAME_SIZE / sa.SAMPLE_RATE,
            'lags_s': lags, 'text': join_typed(texts).strip()}


def peak_memory_mb():
    """None where the system does not tell it this way."""
    if not os.path.exists('/proc/self/status'):
        return None
    with open('/proc/self/status') as f:
        return int(re.search(r'VmHWM:\s+(\d+)', f.read()).group(1)) / 1024


def configure(overrides):
    """Load the user's configuration in memory, then apply the variant's values."""
    from utils import ConfigManager
    ConfigManager.initialize()
    for name, value in overrides:
        ConfigManager.set_config_value(value, *name.split('.'))
    ConfigManager.set_config_value(False, 'misc', 'print_to_terminal')
    ConfigManager.set_config_value(None, 'recording_options', 'save_dictations_dir')
    return ConfigManager


def worker(job_path):
    with open(job_path, encoding='utf-8') as f:
        job = json.load(f)
    os.chdir(job['app_dir'])  # config, models and hotwords are relative to it
    sys.path.insert(0, SRC_DIR)
    config = configure(job['overrides'])
    import streaming_asr as sa
    from transcription import create_local_model
    model = create_local_model()
    result = {'engine': config.get_config_value('model_options', 'local', 'engine'),
              'threads': config.get_config_value('model_options', 'local', 'cpu_threads'),
              'files': [replay(sa, model, path) for path in job['files']]}
    result['peak_memory_mb'] = peak_memory_mb()
    with open(job['output'], 'w', encoding='utf-8') as f:
        json.dump(result, f)


# ----------------------------------------------------------------------
# Variants, report
# ----------------------------------------------------------------------

def parse_setting(argument):
    """``section.key=value``, checked against the schema so a typo cannot pass."""
    import yaml
    name, separator, value = argument.partition('=')
    with open(os.path.join(SRC_DIR, 'config_schema.yaml'), encoding='utf-8') as f:
        node = yaml.safe_load(f)
    for key in name.split('.'):
        node = node.get(key) if isinstance(node, dict) else None
    if not separator or not isinstance(node, dict) or 'value' not in node:
        raise argparse.ArgumentTypeError(f'unknown setting {argument!r} (section.key=value)')
    return name, yaml.safe_load(value)


def variants(engines, settings):
    """``[(label, overrides)]``; the first one is the baseline.

    With several engines, the settings apply to all of them. Otherwise the
    settings are compared with the configuration as it is.
    """
    def engine_override(engine):
        return [('model_options.local.engine', engine)] if engine else []

    if len(engines) > 1:
        return [(engine, engine_override(engine) + settings) for engine in engines]
    engine = engines[0] if engines else None
    base = (engine or 'config', engine_override(engine))
    if not settings:
        return [base]
    label = '+'.join(f'{name.split(".")[-1]}={value}' for name, value in settings)
    return [base, (label, base[1] + settings)]


def measure(label, overrides, files, app_dir):
    """Run one variant in its own process, so that its peak memory is its own."""
    with tempfile.TemporaryDirectory() as folder:
        job = {'app_dir': app_dir, 'overrides': overrides, 'files': files,
               'output': os.path.join(folder, 'result.json')}
        job_path = os.path.join(folder, 'job.json')
        with open(job_path, 'w', encoding='utf-8') as f:
            json.dump(job, f)
        environment = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        if subprocess.run([sys.executable, os.path.abspath(__file__), '_worker', job_path],
                          env=environment).returncode:
            sys.exit(f'Variant {label!r} failed.')
        with open(job['output'], encoding='utf-8') as f:
            return dict(json.load(f), label=label)


def add_scores(result, references):
    for row, reference in zip(result['files'], references):
        if reference is not None:
            row['errors'], row['words'], row['first_word'] = score(reference, row['text'])


def summarize(rows):
    """Totals over the files; the error rate only over the referenced ones."""
    scored = [r for r in rows if 'words' in r]
    lags = [lag for r in rows for lag in r['lags_s']]
    sound = sum(r['sound_s'] for r in rows)
    words = sum(r['words'] for r in scored)
    return {'sound_s': sound, 'silence_s': sum(r['silence_s'] for r in rows),
            'compute_per_s': sum(r['compute_s'] for r in rows) / sound,
            'lag_median_s': float(np.median(lags)) if lags else None,
            'lag_p90_s': float(np.percentile(lags, 90)) if lags else None,
            'referenced_files': len(scored), 'words': words,
            'errors': sum(r['errors'] for r in scored),
            'wer': sum(r['errors'] for r in scored) / words if words else None,
            'first_words_lost': sum(r['first_word'] == 'lost' for r in scored)}


def compare(baseline, other):
    """WER difference and its 95 % interval, resampling whole files (paired)."""
    pairs = np.array([(a['errors'], b['errors'], a['words'])
                      for a, b in zip(baseline['files'], other['files']) if 'words' in a])
    if not len(pairs) or not pairs[:, 2].sum():
        return None
    picks = np.random.default_rng(0).integers(len(pairs), size=(BOOTSTRAP_ROUNDS, len(pairs)))
    totals = pairs[picks].sum(axis=1)
    totals = totals[totals[:, 2] > 0]
    low, high = np.percentile((totals[:, 1] - totals[:, 0]) / totals[:, 2], [2.5, 97.5])
    difference = (pairs[:, 1].sum() - pairs[:, 0].sum()) / pairs[:, 2].sum()
    if len(pairs) < MIN_FILES_FOR_VERDICT:
        verdict = f'inconclusive (fewer than {MIN_FILES_FOR_VERDICT} referenced files)'
    elif low <= 0 <= high:
        verdict = 'inconclusive (the interval includes zero)'
    else:
        verdict = 'better' if difference < 0 else 'worse'
    return {'variant': other['label'], 'baseline': baseline['label'],
            'wer_difference': float(difference), 'interval': [float(low), float(high)],
            'words': int(pairs[:, 2].sum()), 'files': len(pairs), 'verdict': verdict}


def table(header, rows):
    widths = [max(len(str(line[i])) for line in [header] + rows) for i in range(len(header))]
    return '\n'.join('  '.join(str(cell).ljust(width) if i < 2 else str(cell).rjust(width)
                               for i, (cell, width) in enumerate(zip(line, widths)))
                     for line in [header] + rows)


def number(value, pattern='{:.2f}'):
    return '-' if value is None else pattern.format(value)


def cells(summary):
    return [f'{summary["sound_s"]:.1f}', number(summary['wer'], '{:.1%}'),
            f'{summary["errors"]}/{summary["words"]}' if summary['words'] else '-',
            f'{summary["silence_s"]:.1f}', number(summary['compute_per_s']),
            number(summary['lag_median_s'], '{:.1f}'), number(summary['lag_p90_s'], '{:.1f}')]


def report(results, comparisons):
    columns = ['sound s', 'WER', 'errors', 'silence s', 'calc/s', 'lag p50', 'lag p90']
    per_file = [[row['file'], result['label']] + cells(summarize([row]))
                + [row.get('first_word') or '-']
                for row_group in zip(*(r['files'] for r in results))
                for result, row in zip(results, row_group)]
    totals = []
    for result in results:
        summary = summarize(result['files'])
        totals.append([result['label'], f'{result["engine"]} x{result["threads"]}'] + cells(summary)
                      + [f'{summary["first_words_lost"]}/{summary["referenced_files"]}',
                         number(result['peak_memory_mb'], '{:.0f}')])
    lines = [table(['file', 'variant'] + columns + ['1st word'], per_file), '',
             table(['variant', 'engine'] + columns + ['1st lost', 'peak MB'], totals)]
    if results[0]['files'] and not any('words' in row for row in results[0]['files']):
        lines += ['', 'No error rate: no corrected reference. See "bench.py ref".']
    for c in comparisons:
        lines += ['', f'{c["variant"]} vs {c["baseline"]}: WER {c["wer_difference"] * 100:+.1f} '
                      f'points, 95% interval [{c["interval"][0] * 100:+.1f}, '
                      f'{c["interval"][1] * 100:+.1f}], {c["words"]} words in {c["files"]} '
                      f'files: {c["verdict"]}.']
    return '\n'.join(lines)


def run(args):
    files = [os.path.abspath(p) for p in sound_files(args.folder)]
    if args.referenced_only:
        files = [p for p in files if read_reference(p) is not None]
    for path in [p for p in files if not has_sound(p)]:
        print(f'Skipped, no sound in it: {path}', file=sys.stderr)
    files = [p for p in files if has_sound(p)][:args.limit]
    if not files:
        sys.exit(f'No dictation to measure in {args.folder}.')
    references = [read_reference(p) for p in files]
    results = []
    for label, overrides in variants(args.engine, args.set):
        print(f'Running {label} on {len(files)} file(s)...', file=sys.stderr, flush=True)
        result = measure(label, overrides, files, os.path.abspath(args.app_dir))
        add_scores(result, references)
        results.append(result)
    comparisons = [c for c in (compare(results[0], r) for r in results[1:]) if c]
    print(report(results, comparisons))
    if args.json:
        for result in results:
            result['total'] = summarize(result['files'])
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump({'variants': results, 'comparisons': comparisons}, f,
                      ensure_ascii=False, indent=1)


def main():
    if sys.argv[1:2] == ['_worker']:
        return worker(sys.argv[2])
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    ref = commands.add_parser('ref', help='create the reference files to correct by hand')
    ref.add_argument('folder')
    bench = commands.add_parser('run', help='measure one or several variants')
    bench.add_argument('folder')
    bench.add_argument('--engine', action='append', default=[],
                       choices=['whisper', 'parakeet', 'tinyasr'])
    bench.add_argument('--set', action='append', default=[], type=parse_setting,
                       metavar='SECTION.KEY=VALUE')
    bench.add_argument('--app-dir', default=os.path.dirname(SRC_DIR),
                       help='folder holding src/config.yaml, models/ and hotwords.txt')
    bench.add_argument('--limit', type=int, help='only the first N files')
    bench.add_argument('--referenced-only', action='store_true',
                       help='skip the files without a corrected reference')
    bench.add_argument('--json', help='also write every measure and text to this file')
    args = parser.parse_args()
    if args.command == 'ref':
        create_references(args.folder)
    else:
        run(args)


if __name__ == '__main__':
    main()
