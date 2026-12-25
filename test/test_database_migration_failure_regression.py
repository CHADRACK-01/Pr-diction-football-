import os
import sys

import pytest

_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_src = os.path.join(_root, "src")
for _path in (_src, _root):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from users.database import maintenance


class _Cursor:
    def fetchall(self):
        return []


class _Connection:
    def __init__(self, failure):
        self.failure = failure
        self.closed = False

    def execute(self, query, params=None):
        if query.startswith("PRAGMA table_info") or "pragma_table_info" in query:
            raise RuntimeError("PRAGMA unavailable")
        if query.startswith("ALTER TABLE"):
            raise self.failure
        return _Cursor()

    def commit(self):
        pass

    def close(self):
        self.closed = True


def test_initialiser_tables_echoue_si_alter_non_benin_apres_pragma(monkeypatch):
    connection = _Connection(RuntimeError("permission denied"))
    monkeypatch.setattr(maintenance, "get_connection", lambda: connection)

    with pytest.raises(RuntimeError, match="Impossible d'ajouter la colonne"):
        maintenance.initialiser_tables()

    assert connection.closed is True


def test_initialiser_tables_tolere_colonne_deja_presente_apres_pragma(monkeypatch):
    connection = _Connection(RuntimeError("duplicate column name: hs"))
    monkeypatch.setattr(maintenance, "get_connection", lambda: connection)

    maintenance.initialiser_tables()

    assert connection.closed is True
