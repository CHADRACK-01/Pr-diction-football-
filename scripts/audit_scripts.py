"""Repère des scripts sans référence locale statique, sans les supprimer."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_EXTENSIONS = {".py", ".sh", ".ps1", ".js", ".bat", ".cmd"}
_EXCLUS = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}


def identifier_scripts_obsoletes(racine: str | Path | None = None) -> dict[str, Any]:
    """Retourne des candidats à revue, sans conclure qu'un script est inutilisé."""
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    dossier_scripts = base / "scripts"
    if not dossier_scripts.is_dir():
        return {"succes": False, "scripts": [], "message": "Répertoire scripts/ absent"}
    candidats = sorted(
        fichier for fichier in dossier_scripts.rglob("*")
        if fichier.is_file() and fichier.suffix.lower() in _EXTENSIONS
        and not _EXCLUS.intersection(fichier.parts)
    )
    corpus: list[tuple[str, str]] = []
    for fichier in sorted(base.rglob("*")):
        if not fichier.is_file() or _EXCLUS.intersection(fichier.parts):
            continue
        try:
            texte = fichier.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        corpus.append((fichier.relative_to(base).as_posix(), texte.casefold()))
    resultat = []
    for script in candidats:
        relatif = script.relative_to(base).as_posix()
        nom = script.name.casefold()
        references = [
            chemin for chemin, texte in corpus
            if chemin != relatif and (relatif.casefold() in texte or nom in texte)
        ]
        resultat.append({
            "script": relatif,
            "statut": "reference_statique_detectee" if references else "candidat_a_revue",
            "references": references,
            "confiance": "reference_detectee" if references else "absence_de_reference_locale_non_conclusive",
        })
    return {
        "succes": True,
        "scripts": resultat,
        "limites": [
            "Une référence textuelle locale est un indice, pas une preuve d'exécution.",
            "Cron, CI externe, commandes manuelles, chemins construits et consommateurs externes peuvent ne pas apparaître dans le dépôt.",
            "Aucun script n'est supprimé, déplacé ou archivé automatiquement.",
        ],
    }


def main() -> int:
    resultat = identifier_scripts_obsoletes()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
