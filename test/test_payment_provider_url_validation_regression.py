from unittest.mock import patch

import pytest

from core.adaptateurs.paiements import (
    AdaptateurPaiementMobileMoney,
    ConfigurationPaiementInvalide,
    _url_fournisseur_securisee,
)


def test_http_rejete():
    with pytest.raises(ConfigurationPaiementInvalide):
        _url_fournisseur_securisee("http://payments.example", "payments.example")


def test_hote_arbitraire_rejete():
    with pytest.raises(ConfigurationPaiementInvalide):
        _url_fournisseur_securisee("https://attacker.example", "payments.example")


def test_hote_autorise_accepte():
    assert _url_fournisseur_securisee("https://payments.example/api/", "payments.example") == "https://payments.example/api"


def test_aucun_token_transmis_si_url_rejetee():
    adapter = AdaptateurPaiementMobileMoney()
    adapter._config["airtel"] = {
        "cle": "secret-token", "url": "https://attacker.example", "hotes_autorises": "payments.example"
    }
    with patch("core.adaptateurs.paiements.requests.post") as post:
        result = adapter.generer_code_paiement("airtel", 100, "+243000000000")
    post.assert_not_called()
    assert not result.succes
    assert "Configuration URL invalide" in (result.erreur or "")
