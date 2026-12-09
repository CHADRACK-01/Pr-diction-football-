# core/betting/outils_paris.py
"""
Outils de paris supplémentaires pour les fonctionnalités marquées
"a_implanter" dans le catalogue principal (IDs 8, 11, 14, 19, 23, 24,
29, 39, 40).

Contrat : retourne un dict avec "succes", logge via core.utils.logs,
aucune dépendance externe critique par défaut.
"""

from __future__ import annotations

import html
import math
from datetime import UTC, datetime
from typing import Any

from core.utils.logs import log_error, log_info


# ---------------------------------------------------------------------------
# 8 - Filtre Anti-Piège
# ---------------------------------------------------------------------------
def detecter_piège(match: dict[str, Any], cote: float, proba_modele: float) -> dict[str, Any]:
    """Détecte si un pari est un piège (cote trop attractive vs probabilité).

    Args:
        match: Infos du match.
        cote: Cote proposée.
        proba_modele: Probabilité estimée par le modèle.

    Returns:
        Dictionnaire {succes, est_piège, score_risque, message}.
    """
    try:
        ev = proba_modele * cote - 1
        score_risque = max(0.0, min(1.0, (cote - 2.0) / 5.0))
        est_piège = cote > 3.5 and proba_modele < 0.30
        log_info(f"Filtre anti-piège : cote={cote}, proba={proba_modele}, EV={ev:.3f}", "PARIS")
        return {
            "succes": True,
            "est_piège": est_piège,
            "score_risque": round(score_risque, 2),
            "ev": round(ev, 3),
            "message": "Piège détecté" if est_piège else "Pari acceptable",
        }
    except Exception as e:
        log_error("Erreur filtre anti-piège", "PARIS", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 11 - Ticket de la Semaine en PDF
# ---------------------------------------------------------------------------
def generer_ticket_semaine_pdf(selections: list[dict[str, Any]], mise: float) -> dict[str, Any]:
    """Génère un ticket de pari hebdomadaire (simulation PDF).

    Args:
        selections: Liste des sélections {match, prono, cote}.
        mise: Montant misé.

    Returns:
        Dictionnaire {succes, ticket_id, cote_totale, gain_potentiel}.
    """
    try:
        import secrets
        if mise <= 0:
            raise ValueError("La mise doit être strictement positive.")
        cote_totale = 1.0
        for s in selections:
            cote_totale *= float(s.get("cote", 1.0))
        ticket_id = f"TKT-{secrets.token_hex(6).upper()}"
        gain_potentiel = round(mise * cote_totale, 2)
        log_info(f"Ticket semaine généré : {ticket_id}, cote={cote_totale:.2f}", "PARIS")
        return {
            "succes": True,
            "ticket_id": ticket_id,
            "selections": len(selections),
            "mise": mise,
            "cote_totale": round(cote_totale, 2),
            "gain_potentiel": gain_potentiel,
            "message": "Ticket généré (simulation PDF)",
        }
    except Exception as e:
        log_error("Erreur génération ticket", "PARIS", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 14 - Comparateur de Bookmakers RDC
# ---------------------------------------------------------------------------
def comparer_bookmakers_rdc(
    match_id: int, bookmakers: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Compare les cotes fournies; aucune cote de bookmaker n'est inventée.

    ``bookmakers`` doit contenir des objets avec ``nom``, ``cote_1``,
    ``cote_nul`` et ``cote_2``. Ces données doivent provenir d'une source
    fiable ou être fournies par l'appelant.
    """
    try:
        if not bookmakers:
            return {
                "succes": False,
                "match_id": match_id,
                "bookmakers": [],
                "meilleure_cote": None,
                "disponible": False,
                "message": "Comparaison impossible : aucune cote fiable n'a été fournie.",
            }
        selections = []
        for bookmaker in bookmakers:
            if not isinstance(bookmaker, dict) or not bookmaker.get("nom"):
                raise ValueError("Chaque bookmaker doit avoir un nom et des cotes.")
            cotes = {
                cle: float(bookmaker[cle])
                for cle in ("cote_1", "cote_nul", "cote_2")
            }
            if any(not math.isfinite(cote) or cote <= 1 for cote in cotes.values()):
                raise ValueError("Chaque cote décimale doit être finie et supérieure à 1.")
            selections.append({"nom": str(bookmaker["nom"]), **cotes})
        meilleure_cote = {
            issue: max(b[cle] for b in selections)
            for issue, cle in (("1", "cote_1"), ("N", "cote_nul"), ("2", "cote_2"))
        }
        log_info(f"Comparaison bookmakers match {match_id}", "PARIS")
        return {
            "succes": True,
            "match_id": match_id,
            "bookmakers": selections,
            "meilleure_cote": meilleure_cote,
            "disponible": True,
            "message": "Comparaison effectuée à partir des cotes fournies.",
        }
    except Exception as e:
        log_error("Erreur comparaison bookmakers", "PARIS", exception=e)
        return {"succes": False, "match_id": match_id, "disponible": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 87 - Graphique d'évolution des cotes
# ---------------------------------------------------------------------------
def evaluer_graphique_evolution_cotes(
    match_id: int,
    historique: list[dict[str, Any]],
    bookmaker: str = "Marché",
    marche: str = "h2h",
) -> dict[str, Any]:
    """Valide une série datée et génère une courbe SVG sans inventer de données."""
    try:
        if isinstance(match_id, bool) or not isinstance(match_id, int) or match_id <= 0:
            raise ValueError("Identifiant de match invalide.")
        if not isinstance(historique, list) or not 2 <= len(historique) <= 500:
            raise ValueError("Fournissez entre 2 et 500 observations historiques.")
        if not isinstance(bookmaker, str) or not bookmaker.strip() or len(bookmaker) > 80:
            raise ValueError("Nom de marché invalide.")
        if not isinstance(marche, str) or not marche.strip() or len(marche) > 40:
            raise ValueError("Type de marché invalide.")

        points_source = []
        for entree in historique:
            if not isinstance(entree, dict):
                raise ValueError("Chaque observation doit être un objet.")
            timestamp, cote = entree.get("timestamp"), entree.get("cote")
            if not isinstance(timestamp, str) or len(timestamp) > 40:
                raise ValueError("Chaque observation doit inclure un timestamp ISO 8601.")
            instant = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if instant.tzinfo is None:
                instant = instant.replace(tzinfo=UTC)
            if isinstance(cote, bool) or not isinstance(cote, int | float):
                raise ValueError("Les cotes doivent être numériques.")
            cote = float(cote)
            if not math.isfinite(cote) or cote <= 1:
                raise ValueError("Les cotes doivent être finies et supérieures à 1.")
            points_source.append((instant.astimezone(UTC), cote))

        points_source.sort(key=lambda item: item[0])
        debut, fin = points_source[0][0], points_source[-1][0]
        cote_initiale, cote_finale = points_source[0][1], points_source[-1][1]
        variation = (cote_finale - cote_initiale) / cote_initiale * 100
        duree_heures = max(0.0, (fin - debut).total_seconds() / 3600)
        largeur, hauteur = 640, 240
        gauche, droite, haut, bas = 48, 615, 24, 190
        valeurs = [point[1] for point in points_source]
        minimum, maximum = min(valeurs), max(valeurs)
        marge = max((maximum - minimum) * 0.1, 0.1)
        minimum, maximum = minimum - marge, maximum + marge
        duree_secondes = (fin - debut).total_seconds()
        coords = []
        for index, (instant, cote) in enumerate(points_source):
            fraction_x = (instant - debut).total_seconds() / duree_secondes if duree_secondes else index / (len(points_source) - 1)
            x = gauche + fraction_x * (droite - gauche)
            y = bas - (cote - minimum) / (maximum - minimum) * (bas - haut)
            coords.append((x, y, cote))
        polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in coords)
        cercles = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#2563eb"/>' for x, y, _ in coords)
        titre = html.escape(f"Match {match_id} · {bookmaker.strip()} · {marche.strip()}")
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{largeur}" height="{hauteur}" viewBox="0 0 {largeur} {hauteur}" role="img">'
            f"<title>{titre}</title><rect width=\"100%\" height=\"100%\" fill=\"white\"/>"
            f'<path d="M{gauche} {haut}V{bas}H{droite}" fill="none" stroke="#64748b"/>'
            f'<polyline points="{polyline}" fill="none" stroke="#2563eb" stroke-width="3"/>{cercles}'
            f'<text x="{gauche}" y="220" font-size="12">{cote_initiale:.2f} → {cote_finale:.2f} ({variation:+.1f}%) · {duree_heures:.1f} h</text></svg>'
        )
        log_info("Courbe d'évolution des cotes générée", "PARIS", extra={"match_id": match_id, "observations": len(coords)})
        return {
            "succes": True, "match_id": match_id, "bookmaker": bookmaker.strip(), "marche": marche.strip(),
            "observations": [{"timestamp": instant.isoformat(), "cote": cote} for instant, cote in points_source],
            "cote_initiale": cote_initiale, "cote_finale": cote_finale,
            "variation_pourcent": round(variation, 2), "duree_heures": round(duree_heures, 2),
            "svg": svg, "message": "Courbe construite à partir des observations fournies; aucun pari n'est garanti.",
        }
    except (TypeError, ValueError, OverflowError) as exc:
        log_error("Données invalides pour la courbe d'évolution des cotes", "PARIS", exception=exc)
        return {"succes": False, "statut": "donnees_invalides", "message": "Historique de cotes invalide ou insuffisant."}
    except Exception as exc:
        log_error("Erreur de génération de la courbe des cotes", "PARIS", exception=exc)
        return {"succes": False, "statut": "erreur", "message": "La courbe des cotes n'a pas pu être générée."}


# ---------------------------------------------------------------------------
# 89 - Signaux de match suspect
# ---------------------------------------------------------------------------
def detecter_match_truque_suspect(
    match_id: int,
    cote_initiale: float,
    cote_actuelle: float,
    volume_actuel: float,
    volume_reference: float,
    petit_match: bool,
) -> dict[str, Any]:
    """Signale des anomalies de marché; les signaux ne prouvent pas un trucage."""
    try:
        if isinstance(match_id, bool) or not isinstance(match_id, int) or match_id <= 0:
            raise ValueError("Identifiant de match invalide.")
        valeurs = (cote_initiale, cote_actuelle, volume_actuel, volume_reference)
        if any(isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(float(v)) for v in valeurs):
            raise ValueError("Les cotes et volumes doivent être numériques et finis.")
        cote_initiale, cote_actuelle, volume_actuel, volume_reference = map(float, valeurs)
        if cote_initiale <= 1 or cote_actuelle <= 1 or volume_actuel < 0 or volume_reference <= 0:
            raise ValueError("Les cotes doivent dépasser 1 et le volume de référence être positif.")
        if not isinstance(petit_match, bool):
            raise ValueError("Le niveau du match doit être un booléen explicite.")

        baisse = (cote_initiale - cote_actuelle) / cote_initiale
        ratio_volume = volume_actuel / volume_reference
        raisons, score = [], 0.0
        if baisse >= 0.20:
            score += 0.45
            raisons.append("baisse_cote_20_pourcent_ou_plus")
        if ratio_volume >= 3.0:
            score += 0.35
            raisons.append("volume_3x_superieur_a_la_reference")
        if petit_match:
            score += 0.20
            raisons.append("competition_a_faible_visibilite")
        suspect = score >= 0.80
        niveau = "suspect" if suspect else "a_surveiller" if score >= 0.45 else "aucun_signal_fort"
        log_info("Analyse de signaux de marché terminée", "PARIS", extra={"match_id": match_id, "niveau": niveau})
        return {
            "succes": True, "match_id": match_id, "est_suspect": suspect, "niveau": niveau,
            "score_signal": round(score, 2), "baisse_cote_pourcent": round(baisse * 100, 2),
            "ratio_volume": round(ratio_volume, 2), "raisons": raisons,
            "message": "Anomalie de marché à examiner; ce signal ne prouve pas un trucage.",
        }
    except (TypeError, ValueError, OverflowError) as exc:
        log_error("Paramètres invalides pour l'analyse de match suspect", "PARIS", exception=exc)
        return {"succes": False, "statut": "donnees_invalides", "message": "Données d'anomalie invalides ou insuffisantes."}
    except Exception as exc:
        log_error("Erreur d'analyse de signaux de match", "PARIS", exception=exc)
        return {"succes": False, "statut": "erreur", "message": "L'analyse du marché n'a pas pu être effectuée."}


# ---------------------------------------------------------------------------
# 19 - Copier le Ticket en 1 Clic
# ---------------------------------------------------------------------------
def copier_ticket(ticket_id: str) -> dict[str, Any]:
    """Prépare la copie d'un ticket existant (simulation presse-papiers).

    Args:
        ticket_id: ID du ticket à copier.

    Returns:
        Dictionnaire {succes, ticket_id, donnees}.
    """
    try:
        log_info(f"Copie ticket : {ticket_id}", "PARIS")
        return {
            "succes": True,
            "ticket_id": ticket_id,
            "donnees": {"id": ticket_id, "copie_a": datetime.now().isoformat()},
            "message": "Ticket copié (simulation presse-papiers)",
        }
    except Exception as e:
        log_error("Erreur copie ticket", "PARIS", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 23 - Spécialiste Match Nul
# ---------------------------------------------------------------------------
def analyser_specialiste_nul(matchs: list[dict[str, Any]]) -> dict[str, Any]:
    """Identifie les matchs probables de match nul.

    Args:
        matchs: Liste des matchs avec cotes et probabilités.

    Returns:
        Dictionnaire {succes, nuls_probables, total}.
    """
    try:
        nuls = []
        for m in matchs:
            p_nul = m.get("p_nul", 0)
            if p_nul >= 0.30:
                nuls.append({
                    "match_id": m.get("match_id"),
                    "equipes": f"{m.get('home', '')} vs {m.get('away', '')}",
                    "p_nul": p_nul,
                    "cote_nul": m.get("cote_nul", 0),
                })
        log_info(f"Spécialiste nul : {len(nuls)} match(s) détecté(s)", "PARIS")
        return {
            "succes": True,
            "nuls_probables": nuls,
            "total": len(nuls),
            "message": f"{len(nuls)} match(s) à risque nul",
        }
    except Exception as e:
        log_error("Erreur spécialiste nul", "PARIS", exception=e)
        return {"succes": False, "message": str(e), "nuls_probables": [], "total": 0}


# ---------------------------------------------------------------------------
# 24 - Alerte But Tardif
# ---------------------------------------------------------------------------
def verifier_alerte_but_tardif(score: str, minute: int, match_id: int) -> dict[str, Any]:
    """Détecte un but marqué tardivement (après la 80e minute).

    Args:
        score: Score actuel.
        minute: Minute du match.
        match_id: ID du match.

    Returns:
        Dictionnaire {succes, alerte, minute}.
    """
    try:
        alerte = minute >= 80
        log_info(f"Alerte but tardif : match {match_id}, minute {minute}, alerte={alerte}", "LIVE")
        return {
            "succes": True,
            "alerte": alerte,
            "minute": minute,
            "score": score,
            "match_id": match_id,
            "message": "But tardif détecté" if alerte else "Rien à signaler",
        }
    except Exception as e:
        log_error("Erreur alerte but tardif", "LIVE", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 29 - Prono Buteur + Passeur
# ---------------------------------------------------------------------------
def pronostic_buteur_passeur(match: dict[str, Any]) -> dict[str, Any]:
    """Propose un pronostic combiné buteur + passeur.

    Args:
        match: Infos du match avec joueurs clés.

    Returns:
        Dictionnaire {succes, buteur_suggere, passeur_suggere, cote_estimee}.
    """
    try:
        buteur = match.get("buteur_vedette", "Inconnu")
        passeur = match.get("passeur_vedette", "Inconnu")
        cote_estimee = round(match.get("cote_buteur", 2.5) * match.get("cote_passeur", 3.0), 2)
        log_info(f"Prono buteur+passeur : {buteur} + {passeur}", "PRÉDICTION")
        return {
            "succes": True,
            "buteur_suggere": buteur,
            "passeur_suggere": passeur,
            "cote_estimee": cote_estimee,
            "message": f"{buteur} marque et {passeur} passe",
        }
    except Exception as e:
        log_error("Erreur prono buteur/passeur", "PRÉDICTION", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 39 - Alerte Underdog
# ---------------------------------------------------------------------------
def detecter_underdog(match: dict[str, Any], seuil_cote: float = 3.0) -> dict[str, Any]:
    """Détecte un outsider avec valeur potentielle.

    Args:
        match: Infos du match avec cotes.
        seuil_cote: Cote minimale pour être considéré underdog.

    Returns:
        Dictionnaire {succes, est_underdog, cote, message}.
    """
    try:
        cote_outsider = match.get("cote_outsider", 0)
        proba_outsider = match.get("proba_outsider", 0)
        est_underdog = cote_outsider >= seuil_cote and proba_outsider > 0.25
        log_info(f"Détection underdog : cote={cote_outsider}, underdog={est_underdog}", "PARIS")
        return {
            "succes": True,
            "est_underdog": est_underdog,
            "cote": cote_outsider,
            "proba": proba_outsider,
            "message": "Outsider détecté" if est_underdog else "Pas d'outsider valorisé",
        }
    except Exception as e:
        log_error("Erreur détection underdog", "PARIS", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 40 - Export TikTok / Statut en 1 Clic
# ---------------------------------------------------------------------------
def generer_statut_tiktok(prono: str, match: str, cote: float) -> dict[str, Any]:
    """Génère un texte de statut optimisé pour TikTok.

    Args:
        prono: Pronostic.
        match: Nom du match.
        cote: Cote associée.

    Returns:
        Dictionnaire {succes, statut, hashtags}.
    """
    try:
        statut = f"🔥 PRONO DU JOUR : {match}\n💡 Mon conseil : {prono}\n📊 Cote : {cote}\n#PronosticFootball #RDC #Football"
        hashtags = ["#PronosticFootball", "#RDC", "#Football", "#PariSportif"]
        log_info("Génération statut TikTok", "CONTENU")
        return {
            "succes": True,
            "statut": statut,
            "hashtags": hashtags,
            "message": "Statut généré",
        }
    except Exception as e:
        log_error("Erreur génération statut TikTok", "CONTENU", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 77 - Générateur de légende TikTok
# ---------------------------------------------------------------------------
def generer_legende_tiktok(
    match: str,
    pronostic: str,
    raisons: list[str],
    cote: float | None = None,
) -> dict[str, Any]:
    """Construit une légende courte à partir de trois éléments fournis.

    Cette fonction ne calcule pas de probabilités et n'invente pas d'arguments.
    """
    try:
        if not isinstance(match, str) or not match.strip() or len(match.strip()) > 120:
            raise ValueError("Le match doit être un texte de 1 à 120 caractères.")
        if not isinstance(pronostic, str) or not pronostic.strip() or len(pronostic.strip()) > 160:
            raise ValueError("Le pronostic doit être un texte de 1 à 160 caractères.")
        if not isinstance(raisons, list) or len(raisons) < 3:
            raise ValueError("Trois raisons concrètes sont requises.")
        raisons_sûres = []
        for raison in raisons[:3]:
            if not isinstance(raison, str):
                raise ValueError("Chaque raison doit être du texte.")
            raison = " ".join(raison.split())
            if not raison or len(raison) > 180:
                raise ValueError("Chaque raison doit contenir de 1 à 180 caractères.")
            raisons_sûres.append(raison)
        if cote is not None:
            if isinstance(cote, bool) or not isinstance(cote, int | float):
                raise ValueError("La cote doit être numérique.")
            if not math.isfinite(float(cote)) or float(cote) <= 1:
                raise ValueError("La cote doit être finie et supérieure à 1.")

        lignes = [f"⚽ 3 raisons de suivre ce pronostic : {match.strip()}"]
        lignes.extend(f"{index}. {raison}" for index, raison in enumerate(raisons_sûres, 1))
        lignes.append(f"Pronostic : {pronostic.strip()}")
        if cote is not None:
            lignes.append(f"Cote fournie : {float(cote):.2f}")
        lignes.extend(("#Kinshasa #Football", "Pronostic indicatif; aucun résultat n'est garanti. Jouez responsable."))
        legende = "\n".join(lignes)
        if len(legende) > 2000:
            raise ValueError("La légende dépasse la limite de 2000 caractères.")
        log_info("Légende TikTok générée à partir des faits fournis", "CONTENU")
        return {
            "succes": True,
            "legende": legende,
            "hashtags": ["#Kinshasa", "#Football"],
            "nb_raisons": len(raisons_sûres),
            "message": "Légende générée localement; aucun contenu n'a été publié.",
        }
    except (TypeError, ValueError) as exc:
        log_error("Paramètres invalides pour la légende TikTok", "CONTENU", exception=exc)
        return {
            "succes": False,
            "statut": "parametres_invalides",
            "message": "Fournissez un match, un pronostic et trois raisons vérifiables.",
        }
    except Exception as exc:
        log_error("Erreur génération légende TikTok", "CONTENU", exception=exc)
        return {
            "succes": False,
            "statut": "erreur",
            "message": "La légende n'a pas pu être générée; l’administration a été alertée.",
        }
