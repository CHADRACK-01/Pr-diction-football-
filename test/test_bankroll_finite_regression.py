import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.betting.bankroll import calculer_mise_kelly, plan_mise_fixe, plan_mise_progresif
from core.domaine import Bankroll


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_kelly_rejette_cote_non_finie(bad):
    with pytest.raises(ValueError):
        calculer_mise_kelly(Bankroll(1, 1000), proba=0.7, cote=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_kelly_rejette_bankroll_non_finie(bad):
    with pytest.raises(ValueError):
        calculer_mise_kelly(Bankroll(1, bad), proba=0.7, cote=2.0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_kelly_rejette_probabilite_non_finie(bad):
    with pytest.raises(ValueError):
        calculer_mise_kelly(Bankroll(1, 1000), proba=bad, cote=2.0)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_kelly_rejette_fraction_non_finie(bad):
    with pytest.raises(ValueError):
        calculer_mise_kelly(Bankroll(1, 1000), proba=0.7, cote=2.0, fraction_kelly=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_plan_fixe_rejette_pourcentage_non_fini(bad):
    with pytest.raises(ValueError):
        plan_mise_fixe(Bankroll(1, 1000), pourcentage=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_plan_fixe_rejette_bankroll_non_finie(bad):
    with pytest.raises(ValueError):
        plan_mise_fixe(Bankroll(1, bad))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_plan_progressif_rejette_pertes_non_finies(bad):
    with pytest.raises(ValueError):
        plan_mise_progresif(Bankroll(1, 1000), pertes_consecutives=bad)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_plan_progressif_rejette_bankroll_non_finie(bad):
    with pytest.raises(ValueError):
        plan_mise_progresif(Bankroll(1, bad), pertes_consecutives=1)


def assert_numeric_outputs_finite(result):
    for value in result.values():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            assert math.isfinite(value)


def test_plans_normaux_preservent_resultats_conventionnels():
    bankroll = Bankroll(user_id=1, montant_total=10000.0, pourcentage_mise=2.0)
    kelly = calculer_mise_kelly(bankroll, proba=0.6, cote=2.5)
    fixe = plan_mise_fixe(bankroll, pourcentage=1.0)
    progressif = plan_mise_progresif(bankroll, pertes_consecutives=2)

    assert kelly["kelly_fraction"] == 0.3333
    assert kelly["mise_kelly"] == 833.33
    assert kelly["mise_recommandee"] == 200.0
    assert fixe["mise"] == 100.0
    assert fixe["pourcentage_applique"] == 1.0
    assert progressif["multiplicateur"] == 2.25
    assert progressif["mise"] == 200.0
    all_numeric = all(
        math.isfinite(v)
        for result in (kelly, fixe, progressif)
        for v in result.values()
        if isinstance(v, (int, float)) and not isinstance(v, bool)
    )
    assert all_numeric


@pytest.mark.parametrize("fn", [
    lambda b: calculer_mise_kelly(b, proba=1.0, cote=2.0, fraction_kelly=1.0),
    lambda b: plan_mise_fixe(b),
    lambda b: plan_mise_progresif(b, pertes_consecutives=0),
])
def test_plafond_non_fini_refuse_sans_recommandation(fn):
    # Le domaine accepte les grands nombres finis, mais un calcul qui produirait
    # des sorties non finies échoue au lieu de proposer une mise incohérente.
    bankroll = Bankroll(user_id=1, montant_total=1e308, pourcentage_mise=10.0)
    with pytest.raises(ValueError):
        fn(bankroll)
