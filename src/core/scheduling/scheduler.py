"""Boucle planifiée, indépendante des routes Flask."""

import time
from datetime import datetime

from core.utils.logs import log_error, log_info


class SchedulerState:
    def __init__(self):
        self.alertes_live = None
        self.sante_apis = None
        self.quota_apis = None
        self.pic_erreurs = None


def cle_intervalle(now, date_du_jour, minutes):
    return f"{date_du_jour}-{now.hour:02d}-{now.minute // minutes}"


def lancer_scheduler(*, bot, timezone, initialiser_bdd, get_parametre,
                     obtenir_derniere_execution, persister_derniere_execution,
                     expirer_premiums, alerter_admin=None, controler_quota=None,
                     controler_pic=None, mode_test=False, sleep_seconds=60):
    """Boucle principale avec services injectés pour faciliter les tests."""
    state = SchedulerState()

    if mode_test:
        log_info("Mode Test : scheduler désactivé.", "SCHEDULER")
        return

    log_info("Scheduler démarré...", "SCHEDULER")
    while True:
        try:
            now = datetime.now(timezone)
            date_du_jour = now.strftime("%Y-%m-%d")

            try:
                heure_notif = int(get_parametre("notif_heure", "8"))
            except (TypeError, ValueError):
                heure_notif = 8

            initialiser_bdd()

            # 02:00 — Mise à jour des résultats : rattrapage dès que 02:00 est atteinte.
            if now.hour >= 2:
                if obtenir_derniere_execution("maj_resultats") != date_du_jour:
                    try:
                        from core.scheduling.jobs import mettre_a_jour_resultats
                        resultat = mettre_a_jour_resultats()
                        if resultat is not None:
                            persister_derniere_execution("maj_resultats", date_du_jour)
                    except Exception as e:
                        log_error("Erreur maj résultats", "SCHEDULER", exception=e)

            # 03:00 — Téléchargement matchs : rattrapage dès que 03:00 est atteinte.
            if now.hour >= 3:
                if obtenir_derniere_execution("telechargement") != date_du_jour:
                    try:
                        from core.scheduling.jobs import telecharger_matchs
                        resultat = telecharger_matchs()
                        if resultat is not None:
                            persister_derniere_execution("telechargement", date_du_jour)
                    except Exception as e:
                        log_error("Erreur téléchargement matchs", "SCHEDULER", exception=e)

                # 03:05 — Nettoyage vieilles données (rattrapage dès 03:05).
                if (now.hour, now.minute) >= (3, 5) and obtenir_derniere_execution("nettoyage_donnees") != date_du_jour:
                    try:
                        from core.scheduling.jobs import nettoyer_matchs_anciens
                        resultat = nettoyer_matchs_anciens()
                        if resultat is not None:
                            persister_derniere_execution("nettoyage_donnees", date_du_jour)
                    except Exception as e:
                        log_error("Erreur nettoyage vieilles données", "SCHEDULER", exception=e)

                # 03:15 — Expiration des abonnements premium (rattrapage dès 03:15).
                if (now.hour, now.minute) >= (3, 15) and obtenir_derniere_execution("expiration_premium") != date_du_jour:
                    try:
                        nombre = expirer_premiums()
                        persister_derniere_execution("expiration_premium", date_du_jour)
                        log_info(f"Expiration premium : {nombre} compte(s) basculé(s)", "SCHEDULER")
                    except Exception as e:
                        log_error("Erreur expiration premium", "SCHEDULER", exception=e)

            cle_live = cle_intervalle(now, date_du_jour, 5)
            if state.alertes_live != cle_live:
                state.alertes_live = cle_live
                try:
                    from core.administration.alertes_live import verifier_buts_live
                    verifier_buts_live(bot)
                except Exception as e:
                    log_error("Erreur alertes live", "SCHEDULER", exception=e)

            cle_api = f"api-{date_du_jour}-{now.hour:02d}-{now.minute // 15}"
            if state.sante_apis != cle_api:
                state.sante_apis = cle_api
                try:
                    from core.administration.alerte_apis import verifier_et_alerter
                    verifier_et_alerter(alerter_admin or (lambda texte: None))
                except Exception as e:
                    log_error("Erreur contrôle APIs", "SCHEDULER", exception=e)

            cle_quota = f"quota-{date_du_jour}-{now.hour:02d}"
            if state.quota_apis != cle_quota:
                state.quota_apis = cle_quota
                try:
                    if controler_quota:
                        controler_quota()
                except Exception as e:
                    log_error("Erreur contrôle quota", "SCHEDULER", exception=e)

            cle_pic = f"pic-{date_du_jour}-{now.hour:02d}-{now.minute // 5}"
            if state.pic_erreurs != cle_pic:
                state.pic_erreurs = cle_pic
                try:
                    if controler_pic:
                        controler_pic()
                except Exception as e:
                    log_error("Erreur contrôle pic d’erreurs", "SCHEDULER", exception=e)

            time.sleep(sleep_seconds)
        except Exception as e:
            log_error("Erreur critique scheduler", "SCHEDULER", exception=e)
            time.sleep(sleep_seconds)
