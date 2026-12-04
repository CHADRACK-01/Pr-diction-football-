# core/betting/paris_builder.py
"""
Constructeur de paris et coupons (fonctionnalités 43, 44, 45).

Génère des coupons du jour, des doubles sûrs, des combinés par risque,
et calcule l'assurance combiné.

Dépendance externe : api_football pour les cotes bookmaker (optionnel).
"""

from __future__ import annotations

import math
from itertools import combinations
from typing import Any

from core.betting.value_bet import analyser_value_bet
from core.utils.logs import log_info, log_warning


# core/betting/paris_builder.py

def get_tous_pronostics_disponibles() -> list[dict[str, Any]]:
    """Récupère tous les pronostics calculés du jour, prêts pour l'affichage.

    Délègue la collecte à :func:`core.data.daily_matches.get_matchs_du_jour`
    puis enrichit chaque match d'un libellé (``reco_label``) et d'une
    probabilité (``reco_pct``) issus du double-chance le plus probable.

    Expose également la clé ``favori`` (``home``/``draw``/``away``, la plus
    forte de ``p_h``/``p_d``/``p_a``) avec ``reco_probabilite``, la probabilité
    associée à cette même issue. :func:`issue_et_probabilite` retrouve ainsi un
    conseil et une probabilité provenant de la même source, au lieu de
    mélanger un libellé double-chance avec la probabilité du favori 1X2.

    Returns:
        Liste de dictionnaires de matchs. Liste vide si aucune donnée.
    """
    try:
        from core.data.daily_matches import get_matchs_du_jour
    except Exception as e:
        log_warning(
            message="Impossible d'importer la source de matchs",
            module="PARIS_BUILDER",
            exception=e,
        )
        return []

    try:
        matchs = get_matchs_du_jour() or []
    except Exception as e:
        log_warning(
            message="Impossible de récupérer les matchs du jour",
            module="PARIS_BUILDER",
            exception=e,
        )
        return []

    pronostics = []
    for match in matchs:
        ligne = dict(match)
        ligne["reco_label"] = match.get("dc_label", "12")
        ligne["reco_pct"] = float(match.get("dc_pct", 0.0))

        probabilites = {
            "home": float(match.get("p_h", 0) or 0),
            "draw": float(match.get("p_d", 0) or 0),
            "away": float(match.get("p_a", 0) or 0),
        }
        favori = max(probabilites, key=lambda cle: probabilites[cle])
        if probabilites[favori] > 0:
            ligne["favori"] = favori
            ligne["reco_probabilite"] = probabilites[favori]
        else:
            ligne["favori"] = None
            ligne["reco_probabilite"] = 0.0

        pronostics.append(ligne)
    return pronostics


def issue_et_probabilite(pred: dict[str, Any]) -> tuple[str | None, float]:
    """Détermine l'issue jouée et sa probabilité à partir de la même source.

    Si ``pred`` expose une clé ``favori`` reconnue, l'issue et la probabilité
    propres à ce favori sont renvoyées. Sinon, l'issue la plus probable (parmi
    ``p_h``, ``p_d`` et ``p_a``) est retenue avec sa probabilité.

    Aucune issue par défaut n'est imposée : si aucune probabilité n'est
    disponible, ``(None, 0.0)`` est renvoyé.

    Returns:
        Couple ``(issue, probabilite)`` ; ``(None, 0.0)`` si indéterminable.
    """
    probabilites = {
        "home": float(pred.get("p_h", 0) or 0),
        "draw": float(pred.get("p_d", 0) or 0),
        "away": float(pred.get("p_a", 0) or 0),
    }
    favori = pred.get("favori")
    if favori in probabilites:
        return favori, probabilites[favori]

    issue = max(probabilites, key=lambda cle: probabilites[cle])
    if probabilites[issue] <= 0:
        return None, 0.0
    return issue, probabilites[issue]


def _cote_estimee_issue(probabilite: float) -> float | None:
    """Cote estimée (inverse de la probabilité) pour une issue donnée."""
    if probabilite and probabilite > 0:
        return round(1.0 / probabilite, 2)
    return None


