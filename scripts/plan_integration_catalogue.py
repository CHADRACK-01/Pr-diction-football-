"""Plan d'intégration du catalogue des fonctionnalités.

Outil de lecture seule : il liste les fonctionnalités du catalogue qui ne
disposent pas d'implémentation dédiée (celles qui retombent sur le repli partiel
de ``feature_registry``) et les découpe en tranches livrables de 15 identifiants
maximum. Aucune écriture n'est effectuée.
"""

from __future__ import annotations

import sys
from pathlib import Path

_RACINE = Path(__file__).resolve().parents[1]
_SRC = _RACINE / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from core import feature_registry  # noqa: E402
from core.catalog.catalogue_fonctionnalites import obtenir_catalogue  # noqa: E402

TAILLE_TRANCHE = 15

# Modules d'implémentation à créer, par thème fonctionnel du catalogue.
MODULES_CIBLES_PAR_GROUPE = {
    "Paris": "core.betting.fonctionnalites_dediees",
    "Live": "core.live.fonctionnalites_dediees",
    "Données": "core.data.fonctionnalites_dediees",
    "Prédiction": "core.predictions.fonctionnalites_dediees",
    "Distribution": "core.distribution.fonctionnalites_dediees",
    "Contenu": "core.distribution.fonctionnalites_dediees",
    "Engagement": "core.engagement.fonctionnalites_dediees",
    "Paiement": "core.payments.fonctionnalites_dediees",
    "Administration": "core.administration.fonctionnalites_dediees",
    "Sécurité": "core.securite.fonctionnalites_dediees",
    "Extension 138-274": "core.catalog.extension_138_274",
}
MODULE_CIBLE_PAR_DEFAUT = "core.fonctionnalites_dediees"


def lister_fonctionnalites_sans_implementation() -> list[str]:
    """Retourne les identifiants sans implémentation dédiée, triés numériquement."""
    statuts = feature_registry.obtenir_statut_global()
    identifiants = [
        feature_id
        for feature_id, info in statuts.items()
        if not info.get("implementation_dediee", False)
    ]
    return sorted(identifiants, key=int)


def construire_tranches(taille: int = TAILLE_TRANCHE) -> list[list[str]]:
    """Découpe les fonctionnalités sans implémentation en tranches ordonnées.

    Chaque tranche contient au plus ``taille`` identifiants (15 par défaut), les
    identifiants étant ordonnés par groupe de catalogue puis par identifiant.
    """
    if taille <= 0:
        raise ValueError("La taille d'une tranche doit être supérieure à zéro.")
    catalogue = obtenir_catalogue()
    identifiants = sorted(
        lister_fonctionnalites_sans_implementation(),
        key=lambda feature_id: (
            catalogue.get(feature_id, {}).get("groupe", ""),
            int(feature_id),
        ),
    )
    return [
        identifiants[index:index + taille]
        for index in range(0, len(identifiants), taille)
    ]


def _slug(valeur: str) -> str:
    return "".join(
        caractere if caractere.isalnum() else "_"
        for caractere in valeur.lower()
    ).strip("_")


def module_cible(groupe: str) -> str:
    """Déduit le module d'implémentation à créer pour un groupe du catalogue."""
    for mot_cle, module in MODULES_CIBLES_PAR_GROUPE.items():
        if mot_cle.lower() in groupe.lower():
            return module
    slug = _slug(groupe)
    if slug:
        return f"{MODULE_CIBLE_PAR_DEFAUT}.{slug}"
    return MODULE_CIBLE_PAR_DEFAUT


def construire_plan() -> list[list[dict[str, str]]]:
    """Construit le plan prêt à afficher, tranche par tranche."""
    catalogue = obtenir_catalogue()
    plan: list[list[dict[str, str]]] = []
    for tranche in construire_tranches():
        details = []
        for feature_id in tranche:
            info = catalogue.get(feature_id, {})
            groupe = info.get("groupe", "")
            details.append(
                {
                    "identifiant": feature_id,
                    "nom": info.get("nom", ""),
                    "groupe": groupe,
                    "module_cible": module_cible(groupe),
                }
            )
        plan.append(details)
    return plan


def afficher_plan() -> None:
    """Affiche le plan d'intégration sur la sortie standard."""
    plan = construire_plan()
    total = sum(len(tranche) for tranche in plan)
    print(
        "Plan d'intégration : "
        f"{total} fonctionnalité(s) sans implémentation dédiée."
    )
    print(f"Nombre de tranches : {len(plan)} (maximum {TAILLE_TRANCHE} par tranche).")
    for numero, tranche in enumerate(plan, start=1):
        print()
        print(f"--- Tranche {numero} ({len(tranche)} fonctionnalité(s)) ---")
        for item in tranche:
            print(
                f"  {item['identifiant']:>3} | {item['groupe']} | "
                f"{item['nom']} -> {item['module_cible']}"
            )


def main() -> int:
    afficher_plan()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
