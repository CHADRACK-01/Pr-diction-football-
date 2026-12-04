# tests/test_betting_paris_builder.py
"""Tests du constructeur de paris et coupons (fonctionnalités 43, 44, 45)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from core.betting.paris_builder import (
    assurance_combine,
    double_sur_du_jour,
    generer_combine_par_risque,
    generer_coupons_du_jour,
    get_tous_pronostics_disponibles,
    issue_et_probabilite,
)


PREDICTIONS = [
    {
        "home_team": "Equipe A",
        "away_team": "Equipe B",
        "competition": "Ligue 1",
        "p_h": 0.7,
        "p_d": 0.2,
        "p_a": 0.1,
        "favori": "home",
    },
    {
        "home_team": "Equipe C",
        "away_team": "Equipe D",
        "competition": "Ligue 1",
        "p_h": 0.6,
        "p_d": 0.25,
        "p_a": 0.15,
        "favori": "home",
    },
    {
        "home_team": "Equipe E",
        "away_team": "Equipe F",
        "competition": "Ligue 2",
        "p_h": 0.4,
        "p_d": 0.3,
        "p_a": 0.3,
        "favori": "home",
    },
]


@pytest.fixture(autouse=True)

def _aucune_cote_bookmaker(monkeypatch):
    """Par défaut aucun bookmaker : les tests n'ont pas d'accès réseau."""
    try:
        from core.betting import bookmakers
    except Exception:
        return
    monkeypatch.setattr(bookmakers, "get_cotes_match", lambda *args, **kwargs: [])


def test_generer_coupons_du_jour_vide():
    coupons = generer_coupons_du_jour([])
    assert isinstance(coupons, list)
    assert coupons == []


def test_generer_coupons_du_jour_selection():
    coupons = generer_coupons_du_jour(PREDICTIONS, nb_coupons=2)
    assert len(coupons) == 2
    assert coupons[0]["numero"] == 1
    assert "Equipe A" in coupons[0]["match"]
    assert coupons[0]["confiance"] == "modere"


def test_generer_coupons_du_jour_confiance_risque():
    preds_risque = [
        {
            "home_team": "X",
            "away_team": "Y",
            "competition": "L1",
            "p_h": 0.5,
            "p_d": 0.3,
            "p_a": 0.2,
            "favori": "home",
        }
    ]
    coupons = generer_coupons_du_jour(preds_risque)
    assert coupons[0]["confiance"] == "risque"


def test_double_sur_du_jour_insuffisant():
    assert double_sur_du_jour([PREDICTIONS[0]]) is None


def test_double_sur_du_jour_deux_selections():
    resultat = double_sur_du_jour(PREDICTIONS)
    assert resultat is not None
    assert len(resultat["selections"]) == 2
    assert "cote_estimee" in resultat
    assert "probabilite_combinee" in resultat


def test_generer_combine_par_risque_vide():
    assert generer_combine_par_risque([], cote_cible=2.0) is None


def test_generer_combine_par_risque_cible_invalide():
    assert generer_combine_par_risque(PREDICTIONS, cote_cible=1.0) is None


def test_generer_combine_par_risque_valide():
    resultat = generer_combine_par_risque(PREDICTIONS, cote_cible=1.5)
    assert resultat is not None
    assert "selections" in resultat
    assert "cote_totale" in resultat
    assert resultat["cote_cible"] == 1.5


def test_assurance_combine_vide():
    assert assurance_combine([], mise=100.0) is None


def test_assurance_combine_mise_invalide():
    assert assurance_combine([{"cote": 2.0}], mise=0.0) is None


def test_assurance_combine_resultat():
    selections = [{"cote": 2.0}, {"cote": 1.8}, {"cote": 2.2}]
    resultat = assurance_combine(selections, mise=100.0)
    assert resultat is not None
    assert resultat["mise"] == 100.0
    assert resultat["nb_selections"] == 3
    assert "gains_par_scenario" in resultat
    assert "0_sur_3" in resultat["gains_par_scenario"]
    assert "3_sur_3" in resultat["gains_par_scenario"]
    assert resultat["gains_par_scenario"]["0_sur_3"] == 0.0


def test_generer_coupons_du_jour_issue_away_sans_favori():
    pred = {
        "home_team": "Equipe G",
        "away_team": "Equipe H",
        "competition": "Ligue 2",
        "p_h": 0.2,
        "p_d": 0.3,
        "p_a": 0.5,
    }
    coupons = generer_coupons_du_jour([pred], nb_coupons=1)
    assert coupons[0]["choix"] == "away"
    assert coupons[0]["probabilite"] == 50.0


def test_double_sur_du_jour_issue_coherente_sans_favori():
    preds = [
        {"home_team": "A", "away_team": "B", "p_h": 0.2, "p_d": 0.3, "p_a": 0.5},
        {"home_team": "C", "away_team": "D", "p_h": 0.1, "p_d": 0.2, "p_a": 0.7},
    ]
    resultat = double_sur_du_jour(preds)
    assert resultat is not None
    assert [s["choix"] for s in resultat["selections"]] == ["away", "away"]


def test_generer_coupons_du_jour_contient_cote_totale_et_niveau():
    coupons = generer_coupons_du_jour(PREDICTIONS, nb_coupons=3)
    assert coupons
    for coupon in coupons:
        assert "cote_totale" in coupon
        assert "niveau" in coupon


def test_generer_coupons_du_jour_utilise_cote_reelle(monkeypatch):
    from core.betting import bookmakers

    monkeypatch.setattr(
        bookmakers,
        "get_cotes_match",
        lambda *args, **kwargs: [
            {"bookmaker": "BK", "cote_home": 1.5, "cote_draw": 4.0, "cote_away": 6.0}
        ],
    )
    coupons = generer_coupons_du_jour(PREDICTIONS, nb_coupons=1)
    assert coupons[0]["cote"] == 1.5
    assert "cote_estimee" not in coupons[0]
    assert coupons[0]["cote_totale"] == 1.5


def test_generer_coupons_du_jour_cote_estimee_si_absente():
    coupons = generer_coupons_du_jour(PREDICTIONS, nb_coupons=1)
    assert "cote" not in coupons[0]
    assert coupons[0]["cote_estimee"] == round(1.0 / 0.7, 2)
    assert coupons[0]["cote_totale"] == coupons[0]["cote_estimee"]


def test_assurance_combine_moyenne_toutes_les_combinaisons_gagnantes():
    selections = [{"cote": 2.0}, {"cote": 1.8}, {"cote": 2.2}]
    resultat = assurance_combine(selections, mise=100.0)
    gains = resultat["gains_par_scenario"]
    assert gains["1_sur_3"] == round(100.0 * (2.0 + 1.8 + 2.2) / 3, 2)
    assert gains["2_sur_3"] == round(100.0 * (2.0 * 1.8 + 2.0 * 2.2 + 1.8 * 2.2) / 3, 2)
    assert gains["3_sur_3"] == round(100.0 * 2.0 * 1.8 * 2.2, 2)


def test_generer_coupons_du_jour_probabilite_coherente_avec_le_favori():
    """La probabilité annoncée est celle de l'issue conseillée (clé ``favori``)."""
    cles = {"home": "p_h", "draw": "p_d", "away": "p_a"}
    predictions = [
        {
            "home_team": "Equipe I",
            "away_team": "Equipe J",
            "p_h": 0.2,
            "p_d": 0.3,
            "p_a": 0.5,
            "favori": "away",
        },
        {
            "home_team": "Equipe K",
            "away_team": "Equipe L",
            "p_h": 0.55,
            "p_d": 0.25,
            "p_a": 0.2,
            "favori": "home",
        },
    ]
    coupons = generer_coupons_du_jour(predictions, nb_coupons=2)
    par_match = {coupon["match"]: coupon for coupon in coupons}
    for pred in predictions:
        coupon = par_match[f"{pred['home_team']} vs {pred['away_team']}"]
        favori = pred["favori"]
        assert "cote_totale" in coupon
        assert "niveau" in coupon
        assert coupon["choix"] == favori
        assert coupon["probabilite"] == round(pred[cles[favori]] * 100, 1)


