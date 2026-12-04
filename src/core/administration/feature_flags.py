"""Gestion persistante des interrupteurs de fonctionnalités.

Les flags sont des surcharges administratives distinctes du statut
 d'implémentation : activer un flag ne crée pas le code d'une fonctionnalité.
"""

from __future__ import annotations

from typing import Any

from core.catalog.catalogue_fonctionnalites import obtenir_catalogue
from core.utils.logs import log_error, log_warning
from users.database import db_execute, db_fetchone, db_fetchall


def _feature_connue(feature_id: str | int) -> tuple[str, dict[str, Any]] | None:
    identifiant = str(feature_id).strip()
    if not identifiant:
        return None
    try:
        catalogue = obtenir_catalogue()
    except Exception as exc:
        log_error(
            message="Impossible de charger le catalogue des fonctionnalités",
            module="FEATURE_FLAGS",
            exception=exc,
        )
        return None
    item = catalogue.get(identifiant)
    return (identifiant, item) if item else None


def est_active(feature_id: str | int) -> bool:
    """Retourne l'état du flag explicite (par défaut : False, échec fermé)."""
    try:
        row = db_fetchone(
            "SELECT actif FROM fonctionnalites_actives WHERE feature_id = ?",
            params=[str(feature_id)],
        )
    except Exception as exc:
        log_error(
            message=f"Impossible de vérifier le feature flag '{feature_id}'",
            module="FEATURE_FLAGS",
            exception=exc,
        )
        return False
    return bool(row[0]) if row else False


def _enregistrer_feature(
    feature_id: str | int,
    actif: bool,
    libelle: str | None = None,
    categorie: str | None = None,
    proprietaire: str | None = None,
) -> bool:
    """Insère ou met à jour un flag; retourne False si l'écriture échoue."""
    resultat = db_execute(
        "INSERT INTO fonctionnalites_actives "
        "(feature_id, actif, libelle, categorie, proprietaire, date_creation) "
        "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT(feature_id) DO UPDATE SET "
        "actif = excluded.actif, "
        "libelle = COALESCE(excluded.libelle, fonctionnalites_actives.libelle), "
        "categorie = COALESCE(excluded.categorie, fonctionnalites_actives.categorie), "
        "proprietaire = COALESCE(excluded.proprietaire, fonctionnalites_actives.proprietaire)",
        params=[str(feature_id), 1 if actif else 0, libelle, categorie, proprietaire],
    )
    return resultat is not None


def journaliser_bascule(
    feature_id: str | int,
    actif: bool,
    auteur_id: int | None = None,
) -> bool:
    """Historise la bascule et son auteur dans la table d'audit dédiée."""
    try:
        resultat = db_execute(
            "INSERT INTO historique_features (feature_id, actif, auteur_id, date_bascule) "
            "VALUES (?, ?, ?, CURRENT_TIMESTAMP)",
            params=[str(feature_id), 1 if actif else 0, auteur_id],
        )
    except Exception as exc:
        log_error(
            message=f"Impossible d'historiser la bascule de la fonctionnalité '{feature_id}'",
            module="FEATURE_FLAGS",
            exception=exc,
        )
        return False
    if resultat is None:
        log_error(
            message=f"Impossible d'historiser la bascule de la fonctionnalité '{feature_id}'",
            module="FEATURE_FLAGS",
        )
        return False
    return True


def _basculer_feature(
    feature_id: str | int,
    actif: bool,
    auteur_id: int | None = None,
    proprietaire: str | None = None,
) -> bool:
    feature = _feature_connue(feature_id)
    if feature is None:
        log_warning(
            message="Bascule refusée : identifiant de fonctionnalité inconnu",
            module="FEATURE_FLAGS",
            extra={"feature_id": str(feature_id)},
        )
        return False

    identifiant, metadonnees = feature
    if not _enregistrer_feature(
        identifiant,
        actif,
        libelle=metadonnees.get("nom"),
        categorie=metadonnees.get("groupe"),
        proprietaire=proprietaire,
    ):
        return False

    journaliser_bascule(identifiant, actif, auteur_id)
    return True


def activer_feature(
    feature_id: str | int,
    libelle: str | None = None,
    categorie: str | None = None,
    proprietaire: str | None = None,
    auteur_id: int | None = None,
) -> bool:
    """Active le flag d'une entrée connue du catalogue et l'audite."""
    feature = _feature_connue(feature_id)
    if feature is None:
        log_warning(
            message="Activation refusée : identifiant de fonctionnalité inconnu",
            module="FEATURE_FLAGS",
            extra={"feature_id": str(feature_id)},
        )
        return False
    identifiant, metadonnees = feature
    resultat = _enregistrer_feature(
        identifiant,
        True,
        libelle=libelle or metadonnees.get("nom"),
        categorie=categorie or metadonnees.get("groupe"),
        proprietaire=proprietaire,
    )
    if resultat:
        journaliser_bascule(identifiant, True, auteur_id)
    return resultat


