# Audits d’hygiène du dépôt — fonctionnalités 691–695

Ces outils sont des diagnostics locaux en lecture seule. Un résultat « candidat » ou « obsolète » ne déclenche jamais de suppression, d’archivage, de refactorisation ou de mise à jour de dépendance. Les actions irréversibles sont séparées de l’inventaire et exigent une revue humaine.

## 691 — Paquet `core/betting`

Commande : `python scripts/audit_betting_imports.py`.

Le contrôle analyse les imports Python hors du répertoire supprimable lui-même et les chaînes littérales directement passées à `importlib.import_module()` ou `__import__()`. Il retourne les fichiers, lignes et noms de modules trouvés; son code retour est non nul si des références ou des erreurs d’analyse sont présentes. Il n’analyse pas les chemins assemblés à l’exécution, commandes manuelles ou consommateurs hors dépôt.

La suppression du paquet est bloquée tant que le contrôle révèle des références. La revue initiale a constaté que `core.betting` est utilisé par du code applicatif et des tests; le paquet n’est donc pas supprimé dans ce lot. Il faut migrer les consommateurs et tests puis relancer le contrôle avant de considérer le retrait.

## 692 — Modules sans import entrant

Commande : `python scripts/inventaire_modules.py`.

Les candidats proviennent des fichiers `.py` sous `src/`; le code Python des tests et scripts sert aussi à repérer les références entrantes. L’outil résout les imports absolus/relatifs, les chaînes littérales de modules (dont le registre) et les appels à `importlib`/`__import__`. Il retourne les candidats et erreurs de lecture/syntaxe. Les tests, scripts autonomes, modules racine, dépendances, modules avec garde `__main__` et noms conventionnels `app.py`, `main.py`, `manage.py` ne sont pas proposés comme candidats. Les plugins et imports construits dynamiquement peuvent encore être signalés à tort comme orphelins.

Un candidat doit être vérifié dans les tests, points d’entrée, tâches planifiées et configurations de déploiement avant tout retrait.

## 693 — Scripts possiblement obsolètes

Commande : `python scripts/audit_scripts.py`.

L’outil repère les scripts Python, shell, JavaScript, PowerShell, batch et cmd sous `scripts/`. Une référence textuelle locale donne l’état `reference_statique_detectee`; son absence donne seulement `candidat_a_revue`. Les usages via CI externe, cron, commandes d’opérateur, appels manuels ou chemins calculés ne sont pas observables de façon fiable. Aucune suppression ni archive n’est effectuée.

## 694 — Blocs dupliqués

Commande : `python scripts/detecter_duplication.py` (seuil par défaut : cinq énoncés logiques). L’API Python accepte `nombre_enonces_min` entre 2 et 100.

L’analyse compare les blocs contigus exacts de code Python sous `src/`, après normalisation lexicale qui ignore commentaires, lignes blanches et largeur d’indentation. Elle ne trouve pas les copies dont les noms ou valeurs ont été renommés, ni les similarités sémantiques. Les occurrences sont des pistes de revue; une abstraction commune peut être moins maintenable que le code répété.

## 695 — Dépendances

Audit local : `python scripts/verifier_dependances.py`. Pour comparer des pins exacts à un instantané choisi par l’exploitant :

```sh
python scripts/verifier_dependances.py \
  --requirements requirements.txt \
  --versions-json versions-reference.json
```

Le JSON fourni a la forme `{ "requests": "2.31.0", "pytest": "8.3.5" }`. L’outil n’interroge aucun index de paquets ni source de vulnérabilités; sans cet instantané, il ne peut pas conclure qu’une dépendance est dépassée. La comparaison ne prend en charge que les versions numériques simples et les égalités exactes. Les contraintes ouvertes, marqueurs complexes, URLs ou versions PEP 440 non simples sont signalés comme non comparables/non épinglés. Les options de fichier (`-r`, `-c`, etc.) sont exposées dans `directives_ignorees` mais ne sont pas suivies; les lignes continuées sont signalées comme erreur.

Aucun package n’est installé et aucun fichier `requirements` n’est modifié. Une mise à niveau nécessite de choisir une source et une politique de versions fiables, vérifier la compatibilité et exécuter les tests avant de modifier les pins.

## Statut déclaré

- **691 : partielle** — le vérificateur est codé, mais le prérequis « paquet non référencé » est contredit par des imports actifs; aucune suppression sûre possible à ce stade.
- **692–694 : complète comme outils d’audit non destructifs**, avec les limites statiques indiquées ci-dessus.
- **695 : partielle** — l’analyse et la comparaison locale sont codées; sans snapshot actuel, l’obsolescence réelle est inconnue et les mises à jour restent manuelles.

Ces états sont repris dans `core.feature_registry.FEATURE_IMPL`. La portée et les procédures devront être réévaluées si des imports dynamiques, outils de livraison ou sources de versions sont ajoutés.
