"""The interface in the user's language: English in the code, French here."""

import locale

LANGUAGES = {'en': 'English', 'fr': 'Français'}

_FRENCH = {
    # Pill
    'Microphone muted': 'Micro muet',
    'Dictation stopped by an error': 'La dictée s\'est arrêtée sur une erreur',
    'Ready: {key}': 'Prêt : {key}',
    'Nothing to correct': 'Rien à corriger',
    'Correcting...': 'Je corrige…',
    'Corrected': 'Corrigé',
    'Corrected, ready to paste': 'Corrigé, prêt à coller',
    'Switched back': 'Version précédente remise',
    'Not corrected: {reason}': 'Pas corrigé : {reason}',
    # Tray menu
    'Settings': 'Réglages',
    'Add a word...': 'Ajouter un mot…',
    'Copy a recent dictation': 'Copier une dictée récente',
    'Correct the last dictation': 'Corriger la dernière dictée',
    'Quit': 'Quitter',
    # Add a word
    'Add a word': 'Ajouter un mot',
    'Word, spelled right': 'Le mot, bien écrit',
    'Typed instead': 'Ce qui s\'écrit à la place',
    'optional': 'facultatif',
    'Used from the next dictation on.': 'Pris en compte dès la prochaine dictée.',
    # Settings: pages
    'General': 'Général',
    'Writing': 'Écriture',
    'My words': 'Mes mots',
    'Advanced': 'Avancé',
    'Save': 'Enregistrer',
    'Cancel': 'Annuler',
    'Discard': 'Ne pas enregistrer',
    'Save your changes?': 'Enregistrer tes changements ?',
    'MiniVox restarts to apply them.': 'MiniVox redémarre pour les appliquer.',
    # Settings: general
    'Key to dictate': 'Touche pour dicter',
    'Way to dictate': 'Façon de dicter',
    'One press starts, another stops': 'Un appui, puis un autre',
    'Hold the key while speaking': 'Maintenir la touche',
    'Language spoken': 'Langue dictée',
    'Detect': 'Détecter',
    'Microphone': 'Micro',
    'System microphone': 'Micro du système',
    'Sound at the end': 'Son de fin',
    'Show the pill': 'Montrer la pastille',
    'Start with the computer': 'Lancer avec l\'ordinateur',
    'Interface language': 'Langue de l\'interface',
    'Same as the system': 'Celle du système',
    # Settings: writing
    'Spoken commands': 'Commandes parlées',
    '"new line", quotes, brackets (in French)': '« à la ligne », guillemets, parenthèses',
    'Key to correct the last dictation': 'Touche pour corriger la dernière dictée',
    'Press it again to switch back': 'Un second appui remet le texte d\'origine',
    'Agreement when I speak about myself': 'Accord quand je parle de moi',
    'French only: "je suis content" or "contente"': '« je suis content » ou « contente »',
    'As heard': 'Comme entendu',
    'Masculine': 'Masculin',
    'Feminine': 'Féminin',
    'Press a key...': 'Appuie sur une touche…',
    'None': 'Aucune',
    # Settings: words
    'Words to recognise': 'Mots à reconnaître',
    'Names and terms the engine would misspell.': 'Noms et termes que l\'outil écrirait mal.',
    'Corrections': 'Corrections',
    'What is heard, then what to write.': 'Ce qui est entendu, puis ce qu\'il faut écrire.',
    'Ready-made texts': 'Textes types',
    'A short phrase you say, then the long text it writes.':
        'Une phrase courte à dire, puis le long texte qu\'elle écrit.',
    'Word': 'Mot',
    'Heard': 'Entendu',
    'Written': 'Écrit',
    'Said': 'Dit',
    'Add': 'Ajouter',
    'Remove': 'Retirer',
    # Settings: advanced
    'Technical options, named as in config.yaml. Nobody should need them.':
        'Options techniques, nommées comme dans config.yaml. Personne ne devrait en avoir besoin.',
    '{name} must be a number.': '{name} doit être un nombre.',
}

_language = 'en'


def system_language():
    code = (locale.getlocale()[0] or '')[:2].lower()
    return code if code in LANGUAGES else 'en'


def set_language(language=None):
    """Choose the interface language, the system's when none is given."""
    global _language
    _language = language if language in LANGUAGES else system_language()


def tr(text, **values):
    if _language == 'fr':
        text = _FRENCH.get(text, text)
    return text.format(**values) if values else text
