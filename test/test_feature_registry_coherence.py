"""Contrôle de cohérence des références du registre des fonctionnalités.

Le registre associe chaque fonctionnalité à un module et à une fonction.
Ce test reconstruit l'index AST de toutes les définitions du dépôt, puis
signale les entrées dont la fonction déclarée n'est pas définie dans le
module déclaré alors qu'elle existe ailleurs : c'est une référence morte
(mauvais module ou mauvaise fonction).

Une fonction absente partout n'est pas signalée : la fonctionnalité n'est
pas encore codée, ce n'est pas une incohérence de référence.
"""

import ast
from functools import lru_cache
from pathlib import Path

from core import feature_registry

RACINE_DEPOT = Path(__file__).resolve().parents[1]
DOSSIER_SRC = RACINE_DEPOT / "src"
DOSSIERS_IGNORES = frozenset(
    {
        ".git",
        ".hg",
        ".mypy_cache",
        ".pytest_cache",
        ".tox",
        ".venv",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "venv",
    }
)


def _fichiers_python():
    for chemin in sorted(RACINE_DEPOT.rglob("*.py")):
        relatif = chemin.relative_to(RACINE_DEPOT)
        if any(partie in DOSSIERS_IGNORES for partie in relatif.parts[:-1]):
            continue
        yield chemin


def _nom_module(chemin: Path) -> str:
    for base in (DOSSIER_SRC, RACINE_DEPOT):
        try:
            relatif = chemin.relative_to(base)
        except ValueError:
            continue
        parties = list(relatif.with_suffix("").parts)
        if parties and parties[-1] == "__init__":
            parties.pop()
        if parties:
            return ".".join(parties)
    return chemin.stem


def _definitions_du_fichier(chemin: Path) -> set:
    try:
        arbre = ast.parse(chemin.read_text(encoding="utf-8"), filename=str(chemin))
    except (OSError, SyntaxError, UnicodeError):
        return set()

    noms = set()
    for noeud in arbre.body:
        if isinstance(noeud, ast.FunctionDef | ast.AsyncFunctionDef):
            noms.add(noeud.name)
        elif isinstance(noeud, ast.ClassDef):
            noms.add(noeud.name)
            for membre in noeud.body:
                if isinstance(membre, ast.FunctionDef | ast.AsyncFunctionDef):
                    noms.add(f"{noeud.name}.{membre.name}")
    return noms


@lru_cache(maxsize=1)
def _indexer_definitions():
    """Indexe le dépôt : module -> définitions, puis symbole -> modules."""
    par_module: dict = {}
    par_symbole: dict = {}
    for chemin in _fichiers_python():
        module = _nom_module(chemin)
        definitions = _definitions_du_fichier(chemin)
        par_module.setdefault(module, set()).update(definitions)
        for nom in definitions:
            par_symbole.setdefault(nom, set()).add(module)
    return par_module, par_symbole


def _definitions_du_module(par_module: dict, nom_module: str) -> set:
    definitions = set(par_module.get(nom_module, set()))
    suffixe = f".{nom_module}"
    for module, noms in par_module.items():
        if module.endswith(suffixe):
            definitions.update(noms)
    return definitions


def _references_mal_ciblees():
    par_module, par_symbole = _indexer_definitions()
    problemes = []
    for feature_id, entree in sorted(
        feature_registry.FEATURE_IMPL.items(), key=lambda item: int(item[0])
    ):
        module = entree.get("impl_module")
        fonction = entree.get("impl_function")
        if not isinstance(module, str) or not isinstance(fonction, str):
            continue
        if fonction in _definitions_du_module(par_module, module):
            continue
        modules_alternatifs = par_symbole.get(fonction, set())
        if modules_alternatifs:
            problemes.append(
                (feature_id, module, fonction, sorted(modules_alternatifs))
            )
    return problemes


def test_aucune_reference_morte_dans_le_registre():
    par_module, par_symbole = _indexer_definitions()
    assert par_module and par_symbole, "l'index AST des définitions est vide"

    problemes = _references_mal_ciblees()
    assert problemes == [], "\n".join(
        f"fonctionnalité {feature_id} : {module} ne définit pas {fonction} "
        f"(définie dans {', '.join(modules)})"
        for feature_id, module, fonction, modules in problemes
    )
