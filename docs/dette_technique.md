# Tableau de bord et audits de dette technique

Les fonctionnalités 696–700 fournissent des contrôles locaux, statiques et non destructifs. Les commandes s'exécutent depuis la racine du dépôt avec Python 3.11. Elles n'appellent pas de service externe. Aucun audit ne supprime, déplace, réécrit ou installe de fichier ou de dépendance; l'audit des migrations ne se connecte pas à une base.

## Commandes

```bash
python -m scripts.verifier_arborescence
python -m scripts.verifier_fichiers_volumineux
python -m scripts.verifier_fichiers_volumineux --seuil-mib 20
python -m scripts.verifier_docstrings
python -m scripts.audit_migrations
python -m scripts.dette_technique
python -m scripts.dette_technique --format json
```

Le tableau de bord renvoie un instantané Markdown sur la sortie standard par défaut. `--sortie chemin/choisi.md` demande explicitement une écriture de rapport à cet emplacement; aucune sortie persistante n'est créée sans cette option. `--seuil-mib` règle le seuil de fichiers du tableau (10 Mio par défaut). Un instantané local facultatif de versions peut être fourni avec `--versions-json fichier.json`, sous la forme `{ "nom-paquet": "version" }`; aucune résolution de version via Internet n'est faite.

## Interprétation des indicateurs

| ID | Mesure | Interprétation et limites |
|---:|---|---|
| 696 | Présence de quelques répertoires et documents structurants | `conforme` décrit uniquement la liste codée dans `verifier_arborescence`; un chemin manquant appelle une revue, pas un déplacement automatique. |
| 697 | Blobs présents dans l'index Git | Rapport des fichiers à taille supérieure ou égale au seuil ou contenant un octet NUL dans les 8192 premiers octets. Ce n'est ni l'historique complet ni une classification fiable de tous les formats binaires. Un fichier signalé peut être légitime. |
| 698 | Modules et fonctions de `src/core/` sans docstring | AST sans import/exécution du code. La présence est testée, pas la qualité, la fraîcheur ou l'exactitude de la docstring; les classes elles-mêmes sont hors mesure. |
| 699 | Littéraux SQL présentant des opérations de schéma | Inventaire pour revue. Les opérations intégrées au code ne sont pas nécessairement des migrations autonomes ni inutiles. Sans journal de schéma et inventaire des bases déployées, aucune migration ne peut être déclarée inutilisée de façon sûre; aucune suppression n'est faite. |
| 700 | Agrégation des audits 691–699 | Instantané non persisté, sans série temporelle ni score composite. Les dimensions ont des périmètres différents et un résultat statique n'est pas une recommandation automatique. |

Le tableau reprend également les mesures des audits 691–695. Les erreurs de collecte et analyses partielles sont séparées des constats. Une valeur `non mesurée` indique une donnée manquante, jamais zéro. Pour les dépendances (695), l'obsolescence ne peut être comparée qu'à un instantané local explicitement fourni; ce dernier n'est pas authentifié ni actualisé par l'outil.

Les statuts `a_revoir`, `bloque_par_references`, `historique_deploiement_non_verifie` et `collecte_partielle` sont des indices de revue, pas des décisions de suppression. Le registre marque les fonctionnalités 699 et 700 `partielle`, car la preuve d'inutilité des migrations et le suivi temporel exigeraient des informations de déploiement ou une politique de rétention que le dépôt ne spécifie pas.

## Sécurité et reproductibilité

Les rapports ne recopient pas le contenu des fichiers repérés; seuls chemins, tailles, compteurs ou positions nécessaires à la revue sont exposés. Les scripts lisent uniquement le dépôt et, pour 697, les blobs déjà présents dans l'index Git. Les erreurs sont capturées au niveau de la collecte et identifiées sans inclure de secret. Les résultats dépendants de l'état de l'index, du contenu du dépôt, du seuil et de l'instantané fourni peuvent varier d'une exécution à l'autre. Le tableau n'enregistre aucun historique; comparer deux exécutions relève de l'opérateur.
