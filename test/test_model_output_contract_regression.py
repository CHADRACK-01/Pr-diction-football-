import numpy as np
import pytest

from core.predictions.contrat_modele import ContratInvalide, _verifier
from core.predictions.nouveau_prediction import _probas_1n2, predire_match_v2


class FakeModel:
    def __init__(self, classes, probabilities):
        self.classes_ = classes
        self.probabilities = probabilities

    def predict_proba(self, _features):
        return np.asarray([self.probabilities])


def test_probabilities_are_mapped_by_class_order():
    model = FakeModel(["A", "H", "D"], [0.2, 0.5, 0.3])
    assert _probas_1n2(model, np.zeros((1, 1))) == (0.5, 0.3, 0.2)


@pytest.mark.parametrize(
    "classes",
    [
        [0, 1],
        [0, 1, 2, 3],
        [0, 0, 2],
        [0, 1, "unexpected"],
        ["H", "D", "H"],
    ],
)
def test_invalid_classes_rejected(classes):
    with pytest.raises(ContratInvalide):
        _probas_1n2(FakeModel(classes, [0.3] * len(classes)), np.zeros((1, 1)))


@pytest.mark.parametrize(
    "probabilities",
    [
        [0.5, 0.5],
        [0.2, 0.3, 0.4, 0.1],
        [float("nan"), 0.3, 0.7],
        [float("inf"), 0.0, 0.0],
        [-0.01, 0.5, 0.51],
        [1.01, 0.0, -0.01],
        [0.2, 0.3, 0.6],
    ],
)
def test_invalid_probability_vectors_rejected(probabilities):
    with pytest.raises(ContratInvalide):
        _probas_1n2(FakeModel([0, 1, 2], probabilities), np.zeros((1, 1)))


def test_unknown_class_order_never_falls_back_to_column_indexes():
    with pytest.raises(ContratInvalide):
        _probas_1n2(FakeModel(["home", "draw", "away"], [0.5, 0.3, 0.2]), np.zeros((1, 1)))


def test_bundle_contract_rejects_wrong_1n2_classes():
    class Model:
        classes_ = [0, 1]

        def predict_proba(self, _features):
            return [[0.5, 0.5]]

    bundle = {
        "schema_version": 2,
        "feature_names": __import__("core.predictions.contrat_modele", fromlist=["FEATURE_NAMES"]).FEATURE_NAMES,
        "models": {"1N2": Model()},
        "metrics": {},
        "etat": {},
        "date_max_donnees": "2025-01-01",
        "date_entrainement": "2025-01-02",
    }
    with pytest.raises(ContratInvalide):
        _verifier(bundle)


def test_public_prediction_returns_controlled_error_on_contract_failure(monkeypatch):
    model = FakeModel(["H", "D", "A"], [0.5, 0.3, 0.3])
    features = {"h": 1.0}
    monkeypatch.setattr(
        "core.predictions.nouveau_prediction.global_model_data",
        {"models": {"1N2": model}, "features": ["h"]},
    )
    monkeypatch.setattr("core.predictions.nouveau_prediction._get_team_features", lambda *_: features)

    result = predire_match_v2("Home", "Away")
    assert result == {"erreur": "Erreur de calcul. L'admin a été prévenu."}
