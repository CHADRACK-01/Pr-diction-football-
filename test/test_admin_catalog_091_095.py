from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from core.administration import admin_outils, dashboard_admin, utilisateurs
from users import admin as users_admin
from users import credits


class ConnectionProxy:
    """Garde une connexion SQLite en mémoire réutilisable par les services testés."""

    def __init__(self, connection):
        self._connection = connection

    def __getattr__(self, name):
        return getattr(self._connection, name)

    def close(self):
        pass


@pytest.fixture

def database(monkeypatch):
    raw = sqlite3.connect(":memory:")
    proxy = ConnectionProxy(raw)
    raw.executescript(
        """
        CREATE TABLE utilisateurs (
            user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
            status TEXT, date_inscription TEXT, date_expiration TEXT,
            premium_depuis TEXT
        );
        CREATE TABLE consentements_utilisateur (
            user_id INTEGER, accepte INTEGER, version TEXT,
            PRIMARY KEY(user_id, version)
        );
        CREATE TABLE activite_utilisateur (
            user_id INTEGER PRIMARY KEY, derniere_activite TEXT NOT NULL
        );
        CREATE TABLE resultats_pronostics (
            id INTEGER PRIMARY KEY, user_id INTEGER, date_match TEXT,
            home_team TEXT, away_team TEXT, competition TEXT,
            pronostic_reco TEXT, score_predit TEXT, score_reel TEXT,
            est_gagnant INTEGER, envoye_le TEXT
        );
        CREATE TABLE paiements_attente (
            id INTEGER PRIMARY KEY, user_id INTEGER, abonnement TEXT,
            montant REAL, statut TEXT, date_demande TEXT, date_validation TEXT
        );
        CREATE TABLE bannis (
            user_id INTEGER PRIMARY KEY, raison TEXT, banni_le TEXT,
            expire_le TEXT, admin_id INTEGER
        );
        CREATE TABLE logs_admin (
            id INTEGER PRIMARY KEY, admin_id INTEGER, action TEXT, details TEXT
        );
        CREATE TABLE credits_premium (
            reference TEXT PRIMARY KEY, user_id INTEGER, jours INTEGER,
            source TEXT, date_creation TEXT DEFAULT CURRENT_TIMESTAMP,
            statut TEXT DEFAULT 'applique'
        );
        """
    )
    now = datetime.now(UTC)
    users = [
        (1, "root", "Admin", "premium", "2026-01-01", (now + timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S"), "2026-01-01"),
        (2, "alice", "Alice", "free", "2026-01-02", None, None),
        (3, "bob", "Bob", "premium", "2026-01-03", (now + timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"), "2026-01-01"),
        (4, "expired", "Expired", "premium", "2026-01-04", "2000-01-01 00:00:00", "2025-01-01"),
        (5, "vip", "Vip", "vip", "2026-01-05", None, None),
        (6, "reseller", "Seller", "revendeur", "2026-01-06", None, None),
    ]
    raw.executemany("INSERT INTO utilisateurs VALUES (?, ?, ?, ?, ?, ?, ?)", users)
    raw.execute("INSERT INTO consentements_utilisateur VALUES (2, 1, 'v1')")
    raw.execute("INSERT INTO consentements_utilisateur VALUES (3, 0, 'v1')")
    raw.commit()

    monkeypatch.setattr(dashboard_admin, "get_connection", lambda: proxy)
    monkeypatch.setattr(utilisateurs, "get_connection", lambda: proxy)
    monkeypatch.setattr(admin_outils, "get_connection", lambda: proxy)
    monkeypatch.setattr(users_admin, "est_administrateur", lambda user_id: user_id == 1)
    monkeypatch.setattr(credits, "get_connection", lambda: proxy)
    monkeypatch.setattr(credits, "_assurer_table", lambda: None)
    monkeypatch.setattr(credits, "_assurer_colonne_statut_credit", lambda: None)
    yield raw
    raw.close()


def test_dashboard_requires_admin_and_reports_recent_metrics(database):
    now = datetime.now(UTC)
    database.execute(
        "INSERT INTO activite_utilisateur VALUES (2, ?)",
        ((now - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S"),),
    )
    database.execute(
        "INSERT INTO activite_utilisateur VALUES (3, ?)",
        ((now - timedelta(minutes=9)).strftime("%Y-%m-%d %H:%M:%S"),),
    )
    kinshasa_date = (now + timedelta(hours=1)).date().isoformat()
    database.execute(
        "INSERT INTO resultats_pronostics (user_id, envoye_le) VALUES (2, ?)",
        (f"{kinshasa_date} 08:00:00",),
    )
    database.execute(
        "INSERT INTO paiements_attente (user_id, statut, date_validation) VALUES (2, 'valide', ?)",
        (f"{kinshasa_date} 08:00:00",),
    )
    database.commit()

    assert dashboard_admin.dashboard_admin_temps_reel(999)["succes"] is False
    result = dashboard_admin.dashboard_admin_temps_reel(1)
    assert result["succes"] is True
    assert result["utilisateurs"]["en_ligne"] == 1
    assert result["utilisateurs"]["premium"] == 2
    assert result["pronostics_du_jour"]["total"] == 1
    assert result["paiements_du_jour"]["total"] == 1


def test_activity_listener_records_only_consented_non_bot_users(database):
    callback_holder = {}

    class FakeBot:
        def set_update_listener(self, callback):
            callback_holder["callback"] = callback

    assert dashboard_admin.enregistrer_activite_telegram(FakeBot()) is True
    messages = [
        SimpleNamespace(from_user=SimpleNamespace(id=2, is_bot=False)),
        SimpleNamespace(from_user=SimpleNamespace(id=3, is_bot=False)),
        SimpleNamespace(from_user=SimpleNamespace(id=4, is_bot=True)),
    ]
    callback_holder["callback"](messages)
    rows = database.execute(
        "SELECT user_id FROM activite_utilisateur ORDER BY user_id"
    ).fetchall()
    assert rows == [(2,)]


def test_status_filters_and_pagination_are_admin_scoped(database):
    denied = utilisateurs.gestion_utilisateurs_statut(
        statut="vip", administrateur_id=99
    )
    assert denied["succes"] is False

    vip = utilisateurs.gestion_utilisateurs_statut(
        statut="vip", administrateur_id=1, limite=1
    )
    assert vip["succes"] is True
    assert vip["total"] == 1
    assert vip["utilisateurs"][0]["user_id"] == 5

    expired = utilisateurs.gestion_utilisateurs_statut(
        statut="expire", administrateur_id=1
    )
    assert [row["user_id"] for row in expired["utilisateurs"]] == [4]
    assert utilisateurs.gestion_utilisateurs_statut(
        statut="vip; DROP TABLE utilisateurs", administrateur_id=1
    )["succes"] is False


def test_user_search_limits_input_and_returns_linked_history(database):
    database.execute(
        "INSERT INTO paiements_attente (user_id, abonnement, montant, statut, date_demande) VALUES (2, 'mensuel', 10, 'valide', '2026-01-01')"
    )
    database.execute(
        "INSERT INTO resultats_pronostics (user_id, date_match, home_team, away_team, competition, pronostic_reco, envoye_le) VALUES (2, '2026-01-01', 'A', 'B', 'C', '1', '2026-01-01 12:00:00')"
    )
    database.commit()

    result = admin_outils.rechercher_utilisateur("@alice", administrateur_id=1)
    assert result["succes"] is True
    assert result["total"] == 1
    history = result["utilisateurs"][0]["historique"]
    assert history["paiements"][0]["abonnement"] == "mensuel"
    assert history["pronostics"][0]["home_team"] == "A"
    assert admin_outils.rechercher_utilisateur("%", administrateur_id=1)["total"] == 0
    assert admin_outils.rechercher_utilisateur("@@@", administrateur_id=1)["succes"] is False
    assert admin_outils.rechercher_utilisateur("alice", administrateur_id=99)["succes"] is False
    assert admin_outils.rechercher_utilisateur("a" * 129, administrateur_id=1)["succes"] is False


def test_bans_expire_and_both_actions_are_audited(database, monkeypatch):
    monkeypatch.setattr(
        users_admin,
        "db_fetchone_strict",
        lambda query, params=None, **kwargs: database.execute(query, tuple(params or ())).fetchone(),
    )
    banned = admin_outils.bannir_utilisateur(
        2, "spam", administrateur_id=1, duree_jours=1
    )
    assert banned["succes"] is True
    assert banned["expire_le"] is not None
    assert users_admin.est_banni(2) is True
    database.execute(
        "UPDATE bannis SET expire_le = '2000-01-01 00:00:00' WHERE user_id = 2"
    )
    database.commit()
    assert users_admin.est_banni(2) is False
    assert database.execute(
        "SELECT raison, admin_id FROM bannis WHERE user_id = 2"
    ).fetchone() == ("spam", 1)
    assert database.execute(
        "SELECT COUNT(*) FROM logs_admin WHERE action = 'ban_utilisateur'"
    ).fetchone()[0] == 1
    assert admin_outils.bannir_utilisateur(
        1, "self", administrateur_id=1
    )["succes"] is False

    removed = admin_outils.debannir_utilisateur(2, administrateur_id=1)
    assert removed["succes"] is True
    assert database.execute("SELECT 1 FROM bannis WHERE user_id = 2").fetchone() is None
    assert database.execute(
        "SELECT COUNT(*) FROM logs_admin WHERE action = 'deban_utilisateur'"
    ).fetchone()[0] == 1


def test_manual_premium_gift_is_atomic_and_idempotent(database):
    first = admin_outils.offrir_premium_manuellement(
        2, jours=7, administrateur_id=1, reference="telegram:1:55"
    )
    assert first["succes"] is True
    expiry_after_first = database.execute(
        "SELECT date_expiration FROM utilisateurs WHERE user_id = 2"
    ).fetchone()[0]
    assert expiry_after_first is not None

    repeated = admin_outils.offrir_premium_manuellement(
        2, jours=7, administrateur_id=1, reference="telegram:1:55"
    )
    assert repeated["succes"] is False
    assert repeated["statut"] == "deja_traite"
    assert database.execute(
        "SELECT COUNT(*) FROM credits_premium"
    ).fetchone()[0] == 1
    assert database.execute(
        "SELECT COUNT(*) FROM logs_admin WHERE action = 'offrir_premium'"
    ).fetchone()[0] == 1
    assert database.execute(
        "SELECT date_expiration FROM utilisateurs WHERE user_id = 2"
    ).fetchone()[0] == expiry_after_first
    assert admin_outils.offrir_premium_manuellement(
        2, 7, administrateur_id=99, reference="denied"
    )["succes"] is False
