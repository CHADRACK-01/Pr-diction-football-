# Consentement au stockage

Au premier `/start` sans accord enregistré pour la version courante, le bot présente `/confidentialite` et les boutons d'acceptation/refus. L'enregistrement du compte est suspendu avant l'acceptation. Un handler placé avant les commandes métier bloque les messages nécessitant du stockage tant qu'un accord valide n'existe pas; un incident DB bloque l'accès par défaut.

Le choix est conservé dans `consentements_utilisateur` avec l'identifiant Telegram, la version et la date. L'accord courant est `v1`; toute modification importante du texte doit faire évoluer cette version. Le refus est mémorisé afin d'éviter les demandes répétées et bloque les fonctions métier. Un utilisateur déjà connu mais sans choix explicite devra choisir à nouveau. `/effacer_mes_donnees` permet une demande d'effacement confirmée.

Hypothèse fonctionnelle : les données strictement nécessaires à l'enregistrement du choix lui-même sont conservées pour appliquer ce choix; les métadonnées Telegram reçues et traitées par la plateforme, les traces techniques préexistantes, les copies et obligations de conservation ne sont pas annulées par ce mécanisme. Le texte doit être relu et validé par l'exploitant selon les pays et services réellement utilisés; il ne constitue pas un consentement juridiquement certifié.