def test_get_tous_pronostics_disponibles_expose_le_favori(monkeypatch):
    """``get_tous_pronostics_disponibles`` produit la clé favori attendue par le builder."""
    daily_matches = pytest.importorskip("core.data.daily_matches")
    monkeypatch.setattr(
        daily_matches,
        "get_matchs_du_jour",
        lambda: [
            {
                "home_team": "Equipe A",
                "away_team": "Equipe B",
                "p_h": 0.2,
                "p_d": 0.3,
                "p_a": 0.5,
                "dc_label": "12",
                "dc_pct": 0.7,
            }
        ],
    )

    pronostics = get_tous_pronostics_disponibles()
    assert pronostics
    assert pronostics[0]["favori"] == "away"
    assert pronostics[0]["reco_probabilite"] == 0.5
    assert issue_et_probabilite(pronostics[0]) == ("away", 0.5)


def test_cote_affiche_sans_reco_pct_ne_divise_pas_par_zero():
    """Un retour sans dc_pct (reco_pct nul) ne divise pas par zéro côté handler."""
    premium_handlers = pytest.importorskip("telegram_bot.premium_handlers")
    assert premium_handlers._cote_implicite_affiche({"reco_pct": 0.0}) is None
    assert premium_handlers._cote_implicite_affiche({}) is None
    assert premium_handlers._cote_implicite_affiche({"reco_pct": None}) is None
    assert premium_handlers._cote_implicite_affiche({"reco_pct": "0"}) is None
    assert premium_handlers._cote_implicite_affiche({"reco_pct": 0.8}) == 1.25
