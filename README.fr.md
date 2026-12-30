<p align="center"><img src="assets/logo.svg" width="88" alt=""></p>
<h1 align="center">MiniVox</h1>
<p align="center">La dictée vocale en français, au fil de la parole, sur un petit ordinateur.<br>
Ni carte graphique ni compte : rien de ce que vous dites ne quitte la machine.</p>
<p align="center"><a href="README.md">English</a></p>

<p align="center"><img src="assets/demo.gif" width="640" alt="Le texte s'écrit dans une fenêtre pendant qu'une pastille suit la voix"></p>

<p align="center"><sub>Trois vraies dictées, rejouées à leur vitesse réelle sur un portable de 2019
(Intel i5-10210U, 8 Go, sans carte graphique).</sub></p>

Appuyez sur **F9**, parlez, appuyez de nouveau sur **F9**. Les mots s'écrivent dans la fenêtre
en cours, environ une seconde et demie après votre voix.

## Ce qu'il fait

- **Il écrit pendant que vous parlez**, dans toute application, sans toucher au presse-papiers.
- **Il prend peu de place** : environ 350 Mo sur le disque et 220 Mo de mémoire.
- **Il gère les pauses.** Vous réfléchissez : la phrase se ferme. Vous continuez : elle se rouvre.
- **Il corrige sur place.** Avec F8, un petit modèle local ponctue la dernière dictée et retire
  les faux départs. F8 de nouveau remet le premier texte.
- **Il vous accorde.** « Je suis content » ou « contente » : vous choisissez, l'oreille ne suffit pas.
- **Il apprend vos mots** : noms à reconnaître, corrections, phrases courtes qui en écrivent de longues.
- **Il met en forme à la voix** : « à la ligne », « ouvre les guillemets », « ferme la parenthèse »...
- **Il prévient quand le micro est muet ou perdu**, avant que vous ayez parlé pour rien.

## Installer sous Linux

```bash
git clone https://github.com/sunnywlad/minivox
cd minivox
./install.sh                     # ou : ./install.sh --with-correction
```

`--with-correction` ajoute le modèle de F8, 660 Mo. Il faut Python 3.11 ou plus récent et un
processeur x86-64. Le script ne demande aucun droit d'administrateur et dit à la fin ce qui manque
encore : le plus souvent [dotool](https://git.sr.ht/~geb/dotool), qui tape le texte, et le droit
d'entendre la touche de dictée. Ouvrez ensuite MiniVox depuis le menu des applications.

Il sert tous les jours sous Ubuntu, avec GNOME et Wayland. Les autres bureaux et Windows devraient
fonctionner, comme avec l'application d'origine, mais ne sont pas testés.

## Limites

- Une seule langue à la fois, le français par défaut. Une phrase en anglais au milieu d'une dictée
  sort déformée ; des *termes* anglais peuvent rejoindre vos mots.
- F8 peut perdre un mot : relisez.
- Pour d'autres langues, [un autre moteur](docs/conception.md) est possible, Whisper ou Parakeet,
  plus lourd et plus lent.

## Comment ça marche

Le micro reste ouvert et [TinyASR](https://github.com/dkaraush/tinyasr) décode sans cesse les dernières
secondes. Un mot s'écrit quand deux décodages s'accordent, une méthode reprise de
[whisper_streaming](https://github.com/ufal/whisper_streaming). Chaque choix a été mesuré sur de vraies
dictées : voir [conception et mesures](docs/conception.md).

## Crédits et licence

MiniVox est issu de [WhisperWriter](https://github.com/savbell/whisper-writer), de savbell et ses
contributeurs, sous la même licence, la [GPL v3](LICENSE). Les autres projets utilisés sont cités dans
le [README anglais](README.md#credits-and-licence).
