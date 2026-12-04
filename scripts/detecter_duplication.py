"""Détecte des blocs Python exacts susceptibles de mériter une revue de factorisation."""

from __future__ import annotations

import io
import json
import sys
import tokenize
from collections import defaultdict
from pathlib import Path
from typing import Any

_EXCLUS = {".git", ".venv", "venv", "__pycache__", "node_modules", "build", "dist"}
_IGNORES = {
    tokenize.ENCODING, tokenize.ENDMARKER, tokenize.NL, tokenize.NEWLINE,
    tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT,
}


def _lire_enonces(fichier: Path) -> list[tuple[tuple[tuple[int, str], ...], int]]:
    source = fichier.read_text(encoding="utf-8")
    enonces: list[tuple[tuple[tuple[int, str], ...], int]] = []
    courant: list[tuple[int, str]] = []
    ligne_debut = 1
    for jeton in tokenize.generate_tokens(io.StringIO(source).readline):
        if jeton.type == tokenize.NEWLINE:
            if courant:
                enonces.append((tuple(courant), ligne_debut))
                courant = []
            continue
        if jeton.type in _IGNORES:
            continue
        if not courant:
            ligne_debut = jeton.start[0]
        valeur = "" if jeton.type in {tokenize.INDENT, tokenize.DEDENT} else jeton.string
        courant.append((jeton.type, valeur))
    if courant:
        enonces.append((tuple(courant), ligne_debut))
    return enonces


def detecter_duplication(
    racine: str | Path | None = None, nombre_enonces_min: int = 5
) -> dict[str, Any]:
    """Trouve les fenêtres de ``nombre_enonces_min`` énoncés exacts sous src/."""
    if isinstance(nombre_enonces_min, bool) or not isinstance(nombre_enonces_min, int) or not 2 <= nombre_enonces_min <= 100:
        return {"succes": False, "blocs": [], "erreurs": ["Seuil d'énoncés invalide"]}
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    source = base / "src"
    if not source.is_dir():
        return {"succes": False, "blocs": [], "erreurs": ["Répertoire src/ absent"]}
    occurrences: dict[tuple[tuple[tuple[int, str], ...], ...], list[dict[str, Any]]] = defaultdict(list)
    erreurs: list[dict[str, str]] = []
    for fichier in sorted(source.rglob("*.py")):
        if _EXCLUS.intersection(fichier.parts):
            continue
        try:
            enonces = _lire_enonces(fichier)
        except (OSError, UnicodeError, tokenize.TokenError, IndentationError) as exc:
            erreurs.append({"fichier": fichier.relative_to(base).as_posix(), "erreur": type(exc).__name__})
            continue
        for index in range(len(enonces) - nombre_enonces_min + 1):
            bloc = tuple(item[0] for item in enonces[index:index + nombre_enonces_min])
            # Les imports identiques à eux seuls ne constituent pas une duplication utile.
            if all(enonce and enonce[0][1] in {"import", "from"} for enonce in bloc):
                continue
            occurrences[bloc].append({
                "fichier": fichier.relative_to(base).as_posix(),
                "ligne": enonces[index][1],
            })
    blocs = []
    for positions in occurrences.values():
        uniques = {(item["fichier"], item["ligne"]) for item in positions}
        if len(uniques) < 2:
            continue
        blocs.append({
            "nombre_enonces": nombre_enonces_min,
            "occurrences": [
                {"fichier": fichier, "ligne": ligne}
                for fichier, ligne in sorted(uniques)
            ],
        })
    blocs.sort(key=lambda item: tuple((pos["fichier"], pos["ligne"]) for pos in item["occurrences"]))
    return {
        "succes": True,
        "blocs": blocs,
        "erreurs_analyse": erreurs,
        "limites": [
            "Périmètre : blocs exacts de Python sous src/, de longueur minimale configurable en énoncés logiques.",
            "Les commentaires et blancs sont ignorés; les noms/valeurs restent exacts. Les similarités renommées ne sont pas détectées.",
            "Les résultats sont des candidats à revue; aucune modification ou factorisation automatique n'est effectuée.",
        ],
    }


def main() -> int:
    resultat = detecter_duplication()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["succes"] else 1


if __name__ == "__main__":
    sys.exit(main())
