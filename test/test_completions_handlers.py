"""Régressions : /daily et /roue doivent utiliser la date de Kinshasa."""

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

from telegram_bot import completions_handlers


class FauxBot:
    """Bot minimal qui enregistre les handlers et capture les réponses."""

    def __init__(self):
        self.handlers = {}
        self.callback_handlers = []
        self.reponses = []

    def message_handler(self, commands=None, **kwargs):
        def decorateur(fonction):
            for commande in commands or []:
                self.handlers[commande] = fonction
            return fonction

        return decorateur

    def callback_query_handler(self, func=None, **kwargs):
        def decorateur(fonction):
            self.callback_handlers.append(fonction)
            return fonction

        return decorateur

    def reply_to(self, message, texte, **kwargs):
        self.reponses.append(texte)


def test_date_jour_kinshasa_utilise_le_fuseau_local(monkeypatch):
    class HorlogeFixe(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is completions_handlers.TZ_KINSHASA
            return cls(2026, 12, 3, 23, 30, tzinfo=tz)

    monkeypatch.setattr(completions_handlers, "datetime", HorlogeFixe)

    assert completions_handlers.TZ_KINSHASA.utcoffset(None) == timedelta(hours=1)
    assert completions_handlers._date_jour_kinshasa() == "2026-12-03"


def test_daily_avec_timestamp_int_ne_leve_pas_d_exception(monkeypatch):
    date_fixe = "2026-12-03"
    monkeypatch.setattr(completions_handlers, "_date_jour_kinshasa", lambda: date_fixe)
    bonus = Mock(return_value={"attribue": True, "xp": 10, "serie": 1})
    monkeypatch.setattr(completions_handlers, "bonus_connexion_quotidienne", bonus)

    bot = FauxBot()
    completions_handlers.enregistrer_completions_handlers(bot)
    message = SimpleNamespace(from_user=SimpleNamespace(id=42), date=1700000000)

    bot.handlers["daily"](message)

    bonus.assert_called_once_with(42, date_fixe)
    assert bot.reponses


def test_roue_avec_timestamp_int_ne_leve_pas_d_exception(monkeypatch):
    date_fixe = "2026-12-03"
    monkeypatch.setattr(completions_handlers, "_date_jour_kinshasa", lambda: date_fixe)
    roue = Mock(return_value={"attribue": True, "gain": "10 XP"})
    monkeypatch.setattr(completions_handlers, "tourner_roue", roue)

    bot = FauxBot()
    completions_handlers.enregistrer_completions_handlers(bot)
    message = SimpleNamespace(from_user=SimpleNamespace(id=42), date=1700000000)

    bot.handlers["roue"](message)

    roue.assert_called_once_with(42, date_fixe)
    assert bot.reponses
