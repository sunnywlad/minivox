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
| 🧑 **Accord** | *Je suis content* ou *contente* : vous choisissez |
| 🔀 **L'anglais dans le français** | *J'ai relu et I think we should start over* s'écrit comme vous l'avez dit |
| 📖 **Vos mots** | Noms, corrections, et phrases courtes qui en écrivent de longues |
| 🗣️ **Mise en forme à la voix** | *À la ligne*, *ouvre les guillemets*... |

## Vitesse

Sur un portable de 2019 (Intel i5-10210U, 8 Go de mémoire, sans carte graphique) :

| Retard sur la voix | Mots faux | Mémoire | Disque |
|---|---|---|---|
| 1,5 s | 4,5 % | 300 Mo | 390 Mo |

<sub>Retard : médiane sur trois longues dictées. Mots faux : 11 sur 244, une seule voix. Sans l'anglais dans le français : 65 Mo de mémoire en moins. [Comment c'est mesuré](docs/conception.md)</sub>

## Installer

### Windows

Téléchargez [MiniVox-Setup.exe](https://github.com/sunnywlad/minivox/releases/latest/download/MiniVox-Setup.exe),
ouvrez-le, puis lancez MiniVox depuis le menu Démarrer. Le programme n'est pas signé : si Windows
vous avertit, cliquez sur *Informations complémentaires*, puis sur *Exécuter quand même*.

### Linux

x86-64, Python 3.11 ou plus récent. Sous Debian ou Ubuntu :

```bash
sudo apt install gcc python3-dev python3-venv libportaudio2
git clone https://github.com/sunnywlad/minivox
cd minivox
./install.sh
```

Le script signale ce qui manque, comme [dotool](https://git.sr.ht/~geb/dotool), qui tape le texte.

## Utiliser

Appuyez sur `F9` pour dicter, puis de nouveau pour arrêter. Un son discret annonce que le texte est
définitif. La touche se change dans les réglages. Glissez la petite pastille où vous voulez : elle y
revient la fois suivante.

## À savoir

| | |
|---|---|
| **Systèmes** | Utilisé chaque jour sous Ubuntu, GNOME, Wayland. Sous Windows 64 bits, essayé par des contrôles automatiques, pas encore au quotidien. Pas de version Mac |
| **Langues** | Le français, avec des passages anglais de quelques mots ou plus. Pour un mot anglais isolé, voir *Mes mots*. Pour ne dicter qu'en français, réglez *Seconde langue* sur *Aucune*. [D'autres moteurs](docs/conception.md) en couvrent plus, mais pèsent davantage |

## Crédits et licence

Issu de [WhisperWriter](https://github.com/savbell/whisper-writer), de savbell, sous [GPL v3](LICENSE).
Les autres projets sont cités dans le [README anglais](README.md#credits).
