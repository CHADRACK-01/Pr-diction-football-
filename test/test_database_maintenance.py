# tests/test_database_maintenance.py
"""
Tests de non-régression pour users.database.maintenance.initialiser_tables.

La connexion factice est indispensable ici : test/conftest.py fait
volontairement échouer le stub libsql en environnement de test, donc le test
doit fournir son propre objet connexion exposant execute / commit / close.
"""

import os
import sys

import pytest

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src = os.path.join(_root, "src")
for _p in (_src, _root):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from users.database import maintenance


class _FakeCursor:
    """Curseur minimal renvoyant une liste de lignes vide."""

    def __init__(self, rows=None):
        self._rows = rows if rows is not None else []

    def fetchall(self):
        return self._rows

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeConnection:
    """Connexion factice qui enregistre les requêtes exécutées."""

    def __init__(self):
        self.queries = []
        self.commits = 0
        self.closed = False

    def execute(self, query, params=None):
        self.queries.append(query)
        return _FakeCursor([])

    def commit(self):
        self.commits += 1

    def close(self):
        self.closed = True


TABLES_ATTENDUES = [
    "utilisateurs",
    "compteurs_jour",
    "matchs",
    "models_cache",
    "parametres",
    "administrateurs",
    "bannis",
    "logs_admin",
    "paiements_attente",
    "codes_premium",
    "resultats_pronostics",
    "sessions_pronostic",
    "fonctionnalites_actives",
    "bankroll",
    "equipes_favorites",
    "codes_promo",
]


def test_initialiser_tables_cree_les_tables_avec_une_connexion_factice(monkeypatch):
    fake = _FakeConnection()
    monkeypatch.setattr(maintenance, "get_connection", lambda: fake)

    maintenance.initialiser_tables()

    creates = " ".join(q for q in fake.queries if "CREATE TABLE IF NOT EXISTS" in q)
    for nom in TABLES_ATTENDUES:
        assert f"CREATE TABLE IF NOT EXISTS {nom}" in creates, nom
    assert fake.commits >= len(TABLES_ATTENDUES)
    assert fake.closed is True


def test_initialiser_tables_propage_l_erreur_de_connexion(monkeypatch):
    def _connexion_impossible():
        raise RuntimeError("TURSO_URL ou TURSO_TOKEN manquant.")

    monkeypatch.setattr(maintenance, "get_connection", _connexion_impossible)

    with pytest.raises(RuntimeError, match="TURSO_URL"):
        maintenance.initialiser_tables()
