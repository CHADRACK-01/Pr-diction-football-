"""Test de démarrage du bot.

Ce test importe l'application complète en MODE_TEST avec une configuration
minimale et échoue si un module (ou une fonction importée au chargement) ne
peut pas être résolu. Il protège contre les régressions d'import liées aux
réorganisations de paquets.
"""

import importlib
import os
import sys

# Configuration minimale, forcée AVANT tout import de l'application.
os.environ["MODE_TEST"] = "true"
os.environ["TELEGRAM_TOKEN"] = "123456:TEST-TOKEN"
os.environ["TURSO_URL"] = "http://test.turso.invalid"
os.environ["TURSO_TOKEN"] = "test-token"
os.environ["ADMIN_ID"] = "1"
os.environ["CANAL_ID"] = "@test"


def test_import_application_complet():
    """L'application et l'ensemble de ses handlers doivent se charger."""
    # On force un rechargement pour que ``config`` lise la configuration
    # ci-dessus même s'il a déjà été importé pendant la collecte.
    sys.modules.pop("app", None)
    sys.modules.pop("config", None)

    application = importlib.import_module("app")

    assert application is not None
    assert hasattr(application, "app"), "L'instance Flask 'app' est absente"
    assert hasattr(application, "bot"), "L'instance TeleBot 'bot' est absente"


def test_import_modules_handlers():
    """Chaque module de handlers doit être importable individuellement."""
    modules = [
        "telegram_bot.handlers",
        "telegram_bot.admin_handlers",
        "telegram_bot.premium_handlers",
        "telegram_bot.completions_handlers",
        "telegram_bot.consultation_handlers",
        "telegram_bot.ai_dev_handlers",
    ]
    for nom in modules:
        importlib.import_module(nom)
