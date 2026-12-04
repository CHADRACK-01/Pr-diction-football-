from unittest.mock import Mock

from core.adaptateurs.api_football import AdaptateurApiFootball


def _response(status_code, payload=None):
    response = Mock()
    response.status_code = status_code
    response.json.return_value = payload or {"response": []}
    return response


def test_une_cle_refusee_retourne_un_echec_borne(monkeypatch):
    appels = []

    def get(*args, **kwargs):
        appels.append(kwargs["headers"]["x-rapidapi-key"])
        return _response(401)

    monkeypatch.setattr("core.adaptateurs.api_football.requests.get", get)
    resultat = AdaptateurApiFootball(["cle-1"])._get("fixtures")

    assert resultat.succes is False
    assert resultat.donnees is None
    assert "toutes les clés" in resultat.erreur
    assert appels == ["cle-1"]


def test_cles_refusees_puis_succes(monkeypatch):
    appels = []
    reponses = [_response(401), _response(403), _response(200, {"response": [{"id": 42}]})]

    def get(*args, **kwargs):
        appels.append(kwargs["headers"]["x-rapidapi-key"])
        return reponses.pop(0)

    monkeypatch.setattr("core.adaptateurs.api_football.requests.get", get)
    resultat = AdaptateurApiFootball(["cle-1", "cle-2", "cle-3"])._get("fixtures")

    assert resultat.succes is True
    assert resultat.donnees == [{"id": 42}]
    assert appels == ["cle-1", "cle-2", "cle-3"]


def test_epuisement_des_cles_retourne_un_echec_explicite(monkeypatch):
    appels = []

    def get(*args, **kwargs):
        appels.append(kwargs["headers"]["x-rapidapi-key"])
        return _response(403)

    monkeypatch.setattr("core.adaptateurs.api_football.requests.get", get)
    resultat = AdaptateurApiFootball(["cle-1", "cle-2"])._get("fixtures")

    assert resultat.succes is False
    assert resultat.donnees is None
    assert "toutes les clés" in resultat.erreur
    assert appels == ["cle-1", "cle-2"]
