"""Régressions de validation numérique centralisée de la configuration."""
import importlib

import pytest


NUMERIQUES = {
    "TAUX_CDF_PAR_STAR": ("40", 1, 1_000_000),
    "LOG_DEDUP_WINDOW_SEC": ("60", 1, 86_400),
    "LOG_RECAP_INTERVAL_SEC": ("3600", 1, 2_592_000),
}


def _charger_config(monkeypatch, **overrides):
    for nom in NUMERIQUES:
        monkeypatch.delenv(nom, raising=False)
    for nom, valeur in overrides.items():
        monkeypatch.setenv(nom, valeur)
    import config
    return importlib.reload(config)


@pytest.mark.parametrize("nom", NUMERIQUES)
def test_valeur_non_numerique_signalee_sans_crash_import(monkeypatch, nom):
    config = _charger_config(monkeypatch, **{nom: "pas-un-nombre"})
    assert getattr(config, nom) is None
    with pytest.raises(RuntimeError, match=nom):
        config.verifier_configuration()


@pytest.mark.parametrize("nom", NUMERIQUES)
@pytest.mark.parametrize("valeur", ["-1", "999999999999999999999999"])
def test_valeur_negative_ou_extreme_refusee(monkeypatch, nom, valeur):
    config = _charger_config(monkeypatch, **{nom: valeur})
    with pytest.raises(RuntimeError, match=nom):
        config.verifier_configuration()


@pytest.mark.parametrize("nom", NUMERIQUES)
def test_defaut_valide_si_absent(monkeypatch, nom):
    config = _charger_config(monkeypatch)
    defaut = int(NUMERIQUES[nom][0])
    assert getattr(config, nom) == defaut


@pytest.mark.parametrize("nom", NUMERIQUES)
def test_limites_inclusives_acceptees(monkeypatch, nom):
    _, minimum, maximum = NUMERIQUES[nom]
    for valeur in (minimum, maximum):
        config = _charger_config(monkeypatch, **{nom: str(valeur)})
        assert getattr(config, nom) == valeur
        assert not any(nom in erreur for erreur in config._ERREURS_ENV)
