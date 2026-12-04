"""Inventaire statique, en lecture seule, des modules Python possiblement orphelins."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from typing import Any

_EXCLUS = {
    ".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist",
    "backups_ia", ".pytest_cache", ".mypy_cache", ".tox",
}


def _nom_module(fichier: Path, source: Path) -> str:
    relatif = fichier.relative_to(source)
    if relatif.name == "__init__.py":
        return ".".join(relatif.parent.parts)
    return ".".join(relatif.with_suffix("").parts)


def _nom_module_de_reference(fichier: Path, base: Path, source: Path) -> tuple[str, str]:
    if fichier.is_relative_to(source):
        module = _nom_module(fichier, source)
    else:
        relatif = fichier.relative_to(base)
        module = (
            ".".join(relatif.parent.parts)
            if relatif.name == "__init__.py"
            else ".".join(relatif.with_suffix("").parts)
        )
    paquet = module if fichier.name == "__init__.py" else module.rpartition(".")[0]
    return module, paquet


def _resoudre_relatif(paquet: str, niveau: int, cible: str | None) -> str:
    morceaux = paquet.split(".") if paquet else []
    parent = morceaux[: max(0, len(morceaux) - niveau + 1)]
    if cible:
        parent.extend(cible.split("."))
    return ".".join(parent)


def _imports(arbre: ast.AST, module: str, modules: set[str], paquet: str) -> set[str]:
    resultat: set[str] = set()
    for noeud in ast.walk(arbre):
        cible = ""
        noms: list[str] = []
        if isinstance(noeud, ast.Import):
            noms.extend(alias.name for alias in noeud.names)
        elif isinstance(noeud, ast.ImportFrom):
            cible = (
                _resoudre_relatif(paquet, noeud.level, noeud.module)
                if noeud.level else (noeud.module or "")
            )
            noms.append(cible)
            noms.extend(f"{cible}.{alias.name}" for alias in noeud.names if cible)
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
        elif isinstance(noeud, ast.Constant) and isinstance(noeud.value, str):
            # Certains registries stockent un chemin de module à charger par réflexion.
            if noeud.value in modules:
                noms.append(noeud.value)
        for nom in noms:
            if nom in modules:
                resultat.add(nom)
            morceaux = nom.split(".")
            for index in range(1, len(morceaux)):
                parent = ".".join(morceaux[:index])
                if parent in modules:
                    resultat.add(parent)
    return resultat


def inventorier_modules_non_importes(racine: str | Path | None = None) -> dict[str, Any]:
    """Liste les modules sous src/ sans import entrant statiquement résolu.

    Les candidats proviennent uniquement de src/, mais tous les fichiers Python
    du dépôt (y compris tests/ et scripts/) contribuent aux références entrantes.
    """
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    source = base / "src"
    if not source.is_dir():
        return {"succes": False, "modules": [], "erreurs": ["Répertoire src/ absent"]}
    fichiers = sorted(
        fichier for fichier in source.rglob("*.py")
        if not _EXCLUS.intersection(fichier.parts)
    )
    modules = {_nom_module(fichier, source): fichier for fichier in fichiers}
    importeurs: dict[str, set[str]] = {module: set() for module in modules}
    erreurs: list[dict[str, str]] = []
    arbres: list[tuple[str, Path, ast.AST, str]] = []
    fichiers_reference = sorted(
        fichier for fichier in base.rglob("*.py")
        if not _EXCLUS.intersection(fichier.parts)
    )
    for fichier in fichiers_reference:
        try:
            arbre = ast.parse(fichier.read_text(encoding="utf-8"), filename=str(fichier))
        except (OSError, UnicodeError, SyntaxError) as exc:
            erreurs.append({"fichier": fichier.relative_to(base).as_posix(), "erreur": type(exc).__name__})
            continue
        module_reference, paquet = _nom_module_de_reference(fichier, base, source)
        arbres.append((module_reference, fichier, arbre, paquet))
    connus = set(modules)
    for module_reference, _fichier, arbre, paquet in arbres:
        for importe in _imports(arbre, module_reference, connus, paquet):
            if importe in importeurs and importe != module_reference:
                importeurs[importe].add(module_reference)
            # Importer un sous-module implique le chargement des paquets parents.
            morceaux = importe.split(".")
            for index in range(1, len(morceaux)):
                parent = ".".join(morceaux[:index])
                if parent in importeurs and parent != module_reference:
                    importeurs[parent].add(module_reference)
    candidats = []
    for module, fichier in modules.items():
        arbre = next((arbre for nom, _fichier, arbre, _paquet in arbres if nom == module), None)
        if arbre is None or importeurs[module]:
            continue
        est_point_entree = any(
            isinstance(noeud, ast.If)
            and isinstance(noeud.test, ast.Compare)
            and isinstance(noeud.test.left, ast.Name)
            and noeud.test.left.id == "__name__"
            for noeud in ast.walk(arbre)
        )
        if est_point_entree or (module in {"app", "main", "manage"}):
            continue
        candidats.append({"module": module, "fichier": fichier.relative_to(base).as_posix()})
    return {
        "succes": True,
        "modules": candidats,
        "erreurs_analyse": erreurs,
        "limites": [
            "Les candidats sont sous src/; les tests/scripts Python du dépôt servent aussi à détecter leurs références, les dépendances restent exclues.",
            "Imports absolus/relatifs, chaînes littérales de registre et importlib/__import__ statiques sont analysés; les plugins et noms construits dynamiquement peuvent manquer.",
            "Un résultat est un candidat à revue, jamais une autorisation de suppression.",
        ],
    }


def main() -> int:
    resultat = inventorier_modules_non_importes()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
