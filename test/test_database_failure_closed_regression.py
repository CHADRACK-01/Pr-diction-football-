"""Régressions : ne pas confondre une panne DB avec des données absentes."""

from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from users.database.exceptions import DatabaseError


def test_get_user_info_propage_les_erreurs_de_lecture(monkeypatch):
    from users import account_base

    def erreur(*_args, **_kwargs):
        raise DatabaseError("database offline")

    monkeypatch.setattr(account_base, "db_fetchone_dict_strict", erreur)

    with pytest.raises(DatabaseError):
        account_base.get_user_info(17)


def test_limite_journaliere_est_nulle_si_statut_inverifiable(monkeypatch):
    from users import account_limits

    monkeypatch.setattr(account_limits, "est_premium", lambda _user_id: False)

    def erreur(*_args, **_kwargs):
        raise DatabaseError("database offline")

    monkeypatch.setattr(account_limits, "db_fetchone_strict", erreur)

    assert account_limits.get_limite_jour(17) == 0


def test_panne_lors_de_la_lecture_des_destinataires_n_est_pas_liste_vide(monkeypatch):
    from users import account_notifications

    class ConnexionEnPanne:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("database offline")

        def close(self):
            pass

    monkeypatch.setattr(account_notifications, "get_connection", ConnexionEnPanne)

    with pytest.raises(DatabaseError):
        account_notifications.get_utilisateurs_notifies()


def test_cause_valueerror_des_destinataires_est_diagnosticable(monkeypatch):
    from users import account_notifications

    class ConnexionEnPanne:
        def execute(self, *_args, **_kwargs):
            raise ValueError("unsupported type")

        def close(self):
            pass

    monkeypatch.setattr(account_notifications, "get_connection", ConnexionEnPanne)

    with pytest.raises(DatabaseError) as exc_info:
        account_notifications.get_utilisateurs_notifies()

    message = str(exc_info.value)
    assert "ValueError" in message
    assert "unsupported type" in message
    assert isinstance(exc_info.value.__cause__, ValueError)


def test_erreur_fournisseur_live_est_propagee_pour_reprise(monkeypatch):
    from core.administration import alertes_live

    fournisseur = SimpleNamespace(
        get_matchs_live=lambda: SimpleNamespace(
            succes=False, erreur="provider offline", donnees=[]
        )
    )
    lectures_destinataires = []
    monkeypatch.setattr(
        alertes_live,
        "get_utilisateurs_notifies",
        lambda: lectures_destinataires.append(True),
    )

    with pytest.raises(RuntimeError, match="Fournisseur live indisponible"):
        alertes_live.verifier_buts_live(object(), fournisseur)

    assert lectures_destinataires == []


def test_erreur_destinataires_live_est_propagee_pour_reprise(monkeypatch):
    from core.administration import alertes_live

    fournisseur = SimpleNamespace(
        get_matchs_live=lambda: SimpleNamespace(succes=True, erreur=None, donnees=[])
    )

    def erreur_destinataires():
        raise DatabaseError("database offline")

    monkeypatch.setattr(alertes_live, "get_utilisateurs_notifies", erreur_destinataires)

    with pytest.raises(DatabaseError):
        alertes_live.verifier_buts_live(object(), fournisseur)
