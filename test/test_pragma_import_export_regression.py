"""Régression : export de ``colonnes_table`` et fin des ``PRAGMA table_info``.

Ce module vérifie que le helper ``colonnes_table`` est bien exporté par le
paquet ``users.database`` (sinon ``core.privacy.operations`` et ``users.credits``
échouent à l'import) et que les deux sites qui interrogeaient encore
``PRAGMA table_info`` — refusé par le driver de production — passent désormais
par le helper, sans jamais renvoyer ``None`` ni croire à une colonne absente.
"""

import importlib
import sqlite3

import pytest

from core.engagement.codes_promo import _assurer_table_codes_promo
from users.database import DatabaseError, colonnes_table
from users.database import __all__ as database_all
from users.paiements import lister_paiements_utilisateur


class _ConnexionFiltree:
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
    """Base sqlite3 réelle contenant les tables utilisées par ces tests."""
    chemin = tmp_path / "base_pragma.sqlite3"
    conn = sqlite3.connect(chemin)
    try:
        conn.execute(
            "CREATE TABLE utilisateurs ("
            "user_id INTEGER PRIMARY KEY, username TEXT, parrain_id INTEGER)"
        )
        conn.execute(
            """
            CREATE TABLE paiements_attente (
                id INTEGER PRIMARY KEY,
                user_id INTEGER,
                abonnement TEXT,
                montant INTEGER,
                statut TEXT,
                date_demande TEXT,
                date_validation TEXT,
                preuve_photo_id INTEGER,
                admin_id INTEGER,
                operateur TEXT,
                reference_externe TEXT,
                numero_expediteur TEXT
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
    return str(chemin)


def test_colonnes_table_est_exporte():
    assert "colonnes_table" in database_all
    assert callable(colonnes_table)


def test_modules_dependants_importables():
    for nom in ("core.privacy.operations", "users.credits"):
        assert importlib.import_module(nom) is not None


def test_lister_paiements_utilisateur_sans_pragma_table_info(base, monkeypatch):
    conn = sqlite3.connect(base)
    try:
        conn.execute(
            "INSERT INTO paiements_attente "
            "(user_id, abonnement, montant, statut, operateur, reference_externe, numero_expediteur) "
            "VALUES (1, 'premium', 5000, 'en_attente', 'airtel', 'REF-42', '0812345678')"
        )
        conn.commit()
    finally:
        conn.close()

    reelle = sqlite3.connect(base)
    filtree = _ConnexionFiltree(reelle, interdits=("PRAGMA table_info",))
    monkeypatch.setattr("users.paiements.get_connection", lambda: filtree)

    resultat = lister_paiements_utilisateur(1)

    assert resultat is not None
    assert len(resultat) == 1
    ligne = resultat[0]
    assert ligne["operateur"] == "airtel"
    assert ligne["reference_externe"] == "REF-42"
    assert ligne["numero_expediteur"] == "0812345678"


def test_assurer_table_codes_promo_ajoute_jours_premium(base, monkeypatch):
    conn = sqlite3.connect(base)
    try:
        conn.execute(
            """
            CREATE TABLE codes_promo (
                code TEXT PRIMARY KEY,
                type_reduction TEXT,
                valeur REAL,
                limite_utilisation INTEGER DEFAULT 0,
                deja_utilise INTEGER DEFAULT 0,
                date_creation TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()
    finally:
        conn.close()

    monkeypatch.setattr(
        "core.engagement.codes_promo.get_connection",
        lambda: sqlite3.connect(base),
    )

    _assurer_table_codes_promo()

    conn = sqlite3.connect(base)
    try:
        colonnes = {
            ligne[1]
            for ligne in conn.execute(
                "SELECT * FROM pragma_table_info('codes_promo')"
            ).fetchall()
        }
    finally:
        conn.close()
    assert "jours_premium" in colonnes


def test_colonnes_table_les_deux_voies_echouent(base):
    conn = sqlite3.connect(base)
    filtree = _ConnexionFiltree(conn, interdits=("table_info", "SELECT *"))
    try:
        with pytest.raises(DatabaseError):
            colonnes_table(filtree, "utilisateurs")
    finally:
        conn.close()
