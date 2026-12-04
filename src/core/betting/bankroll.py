# core/betting/bankroll.py
"""
Gestion de bankroll et mise Kelly fractionné (fonctionnalités 41 et 42).

Calcule la mise optimale selon la formule de Kelly, avec fractionnement
pour la prudence, et vérifie les plafonds de bankroll.

Aucune dépendance externe : calcul pur.
"""

from __future__ import annotations

import math
from typing import Any

from core.domaine import Bankroll
from core.exceptions import BankrollInsuffisanteError
from core.utils.logs import log_info, log_warning


def _valider_fini(nom: str, valeur: float) -> None:
    """Refuse les valeurs non numériques ou non finies avant tout calcul."""
    try:
        fini = math.isfinite(valeur)
    except (TypeError, ValueError, OverflowError):
        fini = False
    if not fini:
        raise ValueError(f"{nom} doit être un nombre fini.")


def _valider_bankroll(bankroll: Bankroll) -> None:
    _valider_fini("montant_total", bankroll.montant_total)
    _valider_fini("pourcentage_mise", bankroll.pourcentage_mise)
    if bankroll.montant_total < 0:
        raise ValueError("montant_total ne peut pas être négatif.")
    if not (0.0 < bankroll.pourcentage_mise <= 10.0):
        raise ValueError("pourcentage_mise doit être dans (0, 10].")
    _valider_fini("plafond_mise", bankroll.plafond_mise())


def _valider_resultat(resultat: dict[str, Any]) -> None:
    for nom, valeur in resultat.items():
        if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
            _valider_fini(nom, valeur)


def calculer_mise_kelly(
    bankroll: Bankroll,
    proba: float,
    cote: float,
    fraction_kelly: float = 0.25,
) -> dict[str, float]:
    """Calcule la mise optimale selon Kelly fractionné, avec entrées finies."""
    _valider_bankroll(bankroll)
    _valider_fini("proba", proba)
    _valider_fini("cote", cote)
    _valider_fini("fraction_kelly", fraction_kelly)
    if not (0.0 <= proba <= 1.0):
        raise ValueError("La probabilité doit être comprise entre 0 et 1.")
    if cote <= 1.0:
        raise ValueError("La cote doit être strictement supérieure à 1.0.")
    if not (0.0 <= fraction_kelly <= 1.0):
        raise ValueError("La fraction Kelly doit être comprise entre 0 et 1.")

    b = cote - 1.0
    p = proba
    q = 1.0 - p
    kelly_fraction = (p * b - q) / b if b > 0 else 0.0
    if kelly_fraction <= 0:
        resultat = {
            "kelly_fraction": 0.0,
            "mise_kelly": 0.0,
            "mise_recommandee": 0.0,
            "plafond_bankroll": bankroll.plafond_mise(),
            "pourcentage_bankroll": 0.0,
            "autorisee": False,
        }
        _valider_resultat(resultat)
        return resultat

    mise_kelly = bankroll.montant_total * kelly_fraction * fraction_kelly
    mise_recommandee = min(mise_kelly, bankroll.plafond_mise())
    autorisee = mise_recommandee > 0
    pourcentage = (mise_recommandee / bankroll.montant_total * 100) if bankroll.montant_total > 0 else 0.0
    resultat = {
        "kelly_fraction": round(kelly_fraction, 4),
        "mise_kelly": round(mise_kelly, 2),
        "mise_recommandee": round(mise_recommandee, 2),
        "plafond_bankroll": bankroll.plafond_mise(),
        "pourcentage_bankroll": round(pourcentage, 2),
        "autorisee": autorisee,
    }
    _valider_resultat(resultat)
    log_info(
        "Mise Kelly calculée", "BANKROLL",
        extra={
            "user_id": bankroll.user_id, "proba": proba, "cote": cote,
            "kelly_fraction": round(kelly_fraction, 4),
            "mise_recommandee": round(mise_recommandee, 2), "autorisee": autorisee,
        },
    )
    return resultat


def plan_mise_fixe(
    bankroll: Bankroll,
    pourcentage: float | None = None,
) -> dict[str, float]:
    """Plan de mise fixe : un pourcentage constant de la bankroll par pari."""
    _valider_bankroll(bankroll)
    pct = pourcentage if pourcentage is not None else bankroll.pourcentage_mise
    _valider_fini("pourcentage", pct)
    if not (0.0 < pct <= 10.0):
        raise ValueError("Le pourcentage doit être compris entre 0 et 10.")
    mise = bankroll.montant_total * pct / 100.0
    plafond = bankroll.plafond_mise()
    mise = min(mise, plafond)
    resultat = {
        "mise": round(mise, 2),
        "pourcentage_applique": round(pct, 2),
        "plafond": plafond,
        "autorisee": mise > 0,
    }
    _valider_resultat(resultat)
    return resultat


