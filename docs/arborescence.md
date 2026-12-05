# Arborescence réelle du dépôt

Ce document décrit la structure présente dans le dépôt, pas une arborescence cible ni un plan de migration. Les chemins ont le préfixe réel `src/` pour le code applicatif et `test/` (singulier) pour les tests. Les caches locaux `.pytest_cache/` et `.ruff_cache/` ne sont pas des dossiers source à versionner.

```text
.
├── app.py, config.py, gunicorn_config.py   # points d'entrée/compatibilité à la racine
├── data/
│   ├── archive_passe/
│   └── saison_actuelle/
├── docs/                                   # spécifications, architecture, exploitation
├── scripts/                                # outils opérateur, audits et développement
├── src/
│   ├── app.py                              # application Telegram
│   ├── core/                               # logique métier, services, adaptateurs
│   ├── telegram_bot/                       # handlers et interfaces Telegram
│   ├── users/                              # comptes et accès base de données
│   └── web/                                # routes/services web
├── test/                                   # suite pytest (répertoire singulier)
├── requirements.txt
├── pyproject.toml
└── pytest.ini
```

Les sous-domaines présents sous `src/core/` comprennent notamment `adaptateurs/`, `administration/`, `api/`, `betting/`, `catalog/`, `data/`, `distribution/`, `education/`, `engagement/`, `experience/`, `features/`, `notifications/`, `predictions/`, `privacy/`, `scheduling/`, `services/` et `utils/`. `src/telegram_bot/` est organisé par interfaces/handlers; `src/users/` sépare notamment `database/`.

## Règles pratiques

- Nouveau code applicatif : `src/`, dans le domaine responsable; nouveaux tests : `test/`.
- Outils d’audit ou de maintenance invoqués explicitement : `scripts/`. Ils doivent annoncer leur périmètre et ne pas effacer/déplacer des fichiers sans approbation et contrôles dédiés.
- Documentation fonctionnelle et technique : `docs/`; les inventaires doivent distinguer le layout vérifié des chemins historiques mentionnés ailleurs.
- Les wrappers `app.py` et `config.py` à la racine sont conservés en attendant une revue de leurs imports et modes de lancement. Ne pas les confondre avec `src/app.py`.
- Aucun dossier autonome `migrations/` ni `tests/` n'est présumé par cette carte. Des opérations de schéma existent dans le code de persistance; leur extraction ou suppression exige une stratégie de compatibilité des bases et tests de migration, non couverte ici.
- Les imports statiques ne recensent pas nécessairement les plugins, importlib dynamique, commandes manuelles ou consommateurs de déploiement externes. Avant tout déplacement, vérifier tests, scripts, `feature_registry`, configuration de lancement et cartographie des dépendances.

## Documents complémentaires

- [`ARCHITECTURE.md`](ARCHITECTURE.md) : responsabilités et règles de dépendance à l’échelle logique; certains chemins de son historique peuvent différer du layout réel ci-dessus.
- [`specifications/cartographie_dependances_etape_D.md`](specifications/cartographie_dependances_etape_D.md) : modules parallèles et zones de compatibilité identifiées; c’est un inventaire de risques, pas une autorisation de supprimer.
- [`audits_hygiene.md`](audits_hygiene.md) : commandes et limites des audits non destructifs 691–695.
- [`dette_technique.md`](dette_technique.md) : indicateurs, commandes, hypothèses et limites des audits 696–700.
- [`07_Fonctionnalites_625_a_700.txt`](07_Fonctionnalites_625_a_700.txt) : fiches sources des fonctionnalités 696–700.

Le vérificateur `scripts/verifier_arborescence.py` contrôle les principaux chemins présents. Il n’essaie pas de réorganiser le dépôt.
