# Administration des comptes — fonctionnalités 91 à 95

Les fonctions 91 à 95 utilisent la base Turso/libSQL déjà configurée par `TURSO_URL` et `TURSO_TOKEN`. Elles n’ajoutent pas de fournisseur externe. Toutes les actions et lectures sensibles vérifient l’identifiant administrateur.

## 91 — Dashboard récent

`/dashboard_admin` affiche les utilisateurs actifs dans les cinq dernières minutes, le nombre de pronostics envoyés aujourd’hui et les paiements validés aujourd’hui. L’activité est enregistrée par le listener Telegram seulement pour les utilisateurs ayant accepté le consentement `v1`. « Actif » désigne une mise à jour de message reçue récemment; Telegram ne fournit pas un état de présence en ligne au bot.

Le compteur de pronostics utilise l’horodatage d’envoi et le fuseau de Kinshasa (UTC+1). Le tableau des paiements n’enregistre pas de devise par transaction; le dashboard affiche donc un nombre, sans somme financière ambiguë.

## 92 — Filtre par statut

La commande `/utilisateurs_statut gratuit|premium|expire|bloque|vip|revendeur [limite]` filtre et pagine les comptes. Les filtres `vip` et `revendeur` lisent les valeurs déjà présentes dans `utilisateurs.status`; ils ne créent ni n’attribuent ces rôles. La limite est plafonnée à 100 comptes par requête.

## 93 — Recherche et historique

La commande `/rechercher_utilisateur ID|@username|nom|numéro` recherche par identifiant, nom ou username. Le numéro n’est recherché que si une colonne téléphonique existe dans le schéma; la base courante n’en crée pas. Les demandes de paiement, crédits Premium, bannissements et pronostics liés sont limités aux 50 derniers éléments par catégorie.

La migration ajoute `user_id` et `envoye_le` à `resultats_pronostics`. Les pronostics créés après cette migration sont associés à leur auteur uniquement si son consentement est actif. Les anciens pronostics restent globaux et ne peuvent pas être reconstitués par utilisateur. L’export et l’effacement des données personnelles incluent ces champs et la table d’activité.

## 94 — Bannissement

Les commandes `/bannir_utilisateur ID 1|7|permanent raison` et `/debannir_utilisateur ID` exigent un administrateur. L’expiration est appliquée par le contrôle d’accès central du bot. La raison, la durée et l’identifiant de l’administrateur sont conservés. L’écriture du bannissement et de son audit est transactionnelle. Cette action refuse les comptes administrateurs.

## 95 — Offre Premium

`/offrir_premium ID|@username [jours]` crédite sept jours par défaut, avec une durée autorisée de 1 à 365 jours. Le crédit et l’entrée d’audit sont écrits dans la même transaction. Le message Telegram sert de référence idempotente pour éviter qu’une nouvelle livraison du même update attribue les jours deux fois.

## Tests

Les tests du lot simulent la base et les mises à jour Telegram; ils ne contactent aucun fournisseur. Lancer `pytest -q test/test_admin_catalog_091_095.py test/test_admin_actions.py test/test_privacy_operations.py` depuis la racine du dépôt.