def desactiver_feature(
    feature_id: str | int,
    libelle: str | None = None,
    categorie: str | None = None,
    proprietaire: str | None = None,
    auteur_id: int | None = None,
) -> bool:
    """Désactive le flag d'une entrée connue du catalogue et l'audite."""
    feature = _feature_connue(feature_id)
    if feature is None:
        log_warning(
            message="Désactivation refusée : identifiant de fonctionnalité inconnu",
            module="FEATURE_FLAGS",
            extra={"feature_id": str(feature_id)},
        )
        return False
    identifiant, metadonnees = feature
    resultat = _enregistrer_feature(
        identifiant,
        False,
        libelle=libelle or metadonnees.get("nom"),
        categorie=categorie or metadonnees.get("groupe"),
        proprietaire=proprietaire,
    )
    if resultat:
        journaliser_bascule(identifiant, False, auteur_id)
    return resultat


def lister_features() -> dict[str, bool]:
    """Retourne les flags explicitement enregistrés (vide en cas d'erreur)."""
    try:
        rows = db_fetchall("SELECT feature_id, actif FROM fonctionnalites_actives")
    except Exception as exc:
        log_error(
            message="Impossible de lister les feature flags",
            module="FEATURE_FLAGS",
            exception=exc,
        )
        return {}
    return {str(row[0]): bool(row[1]) for row in rows}


def lister_catalogue() -> dict[str, dict[str, Any]]:
    """Retourne les lignes de flags persistées, pour compatibilité historique."""
    try:
        rows = db_fetchall(
            "SELECT feature_id, actif, libelle, categorie, priorite, proprietaire, "
            "date_creation, date_expiration FROM fonctionnalites_actives"
        )
    except Exception as exc:
        log_error(
            message="Impossible de lister le catalogue des fonctionnalités",
            module="FEATURE_FLAGS",
            exception=exc,
        )
        return {}

    return {
        str(row[0]): {
            "feature_id": str(row[0]),
            "actif": bool(row[1]),
            "libelle": row[2] or str(row[0]),
            "categorie": row[3],
            "priorite": row[4],
            "proprietaire": row[5],
            "date_creation": row[6],
            "date_expiration": row[7],
        }
        for row in rows
    }


def lister_catalogue_complet() -> dict[str, dict[str, Any]]:
    """Fusionne toutes les entrées catalogue et les flags persistants.

    Les entrées nouvelles du catalogue apparaissent automatiquement sans
    pré-création de ligne DB. Une erreur DB remonte à l'appelant pour éviter
    d'afficher un faux état comme s'il était fiable.
    """
    catalogue = obtenir_catalogue()
    try:
        from core.feature_registry import obtenir_statut_global

        details_implementation = obtenir_statut_global()
    except Exception as exc:
        log_error(
            message="Impossible de charger les détails d'implémentation des fonctionnalités",
            module="FEATURE_FLAGS",
            exception=exc,
        )
        details_implementation = {}
    rows = db_fetchall(
        "SELECT feature_id, actif, proprietaire, date_creation, date_expiration "
        "FROM fonctionnalites_actives"
    )
    flags = {
        str(row[0]): {
            "actif": bool(row[1]),
            "proprietaire": row[2],
            "date_creation": row[3],
            "date_expiration": row[4],
        }
        for row in rows
    }

    resultat: dict[str, dict[str, Any]] = {}
    for identifiant, item in catalogue.items():
        flag = flags.get(str(identifiant))
        details = details_implementation.get(str(identifiant), {})
        resultat[str(identifiant)] = {
            "feature_id": str(identifiant),
            "nom": item.get("nom", str(identifiant)),
            "groupe": item.get("groupe", "Non classée"),
            "statut_impl": details.get("statut_impl", item.get("statut", "inconnu")),
            "module_impl": details.get("impl_module"),
            "fonction_impl": details.get("impl_function"),
            "dependances": details.get("dependances_externes", []),
            "note_impl": details.get("note"),
            "pret": bool(details.get("pret", False)),
            "actif": bool(flag and flag["actif"]),
            "flag_configure": flag is not None,
            "proprietaire": flag.get("proprietaire") if flag else None,
            "date_creation": flag.get("date_creation") if flag else None,
            "date_expiration": flag.get("date_expiration") if flag else None,
        }
    return resultat
