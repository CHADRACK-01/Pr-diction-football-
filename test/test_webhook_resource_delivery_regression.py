import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from web import routes_public  # noqa: E402


SECRET = "test-webhook-secret"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", SECRET)
    app = Flask(__name__)
    app.testing = True
    bot = Mock()
    routes_public.register_public_routes(
        app, bot=bot, initialiser_bdd_si_necessaire=Mock()
    )
    return app.test_client(), bot


def post(client, data=b'{"update_id":1,"message":{"message_id":1,"date":1,"chat":{"id":1,"type":"private"},"text":"hello"}}'):
    return client.post(
        "/webhook",
        data=data,
        content_type="application/json",
        headers={"X-Telegram-Bot-Api-Secret-Token": SECRET},
    )


def test_oversized_body_rejected_before_read(client, monkeypatch):
    flask_client, bot = client
    read_body = Mock(side_effect=AssertionError("body must not be read"))
    monkeypatch.setattr("werkzeug.wrappers.Request.get_data", read_body)
    response = post(flask_client, b"x" * (routes_public._WEBHOOK_BODY_LIMIT + 1))
    assert response.status_code == 413
    read_body.assert_not_called()
    bot.process_new_updates.assert_not_called()


def test_malformed_and_invalid_updates_are_non_2xx(client, monkeypatch):
    flask_client, bot = client
    malformed = post(flask_client, b"{")
    assert malformed.status_code == 400
    monkeypatch.setattr(routes_public.telebot.types.Update, "de_json", lambda payload: None)
    invalid = post(flask_client, b"{}")
    assert invalid.status_code == 400
    bot.process_new_updates.assert_not_called()


def test_transient_processing_failure_is_retryable(client):
    flask_client, bot = client
    bot.process_new_updates.side_effect = RuntimeError("temporary failure")
    response = post(flask_client)
    assert response.status_code == 503


def test_saturation_is_retryable_without_processing(client, monkeypatch):
    flask_client, bot = client
    monkeypatch.setattr(routes_public, "_webhook_slots", Mock(acquire=Mock(return_value=False)))
    response = post(flask_client)
    assert response.status_code == 503
    bot.process_new_updates.assert_not_called()


def test_valid_update_is_processed_and_acknowledged(client):
    flask_client, bot = client
    response = post(flask_client)
    assert response.status_code == 200
    bot.process_new_updates.assert_called_once()
    assert len(bot.process_new_updates.call_args.args[0]) == 1
