# Localisation des messages

`core.education.editorial.traduire_message(cle, langue, **variables)` s'appuie sur le dictionnaire partagé `core.translations.TEXTES` et son formateur `get_text`. Les langues connues sont celles présentes dans ce dictionnaire; toute langue inconnue est ramenée au français. Une clé absente dans la langue choisie retombe sur sa traduction française si elle existe. Une clé absente partout est signalée et n'est pas inventée.

Les variables interpolées doivent correspondre aux champs nommés dans le texte. Les traductions restent éditoriales et doivent être relues par une personne compétente.
