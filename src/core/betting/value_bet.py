# core/betting/value_bet.py
"""
Calcul pur du value bet.

Module sans base de données ni réseau : uniquement des fonctions de calcul
réutilisées par paris_builder et nouveau_prediction pour garantir un verdict
identique (EV strictement supérieure au seuil configuré VALUE_BET_MIN_EV).
"""

from __future__ import annotations

import math

from config import VALUE_BET_MIN_EV
from core.utils.logs import log_warning


def _proba_valide(proba: float) -> bool:
    return proba is not None and math.isfinite(proba) and 0.0 <= proba <= 1.0


def _cote_valide(cote: float) -> bool:
    return cote is not None and math.isfinite(cote) and cote > 1.0


def _seuil_valide(seuil: float) -> bool:
    return seuil is not None and math.isfinite(seuil) and seuil >= 0.0


def calculer_ev(proba: float, cote: float) -> float:
    """Calcule l'espérance mathématique EV = (proba * cote) - 1.

    Args:
        proba: Probabilité de l'issue, comprise entre 0 et 1.
        cote: Cote proposée par le bookmaker, strictement supérieure à 1.

    Raises:
        ValueError: Si la probabilité ou la cote est absente, non finie ou
            hors de son domaine valide.
    """
    if not _proba_valide(proba):
        raise ValueError(f"Probabilité invalide : {proba!r}")
    if not _cote_valide(cote):
        raise ValueError(f"Cote invalide : {cote!r}")
    ev = (proba * cote) - 1
    if not math.isfinite(ev):
        raise ValueError("EV non finie")
    return ev


def est_value_bet(
    proba: float,
    cote: float,
    seuil: float | None = None,
) -> bool:
    """Retourne True si la cote est jouable et que l'EV dépasse le seuil.

    Les entrées absentes, non finies ou hors domaine renvoient False.
    Le seuil par défaut est VALUE_BET_MIN_EV.
    """
    if not _cote_valide(cote) or not _proba_valide(proba):
        return False
    seuil_effectif = VALUE_BET_MIN_EV if seuil is None else seuil
    if not _seuil_valide(seuil_effectif):
        return False
    return calculer_ev(proba, cote) > seuil_effectif


def analyser_value_bet(
    proba: float,
    cote_book: float,
    label: str | None = None,
) -> dict | None:
    """Analyse une issue et retourne son verdict, ou None si invalide."""
    if not _cote_valide(cote_book):
        log_warning(
            f"Cote book invalide pour le value bet : {cote_book!r}",
            "VALUE_BET",
        )
        return None
    if not _proba_valide(proba):
        log_warning(
            f"Probabilité invalide pour le value bet : {proba!r}",
            "VALUE_BET",
        )
        return None

    ev = calculer_ev(proba, cote_book)
    return {
        "label": label,
        "proba": proba,
        "cote_book": cote_book,
        "is_value": ev > VALUE_BET_MIN_EV,
        "ev": ev,
    }
