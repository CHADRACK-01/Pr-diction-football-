"""Régressions du client quota API-Football face aux variantes de /status."""

from unittest.mock import Mock

from core.api import api_football


def _response(payload):
    response = Mock()
    response.status_code = 200
    response.json.return_value = payload
    return response


def test_tester_api_ne_plante_pas_si_response_status_est_une_liste(monkeypatch):
    monkeypatch.setattr(api_football, "API_FOOTBALL_KEYS", ["test-key"])
    monkeypatch.setattr(
        api_football.requests,
        "get",
        lambda *_args, **_kwargs: _response({"response": []}),
    )

    assert api_football.tester_api() is True


def test_lire_consommation_ignore_un_schema_status_inattendu(monkeypatch):
    monkeypatch.setattr(api_football, "API_FOOTBALL_KEYS", ["test-key"])
    monkeypatch.setattr(
        api_football.requests,
        "get",
        lambda *_args, **_kwargs: _response({"response": []}),
    )

    assert api_football.lire_consommation() == []


def test_lire_consommation_extrait_le_schema_status_attendu(monkeypatch):
    monkeypatch.setattr(api_football, "API_FOOTBALL_KEYS", ["test-key"])
    monkeypatch.setattr(
        api_football.requests,
        "get",
        lambda *_args, **_kwargs: _response(
            {"response": {"requests": {"current": "7", "limit_day": "100"}}}
        ),
    )

    assert api_football.lire_consommation() == [
        {"cle": 1, "used": 7, "limit": 100}
    ]


def test_entier_quota_refuse_les_booleens_et_valeurs_invalides():
    assert api_football._entier_quota(True, -1) == -1
    assert api_football._entier_quota("inconnu", -1) == -1
    assert api_football._entier_quota("12", -1) == 12
