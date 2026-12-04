import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.administration.alerte_apis import EtatEnMemoire, verifier_et_alerter


def test_api_failure_alert_retries_after_send_failure_without_duplicate():
    etat = EtatEnMemoire()
    etat.ecrire("API-test", {"echecs": 1, "signale": False})
    testeurs = {"API-test": lambda: False}
    calls = []

    def echec_puis_succes(message):
        calls.append(message)
        if len(calls) == 1:
            raise RuntimeError("Telegram indisponible")
        return True

    assert verifier_et_alerter(echec_puis_succes, testeurs, etat) == 0
    assert etat.lire("API-test") == {"echecs": 2, "signale": False}

    assert verifier_et_alerter(echec_puis_succes, testeurs, etat) == 1
    assert etat.lire("API-test") == {"echecs": 3, "signale": True}

    assert verifier_et_alerter(echec_puis_succes, testeurs, etat) == 0
    assert len(calls) == 2
    assert "API-test ne répond plus" in calls[0]
    assert "API-test ne répond plus" in calls[1]
