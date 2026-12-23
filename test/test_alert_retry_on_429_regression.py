import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import core.utils.logs as logs


class _FakeReponse:
    def __init__(self, status_code, retry_apres=None):
        self.status_code = status_code
        self.headers = {}
        if retry_apres is not None:
            self.headers["Retry-After"] = str(retry_apres)


def _preparer_logs(monkeypatch):
    monkeypatch.setattr(logs, "TOKEN", "token-test")
    monkeypatch.setattr(logs, "ADMIN_ID", "123")
    logs._DEDUP_CACHE.clear()
    logs._SUPPRIMEES.clear()
    logs._DERNIER_RECAP = time.time()
    logs._DERNIER_RETRY_APRES = 0.0
    logs._FILE_ENVOI.clear()
    logs._FILE_ENVOI_WORKER = None


def test_429_puis_200_les_deux_envois_atteignent_telegram(monkeypatch):
    _preparer_logs(monkeypatch)
    appels = []

    def faux_post(url, json=None, timeout=None):
        appels.append(json)
        if len(appels) == 1:
            return _FakeReponse(429)
        return _FakeReponse(200)

    monkeypatch.setattr(logs.requests, "post", faux_post)

    logs.log_error("API en panne", module="TEST")
    logs.log_error("API en panne", module="TEST")

    assert len(appels) == 2


def test_succes_consecutif_est_deduplique(monkeypatch):
    _preparer_logs(monkeypatch)
    appels = []

    def faux_post(url, json=None, timeout=None):
        appels.append(json)
        return _FakeReponse(200)

    monkeypatch.setattr(logs.requests, "post", faux_post)

    logs.log_error("Erreur stable", module="TEST")
    logs.log_error("Erreur stable", module="TEST")

    assert len(appels) == 1


def test_429_avec_retry_after_evite_la_rafale(monkeypatch):
    _preparer_logs(monkeypatch)
    appels = []

    def faux_post(url, json=None, timeout=None):
        appels.append(json)
        return _FakeReponse(429, retry_apres=30)

    monkeypatch.setattr(logs.requests, "post", faux_post)

    logs.log_error("Trop de requêtes", module="TEST")
    logs.log_error("Trop de requêtes", module="TEST")

    assert len(appels) == 1


def test_un_seul_thread_worker_pour_plusieurs_alertes(monkeypatch):
    _preparer_logs(monkeypatch)
    monkeypatch.setattr(logs, "_envoyer_telegram_sync", lambda texte: True)

    crees = []
    vrai_thread = threading.Thread

    def faux_thread(*args, **kwargs):
        crees.append(kwargs.get("target"))
        return vrai_thread(*args, **kwargs)

    monkeypatch.setattr(logs.threading, "Thread", faux_thread)

    for i in range(5):
        logs._envoyer_async(f"alerte {i}")

    assert len(crees) == 1
