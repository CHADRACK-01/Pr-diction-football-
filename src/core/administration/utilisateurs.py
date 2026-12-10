# core/administration/utilisateurs.py
"""Filtres de consultation des utilisateurs réservés aux administrateurs."""

from __future__ import annotations

from typing import Any

from core.utils.logs import log_error, log_info
from users.database import get_connection

_REQUETES_STATUT = {
    "gratuit": "lower(COALESCE(u.status, 'free')) = 'free'",
    "premium": "lower(u.status) = 'premium' AND datetime(u.date_expiration) > datetime('now')",
    "expire": "lower(u.status) = 'premium' AND (u.date_expiration IS NULL OR datetime(u.date_expiration) IS NULL OR datetime(u.date_expiration) <= datetime('now'))",
    "bloque": "EXISTS (SELECT 1 FROM bannis b WHERE b.user_id = u.user_id AND (b.expire_le IS NULL OR datetime(b.expire_le) > datetime('now'))) ",
    "vip": "lower(u.status) = 'vip'",
    "revendeur": "lower(u.status) = 'revendeur'",
}


def _est_admin(admin_id: int | None) -> bool:
    if isinstance(admin_id, bool) or not isinstance(admin_id, int) or admin_id <= 0:
        return False
    try:
        from users.admin import est_administrateur

        return bool(est_administrateur(admin_id))
    except Exception:
        return False


def gestion_utilisateurs_statut(
    action: str = "lister",
    user_id: int | None = None,
    *,
    statut: str | None = None,
    administrateur_id: int | None = None,
    limite: int = 50,
    offset: int = 0,
    **kwargs,
) -> dict[str, Any]:
    """Liste les comptes correspondant à un des six statuts du catalogue.

    Les états VIP et revendeur sont lus depuis ``utilisateurs.status`` si le
    déploiement les utilise; aucun rôle manquant n'est créé implicitement.
    """
    del user_id, kwargs
    if not _est_admin(administrateur_id):
        return {"succes": False, "message": "Accès réservé aux administrateurs", "utilisateurs": []}
    if action not in {"lister", "filtrer"}:
        return {"succes": False, "message": "Action invalide", "utilisateurs": []}
    if not isinstance(statut, str) or statut.strip().lower() not in _REQUETES_STATUT:
        return {"succes": False, "message": "Statut invalide", "utilisateurs": []}
    if isinstance(limite, bool) or not isinstance(limite, int) or not 1 <= limite <= 100:
        return {"succes": False, "message": "La limite doit être comprise entre 1 et 100", "utilisateurs": []}
    if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= 1_000_000:
        return {"succes": False, "message": "Décalage invalide", "utilisateurs": []}

    code_statut = statut.strip().lower()
    requete = _REQUETES_STATUT[code_statut]
    conn = None
    try:
        conn = get_connection()
        total = conn.execute(
            f"SELECT COUNT(*) FROM utilisateurs u WHERE {requete}"
        ).fetchone()[0]
        lignes = conn.execute(
            f"""SELECT u.user_id, u.username, u.first_name, u.status,
                       u.date_inscription, u.date_expiration
                FROM utilisateurs u WHERE {requete}
                ORDER BY u.date_inscription DESC, u.user_id DESC LIMIT ? OFFSET ?""",
            (limite, offset),
        ).fetchall()
        colonnes = ("user_id", "username", "first_name", "status", "date_inscription", "date_expiration")
        utilisateurs = [dict(zip(colonnes, ligne, strict=True)) for ligne in lignes]
        log_info(
            "Filtre administrateur utilisateurs consulté",
            "ADMINISTRATION",
            extra={"admin_id": administrateur_id, "statut": code_statut, "total": total},
        )
        return {
            "succes": True,
            "statut": code_statut,
            "utilisateurs": utilisateurs,
            "total": int(total or 0),
            "limite": limite,
            "offset": offset,
            "message": f"{int(total or 0)} utilisateur(s) correspondant au statut {code_statut}",
        }
    except Exception as exc:
        log_error("Erreur de filtrage des utilisateurs", "ADMINISTRATION", exception=exc)
        return {"succes": False, "message": "Filtre indisponible", "utilisateurs": [], "total": 0}
    finally:
        if conn is not None:
            conn.close()
