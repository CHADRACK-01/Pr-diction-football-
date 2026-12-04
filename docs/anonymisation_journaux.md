# Anonymisation des journaux

Le logger central passe désormais les messages, valeurs de contexte associées à un compte, paramètres SQL, extraits de requête, corps de réponse API et traces d'exception dans `core.utils.anonymisation.masquer_texte()` avant impression ou alerte Telegram. `user_id`/`admin_id` étiquetés, usernames, emails et numéros congolais usuels sont masqués; les IDs Telegram et noms/handles fournis via `user_context` sont remplacés exactement. La fonction métier `core.privacy.operations.anonymiser_journal(texte, identifiants=[])` rend le même masquage disponible pour des exports/archives préparés séparément.

Le masquage est heuristique : il ne peut reconnaître toute donnée personnelle en texte libre, ni revenir sur les logs déjà écrits. La minimisation à la source reste indispensable. Il n'efface pas les traces chez Telegram, dans les sauvegardes ou les systèmes de journalisation externes. Les systèmes aval doivent être contrôlés eux aussi.
