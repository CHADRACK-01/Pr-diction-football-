# Configuration du relais WhatsApp (fonctionnalité 75)

Le bot utilise l’API officielle WhatsApp Business Cloud de Meta pour envoyer un message à un destinataire individuel. Cette API ne fournit pas ici de relais natif vers les groupes ou chaînes WhatsApp; la fonctionnalité reste donc partielle par rapport à une réplication de canal. Aucun envoi n’est simulé : sans configuration complète, la fonction retourne `configuration_manquante`, journalise une alerte assainie pour l’administration et n’effectue aucune requête réseau.

Définir ces variables dans l’environnement du processus (ne pas les committer) :

```dotenv
WHATSAPP_CLOUD_API_TOKEN=<jeton d’accès WhatsApp Cloud API>
WHATSAPP_PHONE_NUMBER_ID=<identifiant numérique du numéro expéditeur>
WHATSAPP_API_VERSION=<version Graph API actuellement supportée>
```

Les trois variables sont requises. Définir `WHATSAPP_API_VERSION` selon la version active/supportée pour le compte Meta au moment du déploiement, plutôt que dépendre d’un défaut codé en dur. Le jeton est envoyé uniquement dans l’en-tête Bearer HTTPS; il n’est jamais renvoyé par la fonction ni journalisé. Le destinataire, au format international E.164, et le corps du message sont également absents des logs.

La fonction `core.distribution.outils_distribution.sync_canal_whatsapp(numero, message)` valide le numéro, l’identifiant expéditeur, la version d’API et le texte (1 à 4096 caractères), puis effectue une requête avec un délai maximal de 10 secondes. Un retour positif signifie que le fournisseur a accepté la requête, pas que le destinataire l’a lue. Les envois initiés par l’entreprise peuvent nécessiter un modèle de message approuvé par Meta hors de la fenêtre de service WhatsApp; l’application doit aussi respecter les permissions, consentements, limites et règles applicables au compte.

En cas de refus HTTP ou d’exception, l’appelant reçoit un message générique et l’administration est alertée par le système de logs existant. Les secrets et corps de réponse du fournisseur ne sont pas copiés dans les journaux.
