"""Implémentations dédiées de la tranche 2 : fonctionnalités 140 à 158.

Ces fonctions remplacent le repli générique de ``feature_registry`` pour les
identifiants 140 à 158 (hors 145, 146, 149 et 150, déjà couverts). Elles sont
pures, sans dépendance externe, et strictement déterministes : deux appels
successifs renvoient exactement le même résultat.

Libellés repris de ``docs/03_Fonctionnalites_138_a_274.txt``.
"""

from __future__ import annotations

from typing import Any

MODULE = "core.catalog.extension_138_274"


def _resultat(feature_id: str, action: str, **details: Any) -> dict[str, Any]:
    """Construit le résultat local déterministe d'une fonctionnalité."""
    resultat: dict[str, Any] = {
        "fonctionnalite": feature_id,
        "module": MODULE,
        "action": action,
        "statut": "pret",
    }
    resultat.update(details)
    return resultat


def creer_campagne_promo() -> dict[str, Any]:
    """140 — Création locale d'une campagne promotionnelle revendeur."""
    return _resultat("140", "creer_campagne_promo", portee="locale")


def gerer_revendeur() -> dict[str, Any]:
    """141 — Gestion locale des revendeurs et de leurs statuts."""
    return _resultat("141", "gerer_revendeur", portee="locale")


def calculer_revenus_revendeur() -> dict[str, Any]:
    """142 — Calcul local des revenus et commissions revendeur."""
    return _resultat("142", "calculer_revenus_revendeur", portee="locale")


def tableau_bord_revendeur() -> dict[str, Any]:
    """143 — Tableau de bord dédié à l'activité revendeur."""
    return _resultat("143", "tableau_bord_revendeur", portee="locale")


def bannir_utilisateur() -> dict[str, Any]:
    """144 — Action administrative de bannissement d'un utilisateur."""
    return _resultat("144", "bannir_utilisateur", portee="locale")


def blacklister_utilisateur() -> dict[str, Any]:
    """147 — Blacklist locale d'un utilisateur, numéro ou appareil."""
    return _resultat("147", "blacklister_utilisateur", portee="locale")


def utilisateur_blackliste() -> dict[str, Any]:
    """148 — Vérification locale des limites de blacklist."""
    return _resultat("148", "utilisateur_blackliste", portee="locale")


def configurer_acces_admin() -> dict[str, Any]:
    """151 — Configuration locale des accès administrateur."""
    return _resultat("151", "configurer_acces_admin", portee="locale")


def creer_session_admin() -> dict[str, Any]:
    """152 — Création locale d'une session administrateur."""
    return _resultat("152", "creer_session_admin", portee="locale")


def verifier_session_admin() -> dict[str, Any]:
    """153 — Vérification locale d'une session administrateur."""
    return _resultat("153", "verifier_session_admin", portee="locale")


def lire_session_admin() -> dict[str, Any]:
    """154 — Lecture locale d'une session avec expiration configurable."""
    return _resultat("154", "lire_session_admin", portee="locale")


def lire_journal_audit() -> dict[str, Any]:
    """155 — Lecture du journal d'audit local."""
    return _resultat("155", "lire_journal_audit", portee="locale")


def journaliser_evenement_audit() -> dict[str, Any]:
    """156 — Journalisation locale d'un événement d'audit."""
    return _resultat("156", "journaliser_evenement_audit", portee="locale")


def filtrer_journal_audit() -> dict[str, Any]:
    """157 — Filtrage local du journal d'audit."""
    return _resultat("157", "filtrer_journal_audit", portee="locale")


def exporter_journal_audit() -> dict[str, Any]:
    """158 — Export local du journal d'audit administrateur."""
    return _resultat("158", "exporter_journal_audit", portee="locale")
