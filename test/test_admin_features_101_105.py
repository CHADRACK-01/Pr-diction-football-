from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from core.administration import admin_outils
from users import account_base, admin as users_admin, paiements


class ConnProxy:
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.fixture
def db(monkeypatch):
    raw = sqlite3.connect(":memory:")
    raw.executescript("""
        CREATE TABLE utilisateurs (
            user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, status TEXT,
            date_inscription TEXT, date_expiration TEXT, premium_depuis TEXT
        );
        CREATE TABLE paiements_attente (
            id INTEGER PRIMARY KEY, user_id INTEGER, abonnement TEXT, montant INTEGER,
            statut TEXT, date_validation TEXT, operateur TEXT
        );
        CREATE TABLE logs_admin (id INTEGER PRIMARY KEY, admin_id INTEGER, action TEXT, details TEXT);
        CREATE TABLE codes_premium (
            code TEXT PRIMARY KEY, jours INTEGER, utilise INTEGER DEFAULT 0, utilise_par INTEGER,
            date_creation TEXT DEFAULT CURRENT_TIMESTAMP, date_utilisation TEXT
        );
    """)
    proxy = ConnProxy(raw)
    monkeypatch.setattr(admin_outils, "get_connection", lambda: proxy)
    monkeypatch.setattr(paiements, "get_connection", lambda: proxy)
    monkeypatch.setattr(account_base, "get_connection", lambda: proxy)
    monkeypatch.setattr(users_admin, "est_administrateur", lambda uid: uid == 1)
    now = datetime.now(timezone(timedelta(hours=1)))
    today = now.date().isoformat()
    future = (now + timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S")
    raw.executemany(
        "INSERT INTO utilisateurs(user_id, status, date_inscription, date_expiration, premium_depuis) VALUES(?,?,?,?,?)",
        [(1, "premium", today, future, today), (2, "free", today, None, None),
         (3, "free", today, None, None)],
    )
    raw.execute(
        "INSERT INTO paiements_attente(user_id, abonnement, montant, statut, date_validation, operateur) "
        "VALUES(1, 'mensuel', 1200, 'valide', CURRENT_TIMESTAMP, 'airtel')"
    )
    raw.commit()
    yield raw
    raw.close()


def test_multi_use_code_is_bounded_unique_per_user_and_releasable(db):
    created = admin_outils.creer_code_usage("VIP-50", 2, jours=14, administrateur_id=1)
    assert created["succes"] and created["usage_max"] == 2
    assert not admin_outils.creer_code_usage("BAD", 51, administrateur_id=1)["succes"]
    assert not admin_outils.creer_code_usage("NOADMIN", 1, administrateur_id=9)["succes"]

    assert paiements.utiliser_code("VIP-50", 2) == {"jours": 14}
    assert "déjà" in paiements.utiliser_code("VIP-50", 2)["erreur"]
    assert paiements.utiliser_code("VIP-50", 3) == {"jours": 14}
    assert "épuisé" in paiements.utiliser_code("VIP-50", 4)["erreur"]
    assert paiements.liberer_code("VIP-50", 2)
    assert paiements.utiliser_code("VIP-50", 4) == {"jours": 14}
    assert db.execute("SELECT utilisations, limite_utilisation, utilise FROM codes_premium WHERE code='VIP-50'").fetchone() == (2, 2, 1)
    assert db.execute("SELECT COUNT(*) FROM logs_admin WHERE action='creer_code_usage'").fetchone()[0] == 1


def test_expiring_code_is_persisted_and_rejected_after_expiry(db):
    create = admin_outils.creer_code_expiration("SOON-ONLY", jours=5, administrateur_id=1)
    assert create["succes"]
    row = db.execute("SELECT date_expiration, limite_utilisation, jours FROM codes_premium WHERE code='SOON-ONLY'").fetchone()
    assert row[0] == create["date_expiration"] and row[1:] == (1, 5)
    db.execute("UPDATE codes_premium SET date_expiration='2000-01-01' WHERE code='SOON-ONLY'")
    db.commit()
    assert paiements.utiliser_code("SOON-ONLY", 2)["erreur"] == "Code expiré"
    assert not admin_outils.creer_code_expiration("INVALID", "2000-01-01", administrateur_id=1)["succes"]


def test_revenue_breakdown_only_counts_validated_payments(db):
    result = admin_outils.tableau_bord_revenus("mensuel", 1)
    assert result["succes"] and result["total"] == 1200
    revenue = result["revenus"]
    assert revenue["par_operateur"] == [{"nom": "airtel", "nombre": 1, "total": 1200}]
    assert revenue["par_abonnement"] == [{"nom": "mensuel", "nombre": 1, "total": 1200}]
    assert not admin_outils.tableau_bord_revenus("mensuel", 9)["succes"]
    assert not admin_outils.tableau_bord_revenus("illimite", 1)["succes"]


def test_growth_series_and_conversion_are_bounded_and_labeled(db):
    growth = admin_outils.croissance_abonnes("journalier", 1)
    assert growth["succes"] and growth["points"] == 7
    assert growth["donnees"][-1]["nouveaux"] == 3
    assert "estimé" in growth["metrique"]
    conversion = admin_outils.taux_conversion_gratuit_premium(1)
    assert conversion["succes"] and conversion["total"] == 3
    assert conversion["total_premium"] == 1 and conversion["taux"] == pytest.approx(33.33)
    assert "actuelle" in conversion["metrique"]
    assert not admin_outils.croissance_abonnes("mensuel", 9)["succes"]
