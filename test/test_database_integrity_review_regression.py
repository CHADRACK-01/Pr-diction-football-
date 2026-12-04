"""Regression tests isolés pour l'intégrité de la persistance."""
import sqlite3
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from users.database import maintenance, queries


class KeepOpen:
    def __init__(self, conn): self.conn = conn
    def execute(self, *args, **kwargs): return self.conn.execute(*args, **kwargs)
    def commit(self): return self.conn.commit()
    def close(self): pass


def test_fresh_schema_supports_match_and_team_cache(monkeypatch):
    conn = sqlite3.connect(":memory:")
    monkeypatch.setattr(maintenance, "get_connection", lambda: KeepOpen(conn))
    maintenance.initialiser_tables()
    conn.execute("INSERT INTO matchs (date,home_team,away_team,competition,saison) VALUES (?,?,?,?,?)", ("2026-01-01", "A", "B", "x", "2025-2026"))
    conn.execute("INSERT OR REPLACE INTO cache_equipes (competition,equipes,date_maj) VALUES (?,?,?)", ("x", "[]", "2026-01-01 00:00:00"))
    assert conn.execute("SELECT saison FROM matchs").fetchone()[0] == "2025-2026"
    assert conn.execute("SELECT equipes FROM cache_equipes").fetchone()[0] == "[]"


def test_catalogue_schema_migrated_on_initialization(monkeypatch):
    conn = sqlite3.connect(":memory:")
    monkeypatch.setattr(maintenance, "get_connection", lambda: KeepOpen(conn))
    maintenance.initialiser_tables()
    cols = {row[1] for row in conn.execute("PRAGMA table_info(fonctionnalites_actives)")}
    assert {"feature_id", "actif", "libelle", "categorie", "priorite", "proprietaire", "date_creation", "date_expiration"} <= cols
    assert conn.execute("SELECT name FROM sqlite_master WHERE name='historique_features'").fetchone()


def test_fetchall_error_not_misreported_as_empty(monkeypatch):
    class Broken:
        def execute(self, *a): raise sqlite3.OperationalError("offline")
        def close(self): pass
    monkeypatch.setattr(queries, "get_connection", Broken)
    try:
        queries.db_fetchall("SELECT 1")
    except queries.DatabaseError:
        pass
    else:
        raise AssertionError("read error must remain distinct from empty result")
