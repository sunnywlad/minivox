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
| 🧑 **Agreement** | *Je suis content* or *contente*: you choose |
| 🔀 **English inside French** | *J'ai relu et I think we should start over* is written as you said it |
| 📖 **Your words** | Names, corrections, and short phrases that write long texts |
| 🗣️ **Voice formatting** | *À la ligne*, *ouvre les guillemets*... |

## Speed

On a 2019 laptop (Intel i5-10210U, 8 GB of RAM, no graphics card):

| Delay behind the voice | Wrong words | Memory | Disk |
|---|---|---|---|
| 1.5 s | 4.5 % | 300 MB | 390 MB |

<sub>Delay: median over three long dictations. Wrong words: 11 of 244, one speaker. Without English inside French: 65 MB less memory. [How it was measured](docs/design.md)</sub>

## Install

### Windows

Download [MiniVox-Setup.exe](https://github.com/sunnywlad/minivox/releases/latest/download/MiniVox-Setup.exe),
open it, then start MiniVox from the Start menu. The program is not signed: if Windows warns you,
click *More info*, then *Run anyway*.

### Linux

x86-64, Python 3.11 or later. On Debian or Ubuntu:

```bash
sudo apt install gcc python3-dev python3-venv libportaudio2
git clone https://github.com/sunnywlad/minivox
cd minivox
./install.sh
```

The script tells you if something is missing, such as [dotool](https://git.sr.ht/~geb/dotool),
which does the typing.

## Use

Press `F9` to start dictating, and again to stop. A soft sound tells you the text is final. The key
can be changed in the settings. Drag the small pill wherever you like: it comes back there next time.

<p align="center"><img src="assets/settings.png" width="520" alt="The settings window"></p>

## Good to know

| | |
|---|---|
| **Systems** | Used daily on Ubuntu, GNOME, Wayland. On 64-bit Windows, tried by automatic checks, not yet in daily use. No Mac version |
| **Languages** | French, with English passages of a few words or more. For a lone English word, use *My words*. To dictate in French only, set *Second language* to *None*. [Other engines](docs/design.md) cover more, but are heavier |

## Credits

A fork of [WhisperWriter](https://github.com/savbell/whisper-writer) by savbell.

| Project | Role | Licence |
|---|---|---|
| [TinyASR](https://github.com/dkaraush/tinyasr) | Speech recognition | Apache 2.0 |
| [whisper_streaming](https://github.com/ufal/whisper_streaming) | Live decoding method | MIT |
| [Grammalecte](https://grammalecte.net) | French word list, for agreement | MPL 2.0 |

## Licence

[GPL v3](LICENSE)
