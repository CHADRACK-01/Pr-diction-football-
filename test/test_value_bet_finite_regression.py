import math

import pytest

from core.betting.value_bet import (
    analyser_value_bet,
    calculer_ev,
    est_value_bet,
)


@pytest.mark.parametrize("invalid", [math.nan, math.inf])
def test_non_finite_odds_rejected_before_ev(invalid):
    assert est_value_bet(0.5, invalid) is False
    assert analyser_value_bet(0.5, invalid) is None
    with pytest.raises(ValueError):
        calculer_ev(0.5, invalid)


@pytest.mark.parametrize("invalid", [math.nan, math.inf])
def test_non_finite_probability_rejected_before_ev(invalid):
    assert est_value_bet(invalid, 3.0) is False
    assert analyser_value_bet(invalid, 3.0) is None
    with pytest.raises(ValueError):
        calculer_ev(invalid, 3.0)


@pytest.mark.parametrize("invalid", [math.nan, math.inf])
def test_non_finite_threshold_rejected(invalid):
    assert est_value_bet(0.5, 3.0, seuil=invalid) is False


def test_normal_value_bet_is_unchanged():
    assert calculer_ev(0.5, 3.0) == pytest.approx(0.5)
    assert est_value_bet(0.5, 3.0, seuil=0.1) is True
    resultat = analyser_value_bet(0.5, 3.0, label="1")
    assert resultat == {
        "label": "1",
        "proba": 0.5,
        "cote_book": 3.0,
        "is_value": True,
        "ev": pytest.approx(0.5),
    }
