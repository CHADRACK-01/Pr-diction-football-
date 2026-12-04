# Inventaire des données personnelles

Cet inventaire est extrait des schémas et appels repérés dans le dépôt. Il n'a pas interrogé la base de production : les tables d'extensions optionnelles peuvent donc varier selon le déploiement.

| Catégorie | Exemples de champs | Usage observé |
|---|---|---|
| Compte | ID Telegram, nom public, nom d'affichage, date d'inscription | Compte, sécurité, abonnement |
| Préférences | langue, notifications, équipe favorite, bankroll, parrain | Personnalisation et parcours utilisateur |
| Activité | compteurs journaliers, sessions de pronostic, récompenses | Quotas, reprise de parcours, fidélité |
| Paiement et support | abonnement, montant, référence de preuve, tickets et litiges | Traitement et assistance |
| Administration | identifiants admin, bannissement, traces d'administration | Sécurité et audit |
| Journaux techniques | ID/contextes utilisateur; potentiellement username, détails d'erreur ou arguments DB | Diagnostic et alertes |
| Consentement | identifiant, version du texte, choix et date de modification | Appliquer le choix courant de l'utilisateur |

L'inventaire exécutable est exposé par `core.privacy.operations.inventorier_donnees_personnelles()`. Il couvre le code et les schémas connus, pas les exports hors dépôt, les sauvegardes, la rétention Telegram ni les copies de fournisseurs tiers. Il doit être revu à chaque ajout de table ou de fournisseur.

## Hypothèses et limites

L'application requiert un identifiant Telegram pour fournir le service. Le nom d'affichage et le username sont transmis par Telegram, mais le bot ne doit pas les persister avant l'accord courant. Les données de paiement, de sécurité et d'audit peuvent être soumises à des contraintes distinctes; les durées appropriées doivent être validées par l'exploitant selon son contexte et son conseil juridique. Ce document ne constitue pas un avis juridique.
