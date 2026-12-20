"""Tests du plan d'intégration du catalogue des fonctionnalités."""

import sys
from pathlib import Path

_RACINE = Path(__file__).resolve().parents[1]
for _chemin in (_RACINE, _RACINE / "src"):
    if str(_chemin) not in sys.path:
        sys.path.insert(0, str(_chemin))

from core import feature_registry
from core.catalog.catalogue_fonctionnalites import obtenir_catalogue
from scripts.plan_integration_catalogue import (
    TAILLE_TRANCHE,
    construire_tranches,
    lister_fonctionnalites_sans_implementation,
)


def test_lister_fonctionnalites_sans_implementation_est_trie_numeriquement():
    identifiants = lister_fonctionnalites_sans_implementation()
    assert identifiants
    assert identifiants == sorted(identifiants, key=int)


def test_fonctionnalites_sans_implementation_correspondent_aux_replis():
    attendues = set(lister_fonctionnalites_sans_implementation())
    assert attendues == set(feature_registry._IDS_REPLI)


def test_union_des_tranches_egale_les_fonctionnalites_sans_implementation():
    tranches = construire_tranches()
    union = {feature_id for tranche in tranches for feature_id in tranche}
    assert union == set(lister_fonctionnalites_sans_implementation())


def test_aucune_tranche_ne_depasse_la_taille_maximale():
    tranches = construire_tranches(taille=TAILLE_TRANCHE)
    assert tranches
    for tranche in tranches:
        assert 0 < len(tranche) <= TAILLE_TRANCHE


def test_chaque_identifiant_apparait_une_seule_fois():
    tranches = construire_tranches()
    identifiants = [feature_id for tranche in tranches for feature_id in tranche]
    assert len(identifiants) == len(set(identifiants))


def test_tranches_ordonnees_par_groupe_puis_par_identifiant():
    catalogue = obtenir_catalogue()
    tranches = construire_tranches(taille=10)
    ordonnes = [feature_id for tranche in tranches for feature_id in tranche]
    cles = [(catalogue[feature_id]["groupe"], int(feature_id)) for feature_id in ordonnes]
    assert cles == sorted(cles)


def test_implementation_dediee_pour_identifiants_deja_codes():
    statuts = feature_registry.obtenir_statut_global()
    for feature_id in ("2", "5", "41"):
        assert statuts[feature_id]["implementation_dediee"] is True
        assert statuts[feature_id]["implementation_callable"] is True


def test_implementation_dediee_pour_identifiant_de_repli():
    statuts = feature_registry.obtenir_statut_global()
    identifiant_repli = sorted(feature_registry._IDS_REPLI, key=int)[0]
    assert statuts[identifiant_repli]["implementation_dediee"] is False
    assert identifiant_repli in feature_registry._IDS_REPLI


def test_implementation_dediee_pour_identifiant_200():
    statuts = feature_registry.obtenir_statut_global()
    assert statuts["200"]["implementation_dediee"] is True
