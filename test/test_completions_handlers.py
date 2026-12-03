"""Régressions de la date Telegram dans la commande /daily."""

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import telebot

from telegram_bot import completions_handlers


@pytest.mark.parametrize(
    "date_message, date_attendue",
    [
        (1796341620, "2026-12-03"),
        (1796341620.0, "2026-12-03"),
        (0, "1970-01-01"),
        (1796254200, "2026-12-02"),
        (datetime(2026, 12, 3, tzinfo=timezone.utc), "2026-12-03"),
    ],
)
def test_daily_convertit_date_telegram(monkeypatch, date_message, date_attendue):
    bot = telebot.TeleBot("123456:TEST-TOKEN", threaded=False)
    bot.reply_to = Mock()
    bonus = Mock(return_value={"attribue": True, "xp": 10, "serie": 1})
    monkeypatch.setattr(completions_handlers, "bonus_connexion_quotidienne", bonus)
    completions_handlers.enregistrer_completions_handlers(bot)
    message = telebot.types.Message.de_json({
        "message_id": 1,
        "date": date_message if isinstance(date_message, (int, float)) else 1796341620,
        "chat": {"id": 42, "type": "private"},
        "from": {"id": 42, "is_bot": False, "first_name": "Test"},
        "text": "/daily",
    })
    message.date = date_message

    bot.process_new_messages([message])

    bonus.assert_called_once_with(42, date_attendue)
    bot.reply_to.assert_called_once()


@pytest.mark.parametrize("date_presente", [True, False])
def test_daily_sans_date_utilise_jour_utc(monkeypatch, date_presente):
    class HorlogeFixe(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is timezone.utc
            return cls(2026, 12, 3, 19, 47, tzinfo=tz)

    monkeypatch.setattr(completions_handlers, "datetime", HorlogeFixe)
    bot = telebot.TeleBot("123456:TEST-TOKEN", threaded=False)
    bot.reply_to = Mock()
    bonus = Mock(return_value={"attribue": False})
    monkeypatch.setattr(completions_handlers, "bonus_connexion_quotidienne", bonus)
    completions_handlers.enregistrer_completions_handlers(bot)
    message = SimpleNamespace(from_user=SimpleNamespace(id=42))
    if date_presente:
        message.date = None
    handler = next(h["function"] for h in bot.message_handlers if h["filters"].get("commands") == ["daily"])

    handler(message)

    bonus.assert_called_once_with(42, "2026-12-03")
    bot.reply_to.assert_called_once()


def test_bouton_bonus_redirige_vers_daily_avec_timestamp(monkeypatch):
    # Charger le point d'entrée dans le même ordre que l'application.
    __import__("telegram_bot.handlers")
    from telegram_bot import menu_commandes_handlers

    bot = telebot.TeleBot("123456:TEST-TOKEN", threaded=False)
    bot.reply_to = Mock()
    bonus = Mock(return_value={"attribue": True, "xp": 10, "serie": 1})
    monkeypatch.setattr(completions_handlers, "bonus_connexion_quotidienne", bonus)
    menu_commandes_handlers.enregistrer_menu_commandes_handlers(bot)
    completions_handlers.enregistrer_completions_handlers(bot)
    message = telebot.types.Message.de_json({
        "message_id": 1,
        "date": 1796341620,
        "chat": {"id": 42, "type": "private"},
        "from": {"id": 42, "is_bot": False, "first_name": "Test"},
        "text": "🎁 Bonus Quotidien",
    })

    bot.process_new_messages([message])

    bonus.assert_called_once_with(42, "2026-12-03")
    bot.reply_to.assert_called_once()