def _cote_reelle_issue(pred: dict[str, Any], issue: str | None) -> float | None:
    """Tente de récupérer la cote réelle d'une issue via les bookmakers.

    Interroge :func:`core.betting.bookmakers.get_cotes_match` pour le match
    concerné. En cas d'absence de cotes ou d'erreur, aucune exception n'est
    levée : ``None`` est renvoyé pour laisser la cote estimée prendre le relais.

    Returns:
        La cote réelle de l'issue si disponible, sinon ``None``.
    """
    cles = {"home": "cote_home", "draw": "cote_draw", "away": "cote_away"}
    cle = cles.get(issue)
    home_team = pred.get("home_team")
    away_team = pred.get("away_team")
    if not cle or not home_team or not away_team:
        return None

    try:
        from core.betting.bookmakers import get_cotes_match
    except Exception as e:
        log_warning(
            message="Impossible d'importer le fournisseur de cotes",
            module="PARIS_BUILDER",
            exception=e,
        )
        return None

    try:
        cotes = get_cotes_match(home_team, away_team) or []
    except Exception as e:
        log_warning(
            message=f"Impossible de récupérer les cotes de {home_team} vs {away_team}",
            module="PARIS_BUILDER",
            exception=e,
        )
        return None

    for match in cotes:
        valeur = match.get(cle)
        if isinstance(valeur, (int, float)) and float(valeur) > 1.0:
            return round(float(valeur), 2)
    return None


def formater_coupon(coupon, langue="fr", montrer_details=True):
    """Formate un coupon pour Telegram avec le ton du Coach Personnel (HTML).

    Args:
        coupon: Dictionnaire du coupon (issu de ``generer_coupons_du_jour``).
        langue: Code langue de l'utilisateur (conservé pour compatibilité).
        montrer_details: Si vrai, affiche choix, probabilité et cote.

    Returns:
        Chaîne HTML prête à être envoyée, ou chaîne vide si coupon absent.
    """
    if not coupon:
        return ""

    numero = coupon.get("numero", "?")
    match = coupon.get("match") or f"{coupon.get('home', '?')} vs {coupon.get('away', '?')}"

    lignes = ["🎟️ <b>COUPON DU JOUR</b>", f"#{numero} — {match}"]

    competition = coupon.get("competition") or coupon.get("nom_competition")
    if competition:
        lignes.append(f"🏆 {competition}")

    choix = coupon.get("choix") or coupon.get("reco_label")
    if montrer_details:
        if choix:
            lignes.append(f"👉 Choix : <b>{choix}</b>")
        proba = coupon.get("probabilite")
        if proba is None and coupon.get("reco_pct") is not None:
            proba = round(float(coupon["reco_pct"]) * 100, 1)
        if proba is not None:
            lignes.append(f"📊 Probabilité estimée : <b>{proba}%</b>")
        cote_reelle = coupon.get("cote")
        cote_estimee = coupon.get("cote_estimee")
        if cote_reelle:
            lignes.append(f"💰 Cote : <b>{cote_reelle}</b>")
        elif cote_estimee:
            lignes.append(f"💰 Cote estimée : <b>{cote_estimee}</b>")
        elif coupon.get("cote_totale"):
            lignes.append(f"💰 Cote estimée : <b>{coupon['cote_totale']}</b>")
    else:
        lignes.append("👉 Conseillé")
        lignes.append("⭐ <i>Passe Premium pour l'analyse détaillée.</i>")

    return "\n".join(lignes)


