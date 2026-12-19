# Plan d'intégration du catalogue des fonctionnalités

## Contexte

Le catalogue `src/core/catalogue_fonctionnalites.py` décrit 700 fonctionnalités.
Les fonctionnalités 1 à 137 sont déclarées en dur, les fonctionnalités 138 à 700
sont extraites des documents `docs/03_*` à `docs/07_*` par
`src/core/catalog/catalogue_extensions.py`.

Le registre `src/core/feature_registry.py` couvre tous les identifiants, mais
seule une partie dispose d'une implémentation réelle. Les autres retombent sur
cinq fonctions génériques via `_PARTIAL_FALLBACK_RANGES`, ce qui affiche
« partielle » pour des fonctionnalités non codées.

## Avancement

- Tranche 1 — Socle outillage : terminée.
- Tranche 2 — Extension 138-274 : terminée, 15 identifiants disposent désormais
d'une implémentation dédiée (140, 141, 142, 143, 144, 147, 148, 151, 152, 153,
154, 155, 156, 157, 158) dans `src/core/catalog/extension_138_274.py`.
- Tranche 3 — Extension 138-274 : terminée, 15 identifiants de plus disposent
d'une implémentation dédiée (160, 162, 177, 183, 184, 187, 189, 191, 195, 197,
199, 200, 203, 204, 213) dans `src/core/catalog/extension_138_274.py`.
- Total des fonctionnalités sans implémentation dédiée : 150.

## Outil de mesure

`scripts/plan_integration_catalogue.py` est un outil de lecture seule qui expose :

- `lister_fonctionnalites_sans_implementation()` : identifiants sans
  implémentation dédiée, triés numériquement ;
- `construire_tranches(taille=15)` : tranches successives de 15 identifiants
  maximum, ordonnées par groupe de catalogue puis par identifiant ;
- `afficher_plan()` : affiche, par tranche, identifiant, nom, groupe et module
  d'implémentation cible à créer.

`src/core/feature_registry.py` expose l'indicateur `implementation_dediee` (vrai
si l'entrée `FEATURE_IMPL` ne provient pas de `_PARTIAL_FALLBACK_RANGES`), via la
constante `_IDS_REPLI` calculée au moment du remplissage. L'outil s'appuie sur
cet indicateur pour mesurer l'écart.

## Découpage en 6 tranches

| Tranche | Thème | Contenu |
| --- | --- | --- |
| 1 | Socle outillage | mesure de l'écart, outil de planification, test de non-régression |
| 2 | Paris / Live | paris, cotes, live, alertes temps réel |
| 3 | Données / Prédiction | données sportives, modèles, backtests |
| 4 | Distribution / Contenu | diffusion, réseaux sociaux, contenus |
| 5 | Engagement / Paiement | engagement, communautés, paiements |
| 6 | Administration / Sécurité | administration, sécurité, conformité |

Chaque tranche est livrable et vérifiable indépendamment, sur la base de l'outil
créé par la tranche 1.

## Critère de sortie par tranche

Une fonctionnalité quitte le repli quand les trois conditions suivantes sont
réunies :

1. un module dédié existe (la fonctionnalité n'appelle plus une fonction de
   repli) ;
2. la fonction est couverte par un test ;
3. l'entrée `FEATURE_IMPL` est explicite (module et fonction réels) et n'est
   plus fournie par `_PARTIAL_FALLBACK_RANGES`.

## Règle de non-régression

Aucune entrée de repli ne doit disparaître sans implémentation réelle
correspondante : `_IDS_REPLI` ne peut que décroître, et chaque identifiant
retiré doit disposer d'une entrée `FEATURE_IMPL` explicite, d'une fonction
résoluble et d'un test dédié.

`test/test_plan_integration_catalogue.py` verrouille cette règle : l'union des
tranches égale exactement l'ensemble des fonctionnalités sans implémentation
dédiée, aucune tranche ne dépasse 15 identifiants, chaque identifiant n'apparaît
qu'une seule fois et `implementation_dediee` reste cohérent pour un identifiant
codé (2, 5, 41) comme pour un identifiant de repli (200).
