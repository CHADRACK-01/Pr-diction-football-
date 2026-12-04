# Conservation des données

`core.privacy.operations.appliquer_duree_conservation(politiques, executer=False)` prend des durées explicites en jours par table. Par défaut, la fonction ne fait qu'un décompte; la suppression exige `executer=True`. Les noms acceptés sont allowlistés : `compteurs_jour` utilise `date`, `sessions_pronostic` utilise `date_maj`. La plage autorisée est de 1 à 36 500 jours.

Aucune durée de conservation n'est imposée par le code : l'exploitant doit définir et valider chaque durée avant toute purge. Les paiements, tickets, litiges et journaux sont exclus de cette purge, car leur traitement nécessite des règles propres. Aucune tâche planifiée n'est configurée automatiquement.

Le script `python scripts/purge_donnees.py --politique TABLE:JOURS` fournit une interface CLI; chaque politique doit être nommée explicitement, répétée si nécessaire, et la simulation est le mode par défaut. Après revue du résultat, l'opérateur peut ajouter `--execute`. Aucune exécution destructive n'est déclenchée par une variable d'environnement ou par un planificateur configuré ici. `--reference-utc` fixe l'instant de référence ISO-8601 afin de reproduire le seuil; une même référence est utilisée pour le comptage et l'exécution.

Exemple de prévisualisation :

```sh
python scripts/purge_donnees.py --politique sessions_pronostic:30 --politique compteurs_jour:90
```

Pour lancer la suppression après validation explicite de la simulation :

```sh
python scripts/purge_donnees.py --politique sessions_pronostic:30 --politique compteurs_jour:90 --execute
```

Les dates malformées non nulles sont comptées et ignorées, jamais supprimées comme si elles étaient expirées; les valeurs vides ou nulles ne sont pas considérées comme expirées. Toute erreur de DB interrompt l'opération transactionnelle et renvoie un échec au lieu de déclarer la purge réussie. Les sauvegardes, journaux hors base et copies de fournisseurs restent hors de ce mécanisme.
