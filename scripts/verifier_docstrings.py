"""Repère statiquement les modules et fonctions de core sans docstring."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import Any

_EXCLUS = {"__pycache__", ".git", ".venv", "venv"}


class _CollecteurDocstrings(ast.NodeVisitor):
    def __init__(self, chemin: str, module: str) -> None:
        self.chemin = chemin
        self.module = module
        self.portee: list[str] = []
        self.manquants: list[dict[str, Any]] = []

    def visiter_module(self, arbre: ast.Module) -> None:
        if ast.get_docstring(arbre) is None:
            self.manquants.append({
                "fichier": self.chemin,
                "nom": self.module,
                "type": "module",
                "ligne": 1,
            })
        self.generic_visit(arbre)

    def _visiter_fonction(self, noeud: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        nom = ".".join([self.module, *self.portee, noeud.name])
        if ast.get_docstring(noeud) is None:
            self.manquants.append({
                "fichier": self.chemin,
                "nom": nom,
                "type": "fonction",
                "ligne": noeud.lineno,
            })
        self.portee.append(noeud.name)
        self.generic_visit(noeud)
        self.portee.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visiter_fonction(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visiter_fonction(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.portee.append(node.name)
        self.generic_visit(node)
        self.portee.pop()


def verifier_docstrings(racine: str | Path | None = None) -> dict[str, Any]:
    """Analyse src/core avec AST; les fichiers audités ne sont jamais importés."""
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    source = base / "src" / "core"
    if not source.is_dir():
        return {"succes": False, "manquants": [], "erreurs": [{"erreur": "Répertoire src/core absent"}]}
    manquants: list[dict[str, Any]] = []
    erreurs: list[dict[str, str]] = []
    modules_analyses = 0
    for fichier in sorted(source.rglob("*.py")):
        if _EXCLUS.intersection(fichier.parts):
            continue
        relatif = fichier.relative_to(source)
        parties_module = relatif.parent.parts if relatif.name == "__init__.py" else relatif.with_suffix("").parts
        module = ".".join(("core", *parties_module))
        try:
            arbre = ast.parse(fichier.read_text(encoding="utf-8"), filename=str(fichier))
        except (OSError, UnicodeError, SyntaxError) as exc:
            erreurs.append({"fichier": fichier.relative_to(base).as_posix(), "erreur": type(exc).__name__})
            continue
        modules_analyses += 1
        collecteur = _CollecteurDocstrings(fichier.relative_to(base).as_posix(), module)
        collecteur.visiter_module(arbre)
        manquants.extend(collecteur.manquants)
    return {
        "succes": not erreurs,
        "modules_analyses": modules_analyses,
        "manquants": manquants,
        "erreurs": erreurs,
        "limites": [
            "Périmètre : modules et fonctions synchrones/asynchrones sous src/core/; les classes ne sont pas elles-mêmes évaluées.",
            "La validité du texte d'une docstring n'est pas jugée; seule la présence d'une vraie docstring Python initiale est vérifiée.",
            "Les erreurs de lecture ou de syntaxe sont signalées; le code audité n'est ni importé ni modifié.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    resultat = verifier_docstrings()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
