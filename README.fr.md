<p align="center"><img src="assets/logo.svg" width="88" alt=""></p>
<h1 align="center">MiniVox</h1>
<p align="center">La dictée vocale en direct, en français, pour petits ordinateurs. Sans carte graphique ni cloud.</p>
<p align="center"><a href="README.md">English</a> · <b>Français</b></p>
<p align="center"><img src="assets/demo.gif" width="640" alt="Le texte s'écrit dans une fenêtre pendant qu'une pastille suit la voix"></p>

## Fonctions

| | |
|---|---|
| ⌨️ **En direct** | Les mots s'écrivent dans toute application pendant que vous parlez |
| 🔒 **Privé** | Rien ne quitte votre ordinateur |
| ⏸️ **Pauses** | La phrase se ferme quand vous vous arrêtez, et se rouvre si vous continuez |
| ✨ **Correction** | Une touche ponctue la dernière dictée, corrige sa grammaire et retire les faux départs |
| 🧑 **Accord** | *Je suis content* ou *contente* : vous choisissez |
| 📖 **Vos mots** | Noms, corrections, et phrases courtes qui en écrivent de longues |
| 🗣️ **Mise en forme à la voix** | *À la ligne*, *ouvre les guillemets*... |

## Vitesse

Sur un portable de 2019 (Intel i5-10210U, 8 Go de mémoire, sans carte graphique) :

| Retard sur la voix | Mots faux | Mémoire | Disque |
|---|---|---|---|
| 1,5 s | 4,5 % | 220 Mo | 350 Mo |

<sub>Retard : médiane sur trois longues dictées. Mots faux : 11 sur 244, une seule voix. [Comment c'est mesuré](docs/conception.md)</sub>

## Installer

Linux, x86-64, Python 3.11 ou plus récent. Sous Debian ou Ubuntu :

```bash
sudo apt install gcc python3-dev python3-venv libportaudio2
git clone https://github.com/sunnywlad/minivox
cd minivox
./install.sh
```

Ajoutez `--with-correction` pour la touche de correction (740 Mo de plus). Le script signale ce qui
manque, comme [dotool](https://git.sr.ht/~geb/dotool), qui tape le texte.

## Utiliser

| Touche | Action |
|---|---|
| `F9` | Commencer ou arrêter la dictée |
| `F8` | Corriger la dernière dictée ; de nouveau, pour annuler |

Les deux touches se changent dans les réglages.

## À savoir

| | |
|---|---|
| **Systèmes** | Utilisé chaque jour sous Ubuntu, GNOME, Wayland. Les autres ne sont pas testés |
| **Langues** | Le français par défaut. [D'autres moteurs](docs/conception.md) en couvrent plus, mais pèsent davantage |
| **Correction** | Elle peut perdre un mot : relisez |

## Crédits et licence

Issu de [WhisperWriter](https://github.com/savbell/whisper-writer), de savbell, sous [GPL v3](LICENSE).
Les autres projets sont cités dans le [README anglais](README.md#credits).
