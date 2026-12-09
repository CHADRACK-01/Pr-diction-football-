# core/experience/outils_experience.py
"""
Outils d'expérience utilisateur pour les fonctionnalités marquées
"a_implanter" dans le catalogue principal (IDs 30, 82, 83, 84, 86, 88).

Contrat : retourne un dict avec "succes", logge via core.utils.logs,
aucune dépendance externe critique par défaut.
"""

from __future__ import annotations

import unicodedata
from datetime import timedelta, timezone
from typing import Any

from core.utils.logs import log_error, log_info

TZ_KINSHASA = timezone(timedelta(hours=1))


# ---------------------------------------------------------------------------
# 30 - Mini App Telegram Visuelle
# ---------------------------------------------------------------------------
def generer_mini_app_telegram(pronos_du_jour: list[dict[str, Any]]) -> dict[str, Any]:
    """Génère les données d'une Mini App Telegram visuelle.

    Args:
        pronos_du_jour: Liste des pronostics du jour.

    Returns:
        Dictionnaire {succes, app_url, elements}.
    """
    try:
        elements = []
        for p in pronos_du_jour:
            elements.append({
                "match": p.get("match", ""),
                "prono": p.get("prono", ""),
                "cote": p.get("cote", 0),
                "confiance": p.get("confiance", "modéré"),
            })
        log_info(f"Mini App Telegram générée : {len(elements)} éléments", "EXPÉRIENCE")
        return {
            "succes": True,
            "app_url": "t.me/pronostic_football_bot/miniapp",
            "elements": elements,
            "total": len(elements),
            "message": "Mini App générée",
        }
    except Exception as e:
        log_error("Erreur génération Mini App", "EXPÉRIENCE", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 82 - Mode Swahili
# ---------------------------------------------------------------------------
def activer_mode_swahili(user_id: int) -> dict[str, Any]:
    """Active le mode Swahili pour un utilisateur.

    Args:
        user_id: ID de l'utilisateur.

    Returns:
        Dictionnaire {succes, user_id, langue}.
    """
    try:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            return {"succes": False, "statut": "user_id_invalide", "message": "Identifiant utilisateur invalide."}
        from users.account_base import set_langue

        if not set_langue(user_id, "sw"):
            return {"succes": False, "statut": "echec_persistance", "message": "La langue n'a pas pu être enregistrée."}
        log_info("Préférence Kiswahili enregistrée", "EXPÉRIENCE", user_context={"user_id": user_id})
        return {
            "succes": True,
            "user_id": user_id,
            "langue": "sw",
            "message": "Lugha imebadilishwa kuwa Kiswahili",
        }
    except Exception as e:
        log_error("Erreur mode Swahili", "EXPÉRIENCE", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 83 - Commande Vocale
# ---------------------------------------------------------------------------
def traiter_commande_vocale(texte_transcrit: str, user_id: int) -> dict[str, Any]:
    """Traite une commande vocale transmise (après STT).

    Args:
        texte_transcrit: Texte issu de la transcription vocale.
        user_id: ID de l'utilisateur.

    Returns:
        Dictionnaire {succes, commande, reponse}.
    """
    try:
        commande = texte_transcrit.strip().lower()
        reponse = f"Commande reçue : '{texte_transcrit}'. Traitement en cours..."
        log_info(f"Commande vocale user {user_id} : {commande}", "EXPÉRIENCE")
        return {
            "succes": True,
            "user_id": user_id,
            "commande": commande,
            "reponse": reponse,
            "message": "Commande vocale traitée",
        }
    except Exception as e:
        log_error("Erreur commande vocale", "EXPÉRIENCE", exception=e)
        return {"succes": False, "message": str(e)}


# ---------------------------------------------------------------------------
# 84 - Recherche par Emoji
# ---------------------------------------------------------------------------
def _normaliser_recherche_equipe(texte: str) -> str:
    decomposed = unicodedata.normalize("NFKD", texte.casefold())
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


def recherche_par_emoji(emoji: str, catalogue_matchs: list[dict[str, Any]]) -> dict[str, Any]:
    """Recherche un match avec un emoji et, optionnellement, un nom d'équipe.

    ``⚽ TP Mazembe`` filtre les équipes du catalogue, sans exiger un champ
    ``emojis`` absent du schéma. Les autres emojis exigent une association
    explicite dans ce champ.
    """
    try:
        if not isinstance(emoji, str) or not emoji.strip() or len(emoji) > 100:
            raise ValueError("Requête emoji invalide.")
        if not isinstance(catalogue_matchs, list) or len(catalogue_matchs) > 5000:
            raise ValueError("Le catalogue doit contenir au plus 5000 matchs.")
        texte = emoji.strip()
        symbole = next((item for item in ("⚽", "🔥", "💪", "🏆", "🚑") if item in texte), None)
        if symbole is None:
            return {"succes": False, "statut": "emoji_non_pris_en_charge", "message": "Emoji non pris en charge."}
        equipe_query = _normaliser_recherche_equipe(texte.replace(symbole, ""))
        resultats = []
        for match in catalogue_matchs:
            if not isinstance(match, dict):
                continue
            equipes = [match.get(k, "") for k in ("home", "away", "home_team", "away_team", "equipe_dom", "equipe_ext")]
            noms = [_normaliser_recherche_equipe(nom) for nom in equipes if isinstance(nom, str)]
            if equipe_query:
                correspond = any(equipe_query in nom for nom in noms)
            else:
                marqueurs = match.get("emojis", "")
                correspond = symbole in marqueurs if isinstance(marqueurs, str) else (
                    isinstance(marqueurs, list) and symbole in marqueurs
                )
                if symbole == "⚽" and not marqueurs:
                    correspond = True
            if correspond:
                resultats.append(match)
        log_info("Recherche locale par emoji effectuée", "EXPÉRIENCE", extra={"resultats": len(resultats)})
        return {
            "succes": True,
            "emoji": symbole,
            "equipe": texte.replace(symbole, "").strip() or None,
            "resultats": resultats,
            "total": len(resultats),
            "message": f"{len(resultats)} match(s) trouvé(s)",
        }
    except (TypeError, ValueError) as exc:
        log_error("Requête invalide pour la recherche emoji", "EXPÉRIENCE", exception=exc)
        return {"succes": False, "statut": "parametres_invalides", "message": "La requête de recherche est invalide."}
    except Exception as exc:
        log_error("Erreur recherche emoji", "EXPÉRIENCE", exception=exc)
        return {"succes": False, "statut": "erreur", "message": "La recherche par emoji a échoué."}


# ---------------------------------------------------------------------------
# 86 - Sync Calendrier Google
# ---------------------------------------------------------------------------
def sync_calendrier_google(match_id: int, titre: str, date_match: str) -> dict[str, Any]:
    """Compatibilité historique vers le client Google Calendar réel."""
    from core.experience.fonctionnalites_restantes import sync_match_calendrier_google

    return sync_match_calendrier_google(match_id, titre, date_match)


# ---------------------------------------------------------------------------
# 88 - Mode Nuit / Économie Data
# ---------------------------------------------------------------------------
def formater_message_mode_nuit(message: str, limite_octets: int = 2048) -> dict[str, Any]:
    """Compacte un texte et garantit une taille UTF-8 maximale de 2 Kio."""
    try:
        if not isinstance(message, str) or len(message) > 100_000:
            return {"succes": False, "statut": "message_invalide", "message": "Le texte fourni est invalide ou trop long."}
        if isinstance(limite_octets, bool) or not isinstance(limite_octets, int) or not 1 <= limite_octets <= 2048:
            return {"succes": False, "statut": "limite_invalide", "message": "La limite doit être comprise entre 1 et 2048 octets."}
        nettoye = "".join(
            caractere for caractere in message
            if caractere in "\n\t" or ord(caractere) >= 32 and ord(caractere) != 127
        )
        texte = "\n".join(" ".join(ligne.split()) for ligne in nettoye.splitlines()).strip()
        brut = texte.encode("utf-8")
        tronque = len(brut) > limite_octets
        if tronque:
            suffixe = "…"
            contenu = brut[: max(0, limite_octets - len(suffixe.encode("utf-8")))].decode("utf-8", errors="ignore")
            texte = contenu + suffixe if limite_octets >= 3 else brut[:limite_octets].decode("utf-8", errors="ignore")
        return {"succes": True, "texte": texte, "octets_utf8": len(texte.encode("utf-8")), "tronque": tronque}
    except Exception as exc:
        log_error("Erreur de formatage mode nuit", "EXPÉRIENCE", exception=exc)
        return {"succes": False, "statut": "erreur", "message": "Le texte n'a pas pu être compacté."}


def activer_mode_nuit(
    user_id: int,
    economie_data: bool = True,
    actif: bool = True,
    message: str | None = None,
) -> dict[str, Any]:
    """Active le mode nuit et/ou économie de données.

    Args:
        user_id: ID de l'utilisateur.
        economie_data: True pour activer l'économie de données.

    Returns:
        Dictionnaire {succes, user_id, mode_nuit, economie_data}.
    """
    try:
        if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
            return {"succes": False, "statut": "parametres_invalides", "message": "Identifiant utilisateur invalide."}
        if not isinstance(economie_data, bool) or not isinstance(actif, bool):
            return {"succes": False, "statut": "parametres_invalides", "message": "Les options doivent être booléennes."}
        texte_compact = None
        if message is not None:
            texte_compact = formater_message_mode_nuit(message)
            if not texte_compact["succes"]:
                return texte_compact
        from users.account_base import set_preference_mode_nuit

        if not set_preference_mode_nuit(user_id, actif, economie_data):
            log_error("Échec de persistance des préférences mode nuit", "EXPÉRIENCE", user_context={"user_id": user_id})
            return {"succes": False, "statut": "echec_persistance", "message": "La préférence n'a pas pu être enregistrée; l’administration a été alertée."}
        log_info("Préférences mode nuit enregistrées", "EXPÉRIENCE", user_context={"user_id": user_id})
        return {
            "succes": True,
            "user_id": user_id,
            "mode_nuit": actif,
            "economie_data": economie_data,
            "message_compact": texte_compact["texte"] if texte_compact else None,
            "octets_utf8": texte_compact["octets_utf8"] if texte_compact else None,
            "message": "Mode nuit activé" if actif else "Mode nuit désactivé",
        }
    except Exception as exc:
        log_error("Erreur mode nuit", "EXPÉRIENCE", exception=exc)
        return {"succes": False, "statut": "erreur", "message": "La préférence mode nuit n'a pas pu être enregistrée."}
