"""Régressions : une écriture DB en échec ne doit plus être comptée comme « 0 bascule »."""

from pathlib import Path
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from users.database.exceptions import DatabaseError


def _compte_expire():
    expiration = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    return (7, expiration)


def test_echec_ecriture_leve_database_error(monkeypatch):
    from users import account_base

    monkeypatch.setattr(account_base, "db_fetchall", lambda *args, **kwargs: [_compte_expire()])
    monkeypatch.setattr(account_base, "db_execute", lambda *args, **kwargs: None)

    with pytest.raises(DatabaseError) as exc_info:
        account_base.expirer_premiums()

    assert "1" in str(exc_info.value)


def test_bascule_reussie_retourne_un_et_journalise(monkeypatch):
    from users import account_base

    monkeypatch.setattr(account_base, "db_fetchall", lambda *args, **kwargs: [_compte_expire()])
    monkeypatch.setattr(account_base, "db_execute", lambda *args, **kwargs: 1)

    messages = []
    monkeypatch.setattr(
        account_base,
        "log_info",
        lambda message, *args, **kwargs: messages.append(message),
    )

    assert account_base.expirer_premiums() == 1
    assert any("1 abonnement" in message for message in messages)


def test_aucune_ligne_basculee_ne_leve_pas(monkeypatch):
    from users import account_base

    monkeypatch.setattr(account_base, "db_fetchall", lambda *args, **kwargs: [_compte_expire()])
    monkeypatch.setattr(account_base, "db_execute", lambda *args, **kwargs: 0)

    assert account_base.expirer_premiums() == 0


def test_db_context_fetchall_reference_expiration_premium(monkeypatch):
    from users import account_base

    captures = []

    def faux_fetchall(*args, **kwargs):
        captures.append(kwargs.get("db_context"))
        return []

    monkeypatch.setattr(account_base, "db_fetchall", faux_fetchall)

    assert account_base.expirer_premiums() == 0
    assert captures[0]["table"] == "utilisateurs"
    assert captures[0]["operation"] == "expiration_premium"
