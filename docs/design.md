# MiniVox: design and measurements

[Français](conception.md)

This version targets one use case: continuous French dictation on a laptop with
no GPU (Intel i5-10210U, 4 cores, 8 GB), with technical jargon. Text is typed
as you speak, without waiting for the end of the sentence.

## What differs from upstream

- **True streaming** (`recording_mode: continuous`, `use_streaming: true`): the
  microphone stays open, and the LocalAgreement algorithm from
  [whisper_streaming](https://github.com/ufal/whisper_streaming) only types the
  words two successive decodes agree on.
- **A second engine, Parakeet TDT 0.6B v3** (`engine: parakeet`), through
  [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) in int8. Whisper remains
  available (`engine: whisper`).
- **Hotwords**: the vocabulary in `hotwords.txt` is favoured at decode time.
  It is Parakeet's equivalent of Whisper's `initial_prompt`.
- Stability and speed fixes, detailed below.

## Approach

The starting point was an app that froze or became very slow. Every step was
measured before it was kept.

**1. Diagnosis from the logs** (`journalctl --user`, 509 real decodes)

- Decoding was slower than speech: 1.27 s of compute per second of audio, so
  the lag could only grow.
- The "freeze" was the backlog draining after the stop key (F9).
- Spikes from 2 s to 23 s on the same chunk came from faster-whisper's
  temperature fallback. With `best_of=5`, one failed pass could cost up to 26
  decodes.
- Whisper always encodes a 30 s window: a fixed 2.15 s per pass, even for
  0.7 s of new audio. Eight threads are worse (4.5 s), so four are kept.
- The rolling buffer was only trimmed on a completed segment, which a long
  French sentence often never produces.

**2. First fixes, on Whisper**

- `best_of: 1` and three temperatures instead of six: spikes gone (worst pass
  4.5 s instead of 23 s).
- `max_buffer_seconds`: a buffer ceiling, cut at the last confirmed word,
  never retyping a word already written.
- Key listener: dotool's virtual keyboard is ignored, and unknown key codes no
  longer swallow an F9 press.
- Result: more stable, but at best level with speech. The limit was Whisper's
  fixed cost.

**3. Three engines compared** on real recordings, with the app's own silence
gate and a simulated clock:

| | Whisper small | SimulStreaming (hybrid) | Parakeet v3 |
|---|---|---|---|
| Compute / second of audio | 0.93 to 1.35 | 1.23 | 0.5 to 0.7 |
| Median lag | 8.6 to 19 s | 6.2 s | 3 to 4 s |

SimulStreaming (through WhisperLiveKit) keeps the fast encoder but decodes in
PyTorch, which is slower here. Parakeet wins because its cost follows the real
audio instead of a fixed 30 s window.

**4. Integrating Parakeet** (`src/parakeet_asr.py`). Streaming an offline model
took four rules, each drawn from an observed failure:

- a word ends with its last token, not at the start of the next word (else it
  stretches over a pause and the buffer cap cuts the next sentence away);
- punctuation never moves a word's end, since the model may emit the "."
  seconds later;
- 0.5 s of silence pads each window, otherwise a window that ends abruptly can
  decode to nothing;
- LocalAgreement compares words ignoring case and punctuation, which removes
  duplicates such as "une. une".

**5. Jargon.** Two post-transcription correctors were tried and rejected:

- a small LLM (Qwen2.5 1.5B invents sentences; 3B is right but takes 5 to 11 s
  per sentence);
- a punctuation-only model (fast, but 2 GB of RAM and a few errors).

The chosen fix works during decoding: sherpa-onnx hotwords, with NVIDIA's
tokenizer. A bias of 2.0 fixes Alyra, TradFi, dApp, Anthropic and Hermes. At
3.0 the model invents acronyms at the start of sessions, so short acronyms
(MRN, IA) are capped at 1.0.

## Installing Parakeet

```bash
venv/bin/pip install sherpa-onnx==1.13.8
mkdir -p models && cd models
curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
tar xjf sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
# tokenizer, required for hotwords (bpe.vocab is generated on first launch)
curl -L -o sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/tokenizer.json \
  https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/resolve/main/tokenizer.json
```

Then create `hotwords.txt` at the repository root (git-ignored), one term per
line, with an optional score at the end of the line:

```text
Claude Code
Alyra
MRN :1.0
```

## Third engine: TinyASR

[TinyASR](https://github.com/dkaraush/tinyasr) (Telegram, Rust, int4) replaces
Parakeet when memory or CPU is short. Measured on 2026-12-30 on the same
laptop, already busy with other programs, replaying the app's loop over 12 real
recordings (463 s):

| | Parakeet v3 int8, 4 threads | TinyASR, 2 threads |
|---|---|---|
| Lag, median / 90th percentile | 7.0 s / 19.3 s | 2.1 s / 3.6 s |
| CPU per second of audio | 4.35 s | 1.35 s |
| Engine peak memory | 1,338 MB | 155 MB |

French accuracy is on par (about 1% wrong words each, judged by hand), and
TinyASR punctuates better. It transcribes one language at a time: see
[English inside French](#english-inside-french).

```bash
scripts/tinyasr/build.sh   # needs git, curl and cargo
```

Then set `engine: tinyasr`, `cpu_threads: 4`, `min_chunk_seconds: 0.6`,
`buffer_trimming_seconds: 6` and `max_buffer_seconds: 12`.

**Tuning for speed (30 December 2026).** 18 sentences read from a known text
(102 s) and three long real dictations (155 s), replayed on the same laptop in use:

| | 1 s bites, 2 threads | 0.6 s bites, 4 threads |
|---|---|---|
| Median lag, long dictations | 2.4 s | 1.5 s |
| Lag of 9 words in 10, long dictations | 3.3 s | 2.1 s |
| Wrong words, 18 sentences | 10 of 244 | 11 of 244 |
| Computing time per second of sound, long dictations | 0.69 s | 0.71 s |

**Vocabulary.** "Add a word...", in the tray menu, adds a term to `hotwords.txt`
and, if needed, a `heard = written` correction to `corrections.txt`. With
TinyASR both apply from the next dictation on, without a restart; Parakeet reads
`hotwords.txt` at startup and ignores corrections. 171 terms were tried with no
slowdown. Avoid terms that sound like a common word: "Dune" broke a "d'une".

## English inside French

TinyASR has no model for French and English together, and its French model skips
an English passage or garbles it. With *Second language* set to English
(`second_language: en`, the default), three parts share the work:

1. A 4 MB detector, tinylid, judges each stretch of 1.5 s once: French or English?
2. Where it hears English, the English model decodes that passage only, once more
   per pass while it lasts, then never again.
3. The two texts are merged (`src/language_fusion.py`). English goes where the
   French model wrote nothing, even if the detector is not sure: refusing it would
   lose what was said. Where both wrote, it takes a sure detector, and most words
   heard alike or by a sure detector.

Measured on 31 December 2026 through the application's loop, one speaker with a
French accent, on the same laptop:

| | French only | With English |
|---|---|---|
| Wrong words, 12 sentences, 10 of them mixed (75 s) | 45 of 188 | 14 of 188 |
| Wrong words, 18 French sentences (102 s) | 11 of 244 | 11 of 244 |
| Median lag: mixed / French / long dictations | 1.1 / 1.0 / 1.1 s | 1.1 / 1.0 / 1.2 s |
| Computing time per second of sound, long dictations | 0.38 s | 0.45 s |
| Engine peak memory, mixed sentences | 157 MB | 222 MB |

The merging rules were tuned on those 12 sentences, so their score flatters them.
Over 163 windows of 8 s from other recordings, nothing French was changed, and
the one English sentence they hold was found.

Limits: a passage needs three words, or two where the French model wrote nothing,
so a lone English word is left to the vocabulary. Words typed before the detector hears English stay as they are.
Two other ways were tried: Parakeet, which dropped the English in two joined
recordings out of four, and the English model on every window, which took the lag
of mixed sentences from 1.3 to 2.1 s.

## Dictating layout, finding a text again, cleaning it

- **Punctuation by name**: "virgule", "point", "point-virgule", "deux points",
  "point d'interrogation", "point d'exclamation", and in English "comma",
  "period", "full stop", "semicolon", "colon", "question mark", "exclamation
  mark". After an article or the like, the name stays a word: "une virgule", "à
  quel point", "remove the comma". "Deux points", "period" and "colon" are
  ordinary phrases as well, so they also need a pause or a mark after them.
- **Spoken commands** (French): "ouvre / ferme les guillemets", "ouvre / ferme
  la parenthèse". With
  `newline_key: ctrl+j`, also "à la ligne" and "nouveau paragraphe": Ctrl+J in a
  terminal, where Shift+Enter may send the message, and Shift+Enter
  (`newline_key_elsewhere`) in other windows. GNOME accessibility tells
  whether a terminal has the focus; one it does not list, such as kitty, is
  assumed to have it whenever it is running. Only terminals are asked: asking
  every application came with background programs freezing. The clipboard is never
  touched. "Le retour à la ligne" or "une nouvelle ligne" stay words, and so
  does a line command dictated between quotation marks.
- **Snippets**: one `spoken phrase = typed text` line each in `snippets.txt`
  (git-ignored), re-read at each dictation.
- **Doubled words**: "dans une une page" loses its double (small words only).
  Replayed over 1,010 real dictations, these rules changed 10, all rightly.
- **Recent dictations**: the tray menu copies any of the last ten, kept in
  memory only.
- **Grammar checker**: tried at the end of each dictation, then removed.
  [Grammalecte](https://grammalecte.net) was fast (0.6 s) and only corrections that
  sound the same were kept. Over 33,641 dictated words, capitals aside, it still
  changed 63 of them: 20 rightly, 35 wrongly, 8 debatable. Foreign words and
  acronyms explain 14 of the wrong ones; the others are plain French.
- **Correction by a language model**: tried behind a key (F8), then removed.
  [Talksify 0.8B](https://huggingface.co/garret2k2/talksify-qwen35-0.8b-gguf) took
  5 to 10 s and 850 MB, and in real use found little that the engine had not
  already got right. `scripts/bench_correction.py` tells whether a newer model
  would do better.
- **Agreement with the speaker**: French "déçu" and "déçue" sound the same. A
  rule, not a model, agrees what follows "je suis", "je me sens"... On seven test
  sentences Talksify and LFM2.5 1.2B fixed none; the rule fixed them all, and
  touched nothing else in 160 real dictations.
- **Pauses**: after 2 s of silence the sentence is closed with the mark the model
  proposes. If it goes on, the mark is taken back. Over 13 replayed pauses, 10
  marks stayed and 3 were taken back, one false full stop among them. Room noise
  can pass for speech, so 2 s of sound without a word is a pause too. A stricter
  silence filter was tried and dropped: the engine then misheard nearby words.
  When the engine proposes no mark but goes on with a capital, a full stop is
  added, if that capital is on an everyday word ("Là", "Maintenant", "We"): a
  name has one anywhere.
- **Sleeping microphone**: Linux suspends an idle microphone and loses about
  half a second of sound waking it up. The pill shows a yellow dot, then bars
  that follow the voice once sound arrives.

## Benchmark on your own dictations

Set `recording_options.save_dictations_dir` to keep each dictation as
`<date>.wav` and `<date>.txt`, then:

```bash
venv/bin/python scripts/bench.py ref ~/dictations
# correct each <date>.ref.txt by ear, then delete its "# TO CHECK" line
venv/bin/python scripts/bench.py run ~/dictations --engine tinyasr --engine parakeet
venv/bin/python scripts/bench.py run ~/dictations --set recording_options.min_chunk_seconds=1.5
```

The first variant is the baseline. With one engine, `--set` compares your
configuration with the changed one; with several engines it applies to all of
them. Each file is replayed through the application's own dictation loop on a
simulated clock, without opening the microphone, typing, or writing the
configuration. `src/config.yaml`, models and hotwords are read from the
repository holding the script, or from `--app-dir`. `--limit N`,
`--referenced-only` and `--json FILE` (which contains the texts) are also there.

- **WER** counts wrong, missing and extra words against the corrected reference,
  ignoring case and punctuation ("l'agent" is two words). There is no error rate
  without a reference. "20" and "vingt" count as different.
- A WER difference is **inconclusive** when the 95% bootstrap interval over files
  includes zero, or with fewer than 5 referenced files.
- **silence s** is the non-speech audio the gate passed to the decoder, counted
  once. **calc/s** is decoding time per second of sound, **lag** the simulated
  time between a word being spoken and being typed. Both depend on the machine's
  load, and so can the text, since a slower decode cuts the windows elsewhere.
- **peak MB** is the peak resident memory of the variant's own process.

Only the streaming mode is measured. The verdict covers WER only, not speed.

## New options

| Option | Purpose | Chosen value |
|---|---|---|
| `local.engine` | `whisper`, `parakeet` or `tinyasr`; only the chosen engine is loaded | `tinyasr` |
| `local.parakeet_model_dir` | model folder | `models/sherpa-onnx-…` |
| `local.parakeet_hotwords_file` | vocabulary to favour; empty = no bias | `hotwords.txt` |
| `local.parakeet_hotwords_score` | bias strength | `2.0` |
| `local.best_of` | candidates per temperature fallback (Whisper) | `1` |
| `post.spoken_commands` / `newline_key` / `snippets_file` | spoken commands, line break key, snippets | `true` / empty / `snippets.txt` |
| `recording.save_dictations_dir` | keeps the sound and text of dictations, for a benchmark; empty = nothing is kept | empty |
| `recording.max_buffer_seconds` | rolling buffer ceiling | `20` |
| `recording.min_chunk_seconds` / `buffer_trimming_seconds` | cadence and trimming, tuned for Parakeet | `2.0` / `10` |

With `engine: whisper`, go back to `min_chunk_seconds: 3.0`,
`buffer_trimming_seconds: 5` and `max_buffer_seconds: 12`.

## Known limitations

- An occasional duplicate at window joins, mostly at session start.
- Glued compound names sometimes come out as two words ("Whisper Writer").
- `scripts/test_streaming_asr.py` checks the mechanics and
  `scripts/test_ui.py` the interface; neither measures transcription quality.
- The microphone can lock up (stream stopped, or dead signal). The app's
  `Audio stall` and `level` log lines and the probe in `debug-tools/` tell the
  two cases apart. `debug-tools/README.md` explains how to run the probe.

