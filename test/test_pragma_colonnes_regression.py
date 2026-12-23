"""Régression : introspection des colonnes sans ``PRAGMA table_info``.

Le driver de production refuse ``PRAGMA table_info``; ``colonnes_table`` doit
fournir un repli fiable, sinon l'effacement RGPD et le crédit Premium échouent
en silence.
"""

import sqlite3

import pytest

from core.privacy import operations
from users.database.exceptions import DatabaseError
from users.database.queries import colonnes_table

SCHEMA = """
CREATE TABLE utilisateurs (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    status TEXT,
    parrain_id INTEGER
);
CREATE TABLE consentements_utilisateur (
    user_id INTEGER PRIMARY KEY,
    version TEXT,
    accepte INTEGER,
    modifie_le TEXT
);
CREATE TABLE codes_premium (
    code TEXT PRIMARY KEY,
    utilise_par INTEGER,
    date_creation TEXT
);
"""

DONNEES = """
INSERT INTO utilisateurs (user_id, username, first_name, status, parrain_id)
VALUES (1, 'alice', 'Alice', 'premium', NULL);
INSERT INTO utilisateurs (user_id, username, first_name, status, parrain_id)
VALUES (2, 'bob', 'Bob', 'gratuit', 1);
INSERT INTO consentements_utilisateur (user_id, version, accepte, modifie_le)
VALUES (1, 'v1', 1, '2024-01-01 00:00:00');
INSERT INTO codes_premium (code, utilise_par, date_creation)
VALUES ('ABC123', 1, '2024-01-01 00:00:00');
"""


class ConnexionFiltree:
    """Connexion sqlite3 réelle dont ``execute`` refuse certains motifs."""

    def __init__(self, conn, interdits=()):
        self._conn = conn
        self._interdits = tuple(interdits)

    def execute(self, sql, params=None):
        for motif in self._interdits:
            if motif in sql:
                raise ValueError(f"Requête refusée par le driver: {motif}")
        if params is None:
            return self._conn.execute(sql)
        return self._conn.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._conn, name)


@pytest.fixture
def base(tmp_path):
    chemin = str(tmp_path / "regression.db")
    conn = sqlite3.connect(chemin)
    conn.executescript(SCHEMA)
    conn.executescript(DONNEES)
    conn.commit()
    conn.close()
    return chemin


def test_effacer_sans_pragma_table_info(base, monkeypatch):
    conn = sqlite3.connect(base)
    filtree = ConnexionFiltree(conn, interdits=("PRAGMA table_info",))
    monkeypatch.setattr(operations, "get_connection", lambda: filtree)

    resultat = operations.effacer_donnees_utilisateur(1, confirmer=True)

    assert resultat["succes"] is True
    assert resultat["supprimees"]["utilisateurs"] == 1
    verif = sqlite3.connect(base)
    try:
        assert verif.execute("SELECT COUNT(*) FROM utilisateurs WHERE user_id = 1").fetchone()[0] == 0
        assert verif.execute("SELECT parrain_id FROM utilisateurs WHERE user_id = 2").fetchone()[0] is None
        assert verif.execute("SELECT utilise_par FROM codes_premium WHERE code = 'ABC123'").fetchone()[0] is None
    finally:
        verif.close()


def test_exporter_sans_pragma_table_info(base, monkeypatch):
    conn = sqlite3.connect(base)
    filtree = ConnexionFiltree(conn, interdits=("PRAGMA table_info",))
    monkeypatch.setattr(operations, "get_connection", lambda: filtree)
    monkeypatch.setattr(operations, "verifier_acces_donnees", lambda *a, **k: {"autorise": True})

    resultat = operations.exporter_donnees_utilisateur(1, principal_id=99)

    assert resultat["succes"] is True
    assert resultat["data"]["utilisateurs"][0]["username"] == "alice"


def test_colonnes_table_voie_pragma(base):
    conn = sqlite3.connect(base)
    try:
        colonnes = colonnes_table(conn, "utilisateurs")
    finally:
        conn.close()
    assert {"user_id", "username", "parrain_id"} <= colonnes


def test_colonnes_table_voie_repli(base):
    conn = sqlite3.connect(base)
    filtree = ConnexionFiltree(conn, interdits=("pragma_table_info", "PRAGMA table_info"))
    try:
        colonnes = colonnes_table(filtree, "utilisateurs")
    finally:
        conn.close()
    assert {"user_id", "username", "parrain_id"} <= colonnes


def test_colonnes_table_les_deux_voies_echouent(base):
    conn = sqlite3.connect(base)
    filtree = ConnexionFiltree(conn, interdits=("table_info", "SELECT *"))
    try:
        with pytest.raises(DatabaseError):
            colonnes_table(filtree, "utilisateurs")
    finally:
        conn.close()


@pytest.mark.parametrize(
    "nom",
    ['utilisateurs"; DROP TABLE x; --', "utilisateurs x", "1utilisateurs", ""],
)
def test_nom_de_table_refuse(nom):
    conn = sqlite3.connect(":memory:")
    try:
        with pytest.raises(DatabaseError):
            colonnes_table(conn, nom)
    finally:
        conn.close()
