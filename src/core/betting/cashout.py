# core/betting/cashout.py
"""
Simulateur de cash-out (fonctionnalités 5 et 46).

Calcule le montant de récupération d'un pari en cours selon :
- la mise initiale
- la cote initiale
- la cote actuelle au moment du cash-out

Aucune dépendance externe : calcul pur.
"""

from __future__ import annotations

from core.utils.logs import log_info, log_warning


def calculer_cashout(
    mise: float,
    cote_initiale: float,
    cote_actuelle: float,
) -> dict[str, float]:
    """Calcule le cash-out total d'un pari.

    Formule : montant_cashout = mise * (cote_initiale / cote_actuelle)

    Cette approximation suppose que la probabilité implicite du ticket
    reste proportionnelle au ratio des cotes.

    Args:
        mise: Montant misé initialement (> 0).
        cote_initiale: Cote au moment du pari (> 1.0).
        cote_actuelle: Cote actuelle du même pari (> 1.0).

    Returns:
        Dictionnaire avec mise, gain_potentiel, montant_cashout, benefice_net.

    Raises:
        ValueError: Si mise <= 0 ou l'une des cotes <= 1.0.
    """
    if mise <= 0:
        raise ValueError("La mise doit être strictement positive.")
    if cote_initiale <= 1.0:
        raise ValueError("La cote initiale doit être > 1.0.")
    if cote_actuelle <= 1.0:
        raise ValueError("La cote actuelle doit être > 1.0.")

    gain_potentiel = mise * cote_initiale
    montant_cashout = mise * (cote_initiale / cote_actuelle)
    benefice_net = montant_cashout - mise

    log_info(
        "Cash-out calculé",
        "CASHOUT",
        extra={
            "mise": mise,
            "cote_initiale": cote_initiale,
            "cote_actuelle": cote_actuelle,
            "montant_cashout": round(montant_cashout, 2),
        },
    )

    return {
        "mise": round(mise, 2),
        "gain_potentiel": round(gain_potentiel, 2),
        "montant_cashout": round(montant_cashout, 2),
        "benefice_net": round(benefice_net, 2),
    }


def calculer_cashout_partiel(
    mise: float,
    cote_initiale: float,
    cote_actuelle: float,
    fraction: float,
) -> dict[str, float]:
    """Calcule un cash-out partiel.

    Encaisse une fraction du ticket et laisse le reste en jeu.

    Args:
        mise: Montant misé initialement (> 0).
        cote_initiale: Cote au moment du pari (> 1.0).
        cote_actuelle: Cote actuelle (> 1.0).
        fraction: Fraction du ticket à encaisser (0.0 < fraction <= 1.0).

    Returns:
        Dictionnaire avec montant_encaisse, mise_restante, benefice_partiel.

    Raises:
        ValueError: Si fraction hors de (0, 1].
    """
    if not (0.0 < fraction <= 1.0):
        raise ValueError("La fraction doit être comprise entre 0 et 1 (exclus de 0).")

    calculer_cashout(mise, cote_initiale, cote_actuelle)  # validations
    montant_encaisse = mise * (cote_initiale / cote_actuelle) * fraction
    mise_restante = mise * (1.0 - fraction)
    benefice_partiel = montant_encaisse - (mise * fraction)

    log_info(
        "Cash-out partiel calculé",
        "CASHOUT",
        extra={
            "mise": mise,
            "fraction": fraction,
            "montant_encaisse": round(montant_encaisse, 2),
        },
    )

    return {
        "montant_encaisse": round(montant_encaisse, 2),
        "mise_restante": round(mise_restante, 2),
        "benefice_partiel": round(benefice_partiel, 2),
    }


def est_interessant_cashout(
    cote_initiale: float,
    cote_actuelle: float,
    seuil_min: float = 1.10,
) -> bool:
    """Détermine si un cash-out est intéressant.

    Un cash-out est intéressant si la cote a baissé suffisamment pour
    offrir une valeur de récupération supérieure à la mise.

    Args:
        cote_initiale: Cote initiale du pari.
        cote_actuelle: Cote actuelle.
        seuil_min: Ratio minimum cote_initiale / cote_actuelle pour accepter.

    Returns:
        True si le cash-out est intéressant.
    """
    if cote_initiale <= 1.0 or cote_actuelle <= 1.0:
        return False
    ratio = cote_initiale / cote_actuelle
    return ratio >= seuil_min


def get_cote_actuelle(home_team: str, away_team: str) -> float | None:
    """Récupère la cote actuelle estimée d'un match.

    Cherche le match dans les pronostics disponibles et convertit la
    probabilité du double-chance conseillé en cote implicite.

    Args:
        home_team: Nom de l'équipe à domicile.
        away_team: Nom de l'équipe à l'extérieur.

    Returns:
        La cote estimée (> 1.0) ou ``None`` si le match est introuvable.
    """
    if not home_team or not away_team:
        return None

    try:
        from core.betting.paris_builder import get_tous_pronostics_disponibles

        matchs = get_tous_pronostics_disponibles()
    except Exception as e:
        log_warning(
            message="Impossible de récupérer les cotes actuelles",
            module="CASHOUT",
            exception=e,
        )
        return None

    cible_home = home_team.strip().lower()
    cible_away = away_team.strip().lower()
    for match in matchs:
        if (
            str(match.get("home", "")).strip().lower() == cible_home
            and str(match.get("away", "")).strip().lower() == cible_away
        ):
            pct = match.get("reco_pct")
            if pct and pct > 0:
                return round(1.0 / float(pct), 2)
            return None
    return None


def simuler_cashout(
    mise: float,
    cote_initiale: float,
    cote_actuelle: float,
) -> dict[str, float]:
    """Simule un cash-out (alias de :func:`calculer_cashout`).

    Conservé pour l'interface des handlers Telegram.
    """
    return calculer_cashout(mise, cote_initiale, cote_actuelle)


def formater_cashout(
    home_team: str,
    away_team: str,
    mise: float,
    cote_initiale: float,
    cote_actuelle: float,
    cashout: dict[str, float],
) -> str:
    """Met en forme le résultat d'un cash-out pour Telegram (HTML)."""
    montant = float(cashout.get("montant_cashout", 0.0))
    benefice = float(cashout.get("benefice_net", 0.0))
    signe = "+" if benefice >= 0 else ""
    return (
        f"💸 <b>Cash-out — {home_team} vs {away_team}</b>\n\n"
        f"🎫 Mise : {mise:.2f}\n"
        f"📈 Cote initiale : {cote_initiale:.2f}\n"
        f"📉 Cote actuelle : {cote_actuelle:.2f}\n\n"
        f"💰 Montant récupérable : <b>{montant:.2f}</b>\n"
        f"📊 Bénéfice net : <b>{signe}{benefice:.2f}</b>"
    )
