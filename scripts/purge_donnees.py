"""Prévisualise ou exécute une purge de rétention explicitement configurée.

Exemple (simulation) : python scripts/purge_donnees.py --politique compteurs_jour:90
Exécution après revue : ajouter --execute. Aucune politique ni tâche planifiée
n'est activée automatiquement par ce script.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

TABLES_RETENTION = {
    "compteurs_jour": "date",
    "sessions_pronostic": "date_maj",
}


def appliquer_duree_conservation(politiques, executer=False, reference_utc=None):
    """Charge la DB à la demande, après le parsing/affichage de l'aide CLI."""
    from core.privacy.operations import appliquer_duree_conservation as purger

    return purger(politiques, executer=executer, reference_utc=reference_utc)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--politique",
        action="append",
        default=[],
        metavar="TABLE:JOURS",
        help="Durée explicite en jours (répétable); aucune durée par défaut.",
    )
    parser.add_argument(
        "--reference-utc",
        help="Instant ISO-8601 avec fuseau UTC pour une simulation reproductible.",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Effectuer la suppression après validation des politiques; défaut: simulation.",
    )
    return parser


def _lire_politiques(valeurs: Sequence[str]) -> dict[str, int]:
    politiques: dict[str, int] = {}
    for valeur in valeurs:
        try:
            table, jours_texte = valeur.split(":", 1)
            jours = int(jours_texte)
        except (ValueError, TypeError) as exc:
            raise ValueError("Politique attendue sous la forme TABLE:JOURS") from exc
        if table not in TABLES_RETENTION or table in politiques or not 1 <= jours <= 36500:
            raise ValueError("Table inconnue, doublon ou durée hors limites")
        politiques[table] = jours
    if not politiques:
        raise ValueError("Au moins une politique explicite est requise")
    return politiques


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        politiques = _lire_politiques(args.politique)
    except ValueError as exc:
        print(json.dumps({"succes": False, "message": str(exc)}, ensure_ascii=False))
        return 2

    reference = args.reference_utc
    if reference is None:
        reference = datetime.now(UTC).isoformat(timespec="seconds")
    try:
        resultat = appliquer_duree_conservation(
            politiques, executer=args.execute, reference_utc=reference
        )
    except Exception as exc:
        resultat = {
            "succes": False,
            "message": f"Purge indisponible ({type(exc).__name__})",
            "resultats": [],
        }
    print(json.dumps(resultat, ensure_ascii=False, indent=2, default=str))
    return 0 if resultat.get("succes") else 1


if __name__ == "__main__":
    raise SystemExit(main())
