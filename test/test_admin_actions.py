"""Tests des actions admin texte : les sessions doivent passer par _verifier_admin_session.

Aucune base ni service réel n'est touché : users.admin.est_administrateur et les
_traiter_* sont monkeypatchés au niveau module.
"""

import pytest

from telegram_bot.admin import actions
from telegram_bot.admin.actions import ADMIN_SESSIONS, executer_action_bas


class _FakeUser:
    def __init__(self, user_id=123, first_name="Admin", username="admin"):
        self.id = user_id
        self.first_name = first_name
        self.username = username


class _FakeChat:
    def __init__(self, chat_id=999):
        self.id = chat_id


class _FakeMessage:
    def __init__(self, user_id=123, chat_id=999, text=""):
        self.from_user = _FakeUser(user_id)
        self.chat = _FakeChat(chat_id)
        self.text = text
        self.message_id = 1


class _FakeBot:
    """Faux bot qui capture les callbacks passés à register_next_step_handler."""

    def __init__(self):
        self.sent = []
        self.handlers = []

    def send_message(self, chat_id, text, **kwargs):
        self.sent.append((chat_id, text, kwargs))
        return _FakeMessage(chat_id=chat_id)

    def register_next_step_handler(self, message, callback):
        self.handlers.append(callback)

    def reply_to(self, message, text, **kwargs):
        self.sent.append((message.chat.id, text, kwargs))


@pytest.fixture(autouse=True)
def _clean_sessions():
    ADMIN_SESSIONS.clear()
    yield
    ADMIN_SESSIONS.clear()


@pytest.mark.parametrize(
    "texte, handler_name",
    [
        ("➕ Ajouter Premium", "_traiter_add_premium"),
        ("➖ Retirer Premium", "_traiter_remove_premium"),
        ("Gen custom", "_traiter_gen_custom"),
        ("Prix Stars", "_traiter_param"),
    ],
)
def test_session_admin_revoquee_ne_traite_pas(monkeypatch, texte, handler_name):
    """Un admin révoqué entre l'ouverture de la session et la réponse ne doit plus agir."""
    monkeypatch.setattr("users.admin.est_administrateur", lambda user_id: False)

    appels = []
    monkeypatch.setattr(
        actions,
        handler_name,
        lambda bot, message, sessions: appels.append((bot, message, sessions)),
    )

    bot = _FakeBot()
    message = _FakeMessage(user_id=123, chat_id=999)
    user_id = 123

    executer_action_bas(bot, message, texte, user_id)

    assert user_id in ADMIN_SESSIONS
    assert len(bot.handlers) == 1

    callback = bot.handlers[0]
    callback(message)

    assert appels == []
    assert user_id not in ADMIN_SESSIONS


def test_add_premium_admin_autorise_delegue(monkeypatch):
    """Un admin toujours valide délègue à _traiter_add_premium avec (bot, message, ADMIN_SESSIONS)."""
    monkeypatch.setattr("users.admin.est_administrateur", lambda user_id: True)

    appels = []
    monkeypatch.setattr(
        actions,
        "_traiter_add_premium",
        lambda bot, message, sessions: appels.append((bot, message, sessions)),
    )

    bot = _FakeBot()
    message = _FakeMessage(user_id=123, chat_id=999)
    user_id = 123

    executer_action_bas(bot, message, "➕ Ajouter Premium", user_id)
    callback = bot.handlers[0]
    callback(message)

    assert len(appels) == 1
    appel_bot, appel_message, appel_sessions = appels[0]
    assert appel_bot is bot
    assert appel_message is message
    assert appel_sessions is ADMIN_SESSIONS


def test_param_admin_autorise_delegue(monkeypatch):
    """Le chemin texte 'Prix Stars' délègue à _traiter_param avec (bot, message, ADMIN_SESSIONS)."""
    monkeypatch.setattr("users.admin.est_administrateur", lambda user_id: True)

    appels = []
    monkeypatch.setattr(
        actions,
        "_traiter_param",
        lambda bot, message, sessions: appels.append((bot, message, sessions)),
    )

    bot = _FakeBot()
    message = _FakeMessage(user_id=123, chat_id=999)
    user_id = 123

    executer_action_bas(bot, message, "Prix Stars", user_id)
    callback = bot.handlers[0]
    callback(message)

    assert len(appels) == 1
    appel_bot, appel_message, appel_sessions = appels[0]
    assert appel_bot is bot
    assert appel_message is message
    assert appel_sessions is ADMIN_SESSIONS
