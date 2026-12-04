# Effacement des données utilisateur

L'utilisateur peut lancer `/effacer_mes_donnees`, puis confirmer dans le bouton Telegram. La fonction `core.privacy.operations.effacer_donnees_utilisateur(user_id, confirmer=True)` effectue l'effacement des références connues en transaction et utilise une liste fixe de tables et colonnes; les noms fournis par un utilisateur ne sont jamais interpolés dans le SQL. Sans confirmation explicite, aucune suppression n'est effectuée.

Le traitement retire notamment le compte, les préférences, quotas, sessions, données d'engagement et références de paiements, ainsi que les tables d'extensions connues lorsqu'elles sont présentes. Les liens de parrainage et l'utilisateur associé à un code déjà utilisé sont dissociés. En cas d'erreur, la transaction est annulée.

Cette opération porte uniquement sur les lignes connues de la base connectée. Elle ne peut supprimer des logs déjà écrits dans le système de fichiers ou envoyés à l'administration, des sauvegardes, les copies détenues par Telegram ou celles des fournisseurs de paiement/données. La durée de ces copies et les obligations éventuelles de conservation doivent être gérées séparément. L'allowlist doit être mise à jour lors de l'ajout d'une nouvelle table utilisateur.