def generer_coupons_du_jour(
    predictions: list[dict[str, Any]],
    nb_coupons: int = 3,
) -> list[dict[str, Any]]:
    """Génère des coupons du jour à partir d'une liste de prédictions.

    Trie les prédictions par confiance décroissante et sélectionne les
    meilleures pour former des coupons. Chaque coupon expose l'issue et la
    probabilité issues de la même source (``issue_et_probabilite``), les clés
    ``cote_totale`` et ``niveau`` attendues par les handlers Premium, ainsi
    qu'une cote réelle si un bookmaker la fournit (clé ``cote``) ou, sinon,
    une cote estimée (clé ``cote_estimee``).

    Args:
        predictions: Liste de dictionnaires de prédiction (avec p_h, p_d, p_a, dc_1x, etc.).
        nb_coupons: Nombre de coupons à générer.

    Returns:
        Liste de coupons, chacun contenant les sélections et la cote associée.
    """
    if not predictions:
        return []

    # Trier par confiance (max de p_h, p_d, p_a)
    def confiance(pred: dict) -> float:
        return max(pred.get("p_h", 0), pred.get("p_d", 0), pred.get("p_a", 0))

    triees = sorted(predictions, key=confiance, reverse=True)
    selectionnes = triees[:nb_coupons]

    coupons = []
    for i, pred in enumerate(selectionnes, 1):
        issue, proba = issue_et_probabilite(pred)
        niveau = "sur" if proba >= 0.75 else "modere" if proba >= 0.65 else "risque"

        cote_reelle = _cote_reelle_issue(pred, issue)
        cote_estimee = _cote_estimee_issue(proba)
        cote_totale = cote_reelle if cote_reelle is not None else cote_estimee

        coupon = {
            "numero": i,
            "match": f"{pred.get('home_team', '?')} vs {pred.get('away_team', '?')}",
            "competition": pred.get("competition", ""),
            "choix": issue,
            "probabilite": round(proba * 100, 1),
            "confiance": niveau,
            "niveau": niveau,
            "cote_totale": cote_totale,
        }
        if cote_reelle is not None:
            coupon["cote"] = cote_reelle
        elif cote_estimee is not None:
            coupon["cote_estimee"] = cote_estimee
        coupons.append(coupon)

    log_info(
        f"{len(coupons)} coupon(s) du jour généré(s)",
        "PARIS_BUILDER",
    )
    return coupons


