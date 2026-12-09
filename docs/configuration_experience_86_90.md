# Configuration et limites — fonctionnalités 86 à 90

## 86 — Synchronisation Google Calendar

La fonction crée un événement par appel à l’API Google Calendar. Elle exige `GOOGLE_CALENDAR_ACCESS_TOKEN` et `GOOGLE_CALENDAR_ID`. Le jeton doit être un jeton OAuth Bearer valide avec permission d’écriture sur le calendrier indiqué. Les clés API Google seules ne donnent pas le droit de créer des événements.

La date doit être ISO 8601. Une date sans heure crée un événement d’une journée. Une date-heure sans fuseau est interprétée dans le fuseau de Kinshasa; la durée retenue est de deux heures. La fonction confirme la réussite uniquement si Google retourne un identifiant d’événement. Le renouvellement du jeton et l’autorisation individuelle de chaque utilisateur restent à brancher. Les erreurs de configuration, réseau et fournisseur sont consignées avec `log_error` sans exposer le jeton.

```dotenv
GOOGLE_CALENDAR_ACCESS_TOKEN=...
GOOGLE_CALENDAR_ID=...
```

## 87 — Évolution des cotes

`evaluer_graphique_evolution_cotes` reçoit de 2 à 500 observations horodatées, valide les cotes décimales et produit un SVG. Le code trie les points par date et calcule la variation ainsi que la durée observée. Le nom du bookmaker est échappé dans le SVG.

Le fournisseur existant The Odds API récupère les cotes courantes avec `ODDS_API_KEY`, relue à chaque requête. Il n’expose pas encore ici de collecte historique locale. L’appelant doit donc fournir des observations historiques issues d’une source fiable. Le stockage des relevés et leur association à un marché restent à relier; le registre maintient la fonctionnalité en état partiel.

```dotenv
ODDS_API_KEY=...
```

## 88 — Mode nuit et économie de données

Les choix de l’utilisateur sont persistés dans `preferences_utilisateur`. La migration ajoute aussi `premium_depuis` à la table `utilisateurs`. `formater_message_mode_nuit` retire les caractères de contrôle, compacte les espaces et limite le résultat à 2048 octets UTF-8 au plus. Les messages tronqués finissent par une ellipse lorsqu’il reste assez de place.

Le formateur prépare le texte léger, mais ne l’envoie pas lui-même. Le handler de diffusion doit lire la préférence et choisir ce format avant l’envoi.

## 89 — Signaux de marché suspects

Le détecteur calcule un score avec trois indicateurs fournis par l’appelant : une baisse de cote d’au moins 20 %, un volume au moins trois fois supérieur à sa référence et une compétition à faible visibilité. Le statut « suspect » requiert un score de 0,80. Le résultat décrit une anomalie de marché et ne constitue pas une preuve de trucage. Les données d’entrée doivent conserver leur provenance et leur horodatage.

## 90 — Déblocage du mode expert

La fonction lit le statut Premium, sa date d’expiration et `premium_depuis` dans le compte utilisateur. Le mode se débloque après 30 jours complets d’abonnement actif. Les nouveaux crédits et les extensions conservent ou définissent cette date; l’expiration la remet à zéro.

Les comptes déjà Premium avant cette migration n’ont pas d’historique fiable de début d’abonnement. Ils restent verrouillés tant qu’une date réelle n’est pas renseignée. La fonction retourne les modules concernés (xG, Elo et Monte Carlo), mais les garde-fous d’accès dans chaque handler doivent encore être raccordés. Le registre conserve donc un statut partiel.

## Vérification

Les tests ciblés simulent les appels HTTP et vérifient les limites et erreurs sans contacter de fournisseur réel :

```bash
PYTHONPATH=src pytest -q test/test_features_086_090.py test/test_fonctionnalites_restantes.py
```
