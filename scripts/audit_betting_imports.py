"""Vérifie les références Python au paquet core.betting sans supprimer de fichiers."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

_EXCLUS = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}
_PREFIXES = ("core.betting", "src.core.betting")


def _est_cible(nom: str) -> bool:
    return any(nom == prefixe or nom.startswith(prefixe + ".") for prefixe in _PREFIXES)


def _module_fichier(fichier: Path, racine: Path) -> str:
    chemin = fichier.relative_to(racine)
    if chemin.parts and chemin.parts[0] == "src":
        chemin = Path(*chemin.parts[1:])
    if chemin.name == "__init__.py":
        return ".".join(chemin.parent.parts)
    return ".".join(chemin.with_suffix("").parts)


def _resoudre_import_relatif(paquet_courant: str, niveau: int, module: str | None) -> str:
    morceaux = paquet_courant.split(".") if paquet_courant else []
    parent = morceaux[: max(0, len(morceaux) - niveau + 1)]
    if module:
        parent.extend(module.split("."))
    return ".".join(parent)


def verifier_absence_imports_betting(racine: str | Path | None = None) -> dict[str, Any]:
    """Analyse les imports Python connus; ne prouve pas l'absence de code dynamique arbitraire."""
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    references: list[dict[str, Any]] = []
    erreurs: list[dict[str, str]] = []
    for fichier in sorted(base.rglob("*.py")):
        if _EXCLUS.intersection(fichier.parts):
            continue
        relatif = fichier.relative_to(base).parts
        if len(relatif) >= 3 and relatif[:3] == ("src", "core", "betting"):
            continue
        try:
            arbre = ast.parse(fichier.read_text(encoding="utf-8"), filename=str(fichier))
        except (OSError, UnicodeError, SyntaxError) as exc:
            erreurs.append({"fichier": fichier.relative_to(base).as_posix(), "erreur": type(exc).__name__})
            continue
        module_courant = _module_fichier(fichier, base)
        paquet_courant = (
            module_courant if fichier.name == "__init__.py"
            else module_courant.rpartition(".")[0]
        )
        for noeud in ast.walk(arbre):
            noms: list[str] = []
            if isinstance(noeud, ast.Import):
                noms.extend(alias.name for alias in noeud.names)
            elif isinstance(noeud, ast.ImportFrom):
                cible = (
                    _resoudre_import_relatif(paquet_courant, noeud.level, noeud.module)
                    if noeud.level
                    else (noeud.module or "")
                )
                if _est_cible(cible):
                    noms.append(cible)
                elif cible in {"core", "src.core"}:
                    noms.extend(
                        f"{cible}.{alias.name}" for alias in noeud.names
                        if alias.name == "betting" or alias.name.startswith("betting.")
                    )
            elif isinstance(noeud, ast.Call):
                fonction = noeud.func
                nom_fonction = (
                    fonction.id if isinstance(fonction, ast.Name)
                    else fonction.attr if isinstance(fonction, ast.Attribute)
                    and isinstance(fonction.value, ast.Name) else ""
                )
                if nom_fonction in {"import_module", "__import__"} and noeud.args:
                    argument = noeud.args[0]
                    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                        noms.append(argument.value)
            for nom in dict.fromkeys(noms):
                if _est_cible(nom):
                    references.append({
                        "fichier": fichier.relative_to(base).as_posix(),
                        "ligne": getattr(noeud, "lineno", 1),
                        "reference": nom,
                    })
    references.sort(key=lambda item: (item["fichier"], item["ligne"], item["reference"]))
    return {
        "succes": True,
        "suppression_autorisee_par_imports_statiques": not references and not erreurs,
        "nombre_references": len(references),
        "references": references,
        "erreurs_analyse": erreurs,
        "limites": [
            "Seuls les imports Python syntaxiquement analysables et les chaînes littérales passées à importlib.import_module ou __import__ sont détectés.",
            "Les usages construits dynamiquement, commandes manuelles et intégrations externes exigent une revue distincte.",
            "Aucun fichier n'est supprimé ou déplacé par cet audit.",
        ],
    }


def main() -> int:
    resultat = verifier_absence_imports_betting()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["suppression_autorisee_par_imports_statiques"] else 1


if __name__ == "__main__":
    sys.exit(main())
