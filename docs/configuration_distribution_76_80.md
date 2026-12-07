# Configuration et limites d’intégration — fonctionnalités 76 à 80

Les fonctionnalités du lot privilégient les traitements locaux et isolent les opérations externes. Aucun secret n’est stocké dans le dépôt. Les fonctions d’envoi lisent la configuration depuis l’environnement à l’exécution; une configuration absente ou invalide bloque l’envoi et produit une alerte d’administration sans inclure de jeton, mot de passe, adresse destinataire ou réponse brute du fournisseur.

## 76 — Publication Facebook (et adaptateur partagé 279)

La publication appelle Meta Graph API sur la Page explicitement configurée. Elle n’envoie pas automatiquement le ticket du jour : la construction du ticket, le consentement éditorial, le déclencheur, l’idempotence et les reprises restent à relier. L’appel est limité à une Page; le jeton est passé dans l’en-tête `Authorization`, jamais dans l’URL.

Variables requises :

- `FACEBOOK_PAGE_ID` : identifiant numérique de la Page autorisée.
- `FACEBOOK_ACCESS_TOKEN` : jeton de Page Meta avec les permissions nécessaires.
- `FACEBOOK_API_VERSION` : version Graph API supportée et activée pour l’application, au format `vN.N`.

Configurer également le feature flag `FEATURE_076_ENABLED` uniquement après avoir obtenu les autorisations Meta et vérifié la Page. L’extension 279 utilise le même adaptateur et les mêmes variables. Aucun appel réel n’est requis pour les tests; les réponses HTTP sont simulées.

## 77 — Légende TikTok

`generer_legende_tiktok` est déterministe et local. Il exige un match, un pronostic et trois raisons vérifiables fournies par l’appelant. Il ne calcule pas de probabilité, ne complète pas des faits manquants et ne publie rien sur TikTok. Aucune variable d’environnement n’est nécessaire.

## 78 — Story Instagram

`generer_template_story_instagram` produit localement une image PNG de 1080 × 1920 (ratio 9:16), encodée en base64 afin que l’appelant puisse la décoder et la transmettre à Telegram ou la sauvegarder. Le ticket est fourni par l’appelant. Le logo doit être fourni comme bytes ou défini par `INSTAGRAM_STORY_LOGO_PATH`; le fichier est limité à 2 Mio et contrôlé comme image avant rendu. La fonction ne contacte ni ne publie sur Instagram. Une publication Meta ultérieure nécessiterait une intégration séparée, autorisée et configurée.

## 79 — Rapport mensuel PDF

`generer_rapport_mensuel_pdf` crée un document PDF d’une page à partir d’agrégats déjà fournis : mois `AAAA-MM`, paris résolus, paris gagnés, mises et retours. Les taux, bénéfice net et ROI sont calculés à partir de ces agrégats; le ROI n’est pas calculé si les mises sont nulles. **L’appelant doit impérativement filtrer les données par utilisateur et période**. Le dépôt ne fournit pas encore un schéma historique mensuel vérifié; le handler utilisateur, la requête de données et l’envoi Telegram ne sont donc pas activés par cette fonction.

Dépendance locale : `reportlab` (déclarée dans `requirements.txt`). Aucun secret ou fournisseur externe n’est requis.

## 80 — Résumé email hebdomadaire

`generer_resume_email_hebdo` prépare un résumé texte et compte les résultats explicitement reconnus. `envoyer_resume_email_hebdo` ne tente aucun envoi sans `consentement=True`. L’appelant doit en plus fournir une adresse vérifiée, exclure les utilisateurs désinscrits et préparer des pronostics appartenant au destinataire. Le scheduler du dimanche, le stockage des préférences/consentements et la vérification d’adresse ne sont pas encore connectés.

Variables SMTP toutes requises :

- `EMAIL_SMTP_HOST`
- `EMAIL_SMTP_PORT` (port SMTP STARTTLS, généralement fourni par l’administrateur du service)
- `EMAIL_SMTP_USERNAME`
- `EMAIL_SMTP_PASSWORD`
- `EMAIL_FROM` (adresse expéditrice vérifiée)

STARTTLS avec validation du certificat est imposé. Les paramètres et secrets sont lus avec le résolveur `lire_env`; l’absence de configuration bloque l’envoi. Tester uniquement avec un serveur simulé, jamais avec un compte de production dans la suite unitaire. Le flag `FEATURE_080_ENABLED` ne doit être activé qu’après ajout des préférences, du contrôle de désinscription et du scheduler idempotent.

## État de livraison

Les fonctions sont testables indépendamment et les intégrations Facebook/SMTP savent lire leurs variables d’environnement. Les IDs 76, 78, 79 et 80 restent marqués partiels, car leurs workflows d’automatisation, données, consentements ou ressources opérationnelles ne sont pas tous branchés. Le générateur local 77 est autonome. Aucun résultat de pari ou gain potentiel n’est présenté comme garanti.
