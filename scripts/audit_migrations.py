"""Repère les opérations de schéma pour revue, sans modifier code ni base."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

_EXCLUS = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}
_OPERATION_SQL = re.compile(
    r"\b(?:ALTER\s+TABLE|CREATE\s+TABLE|DROP\s+TABLE|PRAGMA\s+table_info|"
    r"pragma_table_info|ADD\s+COLUMN|DROP\s+COLUMN|CREATE\s+INDEX|DROP\s+INDEX)\b",
    re.IGNORECASE,
)


def identifier_migrations_inutiles(racine: str | Path | None = None) -> dict[str, Any]:
    """Inventorie les DDL SQLite et dossiers migrations; inutilité non prouvable localement."""
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    extensions = {".py", ".sql"}
    fichiers: set[Path] = set()
    for dossier in (base / "src", base / "scripts", base / "migrations"):
        if dossier.is_dir():
            fichiers.update(
                fichier for fichier in dossier.rglob("*")
                if fichier.is_file() and fichier.suffix.lower() in extensions
                and not _EXCLUS.intersection(fichier.parts)
            )
    operations: list[dict[str, Any]] = []
    erreurs: list[dict[str, str]] = []
    for fichier in sorted(fichiers):
        relatif = fichier.relative_to(base).as_posix()
        try:
            texte = fichier.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            erreurs.append({"fichier": relatif, "erreur": type(exc).__name__})
            continue
        if fichier.suffix.lower() == ".sql":
            sources = [(ligne, texte_ligne) for ligne, texte_ligne in enumerate(texte.splitlines(), 1)]
        else:
            try:
                arbre = ast.parse(texte, filename=str(fichier))
            except SyntaxError as exc:
                erreurs.append({"fichier": relatif, "erreur": type(exc).__name__})
                continue
            sources = []
            for noeud in ast.walk(arbre):
                if isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
                    sources.extend(
                        (noeud.lineno + decalage, ligne)
                        for decalage, ligne in enumerate(noeud.value.splitlines())
                    )
        for ligne_numero, ligne in sources:
            for match in _OPERATION_SQL.finditer(ligne):
                operations.append({
                    "fichier": relatif,
                    "ligne": ligne_numero,
                    "operation": re.sub(r"\s+", " ", match.group(0)).upper(),
                    "statut": "evolution_schema_a_revoir",
                })
    operations.sort(key=lambda item: (item["fichier"], item["ligne"], item["operation"]))
    dossiers = sorted(
        dossier.relative_to(base).as_posix()
        for dossier in base.rglob("migrations")
        if dossier.is_dir() and not _EXCLUS.intersection(dossier.parts)
    )
    return {
        "succes": not erreurs,
        "dossiers_migrations": dossiers,
        "operations_schema_detectees": operations,
        "candidats_inutiles_confirmes": [],
        "historique_deploiement_disponible": False,
        "erreurs_analyse": erreurs,
        "limites": [
            "Un DDL détecté n'est pas une migration inutile; des opérations actives existent dans le code d'initialisation.",
            "L'historique des versions de schéma et bases déployées n'est pas disponible dans le dépôt.",
            "Le détecteur statique lit les littéraux Python et lignes SQL; constructions dynamiques et usages externes peuvent manquer.",
            "Aucun fichier ou contenu de base n'est supprimé ou modifié.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    resultat = identifier_migrations_inutiles()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
