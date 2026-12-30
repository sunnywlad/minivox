<p align="center"><img src="assets/logo.svg" width="88" alt=""></p>
<h1 align="center">MiniVox</h1>
<p align="center">Live voice dictation in French for small computers.<br>
No GPU, no account: nothing you say leaves the machine.</p>
<p align="center"><a href="README.fr.md">Français</a></p>

<p align="center"><img src="assets/demo.gif" width="640" alt="Text appearing in a window while a pill follows the voice"></p>

<p align="center"><sub>Three real dictations, replayed at their real speed on a 2019 laptop
(Intel i5-10210U, 8 GB, no graphics card).</sub></p>

Press **F9**, speak, press **F9** again. The words are typed into whatever window you
are using, about a second and a half behind your voice.

## What it does

- **Types while you speak**, in any application, without touching your clipboard.
- **Takes little room**: about 350 MB on disk and 220 MB of memory.
- **Handles pauses.** Stop to think: the sentence is closed. Go on: it is reopened.
- **Corrects in place.** F8 has a small local model punctuate the last dictation and drop
  its false starts. F8 again brings the first text back.
- **Agrees with you.** "Je suis content" or "contente": you choose, the engine cannot hear it.
- **Learns your words**: names to recognise, corrections, and short phrases that write long texts.
- **Formats by voice**: "à la ligne", "ouvre les guillemets", "ferme la parenthèse"...
- **Tells you when the microphone is muted or lost**, before you have spoken for nothing.

<p align="center"><img src="assets/settings.png" width="560" alt="The settings window"></p>

## Install on Linux

```bash
git clone https://github.com/sunnywlad/minivox
cd minivox
./install.sh                     # or: ./install.sh --with-correction
```

`--with-correction` adds the 660 MB model behind F8. The script needs Python 3.11 or later
and an x86-64 processor. It asks for no root access, and says what is still missing at the
end: usually [dotool](https://git.sr.ht/~geb/dotool), which does the typing, and the right to
hear the dictation key. Then open MiniVox from the applications menu.

It is used every day on Ubuntu with GNOME and Wayland. Other desktops and Windows should
work, as they did with the original application, but are not tested.

## Limits

- One language at a time, French by default. An English sentence in the middle of a French
  dictation comes out garbled; English *terms* can be added to your words.
- "F8" can lose a word: read the text over.
- To dictate in other languages, [choose another engine](docs/design.md): Whisper or Parakeet,
  heavier and slower.

## How it works

The microphone stays open and [TinyASR](https://github.com/dkaraush/tinyasr) decodes the last
seconds again and again. A word is typed once two decodings agree on it, a method taken from
[whisper_streaming](https://github.com/ufal/whisper_streaming). Every choice was measured on
real dictations: see [design and measurements](docs/design.md).

```bash
venv/bin/python scripts/test_streaming_asr.py   # the dictation loop
venv/bin/python scripts/test_ui.py              # the interface
venv/bin/python scripts/bench.py --help         # speed and accuracy on your own recordings
```

## Credits and licence

MiniVox is a fork of [WhisperWriter](https://github.com/savbell/whisper-writer) by savbell and
its contributors, under the same licence, the [GPL v3](LICENSE). It builds on
[TinyASR](https://github.com/dkaraush/tinyasr) (Apache 2.0),
[whisper_streaming](https://github.com/ufal/whisper_streaming) (MIT),
[Talksify](https://huggingface.co/garret2k2/talksify-qwen35-0.8b-gguf) (Apache 2.0),
[llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT) and the
[Grammalecte](https://grammalecte.net) dictionary (MPL 2.0).
