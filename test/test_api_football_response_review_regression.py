from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from core.adaptateurs.api_football import AdaptateurApiFootball


def _response(status_code, payload=None, json_error=None):
    response = Mock()
    response.status_code = status_code
    if json_error:
        response.json.side_effect = json_error
    else:
        response.json.return_value = payload
    return response


def test_quota_429_bascule_sur_la_cle_suivante(monkeypatch):
    cles_vues = []
    reponses = [_response(429), _response(200, {"response": [{"id": 17}]})]

    def get(*args, **kwargs):
        cles_vues.append(kwargs["headers"]["x-rapidapi-key"])
        return reponses.pop(0)

    monkeypatch.setattr("core.adaptateurs.api_football.requests.get", get)
    resultat = AdaptateurApiFootball(["cle-1", "cle-2", "cle-3"])._get("fixtures")

    assert resultat.succes is True
    assert resultat.donnees == [{"id": 17}]
    assert cles_vues == ["cle-1", "cle-2"]


def test_retries_429_sont_bornes_au_nombre_de_cles(monkeypatch):
    cles_vues = []

    def get(*args, **kwargs):
        cles_vues.append(kwargs["headers"]["x-rapidapi-key"])
        return _response(429)

    monkeypatch.setattr("core.adaptateurs.api_football.requests.get", get)
    resultat = AdaptateurApiFootball(["cle-1", "cle-2"])._get("fixtures")

    assert resultat.succes is False
    assert resultat.donnees is None
    assert cles_vues == ["cle-1", "cle-2"]


@pytest.mark.parametrize(
    ("response", "json_error"),
    [
        (None, ValueError("JSON invalide")),
        ([{"response": []}], None),
        ({"response": {"id": 1}}, None),
        ({"response": None}, None),
        ({"autre": []}, None),
    ],
)
def test_json_malforme_ou_schema_incorrect_retourne_une_erreur(response, json_error, monkeypatch):
    monkeypatch.setattr(
        "core.adaptateurs.api_football.requests.get",
        lambda *args, **kwargs: _response(200, response, json_error),
    )

    resultat = AdaptateurApiFootball(["cle-1"])._get("fixtures")

    assert resultat.succes is False
    assert resultat.donnees is None
    assert resultat.erreur


def test_selection_et_rotation_index_sont_sures_en_concurrence():
    adaptateur = AdaptateurApiFootball(["cle-1", "cle-2", "cle-3"])

    def rotation_et_selection(_):
        adaptateur._rotater_cle()
        cle = adaptateur._selectionner_cle()
        headers = adaptateur._headers()
        return cle, headers["x-rapidapi-key"]

    with ThreadPoolExecutor(max_workers=12) as pool:
        selections = list(pool.map(rotation_et_selection, range(600)))

    assert all(cle in adaptateur._cles for paire in selections for cle in paire)
    with adaptateur._verrou_cles:
        assert 0 <= adaptateur._index_cle < len(adaptateur._cles)


def test_get_selectionne_une_cle_configuree(monkeypatch):
    cles_vues = []
    monkeypatch.setattr(
        "core.adaptateurs.api_football.requests.get",
        lambda *args, **kwargs: (cles_vues.append(kwargs["headers"]["x-rapidapi-key"]) or _response(200, {"response": []})),
    )

    resultat = AdaptateurApiFootball(["cle-1", "cle-2"])._get("fixtures")

    assert resultat.succes is True
    assert cles_vues == ["cle-1"]
