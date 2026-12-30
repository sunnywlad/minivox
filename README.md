<p align="center"><img src="assets/logo.svg" width="88" alt=""></p>
<h1 align="center">MiniVox</h1>
<p align="center">Live French voice dictation for small computers. No GPU, no cloud.</p>
<p align="center"><b>English</b> · <a href="README.fr.md">Français</a></p>
<p align="center"><img src="assets/demo.gif" width="640" alt="Text appearing in a window while a pill follows the voice"></p>

## Features

| | |
|---|---|
| ⌨️ **Live typing** | Words appear in any application while you speak |
| 🔒 **Private** | Nothing leaves your computer |
| ⏸️ **Pauses** | The sentence closes when you stop, and reopens if you go on |
| ✨ **Correction** | One key punctuates the last dictation, fixes its grammar and drops false starts |
| 🧑 **Agreement** | *Je suis content* or *contente*: you choose |
| 📖 **Your words** | Names, corrections, and short phrases that write long texts |
| 🗣️ **Voice formatting** | *À la ligne*, *ouvre les guillemets*... |

## Speed

On a 2019 laptop (Intel i5-10210U, 8 GB of RAM, no graphics card):

| Delay behind the voice | Wrong words | Memory | Disk |
|---|---|---|---|
| 1.5 s | 4.5 % | 220 MB | 350 MB |

<sub>Delay: median over three long dictations. Wrong words: 11 of 244, one speaker. [How it was measured](docs/design.md)</sub>

## Install

Linux, x86-64, Python 3.11 or later. On Debian or Ubuntu:

```bash
sudo apt install gcc python3-dev python3-venv libportaudio2
git clone https://github.com/sunnywlad/minivox
cd minivox
./install.sh
```

Add `--with-correction` for the correction key (740 MB more). The script tells you if something
is missing, such as [dotool](https://git.sr.ht/~geb/dotool), which does the typing.

## Use

| Key | Action |
|---|---|
| `F9` | Start or stop dictating |
| `F8` | Correct the last dictation; again to undo |

Both keys can be changed in the settings.

<p align="center"><img src="assets/settings.png" width="520" alt="The settings window"></p>

## Good to know

| | |
|---|---|
| **Systems** | Used daily on Ubuntu, GNOME, Wayland. Others are untested |
| **Languages** | French by default. [Other engines](docs/design.md) cover more, but are heavier |
| **Correction** | It can lose a word: read the text over |

## Credits

A fork of [WhisperWriter](https://github.com/savbell/whisper-writer) by savbell.

| Project | Role | Licence |
|---|---|---|
| [TinyASR](https://github.com/dkaraush/tinyasr) | Speech recognition | Apache 2.0 |
| [whisper_streaming](https://github.com/ufal/whisper_streaming) | Live decoding method | MIT |
| [Talksify](https://huggingface.co/garret2k2/talksify-qwen35-0.8b-gguf) | Correction model | Apache 2.0 |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | Runs the correction model | MIT |
| [Grammalecte](https://grammalecte.net) | French grammar and dictionary | GPL v3, MPL 2.0 |

## Licence

[GPL v3](LICENSE)
