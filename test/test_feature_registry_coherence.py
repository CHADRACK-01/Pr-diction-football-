"""Contrôle la cohérence des références du registre d'implémentation.

Pour chaque entrée de FEATURE_IMPL, ce module vérifie que la fonction
citée est bien définie dans le module déclaré. Une fonction absente de
tout le dépôt n'est pas signalée : elle correspond à une fonctionnalité
non encore implémentée, hors du périmètre de ce contrôle.

Aucun accès base de données n'est effectué : seuls des imports de modules
purs et une analyse AST sont utilisés (voir conftest.py et le stub libsql).
"""

import ast
import importlib
from pathlib import Path

from core.feature_registry import FEATURE_IMPL


RACINE = Path(__file__).resolve().parents[1]
SRC = RACINE / "src"
_DOSSIERS_IGNORES = {"test", ".git", "__pycache__", "venv", ".venv"}


def _nom_module(chemin):
    for racine in (SRC, RACINE):
        try:
            relatif = chemin.relative_to(racine)
        except ValueError:
            continue
        parties = list(relatif.with_suffix("").parts)
        if not parties or any(partie in _DOSSIERS_IGNORES for partie in parties):
            return None
        if parties[-1] == "__init__":
            parties = parties[:-1]
        if not parties:
            return None
        return ".".join(parties)
    return None


def _index_fonctions():
    index = {}
    for chemin in RACINE.rglob("*.py"):
        if any(partie in _DOSSIERS_IGNORES for partie in chemin.parts):
            continue
        module = _nom_module(chemin)
        if module is None:
            continue
        try:
            arbre = ast.parse(chemin.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        for noeud in ast.walk(arbre):
            noms = []
            if isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                noms = [noeud.name]
            elif isinstance(noeud, ast.Assign):
                noms = [c.id for c in noeud.targets if isinstance(c, ast.Name)]
            for nom in noms:
                index.setdefault(nom, set()).add(module)
    return index


def _fonction_existe(impl):
    try:
        cible = importlib.import_module(impl["impl_module"])
        for attribut in impl["impl_function"].split("."):
            if not hasattr(cible, attribut):
                return False
            cible = getattr(cible, attribut)
    except Exception:
        return False
    return True


def _reference_morte(impl, index):
    """Retourne les modules qui définissent réellement la fonction quand la
    référence est morte, sinon None.

    Une fonction absente de tout le dépôt n'est pas signalée : elle
    correspond à une fonctionnalité non encore implémentée, hors du
    périmètre de ce contrôle de cohérence.
    """
    nom = impl["impl_function"].split(".")[-1]
    destinations = index.get(nom, set())
    if not destinations:
        return None
    if impl["impl_module"] in destinations:
        return None
    if _fonction_existe(impl):
        return None
    return sorted(destinations)


def test_localiser_references_mortes():
    index = _index_fonctions()
    manquants = []
    for feature_id, impl in FEATURE_IMPL.items():
        destinations = _reference_morte(impl, index)
        if destinations is not None:
            manquants.append(
                (feature_id, impl["impl_module"], impl["impl_function"], destinations)
            )
    if not manquants:
        return
    lignes = [
        f"{feature_id}: {module}.{fonction} -> {', '.join(destinations)}"
        for feature_id, module, fonction, destinations in manquants
    ]
    raise AssertionError(
        f"{len(manquants)} références mortes\n" + "\n".join(lignes)
    )
