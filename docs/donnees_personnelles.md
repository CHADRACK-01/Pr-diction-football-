# Inventaire des données personnelles

Cet inventaire est extrait des schémas et appels repérés dans le dépôt. Il n'a pas interrogé la base de production : les tables d'extensions optionnelles peuvent varier selon le déploiement.

| Catégorie | Exemples de champs | Usage observé |
|---|---|---|
| Compte | ID Telegram, nom public, nom d'affichage, date d'inscription | Compte, sécurité, abonnement |
| Préférences | langue, notifications, équipe favorite, bankroll, parrain | Personnalisation et parcours utilisateur |
| Activité | compteurs journaliers, sessions de pronostic, XP, dates d'activité et récompenses | Quotas, reprise de parcours, fidélité |
| Paiement et support | abonnement, montant, référence de preuve, tickets et litiges | Traitement et assistance |
| Administration | identifiants admin, bannissement, traces d'administration | Sécurité et audit |
| Journaux techniques | ID/contextes utilisateur; potentiellement username, détails d'erreur ou arguments DB | Diagnostic et alertes |
| Consentement | identifiant, version du texte, choix et date de modification | Appliquer le choix courant de l'utilisateur |

L'inventaire exécutable est exposé par `core.privacy.operations.inventorier_donnees_personnelles()`. Il couvre le code et les schémas connus, pas les exports hors dépôt, les sauvegardes, la rétention Telegram ni les copies de fournisseurs tiers. Il doit être revu à chaque ajout de table ou de fournisseur.

## Hypothèses et limites

L'application requiert un identifiant Telegram pour fournir le service. Le nom d'affichage et le username sont transmis par Telegram, mais le bot ne doit pas les persister avant l'accord courant. Les données de paiement, de sécurité et d'audit peuvent être soumises à des contraintes distinctes; les durées appropriées doivent être validées par l'exploitant selon son contexte et son conseil juridique. Ce document ne constitue pas un avis juridique.

## Export personnel

La commande `/exporter_mes_donnees` envoie un fichier JSON uniquement en conversation privée. Elle utilise l'identité issue du compte Telegram connecté et un contrôle propriétaire/admin explicite. La projection n'inclut que des tables et colonnes allowlistées présentes dans la base active; les IDs d'administrateurs, détails libres de support, preuves de paiement, références techniques, journaux d'audit et données de tiers sont exclus. Les tables absentes apparaissent comme listes vides. Les colonnes allowlistées absentes sont omises lorsqu'une projection reste possible; si la table ne permet pas une projection sûre, l'export entier échoue sans données. Une panne de base ne produit pas d'export partiel.

Pour le registre des finalités et éléments à confirmer, voir [`registre_traitements.md`](registre_traitements.md).
