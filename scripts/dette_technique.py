"""Construit un instantané local d'indicateurs de dette technique sans score global."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.audit_betting_imports import verifier_absence_imports_betting
from scripts.audit_migrations import identifier_migrations_inutiles
from scripts.audit_scripts import identifier_scripts_obsoletes
from scripts.detecter_duplication import detecter_duplication
from scripts.inventaire_modules import inventorier_modules_non_importes
from scripts.verifier_arborescence import verifier_arborescence
from scripts.verifier_dependances import verifier_dependances_obsoletes
from scripts.verifier_docstrings import verifier_docstrings
from scripts.verifier_fichiers_volumineux import verifier_fichiers_volumineux


def _mesure(
    feature_id: int,
    indicateur: str,
    source: str,
    limite: str,
    collecteur: Callable[[], dict[str, Any]],
    valeur_cle: str,
    statut_fn: Callable[[dict[str, Any], Any], str],
    erreurs: list[dict[str, str]],
) -> dict[str, Any]:
    try:
        resultat = collecteur()
    except Exception as exc:
        erreurs.append({"indicateur": indicateur, "erreur": type(exc).__name__})
        return {
            "feature_id": feature_id,
            "indicateur": indicateur,
            "valeur": None,
            "statut": "collecte_en_erreur",
            "source": source,
            "limite": limite,
        }
    if resultat.get("succes") is not True:
        erreurs.append({"indicateur": indicateur, "erreur": "collecteur_indisponible"})
        return {
            "feature_id": feature_id,
            "indicateur": indicateur,
            "valeur": None,
            "statut": "collecte_incomplete",
            "source": source,
            "limite": limite,
        }
    valeur = resultat.get(valeur_cle)
    statut = statut_fn(resultat, valeur)
    anomalies = resultat.get("erreurs_analyse") or resultat.get("erreurs") or []
    if isinstance(anomalies, list) and anomalies:
        erreurs.append({
            "indicateur": indicateur,
            "erreur": "analyse_partielle",
            "nombre": str(len(anomalies)),
        })
        statut = f"{statut}_collecte_partielle"
    return {
        "feature_id": feature_id,
        "indicateur": indicateur,
        "valeur": valeur,
        "statut": statut,
        "source": source,
        "limite": limite,
    }


def construire_tableau_dette(
    racine: str | Path | None = None,
    versions_reference: dict[str, str] | None = None,
    seuil_fichiers_octets: int = 10 * 1024 * 1024,
) -> dict[str, Any]:
    """Agrège des instantanés des audits 691–699; ne conserve aucun historique."""
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    erreurs: list[dict[str, str]] = []
    mesures: list[dict[str, Any]] = []

    mesures.append(_mesure(
        696, "Chemins structurants absents", "scripts.verifier_arborescence",
        "Contrôle ciblé des racines et documents attendus; pas de parcours de tous les fichiers.",
        lambda: verifier_arborescence(base), "manquants",
        lambda r, _v: "conforme" if r.get("conforme") else "a_revoir", erreurs,
    ))
    if isinstance(mesures[-1]["valeur"], list):
        mesures[-1]["valeur"] = len(mesures[-1]["valeur"])
    mesures.append(_mesure(
        697, "Fichiers suivis volumineux ou binaires", "scripts.verifier_fichiers_volumineux",
        "Blobs de l'index Git; seuil inclusif configurable; binaire détecté par heuristique NUL.",
        lambda: verifier_fichiers_volumineux(base, seuil_fichiers_octets), "fichiers",
        lambda _r, v: "a_revoir" if v else "aucun_fichier_signale", erreurs,
    ))
    mesures[-1]["valeur"] = len(mesures[-1]["valeur"]) if isinstance(mesures[-1]["valeur"], list) else mesures[-1]["valeur"]
    mesures.append(_mesure(
        698, "Modules/fonctions sans docstring", "scripts.verifier_docstrings",
        "Modules et fonctions de src/core; présence évaluée, qualité du texte non jugée.",
        lambda: verifier_docstrings(base), "manquants",
        lambda _r, v: "a_revoir" if v else "aucun_manquant", erreurs,
    ))
    mesures[-1]["valeur"] = len(mesures[-1]["valeur"]) if isinstance(mesures[-1]["valeur"], list) else mesures[-1]["valeur"]
    mesures.append(_mesure(
        699, "Opérations de schéma repérées", "scripts.audit_migrations",
        "L'historique des bases déployées manque; détection des DDL ne démontre aucune inutilité.",
        lambda: identifier_migrations_inutiles(base), "operations_schema_detectees",
        lambda _r, _v: "historique_deploiement_non_verifie", erreurs,
    ))
    mesures[-1]["valeur"] = len(mesures[-1]["valeur"]) if isinstance(mesures[-1]["valeur"], list) else mesures[-1]["valeur"]

    mesures.append(_mesure(
        691, "Références statiques à core.betting", "scripts.audit_betting_imports",
        "Imports dynamiques construits et usages hors dépôt peuvent ne pas être vus.",
        lambda: verifier_absence_imports_betting(base), "nombre_references",
        lambda _r, v: "bloque_par_references" if v else "aucune_reference_statique", erreurs,
    ))
    mesures.append(_mesure(
        692, "Modules candidats sans import entrant", "scripts.inventaire_modules",
        "Résultat statique; plugins et imports dynamiques peuvent produire des faux positifs.",
        lambda: inventorier_modules_non_importes(base), "modules",
        lambda _r, v: "a_revoir" if v else "aucun_candidat", erreurs,
    ))
    mesures[-1]["valeur"] = len(mesures[-1]["valeur"]) if isinstance(mesures[-1]["valeur"], list) else mesures[-1]["valeur"]
    mesures.append(_mesure(
        693, "Scripts sans référence textuelle locale", "scripts.audit_scripts",
        "Les appels manuels, cron et références externes ne sont pas visibles dans le dépôt.",
        lambda: identifier_scripts_obsoletes(base), "scripts",
        lambda _r, v: "a_revoir" if any(item.get("statut") == "candidat_a_revue" for item in v) else "aucun_candidat", erreurs,
    ))
    mesures[-1]["valeur"] = sum(
        item.get("statut") == "candidat_a_revue" for item in mesures[-1]["valeur"]
    ) if isinstance(mesures[-1]["valeur"], list) else mesures[-1]["valeur"]
    mesures.append(_mesure(
        694, "Blocs de code Python dupliqués", "scripts.detecter_duplication",
        "Blocs exacts normalisés seulement; une répétition n'est pas automatiquement à factoriser.",
        lambda: detecter_duplication(base), "blocs",
        lambda _r, v: "a_revoir" if v else "aucune_repetition_exacte", erreurs,
    ))
    mesures[-1]["valeur"] = len(mesures[-1]["valeur"]) if isinstance(mesures[-1]["valeur"], list) else mesures[-1]["valeur"]

    def collecter_dependances() -> dict[str, Any]:
        return verifier_dependances_obsoletes(base / "requirements.txt", versions_reference)

    def statut_dependances(resultat: dict[str, Any], valeur: Any) -> str:
        if not versions_reference:
            return "non_mesure_sans_instantane"
        return "a_revoir" if any(
            item.get("statut") == "obsolette_selon_instantane"
            for item in resultat.get("dependances", [])
        ) else "compare_a_instantane_local"

    dependances = _mesure(
        695, "Dépendances obsolètes selon instantané", "scripts.verifier_dependances",
        "Sans instantané local, l'obsolescence n'est pas mesurée; aucun accès réseau ni installation.",
        collecter_dependances, "dependances", statut_dependances, erreurs,
    )
    if not versions_reference:
        dependances["valeur"] = None
    elif isinstance(dependances["valeur"], list):
        dependances["valeur"] = sum(
            item.get("statut") == "obsolette_selon_instantane"
            for item in dependances["valeur"]
        )
    mesures.append(dependances)

    return {
        "succes": not erreurs,
        "genere_le_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "racine": str(base),
        "type": "instantane_sans_historique",
        "mesures": mesures,
        "erreurs_collecte": erreurs,
        "limites": [
            "Les compteurs mélangent des audits aux périmètres différents; aucun score agrégé ni seuil de conformité n'est calculé.",
            "Les statuts déclarés/documentaires ne prouvent pas qu'une correction doit être appliquée.",
            "Aucun historique, base, secret, fichier source ou dépendance n'est écrit/modifié par cette fonction.",
        ],
    }


def rendre_markdown(tableau: dict[str, Any]) -> str:
    """Formate un instantané en Markdown pour la console ou un fichier choisi explicitement."""
    lignes = [
        "# Tableau de bord de la dette technique",
        "",
        f"Instantané UTC : `{tableau.get('genere_le_utc', 'inconnu')}`",
        "",
        "| ID | Indicateur | Valeur | Statut | Source |",
        "|---:|---|---:|---|---|",
    ]
    for mesure in tableau.get("mesures", []):
        valeur = "non mesuré" if mesure.get("valeur") is None else str(mesure["valeur"])
        lignes.append(
            f"| {mesure.get('feature_id')} | {mesure.get('indicateur', '')} | "
            f"{valeur} | {mesure.get('statut', '')} | `{mesure.get('source', '')}` |"
        )
    lignes.extend(["", "Les valeurs sont un instantané local; les statuts `a_revoir` ou `partiel` ne commandent aucune suppression ni mise à jour."])
    return "\n".join(lignes) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--versions-json", type=Path, help="Instantané local {nom: version}; aucun accès réseau")
    parser.add_argument("--seuil-mib", type=int, default=10)
    parser.add_argument("--sortie", type=Path, help="Fichier de sortie facultatif; sans option, écrit uniquement sur stdout")
    args = parser.parse_args(argv)
    if args.seuil_mib < 1:
        parser.error("--seuil-mib doit être supérieur ou égal à 1")
    versions = None
    if args.versions_json:
        try:
            versions = json.loads(args.versions_json.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            print(json.dumps({"succes": False, "erreur": type(exc).__name__}, ensure_ascii=False), file=sys.stderr)
            return 2
    tableau = construire_tableau_dette(
        versions_reference=versions,
        seuil_fichiers_octets=args.seuil_mib * 1024 * 1024,
    )
    contenu = json.dumps(tableau, ensure_ascii=False, indent=2) if args.format == "json" else rendre_markdown(tableau)
    if args.sortie:
        try:
            args.sortie.write_text(contenu, encoding="utf-8")
        except OSError as exc:
            print(json.dumps({"succes": False, "erreur": type(exc).__name__}, ensure_ascii=False), file=sys.stderr)
            return 2
    else:
        print(contenu, end="")
    return 0 if tableau["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
