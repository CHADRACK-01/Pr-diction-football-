"""Tests du catalogue central complet des fonctionnalités 1 à 700."""

from core.catalogue_fonctionnalites import (
    obtenir_catalogue,
    lister_par_statut,
)


def test_catalogue_contient_les_700_fonctionnalites():
    catalogue = obtenir_catalogue()
    assert len(catalogue) == 700
    assert set(catalogue) == {str(numero) for numero in range(1, 701)}


def test_fonctionnalites_requises_sont_documentees():
    catalogue = obtenir_catalogue()
    for item in catalogue.values():
        assert item["nom"]
        assert item["groupe"]
        assert item["statut"] in {"complete", "partielle", "a_implanter"}


def test_filtrage_du_catalogue_par_statut():
    catalogue = lister_par_statut("complete")
    assert catalogue
    assert all(item["statut"] == "complete" for item in catalogue)
