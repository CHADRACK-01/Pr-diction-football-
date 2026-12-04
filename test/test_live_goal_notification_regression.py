"""Régressions des notifications live et de leur déduplication persistante."""

import sqlite3

import pytest

from core.adaptateurs.base import _resultat
from core.administration import alertes_live


class Fournisseur:
    def __init__(self, score=(1, 0), succes=True):
        self.score = score
        self.succes = succes

    def get_matchs_live(self):
        if not self.succes:
            return _resultat(False, None, "indisponible")
        home, away = self.score
        return _resultat(True, [{
            "fixture": {"id": 77, "status": {"short": "LIVE"}},
            "teams": {"home": {"name": "A <B>"}, "away": {"name": "Club"}},
            "goals": {"home": home, "away": away},
        }])


class Bot:
    def __init__(self, fail_first=False):
        self.messages = []
        self.fail_first = fail_first

    def send_message(self, user_id, text, parse_mode=None):
        if self.fail_first:
            self.fail_first = False
            raise RuntimeError("Telegram indisponible")
        self.messages.append((user_id, text, parse_mode))


class ConnexionPersistante(sqlite3.Connection):
    def close(self):
        # En production la connexion sera recréée au prochain passage;
        # conserver le même handle reproduit la base durable du test.
        pass


@pytest.fixture
def stockage(monkeypatch):
    conn = sqlite3.connect(":memory:", factory=ConnexionPersistante)
    # Simule une connexion durable entre les appels de vérification.
    monkeypatch.setattr(alertes_live, "get_connection", lambda: conn)
    monkeypatch.setattr(alertes_live, "get_utilisateurs_notifies", lambda: [101, 202])
    yield conn
    conn.close()


def test_but_nouveau_envoye_une_fois_par_utilisateur(stockage):
    bot = Bot()
    fournisseur = Fournisseur((1, 0))

    assert alertes_live.verifier_buts_live(bot, fournisseur) == 2
    assert len(bot.messages) == 2
    assert all(message[2] == "HTML" for message in bot.messages)
    assert all("&lt;B&gt;" in message[1] for message in bot.messages)


def test_repetition_du_score_ne_renvoie_pas_de_doublon(stockage):
    bot = Bot()
    fournisseur = Fournisseur((1, 0))

    assert alertes_live.verifier_buts_live(bot, fournisseur) == 2
    assert alertes_live.verifier_buts_live(bot, fournisseur) == 0
    assert len(bot.messages) == 2


def test_echec_telegram_garde_la_possibilite_de_reprise(stockage):
    bot = Bot(fail_first=True)
    fournisseur = Fournisseur((1, 0))

    assert alertes_live.verifier_buts_live(bot, fournisseur) == 1
    assert len(bot.messages) == 1
    assert alertes_live.verifier_buts_live(bot, fournisseur) == 1
    assert len(bot.messages) == 2
    assert sorted(message[0] for message in bot.messages) == [101, 202]
