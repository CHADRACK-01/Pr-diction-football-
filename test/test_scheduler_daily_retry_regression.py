"""Régressions des marqueurs quotidiens du scheduler de ``app.py``."""

import importlib
import sys
from datetime import datetime as _datetime

import pytest


@pytest.fixture
def app_module(monkeypatch):
    # L'import de l'application vérifie sa configuration et démarre le runtime.
    monkeypatch.setenv("TELEGRAM_TOKEN", "123456:test-token")
    monkeypatch.setenv("TURSO_URL", "libsql://test")
    monkeypatch.setenv("TURSO_TOKEN", "test-token")
    monkeypatch.setenv("ADMIN_ID", "1")
    monkeypatch.setenv("CANAL_ID", "-100123")
    monkeypatch.setenv("MODE_TEST", "true")
    import config
    monkeypatch.setattr(config, "TOKEN", "123456:test-token")
    monkeypatch.setattr(config, "MODE_TEST", True)
    monkeypatch.setattr(config, "verifier_configuration", lambda: None)
    import web.application
    monkeypatch.setattr(web.application.ApplicationRuntime, "start", lambda self: None)
    sys.modules.pop("app", None)
    module = importlib.import_module("app")
    yield module
    sys.modules.pop("app", None)


class _StopCycle(BaseException):
    pass


def _run_one_cycle(monkeypatch, app, *, cleanup_result, notification_result, instant=None):
    markers = {}
    calls = []
    instant = instant or _datetime(2025, 4, 7, 9, 0)  # Lundi, déclenche nettoyage et notifications à 09 h.

    class Clock:
        @classmethod
        def now(cls, tz=None):
            return instant

    monkeypatch.setattr(app, "datetime", Clock)
    monkeypatch.setattr(app, "_initialiser_bdd_si_necessaire", lambda: None)
    monkeypatch.setattr(app, "get_parametre", lambda cle, defaut=None: defaut)
    monkeypatch.setattr(app, "_get_derniere_execution", lambda cle: markers.get(cle))

    def mark(cle, date):
        calls.append(cle)
        markers[cle] = date

    monkeypatch.setattr(app, "_set_derniere_execution", mark)
    monkeypatch.setattr(app, "_nettoyer_vieilles_donnees", lambda: cleanup_result)
    monkeypatch.setattr(app, "_envoyer_notifications", lambda: notification_result)
    monkeypatch.setattr(app, "_envoyer_coupons_premium", lambda: None)
    monkeypatch.setattr(app, "verifier_buts_live", lambda bot: 0)
    monkeypatch.setattr(app.time, "sleep", lambda _: (_ for _ in ()).throw(_StopCycle()))
    monkeypatch.setattr(app, "log_info", lambda *a, **k: None)
    monkeypatch.setattr(app, "log_warning", lambda *a, **k: None)
    monkeypatch.setattr(app, "log_error", lambda *a, **k: None)
    monkeypatch.setattr(app, "_derniere_alerte_live", None)
    monkeypatch.setattr(app, "_derniere_verif_apis", "api-2025-04-07-08-0")
    monkeypatch.setattr(app, "_derniere_verif_quota", "quota-2025-04-07-08")
    monkeypatch.setattr(app, "_derniere_verif_pic", "pic-2025-04-07-08-0")
    with pytest.raises(_StopCycle):
        app._scheduler_notifications()
    return markers, calls


def test_nettoyage_en_echec_reste_retentable(app_module, monkeypatch):
    markers, calls = _run_one_cycle(
        monkeypatch, app_module,
        cleanup_result=app_module.RESULTAT_ECHEC,
        notification_result=app_module.RESULTAT_SUCCES,
    )
    assert "nettoyage_donnees" not in markers
    assert "notifs_jour" in markers


def test_notifications_en_echec_reste_retentable_sans_bloquer_nettoyage(app_module, monkeypatch):
    markers, _ = _run_one_cycle(
        monkeypatch, app_module,
        cleanup_result=app_module.RESULTAT_SUCCES,
        notification_result=app_module.RESULTAT_ECHEC,
    )
    assert markers["nettoyage_donnees"] == "2025-04-07"
    assert "notifs_jour" not in markers


def test_aucun_match_est_un_resultat_valide_persistable(app_module, monkeypatch):
    markers, _ = _run_one_cycle(
        monkeypatch, app_module,
        cleanup_result=app_module.RESULTAT_SUCCES,
        notification_result=app_module.RESULTAT_AUCUN_MATCH,
    )
    assert markers["notifs_jour"] == "2025-04-07"
    assert markers["nettoyage_donnees"] == "2025-04-07"


def test_notification_matinale_ne_part_pas_avant_09h_kinshasa(app_module, monkeypatch):
    markers, _ = _run_one_cycle(
        monkeypatch,
        app_module,
        cleanup_result=app_module.RESULTAT_SUCCES,
        notification_result=app_module.RESULTAT_SUCCES,
        instant=_datetime(2025, 4, 7, 8, 59),
    )

    assert "notifs_jour" not in markers


def test_notification_echouee_reste_eligible_apres_09h_kinshasa(app_module, monkeypatch):
    markers, _ = _run_one_cycle(
        monkeypatch, app_module,
        cleanup_result=app_module.RESULTAT_SUCCES,
        notification_result=app_module.RESULTAT_SUCCES,
        instant=_datetime(2025, 4, 7, 10, 0),
    )
    assert markers["notifs_jour"] == "2025-04-07"


def test_retry_notifications_ne_renvoie_pas_aux_destinataires_deja_servis(app_module, monkeypatch):
    import core.data.daily_matches as daily_matches

    app_module.MODE_TEST = False
    monkeypatch.setattr(app_module, "charger_modele_universel", lambda: True)
    monkeypatch.setattr(daily_matches, "get_matchs_du_jour", lambda: [
        {"home": "A", "away": "B", "dc_label": "1X", "dc_pct": 0.8},
    ])
    monkeypatch.setattr(app_module, "get_utilisateurs_notifies", lambda: [10, 20])
    monkeypatch.setattr(app_module.time, "sleep", lambda _delay: None)

    state = {}
    monkeypatch.setattr(app_module, "_get_derniere_execution", lambda key: state.get(key))

    def persist(key, value):
        state[key] = value
        return True

    monkeypatch.setattr(app_module, "_set_derniere_execution", persist)
    delivery_calls = []
    attempts = {20: 0}

    def send(user_id, _text, parse_mode="HTML"):
        delivery_calls.append(user_id)
        if user_id == 20:
            attempts[20] += 1
            return attempts[20] > 1
        return True

    monkeypatch.setattr(app_module, "_envoyer_message_securise", send)

    assert app_module._envoyer_notifications() == app_module.RESULTAT_ECHEC
    assert app_module._envoyer_notifications() == app_module.RESULTAT_SUCCES
    assert delivery_calls.count(10) == 1
    assert delivery_calls.count(20) == 2