def double_sur_du_jour(
    predictions: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Sélectionne deux favoris et expose un calcul théorique sous indépendance.

    La cote calculée n'est pas une cote de marché/bookmaker. La dépendance
    entre les sélections n'est pas estimée; l'indépendance est une hypothèse.
    """
    if len(predictions) < 2:
        return None

    def confiance(pred: dict) -> float:
        valeurs = [_probabilite_valide(pred.get(k, 0)) for k in ("p_h", "p_d", "p_a")]
        return max((p for p in valeurs if p is not None), default=-1.0)

    top2 = sorted(predictions, key=confiance, reverse=True)[:2]
    selections = []
    probabilites = []
    for pred in top2:
        issue, proba = issue_et_probabilite(pred)
        if issue is None or _probabilite_valide(proba) is None or proba <= 0:
            return None
        selections.append({
            "match": f"{pred.get('home_team', '?')} vs {pred.get('away_team', '?')}",
            "choix": issue,
            "probabilite": round(proba * 100, 1),
        })
        probabilites.append(proba)

    p1, p2 = probabilites
    probabilite_jointe = p1 * p2
    cote_equitable = 1.0 / probabilite_jointe
    return {
        "selections": selections,
        "cote_estimee": round(cote_equitable, 2),  # alias de compatibilité historique
        "cote_equitable_theorique": round(cote_equitable, 2),
        "type_cote": "equitable_theorique_sous_independance",
        "cote_marche": None,
        "dependance_estimee": False,
        "hypothese": "Indépendance supposée; dépendance entre matchs non estimée.",
        "probabilite_combinee": round(probabilite_jointe * 100, 1),
    }


def generer_combine_par_risque(
    predictions: list[dict[str, Any]],
    cote_cible: float,
    max_selections: int = 5,
) -> dict[str, Any] | None:
    """Construit une sélection sur cote équitable théorique sous indépendance.

    ``cote_cible`` est un seuil du calcul théorique, non une cote offerte par
    un bookmaker. La dépendance entre événements n'est pas estimée.
    """
    if (not predictions or not isinstance(cote_cible, (int, float))
            or not math.isfinite(cote_cible) or cote_cible <= 1.0
            or not isinstance(max_selections, int) or max_selections <= 0):
        return None

    def confiance(pred: dict) -> float:
        valeurs = [_probabilite_valide(pred.get(k, 0)) for k in ("p_h", "p_d", "p_a")]
        return max((p for p in valeurs if p is not None), default=-1.0)

    triees = sorted(predictions, key=confiance, reverse=True)
    selections = []
    cote_totale = 1.0
    for pred in triees[:max_selections]:
        issue, proba = issue_et_probabilite(pred)
        if issue is None or _probabilite_valide(proba) is None or proba <= 0:
            continue
        cote_equitable = 1.0 / proba
        nouvelle_cote = cote_totale * cote_equitable
        if nouvelle_cote > cote_cible * 1.1:
            continue
        selections.append({
            "match": f"{pred.get('home_team', '?')} vs {pred.get('away_team', '?')}",
            "choix": issue,
            "cote_estimee": round(cote_equitable, 2),  # alias historique
            "cote_equitable_theorique": round(cote_equitable, 2),
            "probabilite": round(proba * 100, 1),
        })
        cote_totale = nouvelle_cote
        if cote_totale >= cote_cible * 0.9:
            break

    if not selections or not (cote_cible * 0.9 <= cote_totale <= cote_cible * 1.1):
        return None

    log_info(
        f"Combiné généré : {len(selections)} sélections, cote équitable théorique sous indépendance {round(cote_totale, 2)}",
        "PARIS_BUILDER",
    )
    return {
        "selections": selections,
        "cote_totale": round(cote_totale, 2),  # alias historique
        "cote_equitable_theorique": round(cote_totale, 2),
        "type_cote": "equitable_theorique_sous_independance",
        "cote_marche": None,
        "dependance_estimee": False,
        "hypothese": "Le produit suppose l'indépendance; dépendance entre matchs non estimée.",
        "cote_cible": cote_cible,
        "nb_selections": len(selections),
    }


def _probabilite_valide(valeur: Any) -> float | None:
    """Convertit une probabilité finie dans [0, 1], sinon renvoie None."""
    try:
        probabilite = float(valeur)
    except (TypeError, ValueError):
        return None
    return probabilite if math.isfinite(probabilite) and 0.0 <= probabilite <= 1.0 else None


def assurance_combine(
    selections: list[dict[str, Any]],
    mise: float,
    cotes_reelles: list[float] | None = None,
) -> dict[str, Any] | None:
    """Estime le retour brut d'un pari système à mise répartie également.

    Pour ``k`` gagnants parmi ``n``, calcule la moyenne des retours sur toutes
    les combinaisons de ``k`` sélections gagnantes, en supposant que la mise
    est répartie uniformément sur les combinaisons correspondantes. Ce n'est
    pas une offre de cash-back ou une règle d'assurance bookmaker : les règles
    réelles et les frais doivent être vérifiés auprès de l'opérateur.

    Args:
        selections: Liste des sélections du combiné.
        mise: Montant misé.
        cotes_reelles: Cotes réelles de chaque sélection (optionnel).

    Returns:
        Estimations brutes par nombre de gagnants, ou None si les entrées sont
        invalides.
    """
    if not selections:
        return None
    nb_selections = len(selections)
    try:
        mise = float(mise)
        cotes = list(cotes_reelles) if cotes_reelles is not None else [
            s.get("cote") or s.get("cote_estimee") or s.get("cote_totale") or 2.0
            for s in selections
        ]
        cotes = [float(cote) for cote in cotes]
    except (TypeError, ValueError, OverflowError, AttributeError):
        return None
    if (
        not math.isfinite(mise)
        or mise <= 0
        or len(cotes) != nb_selections
        or not all(math.isfinite(cote) and cote > 1.0 for cote in cotes)
    ):
        return None

    # Moyenne des retours de toutes les sélections de k gagnants possibles.
    resultats = {}
    for nb_gagnants in range(nb_selections + 1):
        if nb_gagnants == 0:
            gains = [0.0]
        else:
            gains = [
                mise * math.prod(cotes[index] for index in indices)
                for indices in combinations(range(nb_selections), nb_gagnants)
            ]
        resultats[f"{nb_gagnants}_sur_{nb_selections}"] = round(sum(gains) / len(gains), 2)

    return {
        "mise": round(mise, 2),
        "nb_selections": nb_selections,
        "gains_par_scenario": resultats,
        "retour_moyen_estime": resultats.get(f"{nb_selections - 1}_sur_{nb_selections}", 0.0),
        "hypothese": "pari_systeme_mise_repartie_uniformement; retour_brut_estime, pas une assurance bookmaker",
    }
