# tests/test_prediction_handlers.py
"""Tests de non-régression de l'affichage des bulletins de prédiction."""

from __future__ import annotations

import pytest


def _resultat(**overrides):
    """Résultat de prédiction minimal pour le bulletin premium."""
    resultat = {
        "home_team": "Equipe A",
        "away_team": "Equipe B",
        "p_h": 0.5,
        "p_d": 0.3,
        "p_a": 0.2,
        "dc_1x": 0.8,
        "dc_x2": 0.5,
        "dc_12": 0.7,
        "top_scores": [],
        "h2h": None,
        "analyse_pari": None,
        "btts_yes": 0.4,
        "over_25": 0.6,
    }
    resultat.update(overrides)
    return resultat


@pytest.fixture(autouse=True)
def _sans_matrice_poisson(monkeypatch):
    """Ne pas dépendre de la fonctionnalité 414 (matrice de Poisson)."""
    from telegram_bot import prediction_handlers

    monkeypatch.setattr(
        prediction_handlers, "est_active", lambda code: False, raising=False
    )


def _bulletin(resultat):
    from telegram_bot import prediction_handlers

    return prediction_handlers._formater_bulletin_premium(resultat)


def test_btts_et_over_absents_affichent_non_disponible():
    txt = _bulletin(_resultat(btts_yes=None, over_25=None))
    assert "Les deux marquent : non disponible" in txt
    assert "Plus de 2.5 buts : non disponible" in txt


def test_modele_btts_absent_ne_montre_pas_50_pourcent():
    txt = _bulletin(_resultat(btts_yes=None, over_25=None))
    assert "Les deux marquent : Non (50.0%)" not in txt
    assert "Les deux marquent : Oui (50.0%)" not in txt


def test_conseil_non_affiche_la_probabilite_complementaire():
    txt = _bulletin(_resultat(btts_yes=0.2, over_25=0.3))
    assert "Les deux marquent : Non (80.0%)" in txt
    assert "Plus de 2.5 buts : Non (70.0%)" in txt


def test_conseil_oui_affiche_la_probabilite():
    txt = _bulletin(_resultat(btts_yes=0.65, over_25=0.55))
    assert "Les deux marquent : Oui (65.0%)" in txt
    assert "Plus de 2.5 buts : Oui (55.0%)" in txt
