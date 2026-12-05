"""Vérifie quelques invariants documentés de l'arborescence du dépôt."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPERTOIRES_ATTENDUS = (
    "src",
    "src/core",
    "src/telegram_bot",
    "src/users",
    "src/web",
    "scripts",
    "test",
    "docs",
)
DOCUMENTS_REFERENCE = (
    "docs/ARCHITECTURE.md",
    "docs/specifications/cartographie_dependances_etape_D.md",
    "docs/arborescence.md",
)


def verifier_arborescence(racine: str | Path | None = None) -> dict[str, Any]:
    """Vérifie les chemins structurants documentés, sans créer ni déplacer de fichiers."""
    base = Path(racine).resolve() if racine is not None else Path(__file__).resolve().parents[1]
    repertoires = [
        {"chemin": chemin, "present": (base / chemin).is_dir()}
        for chemin in REPERTOIRES_ATTENDUS
    ]
    documents = [
        {"chemin": chemin, "present": (base / chemin).is_file()}
        for chemin in DOCUMENTS_REFERENCE
    ]
    manquants = [item["chemin"] for item in repertoires + documents if not item["present"]]
    return {
        "succes": True,
        "conforme": not manquants,
        "racine": str(base),
        "repertoires": repertoires,
        "documents": documents,
        "manquants": manquants,
        "limites": [
            "Vérifie seulement les répertoires/documentations structurants explicitement listés, pas tous les fichiers du dépôt.",
            "Ne déplace, crée, supprime ni renomme aucun élément.",
            "Un chemin manquant appelle une revue de la documentation et des imports; aucune migration n'est effectuée.",
        ],
    }


def main() -> int:
    resultat = verifier_arborescence()
    print(json.dumps(resultat, ensure_ascii=False, indent=2))
    return 0 if resultat["conforme"] else 1


if __name__ == "__main__":
    sys.exit(main())
