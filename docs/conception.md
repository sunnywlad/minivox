# MiniVox : conception et mesures

[English](design.md)

Cette version vise un usage précis : dicter en français, en continu, sur un
portable sans GPU (Intel i5-10210U, 4 cœurs, 8 Go), avec du jargon technique.
Le texte s'écrit au fil de la parole, sans attendre la fin de la phrase.

## Ce qui diffère d'upstream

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

## Démarche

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

## Installation de Parakeet

```bash
venv/bin/pip install sherpa-onnx==1.13.8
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

## Troisième moteur : TinyASR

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
fois : voir [L'anglais dans le français](#langlais-dans-le-français).

```bash
scripts/tinyasr/build.sh   # demande git, curl et cargo
```

Puis, dans la configuration : `engine: tinyasr`, `cpu_threads: 4`,
`min_chunk_seconds: 0.6`, `buffer_trimming_seconds: 6`, `max_buffer_seconds: 12`.

**Réglage de la vitesse (30/12/2026).** 18 phrases lues au texte connu (102 s) et
trois longues dictées réelles (155 s), rejouées sur le même portable en service :

| | Blocs de 1 s, 2 fils | Blocs de 0,6 s, 4 fils |
|---|---|---|
| Retard médian, longues dictées | 2,4 s | 1,5 s |
| Retard de 9 mots sur 10, longues dictées | 3,3 s | 2,1 s |
| Mots faux, 18 phrases | 10 sur 244 | 11 sur 244 |
| Processeur par seconde de son, longues dictées | 0,69 s | 0,71 s |

**Vocabulaire.** « Ajouter un mot… », dans le menu de l'icône, ajoute un terme à
`hotwords.txt` et, au besoin, une correction `entendu = écrit` à
`corrections.txt`. Avec TinyASR, les deux servent dès la dictée suivante, sans
redémarrage ; Parakeet lit `hotwords.txt` au démarrage et ignore les
corrections. 171 termes ont été essayés sans ralentissement. Évitez les termes
qui sonnent comme un mot courant : « Dune » a transformé un « d'une ».

## L'anglais dans le français

TinyASR n'a pas de modèle réunissant le français et l'anglais, et son modèle
français saute ou déforme un passage anglais. Avec *Seconde langue* réglée sur
l'anglais (`second_language: en`, par défaut), trois pièces se partagent
le travail :

1. Un détecteur de 4 Mo, tinylid, juge une seule fois chaque tranche de 1,5 s :
   français ou anglais ?
2. Là où il entend de l'anglais, le modèle anglais décode ce seul passage, à
   chaque passe tant qu'il dure, puis plus jamais.
3. Les deux textes sont fusionnés (`src/language_fusion.py`). L'anglais va là où le
   modèle français n'a rien écrit, même si le détecteur hésite : le refuser
   perdrait ce qui a été dit. Là où les deux ont écrit, il faut un détecteur sûr,
   et que la plupart des mots aient été entendus pareil ou par un détecteur sûr.

Mesuré le 31/12/2026 dans la boucle de l'application, une seule voix à l'accent
français, sur le même portable :

| | Français seul | Avec l'anglais |
|---|---|---|
| Mots faux, 12 phrases dont 10 mêlées (75 s) | 45 sur 188 | 14 sur 188 |
| Mots faux, 18 phrases françaises (102 s) | 11 sur 244 | 11 sur 244 |
| Retard médian : mêlé / français / longues dictées | 1,1 / 1,0 / 1,1 s | 1,1 / 1,0 / 1,2 s |
| Calcul par seconde de son, longues dictées | 0,38 s | 0,45 s |
| Pic mémoire du moteur, phrases mêlées | 157 Mo | 222 Mo |

Les règles de fusion ont été réglées sur ces 12 phrases : leur score est donc
flatteur. Sur 163 fenêtres de 8 s tirées d'autres enregistrements, aucun mot
français n'a été changé, et la seule phrase anglaise qu'ils contiennent a été
retrouvée.

Limites : un passage demande trois mots, ou deux là où le modèle français n'a rien
écrit, donc un mot anglais isolé relève du vocabulaire. Les mots tapés avant que le détecteur entende l'anglais restent tels
quels. Deux autres voies ont été essayées : Parakeet, qui a perdu l'anglais dans
deux collages sur quatre, et le modèle anglais sur chaque fenêtre, qui portait le
retard des phrases mêlées de 1,3 à 2,1 s.

## Dicter la mise en forme, retrouver et nettoyer un texte

- **Ponctuation dite** : « virgule », « point », « point-virgule », « deux
  points », « point d'interrogation », « point d'exclamation », et en anglais
  « comma », « period », « full stop », « semicolon », « colon », « question
  mark », « exclamation mark ». Après un article ou un équivalent, le nom reste
  un mot : « une virgule », « à quel point », « remove the comma ». « Deux
  points », « period » et « colon » sont aussi des expressions courantes : il
  leur faut en plus une pause ou un signe derrière.
- **Commandes parlées** : « ouvre / ferme les guillemets », « ouvre / ferme la
  parenthèse ». Avec
  `newline_key: ctrl+j`, aussi « à la ligne » et « nouveau paragraphe » : Ctrl+J
  dans un terminal, où Maj+Entrée peut envoyer le message, et Maj+Entrée
  (`newline_key_elsewhere`) ailleurs. L'accessibilité de GNOME dit si un
  terminal est actif ; un terminal qu'elle ne voit pas, comme kitty, est supposé
  actif dès qu'il est ouvert. Seuls les terminaux sont interrogés : quand toutes
  les applications l'étaient, des programmes d'arrière-plan se figeaient. Le
  presse-papiers n'est jamais touché. « Le retour à la ligne » ou « une nouvelle
  ligne » restent des mots, comme une commande de ligne dictée entre guillemets.
- **Textes types** : une ligne `phrase dite = texte tapé` par texte dans
  `snippets.txt` (ignoré par git), relu à chaque dictée.
- **Mots doublés** : « dans une une page » perd son doublon (petits mots
  seulement). Rejouées sur 1 010 dictées réelles, ces règles en ont modifié 10,
  toutes à raison.
- **Dictées récentes** : le menu de l'icône recopie l'une des dix dernières,
  gardées en mémoire vive seulement.
- **Correcteur de grammaire** : essayé à la fin de chaque dictée, puis retiré.
  [Grammalecte](https://grammalecte.net) était rapide (0,6 s), et seules les
  corrections qui se prononcent pareil étaient gardées. Sur 33 641 mots dictés,
  hors majuscules, il en changeait pourtant 63 : 20 à raison, 35 à tort, 8
  discutables. Les mots étrangers et les sigles expliquent 14 des erreurs ; les
  autres portent sur du français courant.
- **Correction par un modèle de langage** : essayée derrière une touche (F8), puis
  retirée. [Talksify 0.8B](https://huggingface.co/garret2k2/talksify-qwen35-0.8b-gguf)
  prenait 5 à 10 s et 850 Mo, et trouvait peu à redire à l'usage : le moteur avait
  déjà juste. `scripts/bench_correction.py` dit si un modèle plus récent ferait
  mieux.
- **Accord avec celui qui parle** : « déçu » et « déçue » s'entendent pareil. Une
  règle, et non un modèle, accorde ce qui suit « je suis », « je me sens »... Sur
  sept phrases d'essai, Talksify et LFM2.5 1.2B n'en ont corrigé aucune ; la
  règle, toutes, sans rien toucher d'autre dans 160 dictées réelles.
- **Pauses** : après 2 s de silence, la phrase est fermée avec le signe que le
  modèle propose. Si elle continue, il est repris. Sur 13 pauses rejouées, 10
  signes sont restés et 3 ont été repris, dont un faux point. Un bruit de fond
  peut passer pour de la parole : 2 s de son sans aucun mot valent donc une pause.
  Un filtre de silence plus strict a été essayé puis écarté : le moteur entendait
  alors mal les mots voisins. Quand le moteur ne propose aucun signe mais repart
  avec une majuscule, un point est ajouté si elle porte sur un mot courant
  (« Là », « Maintenant », « We ») : un nom propre en a une partout.
- **Micro endormi** : Linux met le micro en veille au repos et perd environ une
  demi-seconde de son au réveil. La pastille montre un point jaune, puis des
  barres qui suivent la voix quand le son arrive.

## Nouvelles options

| Option | Rôle | Valeur retenue |
|---|---|---|
| `local.engine` | `whisper`, `parakeet` ou `tinyasr` ; seul le moteur choisi est chargé | `tinyasr` |
| `local.parakeet_model_dir` | dossier du modèle | `models/sherpa-onnx-…` |
| `local.parakeet_hotwords_file` | vocabulaire à favoriser ; vide = pas de biais | `hotwords.txt` |
| `local.parakeet_hotwords_score` | force du biais | `2.0` |
| `local.best_of` | candidats par repli de température (Whisper) | `1` |
| `post.spoken_commands` / `newline_key` / `snippets_file` | commandes parlées, touche du saut de ligne, textes types | `true` / vide / `snippets.txt` |
| `recording.save_dictations_dir` | garde son et texte des dictées, pour un banc de mesure ; vide = rien n'est gardé | vide |
| `recording.max_buffer_seconds` | plafond du buffer glissant | `20` |
| `recording.min_chunk_seconds` / `buffer_trimming_seconds` | cadence et découpe, réglées pour Parakeet | `2.0` / `10` |

Avec `engine: whisper`, revenez à `min_chunk_seconds: 3.0`,
`buffer_trimming_seconds: 5` et `max_buffer_seconds: 12`.

## Limites connues

- Un doublon occasionnel aux jonctions entre fenêtres, surtout en début de
  session.
- Les noms composés collés sortent parfois en deux mots (« Whisper Writer »).
- `scripts/test_streaming_asr.py` teste la mécanique et `scripts/test_ui.py`
  l'interface ; ni l'un ni l'autre ne mesure la qualité de transcription.
- Le micro peut se bloquer (flux arrêté, ou signal mort). Les journaux
  `Audio stall` et `level` de l'application et la sonde de `debug-tools/`
  permettent de distinguer les deux cas. `debug-tools/README.md` explique
  comment lancer la sonde.

