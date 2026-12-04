"""Audite localement les dépendances sans consulter d'index ni modifier requirements."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_LIGNE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]+\])?\s*(.*?)\s*$")
_PIN = re.compile(r"^(?:===|==)\s*([A-Za-z0-9][A-Za-z0-9.+_-]*)\s*$")
_VERSION_NUMERIQUE = re.compile(r"^v?(\d+(?:\.\d+)*)(?:[-+].*)?$", re.IGNORECASE)


def _normaliser_nom(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", nom).lower()


def _tuple_version(version: str) -> tuple[int, ...] | None:
    resultat = _VERSION_NUMERIQUE.fullmatch(version.strip())
    if not resultat:
        return None
    try:
        return tuple(int(partie) for partie in resultat.group(1).split("."))
    except ValueError:
        return None


def verifier_dependances_obsoletes(
    chemin: str | Path | None = None,
    versions_reference: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compare les pins exacts à un instantané local optionnel (jamais au réseau)."""
    fichier = Path(chemin).resolve() if chemin is not None else Path(__file__).resolve().parents[1] / "requirements.txt"
    try:
        lignes = fichier.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        return {"succes": False, "dependances": [], "erreurs": [type(exc).__name__]}
    if versions_reference is not None and (
        not isinstance(versions_reference, dict)
        or any(not isinstance(cle, str) or not isinstance(valeur, str) for cle, valeur in versions_reference.items())
    ):
        return {"succes": False, "dependances": [], "erreurs": ["Instantané de versions invalide"]}
    reference = {_normaliser_nom(nom): valeur for nom, valeur in (versions_reference or {}).items()}
    dependances: list[dict[str, Any]] = []
    erreurs: list[dict[str, Any]] = []
    directives_ignorees: list[dict[str, Any]] = []
    premieres_lignes: dict[str, int] = {}
    for numero, brute in enumerate(lignes, start=1):
        ligne = brute.strip()
        if not ligne or ligne.startswith("#"):
            continue
        if ligne.startswith("-"):
            directives_ignorees.append({"ligne": numero, "directive": ligne.split(maxsplit=1)[0]})
            continue
        if ligne.endswith("\\"):
            erreurs.append({"ligne": numero, "message": "Continuation sur plusieurs lignes non prise en charge"})
            continue
        # Les marqueurs d'environnement ne changent pas l'identité ni le pin.
        ligne = ligne.split(";", 1)[0].split(" #", 1)[0].strip()
        correspondance = _LIGNE.fullmatch(ligne)
        if not correspondance:
            erreurs.append({"ligne": numero, "message": "Syntaxe non prise en charge"})
            continue
        nom, contrainte = correspondance.groups()
        cle = _normaliser_nom(nom)
        if cle in premieres_lignes:
            erreurs.append({"ligne": numero, "message": f"Dépendance dupliquée (première ligne {premieres_lignes[cle]})", "nom": nom})
            continue
        premieres_lignes[cle] = numero
        pin = _PIN.fullmatch(contrainte)
        item: dict[str, Any] = {"nom": nom, "contrainte": contrainte or "non précisée", "ligne": numero}
        if not pin:
            item["statut"] = "version_exacte_non_epinglee"
        elif not versions_reference:
            item["statut"] = "obsolescence_non_verifiable_sans_instantane"
            item["version_installee_ou_epinglee"] = pin.group(1)
        elif cle not in reference:
            item["statut"] = "absente_de_l_instantane"
            item["version_installee_ou_epinglee"] = pin.group(1)
        else:
            version_actuelle = pin.group(1)
            actuelle = _tuple_version(version_actuelle)
            derniere = _tuple_version(reference[cle])
            item["version_installee_ou_epinglee"] = version_actuelle
            item["version_reference_locale"] = reference[cle]
            if actuelle is None or derniere is None:
                item["statut"] = "format_version_non_comparable"
            else:
                largeur = max(len(actuelle), len(derniere))
                a, b = actuelle + (0,) * (largeur - len(actuelle)), derniere + (0,) * (largeur - len(derniere))
                item["statut"] = "obsolette_selon_instantane" if a < b else "a_jour_selon_instantane" if a == b else "epinglee_plus_recente_que_reference"
        dependances.append(item)
    return {
        "succes": True,
        "fichier": str(fichier),
        "dependances": dependances,
        "erreurs": erreurs,
        "directives_ignorees": directives_ignorees,
        "limites": [
            "Aucun index distant, fournisseur d'avis de sécurité ou environnement installé n'est interrogé.",
            "La comparaison de versions exactes exige un instantané local explicite; seules les versions numériques simples sont comparées.",
            "Aucune installation, mise à niveau, modification de requirements ou recommandation de compatibilité n'est effectuée.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requirements", type=Path, help="Fichier requirements à auditer")
    parser.add_argument("--versions-json", type=Path, help="Instantané local JSON {nom: version}; aucun réseau utilisé")
    args = parser.parse_args(argv)
    versions = None
    if args.versions_json:
        try:
            versions = json.loads(args.versions_json.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            print(json.dumps({"succes": False, "erreurs": [type(exc).__name__]}, ensure_ascii=False))
            return 2
    resultat = verifier_dependances_obsoletes(args.requirements, versions)
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
