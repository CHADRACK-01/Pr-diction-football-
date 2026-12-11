# Fonctionnalités 96–100 : règles retenues

## 96 — Modification d’abonnement

Les commandes admin acceptent une durée de 1 à 365 jours. Une prolongation ajoute les jours à une expiration Premium future. Si l’abonnement est absent ou expiré, la prolongation repart de l’heure actuelle. Une réduction n’est acceptée que pour un abonnement Premium actif. Si la nouvelle expiration tombe dans le passé, le compte repasse au statut `free`. La mise à jour et l’entrée `logs_admin` sont enregistrées dans la même transaction.

Commande : `/modifier_abonnement ID prolonger|raccourcir JOURS`.

## 97 — Historique de paiements

La commande admin affiche au plus 100 demandes, avec date, montant, abonnement, statut et présence de preuve. Les demandes créées après la migration incluent aussi l’opérateur, la référence et le numéro déclarés. Les anciennes demandes ne contiennent pas ces informations; elles restent indiquées comme non enregistrées. Le fichier/preuve lui-même n’est pas retransmis dans le message.

Commande : `/historique_paiements ID_UTILISATEUR`.

## 98 — Vérification Mobile Money

Le parcours demande le réseau, le numéro expéditeur, la référence et la preuve. Ces métadonnées sont persistées avec la demande. Un bouton réservé à l’administration interroge le service externe. Le crédit Premium n’est exécuté que si le fournisseur renvoie un statut positif, le montant exact et la référence exacte. La demande est ensuite marquée atomiquement et le crédit s’appuie sur la référence idempotente `paiement:<id>`.

Les variables d’environnement sont `AIRTEL_API_KEY`, `AIRTEL_API_URL`, `AIRTEL_API_ALLOWED_HOSTS`, `MPESA_API_KEY`, `MPESA_API_URL`, `MPESA_API_ALLOWED_HOSTS`, `ORANGE_API_KEY`, `ORANGE_API_URL` et `ORANGE_API_ALLOWED_HOSTS`. Les URL doivent être en HTTPS et leur hôte doit correspondre exactement à la liste autorisée. Le squelette appelle `POST <API_URL>/verify` avec `montant`, `reference` et `numero`. La réponse doit fournir `statut` ou `success`, ainsi qu’une référence et un montant concordants. Les contrats de production des trois opérateurs doivent confirmer ce format avant activation des clés. Sans configuration ou sans réponse complète, aucun crédit automatique n’est accordé; l’administration conserve la validation manuelle.

## 99 — Générateur de codes en masse

La création admin accepte exactement 100, 500 ou 1000 codes Premium, un préfixe alphanumérique de 2 à 12 caractères et une durée de 1 à 365 jours. Les codes sont cryptographiquement aléatoires, insérés en une transaction et enregistrés dans `codes_premium`. En cas d’échec, aucun lot partiel n’est validé. Le bot envoie le résultat en CSV privé à l’administrateur.

Commande : `/generer_codes_masse 100|500|1000 PREFIXE JOURS`.

## 100 — Codes par campagne

Une campagne conserve son nom, sa remise déclarée, son créateur et ses codes dans les tables `codes_promo_campaignes` et `codes_promo`. L’indicateur compare les codes consommés par campagne. Il ne mesure pas les paiements encaissés ni le chiffre d’affaires. Le flux `/utilisercode` existant accorde un jour Premium par défaut et affiche la remise comme information commerciale; le paiement n’applique pas automatiquement cette remise au prix. Le statut reste donc `partielle` tant qu’un parcours de vente ne relie pas la remise à une commande réglée.

Commandes : `/creer_campagne_codes NOM DE CAMPAGNE QUANTITE REMISE_PCT` et `/rapport_campagnes_codes`.

## Contrôles et tests

Toutes les commandes sont réservées aux administrateurs. Les changements d’abonnement, les lots Premium et les campagnes sont audités. Les écritures utilisent des paramètres SQL, des transactions et des identifiants de codes uniques. Les détails confidentiels du fournisseur ne sont pas inclus dans les messages d’erreur.
