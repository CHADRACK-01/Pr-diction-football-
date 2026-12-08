# Configuration et limites — fonctionnalités 81 à 85

## 81 — Notifications silencieuses

La préférence est conservée dans `parametres` sous une clé par utilisateur (`silent_notifications_user_<id>`), avec activation, heure locale et fuseau IANA. Le défaut documenté est 07:00 à `Africa/Kinshasa`. La désactivation remet les envois au comportement normal. `activer_notifications_silencieuses` ne prétend pas envoyer ni mettre un message dans une file : le consommateur du scheduler et la file persistante restent à connecter. La fonctionnalité demeure donc déclarée partielle.

## 82 — Kiswahili

La langue utilisateur peut être persistée avec le code `sw`. Les traductions ajoutées couvrent l’accueil et des actions/menu fréquents; toutes les chaînes métier du bot ne sont pas traduites. Les traductions sont une première base à faire valider par un locuteur natif, notamment pour le Kiswahili de l’Est de la RDC. `get_text` applique le fallback français pour toute clé absente.

## 83 — Commande vocale

Le code utilise un endpoint de transcription compatible avec le format multipart de l’API OpenAI Audio Transcriptions; aucun fournisseur n’est présumé. Variables requises :

```dotenv
STT_API_URL=https://provider.example/v1/audio/transcriptions
STT_API_KEY=...
STT_MODEL=...
```

L’URL doit être HTTPS, sans identifiants, paramètres ou fragment. Le fichier est limité à 20 Mo; seuls les MIME types audio déclarés dans le code sont acceptés. Le timeout est de 30 secondes, les redirections sont désactivées et le secret/la transcription ne sont pas renvoyés ni journalisés. Les appels HTTP échoués sont remontés aux logs d’administration via `log_error`. Le handler Telegram qui télécharge les vocaux et les actions métier (produire effectivement le pronostic, résultat ou bankroll) restent à brancher : le classifieur renvoie une intention, pas un résultat métier simulé.

## 84 — Recherche par emoji

La recherche est locale sur une liste de matchs fournie. `⚽ <nom d’équipe>` filtre les noms domicile/extérieur, sans dépendre d’un champ emoji absent du schéma des matchs; les accents et la casse sont normalisés. Pour `🔥`, `💪`, `🏆` et `🚑`, le catalogue doit fournir un champ `emojis` (chaîne ou liste). La recherche ne collecte pas de matchs et ne contacte aucun fournisseur.

## 85 — Alerte d’équipe favorite

L’envoi exige un consentement explicite (`consentement=True`), l’équipe dans les favoris persistés, un `match_id` stable et un objet bot Telegram. La clé d’idempotence SQL unique est `(user_id, match_id, equipe)`; un même événement ne peut être renvoyé deux fois. Le contenu est échappé avant envoi HTML. Les erreurs d’envoi sont remontées à l’administration et ne divulguent pas le contenu. Le fournisseur de calendriers/résultats et la planification effective « une heure avant » ne sont pas encore raccordés; l’appelant doit déclencher la fonction au bon moment.

## Test local

Lancer depuis la racine du dépôt :

```bash
pytest -q test/test_features_081_085.py
```

Les tests utilisent des fournisseurs HTTP, bot Telegram et connexion DB simulés; ils n’envoient aucun message réel et n’appellent aucune API externe.
