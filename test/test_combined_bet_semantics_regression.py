import math

from core.betting.paris_builder import (
    double_sur_du_jour,
    generer_combine_par_risque,
)


def _pred(home, probs):
    return {
        "home_team": home,
        "away_team": f"{home} away",
        "p_h": probs[0],
        "p_d": probs[1],
        "p_a": probs[2],
    }


def test_double_exposes_only_theoretical_fair_odds_and_independence_assumption():
    result = double_sur_du_jour([
        _pred("A", (0.6, 0.25, 0.15)),
        _pred("B", (0.5, 0.3, 0.2)),
    ])
    assert result is not None
    assert result["cote_equitable_theorique"] == round(1 / (0.6 * 0.5), 2)
    assert result["type_cote"] == "equitable_theorique_sous_independance"
    assert result["cote_marche"] is None
    assert result["dependance_estimee"] is False
    assert "indépendance" in result["hypothese"].lower()


def test_risk_builder_labels_selection_and_combined_theoretical_odds():
    result = generer_combine_par_risque([
        _pred("A", (0.5, 0.3, 0.2)),
        _pred("B", (0.5, 0.3, 0.2)),
    ], cote_cible=4.0)
    assert result is not None
    assert result["cote_equitable_theorique"] == 4.0
    assert result["type_cote"] == "equitable_theorique_sous_independance"
    assert result["cote_marche"] is None
    assert all("cote_equitable_theorique" in selection for selection in result["selections"])


def test_zero_probability_cannot_create_infinite_or_zero_odds():
    zero = _pred("zero", (0.0, 0.0, 0.0))
    valid = _pred("valid", (0.6, 0.25, 0.15))
    assert double_sur_du_jour([zero, valid]) is None
    assert generer_combine_par_risque([zero, valid], cote_cible=2.0) is None


def test_nonfinite_and_out_of_range_probabilities_are_rejected():
    for bad in (math.nan, math.inf, -math.inf, -0.1, 1.1):
        invalid = _pred("bad", (bad, 0.0, 0.0))
        valid = _pred("valid", (0.6, 0.25, 0.15))
        assert double_sur_du_jour([invalid, valid]) is None
        assert generer_combine_par_risque([invalid, valid], cote_cible=2.0) is None


def test_nonfinite_target_and_selection_limit_are_rejected():
    valid = [_pred("A", (0.5, 0.3, 0.2)), _pred("B", (0.5, 0.3, 0.2))]
    for target in (math.nan, math.inf, -math.inf):
        assert generer_combine_par_risque(valid, cote_cible=target) is None
    assert generer_combine_par_risque(valid, cote_cible=4.0, max_selections=0) is None
