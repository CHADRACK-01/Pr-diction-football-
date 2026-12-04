# Conservation des données

`core.privacy.operations.appliquer_duree_conservation(politiques, executer=False)` prend des durées explicites en jours par table. Par défaut, la fonction ne fait qu'un décompte; la suppression exige `executer=True`. Les noms acceptés sont allowlistés : `compteurs_jour` utilise `date`, `sessions_pronostic` utilise `date_maj`. La plage autorisée est de 1 à 36 500 jours.

Aucune durée de conservation n'est imposée par le code : l'exploitant doit définir et valider chaque durée avant toute purge. Les paiements, tickets, litiges et journaux sont exclus de cette purge automatique, car leur traitement nécessite des règles propres. Il n'existe pas encore de planificateur configuré pour lancer ces purges automatiquement.

Exemple de prévisualisation :

```python
appliquer_duree_conservation({"sessions_pronostic": 30, "compteurs_jour": 90})
```

Pour lancer la suppression après revue du résultat, ajouter explicitement `executer=True`. Toute erreur interrompt la transaction et renvoie un échec au lieu de déclarer la purge réussie.