def plan_mise_progresif(
    bankroll: Bankroll,
    pertes_consecutives: int,
    type_plan: str = "martingale_douce",
) -> dict[str, float]:
    """Plan progressif (Martingale douce ou Fibonacci), avec validation."""
    _valider_bankroll(bankroll)
    _valider_fini("pertes_consecutives", pertes_consecutives)
    if isinstance(pertes_consecutives, bool) or not isinstance(pertes_consecutives, int) or pertes_consecutives < 0:
        raise ValueError("pertes_consecutives doit être un entier positif ou nul.")
    plafond = bankroll.plafond_mise()
    base = bankroll.montant_total * bankroll.pourcentage_mise / 100.0
    if type_plan == "fibonacci":
        if pertes_consecutives > 1500:
            raise ValueError("Le multiplicateur calculé doit rester fini.")
        a, b = 1, 1
        for _ in range(pertes_consecutives):
            a, b = b, a + b
            if a > 10**308:
                raise ValueError("Le multiplicateur calculé doit rester fini.")
        multiplicateur = float(a)
    else:
        # Dès trois pertes, la martingale est au plafond : évite les puissances extrêmes.
        multiplicateur = 3.0 if pertes_consecutives >= 3 else 1.5 ** pertes_consecutives
    mise = min(base * multiplicateur, plafond)
    avertissement = None
    if pertes_consecutives >= 3:
        avertissement = (
            "Plan de mise progressif après 3 pertes consécutives : "
            "risque accru. Pensez à faire une pause."
        )
    resultat = {
        "mise": round(mise, 2),
        "multiplicateur": round(multiplicateur, 2),
        "plafond": plafond,
        "autorisee": mise > 0,
        "avertissement": avertissement,
    }
    _valider_resultat(resultat)
    return resultat


def get_bankroll(user_id: int) -> dict[str, Any] | None:
    """Récupère la bankroll persistée d'un utilisateur.

    Args:
        user_id: Identifiant Telegram de l'utilisateur.

    Returns:
        Dictionnaire {user_id, montant_total, strategie, pourcentage_mise}
        ou ``None`` si aucune bankroll n'est enregistrée.
    """
    try:
        from users.database import db_fetchone_dict

        row = db_fetchone_dict(
            """
            SELECT user_id, montant_total, strategie, pourcentage_mise
            FROM bankroll WHERE user_id = ?
            """,
            params=[user_id],
            db_context={"table": "bankroll", "operation": "get"},
        )
    except Exception as e:
        log_warning(
            message="Impossible de lire la bankroll",
            module="BANKROLL",
            exception=e,
        )
        return None

    if not row:
        return None
    return {
        "user_id": row.get("user_id", user_id),
        "montant_total": float(row.get("montant_total") or 0.0),
        "strategie": row.get("strategie") or "kelly_fractionne",
        "pourcentage_mise": float(row.get("pourcentage_mise") or 2.0),
    }


def set_bankroll(user_id: int, montant: float, strategie: str = "kelly_fractionne") -> bool:
    """Enregistre (ou met à jour) la bankroll d'un utilisateur.

    Returns:
        True si l'enregistrement a réussi, False sinon.
    """
    try:
        montant = float(montant)
    except (TypeError, ValueError):
        log_warning(
            message="Montant de bankroll invalide",
            module="BANKROLL",
            extra={"user_id": user_id, "montant": montant},
        )
        return False

    if montant < 0:
        return False

    try:
        from users.database import db_execute

        rowcount = db_execute(
            """
            INSERT INTO bankroll (user_id, montant_total, strategie)
            VALUES (?, ?, ?)
            ON CONFLICT (user_id) DO UPDATE SET
                montant_total = excluded.montant_total,
                strategie = excluded.strategie
            """,
            params=[user_id, montant, strategie],
            db_context={"table": "bankroll", "operation": "set"},
        )
    except Exception as e:
        log_warning(
            message="Impossible d'enregistrer la bankroll",
            module="BANKROLL",
            exception=e,
        )
        return False

    return rowcount is not None


def calculer_mise(user_id: int, proba: float, cote: float) -> tuple[float, str]:
    """Calcule la mise recommandée pour un utilisateur selon sa stratégie.

    Args:
        user_id: Identifiant Telegram de l'utilisateur.
        proba: Probabilité estimée de gain (0.0 à 1.0).
        cote: Cote proposée par le bookmaker (> 1.0).

    Returns:
        Tuple ``(mise, explication)``.
    """
    bankroll = get_bankroll(user_id)
    if not bankroll:
        return 0.0, "Aucune bankroll définie. Utilise /bankroll MONTANT."

    domaine = Bankroll(
        user_id=user_id,
        montant_total=bankroll["montant_total"],
        strategie=bankroll["strategie"],
        pourcentage_mise=bankroll["pourcentage_mise"],
    )

    try:
        if bankroll["strategie"] == "fixe":
            resultat = plan_mise_fixe(domaine)
            return resultat["mise"], (
                f"Mise fixe : {resultat['pourcentage_applique']}% de la bankroll."
            )

        resultat = calculer_mise_kelly(domaine, proba, cote)
        if not resultat["autorisee"]:
            return 0.0, "Aucune valeur positive : Kelly conseille de ne pas parier."
        return resultat["mise_recommandee"], (
            f"Kelly fractionné : {round(resultat['kelly_fraction'] * 100, 2)}% "
            f"de la bankroll, plafonné à {resultat['plafond_bankroll']:,.0f} CDF."
        )
    except (ValueError, BankrollInsuffisanteError) as e:
        return 0.0, str(e)


def formater_bankroll(bankroll, mise: float, explication: str) -> str:
    """Met en forme la bankroll et la mise conseillée pour Telegram (HTML)."""
    if isinstance(bankroll, dict):
        montant = bankroll.get("montant_total", 0.0)
        strategie = bankroll.get("strategie", "kelly_fractionne")
    else:
        montant = getattr(bankroll, "montant_total", 0.0)
        strategie = getattr(bankroll, "strategie", "kelly_fractionne")

    return (
        "💰 <b>Ta mise conseillée</b>\n\n"
        f"💵 Bankroll : {montant:,.0f} CDF\n"
        f"📊 Stratégie : {strategie}\n"
        f"🎯 Mise recommandée : <b>{mise:,.0f} CDF</b>\n\n"
        f"ℹ️ {explication}"
    )
