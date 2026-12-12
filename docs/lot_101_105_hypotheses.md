# Fonctionnalités 101–105 : règles et limites retenues

## 101 — Codes à usage unique ou multiple

`/creer_code_usage CODE USAGES_MAX JOURS [ID_CIBLE]` crée un code Premium persistant. La limite autorisée est de 1 à 50 usages et chaque compte Telegram ne peut le consommer qu’une seule fois. Une cible peut réserver le code à un compte donné. L’usage et son identifiant utilisateur sont enregistrés transactionnellement. Le code reste marqué épuisé quand son compteur atteint sa limite. En cas d’échec ultérieur du crédit, la consommation associée au compte est restituée.

## 102 — Codes expirants

`/creer_code_expiration CODE [JOURS_VALIDITE=7] [JOURS_PREMIUM=30]` crée un code à usage unique. La validité par défaut est de sept jours, en heure de Kinshasa. Le code expiré est refusé au moment de la consommation. Il est invalidé logiquement et conservé en base pour l’audit; aucun nettoyage destructif ne supprime les traces.

## 103 — Tableau de bord des revenus

`/tableau_revenus [jour|semaine|mois]` compte seulement les demandes de paiement au statut `valide`, en CDF et dans la fenêtre demandée. Le résultat inclut le total, le nombre de paiements et les ventilations par opérateur et abonnement. Une demande en attente ou refusée n’est pas considérée comme un revenu encaissé.

## 104 — Croissance des abonnés

`/croissance_abonnes [jour|semaine|mois]` envoie un graphique PNG pour les 7, 30 ou 90 derniers jours. Il présente les nouvelles inscriptions, le churn estimé à partir des dates d’expiration présentes et le nombre de comptes Premium actifs encore observables.

La base ne conserve pas les transitions successives d’abonnement. Le graphique n’est donc pas une reconstruction historique exacte. Le registre laisse la fonctionnalité en état partiel. Une mesure historique exacte nécessite un journal append-only des changements d’abonnement.

## 105 — Taux gratuit vers Premium

`/taux_conversion` affiche la part des comptes actuellement Premium actifs parmi tous les comptes enregistrés. Les données existantes ne tracent ni les essais, ni les conversions passées, ni les abonnements expirés. Cette proportion n’est pas le taux historique « après essai »; le registre garde la fonctionnalité partielle.

## Sécurité et validation

Les cinq commandes et fonctions métier sont limitées aux administrateurs. Les codes et les événements de consommation sont enregistrés avec des requêtes paramétrées et des transactions. Les entrées sont bornées. Les rapports de revenus et d’abonnés ne mélangent pas les données estimées avec les totaux encaissés.
