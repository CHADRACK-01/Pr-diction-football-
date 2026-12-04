"""Contrôle d'accès explicite, à moindre privilège, aux données sensibles.

Ce module n'intercepte pas les requêtes SQL génériques. Les services doivent
l'appeler lorsqu'ils franchissent une frontière de propriété ou d'administration.
"""

from __future__ import annotations

from typing import Any

# Les utilisateurs ne peuvent agir que sur leurs propres données personnelles.
_ACCES_PROPRIETAIRE = {
    "donnees_utilisateur": {"read", "export", "delete"},
    "consentement": {"read", "write"},
    "preferences": {"read", "write"},
}

# Un accès transversal exige un rôle admin vérifié depuis la source d'autorité.
_ACCES_ADMIN = {
    "donnees_utilisateur": {"read", "export", "delete"},
    "utilisateurs": {"read", "update", "delete"},
    "paiements": {"read", "review"},
    "journaux": {"read"},
    "support": {"read", "update"},
    "configuration": {"read", "write"},
}


def verifier_acces_donnees(
    principal_id: int,
    ressource: str,
    action: str,
    cible_id: int | None = None,
) -> dict[str, Any]:
    """Évalue l'accès au moindre privilège; refuse les entrées inconnues/pannes.

    ``principal_id`` doit provenir d'une identité authentifiée (Telegram ou
    session admin). Le rôle administrateur est toujours relu via
    ``users.admin.est_administrateur`` et n'est jamais accepté comme booléen fourni
    par l'appelant. ``cible_id`` identifie le propriétaire des données.
    """
    if isinstance(principal_id, bool) or not isinstance(principal_id, int) or principal_id <= 0:
        return {"autorise": False, "motif": "principal_invalide"}
    if cible_id is not None and (
        isinstance(cible_id, bool) or not isinstance(cible_id, int) or cible_id <= 0
    ):
        return {"autorise": False, "motif": "cible_invalide"}
    if not isinstance(ressource, str) or not isinstance(action, str):
        return {"autorise": False, "motif": "permission_inconnue"}

    proprietaire = _ACCES_PROPRIETAIRE.get(ressource, set())
    if cible_id == principal_id and action in proprietaire:
        return {"autorise": True, "motif": "proprietaire"}

    actions_admin = _ACCES_ADMIN.get(ressource, set())
    if action not in actions_admin:
        return {"autorise": False, "motif": "permission_inconnue"}

    try:
        from users.admin import est_administrateur

        est_admin = est_administrateur(principal_id)
    except Exception:
        est_admin = False
    if not est_admin:
        return {"autorise": False, "motif": "admin_requis"}
    return {"autorise": True, "motif": "administrateur"}
