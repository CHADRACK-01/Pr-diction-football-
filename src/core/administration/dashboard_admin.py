# core/administration/dashboard_admin.py
"""Métriques administrateur récentes, calculées depuis la base active."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from core.utils.logs import log_error, log_info
from users.database import get_connection


FENETRE_ACTIVITE_MINUTES = 5


def _est_admin(admin_id: int | None) -> bool:
    if isinstance(admin_id, bool) or not isinstance(admin_id, int) or admin_id <= 0:
        return False
    try:
        from users.admin import est_administrateur

        return bool(est_administrateur(admin_id))
    except Exception:
        return False


def enregistrer_activite_telegram(bot: Any) -> bool:
    """Enregistre les mises à jour Telegram des utilisateurs ayant consenti."""
    if bot is None or not callable(getattr(bot, "set_update_listener", None)):
        return False

    def _listener(messages):
        user_ids = {
            message.from_user.id
            for message in messages or []
            if getattr(message, "from_user", None) is not None
            and isinstance(getattr(message.from_user, "id", None), int)
            and not isinstance(message.from_user.id, bool)
            and message.from_user.id > 0
            and not getattr(message.from_user, "is_bot", False)
        }
        if not user_ids:
            return
        conn = None
        try:
            conn = get_connection()
            conn.execute("BEGIN")
            for user_id in user_ids:
                conn.execute(
                    """INSERT INTO activite_utilisateur (user_id, derniere_activite)
                       SELECT ?, CURRENT_TIMESTAMP
                       WHERE EXISTS (
                           SELECT 1 FROM consentements_utilisateur
                           WHERE user_id = ? AND accepte = 1 AND version = ?
                       )
                       ON CONFLICT(user_id) DO UPDATE SET
                         derniere_activite = excluded.derniere_activite""",
                    (user_id, user_id, "v1"),
                )
            conn.commit()
        except Exception as exc:
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    pass
            log_error("Échec d'enregistrement de l'activité Telegram", "DASHBOARD_ADMIN", exception=exc)
        finally:
            if conn is not None:
                conn.close()

    try:
        bot.set_update_listener(_listener)
        return True
    except Exception as exc:
        log_error("Impossible d'installer le suivi d'activité Telegram", "DASHBOARD_ADMIN", exception=exc)
        return False


def dashboard_admin_temps_reel(administrateur_id: int | None = None) -> dict[str, Any]:
    """Retourne le nombre d'utilisateurs actifs, pronostics envoyés et paiements du jour."""
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs"}

    conn = None
    try:
        conn = get_connection()
        utilisateurs_total = conn.execute("SELECT COUNT(*) FROM utilisateurs").fetchone()[0]
        premiums = conn.execute(
            """SELECT COUNT(*) FROM utilisateurs
               WHERE lower(status) = 'premium' AND datetime(date_expiration) > datetime('now')"""
        ).fetchone()[0]
        actifs = conn.execute(
            """SELECT COUNT(*) FROM activite_utilisateur
               WHERE datetime(derniere_activite) >= datetime('now', ?)""",
            (f"-{FENETRE_ACTIVITE_MINUTES} minutes",),
        ).fetchone()[0]
        pronostics = conn.execute(
            """SELECT COUNT(*) FROM resultats_pronostics
               WHERE envoye_le IS NOT NULL
                 AND date(envoye_le, '+1 hour') = date('now', '+1 hour')"""
        ).fetchone()[0]
        paiements = conn.execute(
            """SELECT COUNT(*)
               FROM paiements_attente
               WHERE statut = 'valide'
                 AND date(date_validation, '+1 hour') = date('now', '+1 hour')"""
        ).fetchone()
        donnees = {
            "succes": True,
            "utilisateurs": {
                "total": int(utilisateurs_total or 0),
                "premium": int(premiums or 0),
                "gratuit": max(int(utilisateurs_total or 0) - int(premiums or 0), 0),
                "en_ligne": int(actifs or 0),
                "fenetre_activite_minutes": FENETRE_ACTIVITE_MINUTES,
            },
            "pronostics_du_jour": {"total": int(pronostics or 0), "envoyes": int(pronostics or 0)},
            "paiements_du_jour": {
                "total": int((paiements or (0,))[0] or 0),
            },
            "mis_a_jour_le": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        log_info("Dashboard temps réel consulté", "DASHBOARD_ADMIN", extra={"admin_id": administrateur_id})
        return donnees
    except Exception as exc:
        log_error("Erreur de lecture du dashboard administrateur", "DASHBOARD_ADMIN", exception=exc)
        return {"succes": False, "message": "Dashboard temporairement indisponible"}
    finally:
        if conn is not None:
            conn.close()
