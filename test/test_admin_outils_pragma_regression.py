import os
import sqlite3
import sys

import pytest

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src = os.path.join(_root, "src")
for _path in (_src, _root):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from core.administration import admin_outils
from users.database import colonnes_table
from users.database.queries import DatabaseError


class _ConnexionRefusePragmaTableInfo:
    """Enveloppe sqlite3 qui refuse la forme PRAGMA table_info (production)."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, query, params=None):
        if "PRAGMA TABLE_INFO" in query.upper():
            raise sqlite3.OperationalError("PRAGMA table_info refusé en production")
        if params is None:
            return self._conn.execute(query)
        return self._conn.execute(query, params)

    def commit(self):
        return self._conn.commit()

    def rollback(self):
        return self._conn.rollback()

    def close(self):
        return self._conn.close()


class _ConnexionSansIntrospection:
    """Connexion qui échoue sur toutes les requêtes d'introspection."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, query, params=None):
        raise sqlite3.OperationalError("introspection impossible")


def _schema_recherche(conn):
    conn.executescript(
        """
        CREATE TABLE utilisateurs (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            status TEXT,
            date_inscription TEXT,
            date_expiration TEXT
        );
        CREATE TABLE paiements_attente (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            abonnement TEXT,
            montant INTEGER,
            statut TEXT,
            date_demande TEXT,
            date_validation TEXT
        );
        CREATE TABLE resultats_pronostics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date_match TEXT,
            home_team TEXT,
            away_team TEXT,
            competition TEXT,
            pronostic_reco TEXT,
            score_predit TEXT,
            score_reel TEXT,
            est_gagnant INTEGER,
            user_id INTEGER,
            envoye_le TEXT
        );
        CREATE TABLE credits_premium (
            reference TEXT,
            user_id INTEGER,
            jours INTEGER,
            source TEXT,
            date_creation TEXT,
            statut TEXT
        );
        CREATE TABLE bannis (
            user_id INTEGER PRIMARY KEY,
            raison TEXT,
            banni_le TEXT,
            expire_le TEXT
        );
        """
    )
    conn.commit()


def test_recherche_admin_reussit_sans_pragma_table_info(tmp_path, monkeypatch):
    chemin = tmp_path / "base.db"
    brut = sqlite3.connect(chemin)
    _schema_recherche(brut)
    brut.execute(
        "INSERT INTO utilisateurs (user_id, username, first_name, status) "
        "VALUES (1, 'alice', 'Alice', 'free')"
    )
    brut.commit()

    monkeypatch.setattr(admin_outils, "_est_admin", lambda administrateur_id: True)
    monkeypatch.setattr(
        admin_outils, "get_connection", lambda: _ConnexionRefusePragmaTableInfo(brut)
    )

    resultat = admin_outils.rechercher_utilisateur("alice", administrateur_id=1)

    assert resultat["succes"] is True
    assert resultat["total"] == 1
    assert resultat["utilisateurs"][0]["username"] == "alice"


def test_recherche_admin_sans_resultats_pronostics(tmp_path, monkeypatch):
    chemin = tmp_path / "base.db"
    brut = sqlite3.connect(chemin)
    _schema_recherche(brut)
    brut.execute("DROP TABLE resultats_pronostics")
    brut.execute(
        "INSERT INTO utilisateurs (user_id, username, first_name, status) "
        "VALUES (2, 'bob', 'Bob', 'free')"
    )
    brut.commit()

    monkeypatch.setattr(admin_outils, "_est_admin", lambda administrateur_id: True)
    monkeypatch.setattr(
        admin_outils, "get_connection", lambda: _ConnexionRefusePragmaTableInfo(brut)
    )

    resultat = admin_outils.rechercher_utilisateur("bob", administrateur_id=1)

    assert resultat["succes"] is True
    assert resultat["total"] == 1
    assert resultat["utilisateurs"][0]["historique"]["pronostics"] == []


def test_creer_campagne_codes_ajoute_les_colonnes(tmp_path, monkeypatch):
    chemin = tmp_path / "base.db"
    brut = sqlite3.connect(chemin)
    brut.executescript(
        """
        CREATE TABLE codes_promo (
            code TEXT PRIMARY KEY,
            type_reduction TEXT,
            valeur REAL,
            limite_utilisation INTEGER DEFAULT 0,
            deja_utilise INTEGER DEFAULT 0,
            date_creation TEXT DEFAULT CURRENT_TIMESTAMP,
            date_utilisation TEXT
        );
        CREATE TABLE logs_admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            action TEXT,
            details TEXT,
            date_action TEXT
        );
        """
    )
    brut.commit()

    monkeypatch.setattr(admin_outils, "_est_admin", lambda administrateur_id: True)
    monkeypatch.setattr(
        admin_outils, "get_connection", lambda: _ConnexionRefusePragmaTableInfo(brut)
    )

    resultat = admin_outils.creer_campagne_codes("Promo Ete", 2, 10, administrateur_id=1)

    assert resultat["succes"] is True
    assert len(resultat["codes"]) == 2

    verification = sqlite3.connect(chemin)
    colonnes = {
        ligne[1]
        for ligne in verification.execute("PRAGMA table_info(codes_promo)").fetchall()
    }
    verification.close()
    assert {"jours_premium", "campaign_id", "date_expiration"} <= colonnes


def test_creer_code_usage_reussit_sans_pragma_table_info(tmp_path, monkeypatch):
    chemin = tmp_path / "base.db"
    brut = sqlite3.connect(chemin)
    brut.executescript(
        """
        CREATE TABLE codes_premium (
            code TEXT PRIMARY KEY,
            jours INTEGER,
            utilise INTEGER DEFAULT 0,
            utilise_par INTEGER,
            date_creation TEXT DEFAULT CURRENT_TIMESTAMP,
            date_utilisation TEXT,
            limite_utilisation INTEGER DEFAULT 1,
            utilisations INTEGER DEFAULT 0,
            date_expiration TEXT,
            utilisateur_cible INTEGER
        );
        CREATE TABLE codes_premium_utilisations (
            code TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            date_utilisation TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (code, user_id)
        );
        CREATE TABLE logs_admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            action TEXT,
            details TEXT,
            date_action TEXT
        );
        """
    )
    brut.commit()

    monkeypatch.setattr(admin_outils, "_est_admin", lambda administrateur_id: True)
    monkeypatch.setattr(
        admin_outils, "get_connection", lambda: _ConnexionRefusePragmaTableInfo(brut)
    )

    resultat = admin_outils.creer_code_usage(
        "PROMO10", usage_max=3, jours=15, administrateur_id=1
    )

    assert resultat["succes"] is True
    assert resultat["usage_max"] == 3


def test_colonnes_table_leve_database_error_si_les_deux_voies_echouent(tmp_path):
    brut = sqlite3.connect(tmp_path / "base.db")
    try:
        with pytest.raises(DatabaseError):
            colonnes_table(_ConnexionSansIntrospection(brut), "utilisateurs")
    finally:
        brut.close()
