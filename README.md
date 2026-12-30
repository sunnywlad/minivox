# <img src="./assets/ww-logo.png" alt="WhisperWriter icon" width="25" height="25"> WhisperWriter

![version](https://img.shields.io/badge/version-1.0.1-blue)

<p align="center">
    <img src="./assets/ww-demo-image-02.gif" alt="WhisperWriter demo gif" width="340" height="136">
</p>

**Update (2024-05-28):** I've just merged in a major rewrite of WhisperWriter! We've migrated from using `tkinter` to using `PyQt5` for the UI, added a new settings window for configuration, a new continuous recording mode, support for a local API, and more! Please be patient as I work out any bugs that may have been introduced in the process. If you encounter any problems, please [open a new issue](https://github.com/savbell/whisper-writer/issues)!

WhisperWriter is a small speech-to-text app that uses [OpenAI's Whisper model](https://openai.com/research/whisper) to auto-transcribe recordings from a user's microphone to the active window.

Once started, the script runs in the background and waits for a keyboard shortcut to be pressed (`ctrl+shift+space` by default). When the shortcut is pressed, the app starts recording from your microphone. There are four recording modes to choose from:
- `continuous` (default): Recording will stop after a long enough pause in your speech. The app will transcribe the text and then start recording again. To stop listening, press the keyboard shortcut again.
- `voice_activity_detection`: Recording will stop after a long enough pause in your speech. Recording will not start until the keyboard shortcut is pressed again.
- `press_to_toggle` Recording will stop when the keyboard shortcut is pressed again. Recording will not start until the keyboard shortcut is pressed again.
- `hold_to_record` Recording will continue until the keyboard shortcut is released. Recording will not start until the keyboard shortcut is held down again.

You can change the keyboard shortcut (`activation_key`) and recording mode in the [Configuration Options](#configuration-options). While recording and transcribing, a small status window is displayed that shows the current stage of the process (but this can be turned off). Once the transcription is complete, the transcribed text will be automatically written to the active window.

The transcription can either be done locally through the [faster-whisper Python package](https://github.com/SYSTRAN/faster-whisper/) or through a request to [OpenAI's API](https://platform.openai.com/docs/guides/speech-to-text). By default, the app will use a local model, but you can change this in the [Configuration Options](#configuration-options). If you choose to use the API, you will need to either provide your OpenAI API key or change the base URL endpoint.

**Fun fact:** Almost the entirety of the initial release of the project was pair-programmed with [ChatGPT-4](https://openai.com/product/gpt-4) and [GitHub Copilot](https://github.com/features/copilot) using VS Code. Practically every line, including most of this README, was written by AI. After the initial prototype was finished, WhisperWriter was used to write a lot of the prompts as well!

## This fork: French streaming dictation on a CPU laptop

[Français](#français) · [English](#english)

### Français

Cette version vise un usage précis : dicter en français, en continu, sur un
portable sans GPU (Intel i5-10210U, 4 cœurs, 8 Go), avec du jargon technique.
Le texte s'écrit au fil de la parole, sans attendre la fin de la phrase.

#### Ce qui diffère d'upstream

- **Streaming réel** (`recording_mode: continuous`, `use_streaming: true`) : le
  micro reste ouvert, et l'algorithme LocalAgreement de
  [whisper_streaming](https://github.com/ufal/whisper_streaming) ne tape que les
  mots sur lesquels deux décodages successifs s'accordent.
- **Second moteur, Parakeet TDT 0.6B v3** (`engine: parakeet`), via
  [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) en int8. Whisper reste
  disponible (`engine: whisper`).
- **Hotwords** : le vocabulaire de `hotwords.txt` est favorisé pendant le
  décodage. C'est l'équivalent de l'`initial_prompt` de Whisper pour Parakeet.
- Correctifs de stabilité et de vitesse, détaillés ci-dessous.

#### Démarche

Le point de départ était une application qui gelait ou devenait très lente.
Chaque étape a été mesurée avant d'être retenue.

**1. Diagnostic à partir des journaux** (`journalctl --user`, 509 décodages réels)

- Le décodage était plus lent que la parole : 1,27 s de calcul par seconde
  d'audio. Le retard s'accumulait donc inévitablement.
- Le « gel » était en fait la vidange de ce retard après l'arrêt (F9).
- Des pics de 2 s à 23 s pour le même morceau venaient du repli en
  température de faster-whisper. Avec `best_of=5`, une passe ratée pouvait
  coûter jusqu'à 26 décodages.
- Whisper encode toujours une fenêtre de 30 s : 2,15 s de coût fixe par passe,
  même pour 0,7 s d'audio nouveau. Avec 8 threads, c'est pire (4,5 s) : on
  garde 4 threads.
- Le buffer glissant ne se coupait que sur un segment terminé, et une longue
  phrase française n'en produit souvent aucun.

**2. Premiers correctifs, sur Whisper**

- `best_of: 1` et trois températures au lieu de six : pics supprimés (pire
  passe 4,5 s au lieu de 23 s).
- `max_buffer_seconds` : plafond du buffer, coupé au dernier mot confirmé, sans
  jamais retaper un mot déjà écrit.
- Key listener : le clavier virtuel de dotool est ignoré, et les codes de
  touche inconnus ne font plus perdre un appui sur F9.
- Résultat : plus stable, mais toujours au rythme de la parole au mieux. La
  limite était le coût fixe de Whisper.

**3. Comparaison de trois moteurs** sur des enregistrements réels, avec le même
filtre de silence et la même horloge simulée que l'application :

| | Whisper small | SimulStreaming (hybride) | Parakeet v3 |
|---|---|---|---|
| Calcul / seconde d'audio | 0,93 à 1,35 | 1,23 | 0,5 à 0,7 |
| Retard médian | 8,6 à 19 s | 6,2 s | 3 à 4 s |

SimulStreaming (via WhisperLiveKit) garde l'encodeur rapide mais décode en
PyTorch : plus lent ici. Parakeet l'emporte, parce que son coût suit l'audio
réel au lieu d'une fenêtre fixe de 30 s.

**4. Intégration de Parakeet** (`src/parakeet_asr.py`). Le passage en streaming
d'un modèle hors ligne a demandé quatre règles, toutes tirées d'erreurs
observées :

- un mot se termine avec son dernier token, pas au début du mot suivant (sinon
  il s'étire sur un silence et le plafond coupe la phrase suivante) ;
- la ponctuation ne repousse jamais la fin d'un mot, parce que le modèle peut
  poser le « . » plusieurs secondes plus tard ;
- 0,5 s de silence entoure chaque fenêtre, sans quoi une fenêtre qui s'arrête
  net peut rendre un texte vide ;
- LocalAgreement compare les mots sans tenir compte de la casse ni de la
  ponctuation, ce qui supprime des doublons comme « une. une ».

**5. Jargon.** Deux correcteurs placés après la transcription ont été testés et
écartés :

- un petit LLM (Qwen2.5 1,5B : invente des phrases ; 3B : juste, mais 5 à 11 s
  par phrase) ;
- un modèle de ponctuation seule (rapide, mais 2 Go de RAM et quelques
  erreurs).

La solution retenue agit pendant le décodage : les hotwords de sherpa-onnx,
avec le tokenizer de NVIDIA. Un biais de 2,0 corrige Alyra, TradFi, dApp,
Anthropic et Hermes. À 3,0, le modèle invente des sigles au début des sessions.
Les sigles courts (MRN, IA) sont donc limités à 1,0.

#### Installation de Parakeet

```bash
pip install -r requirements.txt   # ajoute sherpa-onnx
mkdir -p models && cd models
curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
tar xjf sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
# tokenizer, requis pour les hotwords (bpe.vocab est généré au premier lancement)
curl -L -o sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8/tokenizer.json \
  https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/resolve/main/tokenizer.json
```

Créez ensuite `hotwords.txt` à la racine (ignoré par git), un terme par ligne.
Un score optionnel se met en fin de ligne :

```text
Claude Code
Alyra
MRN :1.0
```

#### Troisième moteur : TinyASR

[TinyASR](https://github.com/dkaraush/tinyasr) (Telegram, Rust, int4) remplace
Parakeet quand la mémoire ou le processeur manquent. Mesuré le 30/12/2026 sur
le même portable, déjà chargé par d'autres programmes, avec la boucle de
l'application rejouée sur 12 enregistrements réels (463 s) :

| | Parakeet v3 int8, 4 fils | TinyASR, 2 fils |
|---|---|---|
| Retard médian / 9 mots sur 10 | 7,0 s / 19,3 s | 2,1 s / 3,6 s |
| Processeur par seconde de son | 4,35 s | 1,35 s |
| Pic mémoire du moteur | 1 338 Mo | 155 Mo |

En français, les textes se valent (environ 1 % de mots faux de part et d'autre,
jugés à la main). TinyASR ponctue mieux. Il ne transcrit qu'une langue à la
fois : une phrase en anglais dictée au milieu du français est perdue ou déformée.

```bash
scripts/tinyasr/build.sh   # demande git, curl et cargo
```

Puis, dans la configuration : `engine: tinyasr`, `cpu_threads: 2`,
`min_chunk_seconds: 1.0`, `buffer_trimming_seconds: 6`, `max_buffer_seconds: 12`.

**Vocabulaire.** « Add a Word... », dans le menu de l'icône, ajoute un terme à
`hotwords.txt` et, au besoin, une correction `entendu = écrit` à
`corrections.txt`. Avec TinyASR, les deux servent dès la dictée suivante, sans
redémarrage ; Parakeet lit `hotwords.txt` au démarrage et ignore les
corrections. 171 termes ont été essayés sans ralentissement. Évitez les termes
qui sonnent comme un mot courant : « Dune » a transformé un « d'une ».

#### Dicter la mise en forme, retrouver et nettoyer un texte

- **Commandes parlées** : « ouvre / ferme les guillemets », « ouvre / ferme la
  parenthèse », « point d'interrogation », « point d'exclamation ». Avec
  `newline_key: ctrl+j`, aussi « à la ligne » et « nouveau paragraphe » : Ctrl+J
  dans un terminal, où Maj+Entrée peut envoyer le message, et Maj+Entrée
  (`newline_key_elsewhere`) ailleurs. La fenêtre active est reconnue par
  l'accessibilité de GNOME ; le presse-papiers n'est jamais touché.
- **Textes types** : une ligne `phrase dite = texte tapé` par texte dans
  `snippets.txt` (ignoré par git), relu à chaque dictée.
- **Mots doublés** : « dans une une page » perd son doublon (petits mots
  seulement). Rejouées sur 1 010 dictées réelles, ces règles en ont modifié 10,
  toutes à raison.
- **Dictées récentes** : le menu de l'icône recopie l'une des dix dernières,
  gardées en mémoire vive seulement.
- **Nettoyage à la demande** : `cleanup_key` ou le menu relit la dernière dictée
  avec un petit modèle local et copie le résultat, à coller. Il faut
  `llama-server` ([llama.cpp](https://github.com/ggml-org/llama.cpp)) et
  [Talksify 0.8B](https://huggingface.co/garret2k2/talksify-qwen35-0.8b-gguf)
  (630 Mo). Comptez une dizaine de secondes et 850 Mo pendant ce temps, rendus
  ensuite. Il ponctue et retire les faux départs ; il lui arrive de perdre un
  mot, relisez.
- **Micro endormi** : Linux met le micro en veille au repos et perd environ une
  demi-seconde de son au réveil. La fenêtre affiche « Wait... », puis
  « Listening... » quand le son arrive.

#### Nouvelles options

| Option | Rôle | Valeur retenue |
|---|---|---|
| `local.engine` | `whisper`, `parakeet` ou `tinyasr` ; seul le moteur choisi est chargé | `parakeet` |
| `local.parakeet_model_dir` | dossier du modèle | `models/sherpa-onnx-…` |
| `local.parakeet_hotwords_file` | vocabulaire à favoriser ; vide = pas de biais | `hotwords.txt` |
| `local.parakeet_hotwords_score` | force du biais | `2.0` |
| `local.best_of` | candidats par repli de température (Whisper) | `1` |
| `post.spoken_commands` / `newline_key` / `snippets_file` | commandes parlées, touche du saut de ligne, textes types | `true` / vide / `snippets.txt` |
| `post.cleanup_key` / `cleanup_server` / `cleanup_model` | nettoyage à la demande | vides |
| `recording.save_dictations_dir` | garde son et texte des dictées, pour un banc de mesure ; vide = rien n'est gardé | vide |
| `recording.max_buffer_seconds` | plafond du buffer glissant | `20` |
| `recording.min_chunk_seconds` / `buffer_trimming_seconds` | cadence et découpe, réglées pour Parakeet | `2.0` / `10` |

Avec `engine: whisper`, revenez à `min_chunk_seconds: 3.0`,
`buffer_trimming_seconds: 5` et `max_buffer_seconds: 12`.

#### Limites connues

- Un doublon occasionnel aux jonctions entre fenêtres, surtout en début de
  session.
- Les noms composés collés sortent parfois en deux mots (« Whisper Writer »).
- `scripts/test_streaming_asr.py` teste la mécanique (21 vérifications), pas la
  qualité de transcription.
- Le micro peut se bloquer (flux arrêté, ou signal mort). Les journaux
  `Audio stall` et `level` de l'application et la sonde de `debug-tools/`
  permettent de distinguer les deux cas. `debug-tools/README.md` explique
  comment lancer la sonde.

### English

This version targets one use case: continuous French dictation on a laptop with
no GPU (Intel i5-10210U, 4 cores, 8 GB), with technical jargon. Text is typed
as you speak, without waiting for the end of the sentence.

#### What differs from upstream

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

#### Approach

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

#### Installing Parakeet

```bash
pip install -r requirements.txt   # adds sherpa-onnx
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

#### Third engine: TinyASR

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
TinyASR punctuates better. It transcribes one language at a time: an English
sentence spoken in the middle of French is lost or garbled.

```bash
scripts/tinyasr/build.sh   # needs git, curl and cargo
```

Then set `engine: tinyasr`, `cpu_threads: 2`, `min_chunk_seconds: 1.0`,
`buffer_trimming_seconds: 6` and `max_buffer_seconds: 12`.

**Vocabulary.** "Add a Word...", in the tray menu, adds a term to `hotwords.txt`
and, if needed, a `heard = written` correction to `corrections.txt`. With
TinyASR both apply from the next dictation on, without a restart; Parakeet reads
`hotwords.txt` at startup and ignores corrections. 171 terms were tried with no
slowdown. Avoid terms that sound like a common word: "Dune" broke a "d'une".

#### Dictating layout, finding a text again, cleaning it

- **Spoken commands** (French): "ouvre / ferme les guillemets", "ouvre / ferme
  la parenthèse", "point d'interrogation", "point d'exclamation". With
  `newline_key: ctrl+j`, also "à la ligne" and "nouveau paragraphe": Ctrl+J in a
  terminal, where Shift+Enter may send the message, and Shift+Enter
  (`newline_key_elsewhere`) in other windows. The focused window is told by
  GNOME accessibility; the clipboard is never touched.
- **Snippets**: one `spoken phrase = typed text` line each in `snippets.txt`
  (git-ignored), re-read at each dictation.
- **Doubled words**: "dans une une page" loses its double (small words only).
  Replayed over 1,010 real dictations, these rules changed 10, all rightly.
- **Recent dictations**: the tray menu copies any of the last ten, kept in
  memory only.
- **Cleaning on demand**: `cleanup_key` or the menu runs the last dictation
  through a small local model and copies the result, ready to paste. It needs
  `llama-server` ([llama.cpp](https://github.com/ggml-org/llama.cpp)) and
  [Talksify 0.8B](https://huggingface.co/garret2k2/talksify-qwen35-0.8b-gguf)
  (630 MB). Allow some ten seconds and 850 MB meanwhile, given back afterwards.
  It punctuates and drops false starts; it can lose a word, so read it over.
- **Sleeping microphone**: Linux suspends an idle microphone and loses about
  half a second of sound waking it up. The window shows "Wait...", then
  "Listening..." once sound arrives.

#### Benchmark on your own dictations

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

#### New options

| Option | Purpose | Chosen value |
|---|---|---|
| `local.engine` | `whisper`, `parakeet` or `tinyasr`; only the chosen engine is loaded | `parakeet` |
| `local.parakeet_model_dir` | model folder | `models/sherpa-onnx-…` |
| `local.parakeet_hotwords_file` | vocabulary to favour; empty = no bias | `hotwords.txt` |
| `local.parakeet_hotwords_score` | bias strength | `2.0` |
| `local.best_of` | candidates per temperature fallback (Whisper) | `1` |
| `post.spoken_commands` / `newline_key` / `snippets_file` | spoken commands, line break key, snippets | `true` / empty / `snippets.txt` |
| `post.cleanup_key` / `cleanup_server` / `cleanup_model` | cleaning on demand | empty |
| `recording.save_dictations_dir` | keeps the sound and text of dictations, for a benchmark; empty = nothing is kept | empty |
| `recording.max_buffer_seconds` | rolling buffer ceiling | `20` |
| `recording.min_chunk_seconds` / `buffer_trimming_seconds` | cadence and trimming, tuned for Parakeet | `2.0` / `10` |

With `engine: whisper`, go back to `min_chunk_seconds: 3.0`,
`buffer_trimming_seconds: 5` and `max_buffer_seconds: 12`.

#### Known limitations

- An occasional duplicate at window joins, mostly at session start.
- Glued compound names sometimes come out as two words ("Whisper Writer").
- `scripts/test_streaming_asr.py` checks the mechanics (21 checks), not
  transcription quality.
- The microphone can lock up (stream stopped, or dead signal). The app's
  `Audio stall` and `level` log lines and the probe in `debug-tools/` tell the
  two cases apart. `debug-tools/README.md` explains how to run the probe.

## Getting Started

### Prerequisites
Before you can run this app, you'll need to have the following software installed:

- Git: [https://git-scm.com/downloads](https://git-scm.com/downloads)
- Python `3.11`: [https://www.python.org/downloads/](https://www.python.org/downloads/)

If you want to run `faster-whisper` on your GPU, you'll also need to install the following NVIDIA libraries:

- [cuBLAS for CUDA 12](https://developer.nvidia.com/cublas)
- [cuDNN 8 for CUDA 12](https://developer.nvidia.com/cudnn)

<details>
<summary>More information on GPU execution</summary>

The below was taken directly from the [`faster-whisper` README](https://github.com/SYSTRAN/faster-whisper?tab=readme-ov-file#gpu):

**Note:** The latest versions of `ctranslate2` support CUDA 12 only. For CUDA 11, the current workaround is downgrading to the `3.24.0` version of `ctranslate2` (This can be done with `pip install --force-reinsall ctranslate2==3.24.0`).

There are multiple ways to install the NVIDIA libraries mentioned above. The recommended way is described in the official NVIDIA documentation, but we also suggest other installation methods below.

#### Use Docker

The libraries (cuBLAS, cuDNN) are installed in these official NVIDIA CUDA Docker images: `nvidia/cuda:12.0.0-runtime-ubuntu20.04` or `nvidia/cuda:12.0.0-runtime-ubuntu22.04`.

#### Install with `pip` (Linux only)

On Linux these libraries can be installed with `pip`. Note that `LD_LIBRARY_PATH` must be set before launching Python.

```bash
pip install nvidia-cublas-cu12 nvidia-cudnn-cu12

export LD_LIBRARY_PATH=`python3 -c 'import os; import nvidia.cublas.lib; import nvidia.cudnn.lib; print(os.path.dirname(nvidia.cublas.lib.__file__) + ":" + os.path.dirname(nvidia.cudnn.lib.__file__))'`
```

**Note**: Version 9+ of `nvidia-cudnn-cu12` appears to cause issues due its reliance on cuDNN 9 (Faster-Whisper does not currently support cuDNN 9). Ensure your version of the Python package is for cuDNN 8.

#### Download the libraries from Purfview's repository (Windows & Linux)

Purfview's [whisper-standalone-win](https://github.com/Purfview/whisper-standalone-win) provides the required NVIDIA libraries for Windows & Linux in a [single archive](https://github.com/Purfview/whisper-standalone-win/releases/tag/libs). Decompress the archive and place the libraries in a directory included in the `PATH`.

</details>

### Installation
To set up and run the project, follow these steps:

#### 1. Clone the repository:

```
git clone https://github.com/savbell/whisper-writer
cd whisper-writer
```

#### 2. Create a virtual environment and activate it:

```
python -m venv venv

# For Linux and macOS:
source venv/bin/activate

# For Windows:
venv\Scripts\activate
```

#### 3. Install the required packages:

```
pip install -r requirements.txt
```

#### 4. Run the Python code:

```
python run.py
```

#### 5. Configure and start WhisperWriter:
On first run, a Settings window should appear. Once configured and saved, another window will open. Press "Start" to activate the keyboard listener. Press the activation key (`ctrl+shift+space` by default) to start recording and transcribing to the active window.

### Configuration Options

WhisperWriter uses a configuration file to customize its behaviour. To set up the configuration, open the Settings window:

<p align="center">
    <img src="./assets/ww-settings-demo.gif" alt="WhisperWriter Settings window demo gif" width="350" height="350">
</p>

#### Model Options
- `use_api`: Toggle to choose whether to use the OpenAI API or a local Whisper model for transcription. (Default: `false`)
- `common`: Options common to both API and local models.
  - `language`: The language code for the transcription in [ISO-639-1 format](https://en.wikipedia.org/wiki/List_of_ISO_639_language_codes). (Default: `null`)
  - `temperature`: Controls the randomness of the transcription output. Lower values make the output more focused and deterministic. (Default: `0.0`)
  - `initial_prompt`: A string used as an initial prompt to condition the transcription. More info: [OpenAI Prompting Guide](https://platform.openai.com/docs/guides/speech-to-text/prompting). (Default: `null`)

- `api`: Configuration options for the OpenAI API. See the [OpenAI API documentation](https://platform.openai.com/docs/api-reference/audio/create?lang=python) for more information.
  - `model`: The model to use for transcription. Currently, only `whisper-1` is available. (Default: `whisper-1`)
  - `base_url`: The base URL for the API. Can be changed to use a local API endpoint, such as [LocalAI](https://localai.io/). (Default: `https://api.openai.com/v1`)
  - `api_key`: Your API key for the OpenAI API. Required for non-local API usage. (Default: `null`)

- `local`: Configuration options for the local Whisper model.
  - `model`: The model to use for transcription. The larger models provide better accuracy but are slower. See [available models and languages](https://github.com/openai/whisper?tab=readme-ov-file#available-models-and-languages). (Default: `base`)
  - `device`: The device to run the local Whisper model on. Use `cuda` for NVIDIA GPUs, `cpu` for CPU-only processing, or `auto` to let the system automatically choose the best available device. (Default: `auto`)
  - `compute_type`: The compute type to use for the local Whisper model. [More information on quantization here](https://opennmt.net/CTranslate2/quantization.html). (Default: `default`)
  - `condition_on_previous_text`: Set to `true` to use the previously transcribed text as a prompt for the next transcription request. (Default: `true`)
  - `vad_filter`: Set to `true` to use [a voice activity detection (VAD) filter](https://github.com/snakers4/silero-vad) to remove silence from the recording. (Default: `false`)
  - `model_path`: The path to the local Whisper model. If not specified, the default model will be downloaded. (Default: `null`)

#### Recording Options
- `activation_key`: The keyboard shortcut to activate the recording and transcribing process. Separate keys with a `+`. (Default: `ctrl+shift+space`)
- `input_backend`: The input backend to use for detecting key presses. `auto` will try to use the best available backend. (Default: `auto`)
- `recording_mode`: The recording mode to use. Options include `continuous` (auto-restart recording after pause in speech until activation key is pressed again), `voice_activity_detection` (stop recording after pause in speech), `press_to_toggle` (stop recording when activation key is pressed again), `hold_to_record` (stop recording when activation key is released). (Default: `continuous`)
- `sound_device`: The numeric index of the sound device to use for recording. To find device numbers, run `python -m sounddevice`. (Default: `null`)
- `sample_rate`: The sample rate in Hz to use for recording. (Default: `16000`)
- `silence_duration`: The duration in milliseconds to wait for silence before stopping the recording. (Default: `900`)
- `min_duration`: The minimum duration in milliseconds for a recording to be processed. Recordings shorter than this will be discarded. (Default: `100`)

#### Post-processing Options
- `writing_key_press_delay`: The delay in seconds between each key press when writing the transcribed text. (Default: `0.005`)
- `remove_trailing_period`: Set to `true` to remove the trailing period from the transcribed text. (Default: `false`)
- `add_trailing_space`: Set to `true` to add a space to the end of the transcribed text. (Default: `true`)
- `remove_capitalization`: Set to `true` to convert the transcribed text to lowercase. (Default: `false`)
- `input_method`: The method to use for simulating keyboard input. (Default: `pynput`)

#### Miscellaneous Options
- `print_to_terminal`: Set to `true` to print the script status and transcribed text to the terminal. (Default: `true`)
- `hide_status_window`: Set to `true` to hide the status window during operation. (Default: `false`)
- `noise_on_completion`: Set to `true` to play a noise after the transcription has been typed out. (Default: `false`)

If any of the configuration options are invalid or not provided, the program will use the default values.

## Known Issues

You can see all reported issues and their current status in our [Issue Tracker](https://github.com/savbell/whisper-writer/issues). If you encounter a problem, please [open a new issue](https://github.com/savbell/whisper-writer/issues/new) with a detailed description and reproduction steps, if possible.

## Roadmap
Below are features I am planning to add in the near future:
- [x] Restructuring configuration options to reduce redundancy
- [x] Update to use the latest version of the OpenAI API
- [ ] Additional post-processing options:
  - [ ] Simple word replacement (e.g. "gonna" -> "going to" or "smiley face" -> "😊")
  - [ ] Using GPT for instructional post-processing
- [x] Updating GUI
- [ ] Creating standalone executable file

Below are features not currently planned:
- [ ] Pipelining audio files

Implemented features can be found in the [CHANGELOG](CHANGELOG.md).

## Contributing

Contributions are welcome! I created this project for my own personal use and didn't expect it to get much attention, so I haven't put much effort into testing or making it easy for others to contribute. If you have ideas or suggestions, feel free to [open a pull request](https://github.com/savbell/whisper-writer/pulls) or [create a new issue](https://github.com/savbell/whisper-writer/issues/new). I'll do my best to review and respond as time allows.

## Credits

- [OpenAI](https://openai.com/) for creating the Whisper model and providing the API. Plus [ChatGPT](https://chat.openai.com/), which was used to write a lot of the initial code for this project.
- [Guillaume Klein](https://github.com/guillaumekln) for creating the [faster-whisper Python package](https://github.com/SYSTRAN/faster-whisper).
- All of our [contributors](https://github.com/savbell/whisper-writer/graphs/contributors)!

## License

This project is licensed under the GNU General Public License. See the [LICENSE](LICENSE) file for details.
