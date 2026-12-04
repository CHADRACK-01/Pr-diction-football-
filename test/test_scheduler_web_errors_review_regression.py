"""Régressions ciblées du scheduler, des alertes live et des erreurs HTTP."""

import importlib
import sqlite3
import sys
import types
from datetime import datetime as _datetime

import pytest


@pytest.fixture
def app_module(monkeypatch):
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


def test_controles_scheduler_echoues_retryent_le_meme_creneau(app_module, monkeypatch):
    app = app_module
    now = _datetime(2025, 4, 7, 4, 20)

    class Clock:
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(app, "datetime", Clock)
    monkeypatch.setattr(app, "_initialiser_bdd_si_necessaire", lambda: None)
    monkeypatch.setattr(app, "get_parametre", lambda key, default=None: "23")
    monkeypatch.setattr(app, "_get_derniere_execution", lambda key: "2025-04-07")
    monkeypatch.setattr(app, "verifier_buts_live", lambda bot: 0)
    for key, value in (("_derniere_alerte_live", "2025-04-07-04-4"),
                       ("_derniere_verif_apis", None),
                       ("_derniere_verif_quota", None),
                       ("_derniere_verif_pic", None)):
        monkeypatch.setattr(app, key, value)
    calls = {"api": 0, "quota": 0, "pic": 0}

    def fail_once(key):
        def run(*args, **kwargs):
            calls[key] += 1
            if calls[key] == 1:
                raise RuntimeError("transient")
        return run

    modules = {
        "core.administration.alerte_apis": ("verifier_et_alerter", "api"),
        "core.administration.controle_quota": ("controler_et_alerter", "quota"),
        "core.administration.pic_erreurs": ("controler_et_alerter", "pic"),
    }
    for name, (fn_name, key) in modules.items():
        mod = types.ModuleType(name)
        setattr(mod, fn_name, fail_once(key))
        monkeypatch.setitem(sys.modules, name, mod)

    cycles = 0
    def sleep(_):
        nonlocal cycles
        cycles += 1
        if cycles == 1:
            return
        raise _StopCycle()
    monkeypatch.setattr(app.time, "sleep", sleep)
    monkeypatch.setattr(app, "log_info", lambda *a, **k: None)
    monkeypatch.setattr(app, "log_error", lambda *a, **k: None)
    monkeypatch.setattr(app, "log_warning", lambda *a, **k: None)
    with pytest.raises(_StopCycle):
        app._scheduler_notifications()
    assert calls == {"api": 2, "quota": 2, "pic": 2}
    assert app._derniere_verif_apis == "api-2025-04-07-04-1"
    assert app._derniere_verif_quota == "quota-2025-04-07-04"
    assert app._derniere_verif_pic == "pic-2025-04-07-04-4"


def test_premier_releve_live_nonzero_etablit_baseline_sans_notifier(app_module, monkeypatch):
    app = app_module
    class ReusableConnection(sqlite3.Connection):
        def close(self):
            pass
    conn = sqlite3.connect(":memory:", factory=ReusableConnection)
    monkeypatch.setattr("core.administration.alertes_live.get_connection", lambda: conn)
    monkeypatch.setattr("core.administration.alertes_live.get_utilisateurs_notifies", lambda: [100])
    messages = []
    bot = types.SimpleNamespace(send_message=lambda *a, **k: messages.append(a))
    class Result:
        succes = True
        erreur = None
        donnees = [{
            "fixture": {"id": 99, "status": {"short": "2H"}},
            "teams": {"home": {"name": "Home"}, "away": {"name": "Away"}},
            "goals": {"home": 2, "away": 1},
        }]
    class Provider:
        def get_matchs_live(self):
            return Result()
    monkeypatch.setattr("core.administration.alertes_live.creer_adaptateur_sportif", Provider)
    assert app._verifier_buts_live_avec_baseline(bot) == 0
    assert messages == []
    assert conn.execute("SELECT buts_total, score_home, score_away FROM alertes_live_scores WHERE match_id='99'").fetchone() == (3, 2, 1)


def test_http_404_405_conservent_statut_et_exception_inattendue_est_500(app_module):
    @app_module.app.get("/method-check")
    def method_check():
        return "ok"
    @app_module.app.get("/test-unexpected-error")
    def unexpected_error():
        raise RuntimeError("unexpected")
    client = app_module.app.test_client()
    assert client.get("/route-inexistante").status_code == 404
    assert client.post("/method-check").status_code == 405
    assert client.get("/test-unexpected-error").status_code == 500
