"""Outils éditoriaux déterministes, sans fournisseur externe."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from core.translations import TEXTES, get_text

LANGUES_DISPONIBLES = tuple(sorted(TEXTES))


def verifier_libelles() -> dict[str, Any]:
    """Repère les libellés vides, les espaces parasites et les clés non alignées."""
    cles_par_langue = {langue: set(textes) for langue, textes in TEXTES.items()}
    cles = set.union(*cles_par_langue.values()) if cles_par_langue else set()
    manquants = {
        langue: sorted(cles - presentes)
        for langue, presentes in cles_par_langue.items()
        if cles - presentes
    }
    anomalies = []
    for langue, textes in TEXTES.items():
        for cle, texte in textes.items():
            if not isinstance(texte, str) or not texte.strip():
                anomalies.append({"langue": langue, "cle": cle, "type": "vide_ou_non_textuel"})
            elif texte != texte.strip():
                anomalies.append({"langue": langue, "cle": cle, "type": "espaces_exterieurs"})
            elif re.search(r" {2,}", texte):
                anomalies.append({"langue": langue, "cle": cle, "type": "espaces_repetes"})
    return {
        "succes": not manquants and not anomalies,
        "langues": list(LANGUES_DISPONIBLES),
        "nombre_cles": len(cles),
        "cles_manquantes": manquants,
        "anomalies": anomalies,
        "message": "Contrôle terminé sans anomalie" if not manquants and not anomalies else "Libellés à réviser",
    }


def traduire_message(cle: str, langue: str = "fr", **variables: Any) -> dict[str, Any]:
    """Traduit une clé existante, avec fallback français explicite."""
    if not isinstance(cle, str) or not cle.strip():
        return {"succes": False, "texte": "", "langue": "fr", "fallback": False, "message": "Clé invalide"}
    langue_demandee = langue if isinstance(langue, str) else "fr"
    if langue_demandee not in TEXTES:
        langue_demandee = "fr"
    existe_cle = cle in TEXTES[langue_demandee] or cle in TEXTES["fr"]
    texte = get_text(cle, langue_demandee, **variables)
    return {
        "succes": existe_cle,
        "texte": texte,
        "langue": langue_demandee,
        "fallback": cle not in TEXTES[langue_demandee] and cle in TEXTES["fr"],
        "message": "Traduction disponible" if existe_cle else "Clé de traduction inconnue",
    }


def rediger_notes_version(version: str, changements: Iterable[str]) -> dict[str, Any]:
    """Met en forme les changements réellement fournis; ne génère pas d'historique fictif."""
    if not isinstance(version, str) or not version.strip() or len(version) > 80:
        return {"succes": False, "message": "Version invalide"}
    if isinstance(changements, str | bytes) or not isinstance(changements, Iterable):
        return {"succes": False, "message": "Les changements doivent être une liste"}
    items = list(changements)
    if not items or len(items) > 100 or any(not isinstance(item, str) or not item.strip() or len(item) > 500 for item in items):
        return {"succes": False, "message": "Fournissez entre 1 et 100 changements non vides (500 caractères maximum chacun)"}
    lignes = [f"Version {version.strip()}", ""]
    lignes.extend(f"- {item.strip()}" for item in items)
    return {"succes": True, "version": version.strip(), "changements": [item.strip() for item in items], "notes": "\n".join(lignes)}


def expliquer_statistiques(statistiques: Mapping[str, Any]) -> dict[str, Any]:
    """Explique prudemment les mesures courantes sans les transformer en promesse."""
    if not isinstance(statistiques, Mapping):
        return {"succes": False, "explications": [], "message": "Statistiques invalides"}
    explications = []
    etiquettes = {
        "accuracy": "Précision : part des prédictions correctes sur l'échantillon évalué; elle ne prédit pas à elle seule la performance future.",
        "precision": "Précision positive : parmi les cas annoncés positifs, part de ceux qui l'étaient réellement.",
        "recall": "Rappel : parmi les cas réellement positifs, part détectée par le modèle.",
        "echantillon": "Taille de l'échantillon : nombre d'observations concernées; un petit échantillon rend les taux plus instables.",
    }
    for cle, valeur in statistiques.items():
        cle_normalisee = str(cle).casefold()
        if cle_normalisee not in etiquettes:
            continue
        if cle_normalisee == "echantillon":
            if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur < 0:
                continue
            detail = f" Valeur observée : {valeur}."
        else:
            if isinstance(valeur, bool) or not isinstance(valeur, int | float) or not 0 <= valeur <= 100:
                continue
            pourcentage = valeur * 100 if valeur <= 1 else valeur
            detail = f" Valeur observée : {pourcentage:.1f} %."
        explications.append({"mesure": cle_normalisee, "explication": etiquettes[cle_normalisee] + detail})
    return {
        "succes": bool(explications),
        "explications": explications,
        "avertissement": "Les statistiques décrivent un échantillon passé et ne garantissent aucun résultat futur.",
        "message": "Mesures expliquées" if explications else "Aucune mesure reconnue et valide",
    }
