"""Tests « oracle » : chaque résultat est comparé à la valeur juste calculée
indépendamment (formules de Poisson, logique de règlement des paris)."""
import math

import pytest
from scipy.stats import poisson, skellam

from core.predictions import poisson as P
from core.predictions.analyses_avancees import detecter_derby
from core.predictions.outils_prediction import generer_debrief_apres_match, stats_ia_temps_reel
from core.betting.cashout import calculer_cashout, calculer_cashout_partiel, est_interessant_cashout
from core.betting.outils_paris import generer_ticket_semaine_pdf
from core.betting.paris_builder import generer_combine_par_risque
from core.services.paris import ServiceParis


@pytest.mark.parametrize("lh,la", [(3, 1), (1.4, 1.1), (2.2, 1.0)])
def test_1n2_loi_complete(lh, la):
    r = P.proba_1n2(lh, la)
    assert r["p_h"] == pytest.approx(skellam.sf(0, lh, la), abs=1e-6)
    assert r["p_d"] == pytest.approx(skellam.pmf(0, lh, la), abs=1e-6)
    assert r["p_a"] == pytest.approx(skellam.cdf(-1, lh, la), abs=1e-6)


def test_over_25_est_au_moins_3_buts():
    assert P.proba_over_under(3, 1, 2.5)["over"] == pytest.approx(poisson.sf(2, 4), abs=1e-6)
    assert P.proba_over(3, 1, 2.5) == pytest.approx(0.761897, abs=1e-5)


def test_btts_formule():
    assert P.proba_btts(3, 1)["btts_oui"] == pytest.approx((1 - math.exp(-3)) * (1 - math.exp(-1)))


def test_score_exact_non_gonfle():
    top = P.top_scores(3, 1, top=10)
    deux_zero = next(p for i, j, p in top if (i, j) == (2, 0))
    assert deux_zero == pytest.approx(poisson.pmf(2, 3) * poisson.pmf(0, 1))


@pytest.mark.parametrize("score,prono,gagne", [
    ("0-2", "1", False), ("2-0", "1", True), ("1-1", "X", True), ("1-1", "1X", True), ("0-1", "X2", True),
])
def test_debrief_regle_sur_le_score(score, prono, gagne):
    r = generer_debrief_apres_match(1, score, prono, "1" if prono != "1" else "2")
    assert ("Gagnant" in r["debrief"]) is gagne


def test_pas_de_stats_inventees():
    assert stats_ia_temps_reel()["precision"] is None


def test_derby_meme_equipe():
    assert detecter_derby("Arsenal", "Arsenal") is False
    assert detecter_derby("Arsenal", "Tottenham") is True


def test_cashout_cote_qui_baisse_augmente_le_ticket():
    assert calculer_cashout(100, 4, 2)["montant_cashout"] == pytest.approx(200)
    assert ServiceParis().calculer_cashout(100, 4, 2)["montant_cashout"] == pytest.approx(200)
    assert calculer_cashout_partiel(100, 4, 2, 0.5)["montant_encaisse"] == pytest.approx(100)
    assert est_interessant_cashout(4, 2) is True
    assert est_interessant_cashout(2, 4) is False


def test_mise_negative_refusee():
    assert generer_ticket_semaine_pdf([{"cote": 2}], -10)["succes"] is False
    assert ServiceParis().calculer_cashout_partiel(-10, 4, 2, 0.5)["mise_restante"] == 0.0


def test_combine_cible_impossible():
    preds = [{"home_team": "A", "away_team": "B", "p_h": .8, "p_d": .1, "p_a": .1},
             {"home_team": "C", "away_team": "D", "p_h": .75, "p_d": .15, "p_a": .1}]
    assert generer_combine_par_risque(preds, 10) is None
