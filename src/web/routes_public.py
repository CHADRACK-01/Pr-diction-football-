"""Routes Flask publiques et webhook Telegram."""

import hmac
import os
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore

import telebot
from flask import request
from werkzeug.exceptions import RequestEntityTooLarge

from core.utils.logs import log_error, log_info, log_warning

# Chemin HTTP sur lequel Telegram doit déposer les mises à jour.
WEBHOOK_PATH = "/webhook"

# Ne jamais créer un thread par requête : le sémaphore ne laisse entrer que
# quatre traitements simultanés et chaque traitement attend son résultat.
_WEBHOOK_WORKERS = 4
_WEBHOOK_BODY_LIMIT = 1024 * 1024
_webhook_executor = ThreadPoolExecutor(max_workers=_WEBHOOK_WORKERS, thread_name_prefix="telegram-webhook")
_webhook_slots = BoundedSemaphore(_WEBHOOK_WORKERS)


def configurer_webhook(bot, url_webhook: str, secret_token: str = "") -> bool:
    """Déclare l'URL publique du webhook auprès de Telegram.

    Sans cette déclaration, Telegram n'envoie aucune mise à jour : /start reste
    muet côté utilisateur. L'opération est idempotente et ne lève jamais.
    """
    if not url_webhook:
        log_warning(
            message="URL publique absente : webhook Telegram non configuré",
            module="BOOT",
        )
        return False
    try:
        bot.set_webhook(url_webhook, secret_token=secret_token or None)
    except Exception as exc:
        log_error(
            message="Impossible de configurer le webhook Telegram",
            module="BOOT",
            extra={"url_webhook": url_webhook},
            exception=exc,
        )
        return False
    log_info(f"Webhook Telegram configuré : {url_webhook}", "BOOT")
    return True


def register_public_routes(app, *, bot, initialiser_bdd_si_necessaire):
    # Flask refuse un Content-Length supérieur avant de lire/cacher le corps.
    app.config["MAX_CONTENT_LENGTH"] = _WEBHOOK_BODY_LIMIT

    @app.route(WEBHOOK_PATH, methods=["POST"])
    def webhook():
        secret_attendu = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
        secret_recu = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not secret_attendu or not hmac.compare_digest(secret_attendu, secret_recu):
            log_warning(
                message="Webhook refusé : secret invalide ou absent",
                module="FLASK",
                extra={"ip": request.remote_addr},
            )
            return "Forbidden", 403

        # Surcharge explicitement renvoyée en 413. L'accès au corps n'a pas
        # encore eu lieu ; MAX_CONTENT_LENGTH est appliqué par Werkzeug.
        if request.content_length is not None and request.content_length > _WEBHOOK_BODY_LIMIT:
            return "Request entity too large", 413

        try:
            initialiser_bdd_si_necessaire()
        except Exception as exc:
            log_error("Initialisation DB impossible depuis le webhook", "FLASK", exception=exc)
            return "Service unavailable", 503

        try:
            payload = request.get_data(cache=False, as_text=True)
            update = telebot.types.Update.de_json(payload)
            if update is None:
                return "Invalid Telegram update", 400
        except RequestEntityTooLarge:
            return "Request entity too large", 413
        except Exception as exc:
            log_error("Erreur de parsing du webhook Telegram", "FLASK", exception=exc)
            return "Invalid Telegram update", 400

        if not _webhook_slots.acquire(blocking=False):
            return "Webhook capacity temporarily unavailable", 503
        try:
            future = _webhook_executor.submit(bot.process_new_updates, [update])
            try:
                future.result()
            except Exception as exc:
                log_error(message="Erreur update Telegram", module="FLASK", exception=exc)
                return "Webhook processing failed", 503
        except Exception as exc:
            log_error("Impossible de démarrer le traitement du webhook", "FLASK", exception=exc)
            return "Webhook processing unavailable", 503
        finally:
            _webhook_slots.release()
        return "OK", 200

    @app.route("/")
    def index():
        return "Bot operationnel !", 200

    @app.route("/health")
    def health():
        try:
            from users.database import db_fetchone

            if db_fetchone("SELECT 1"):
                return "✅ OK", 200
            return "❌ DB muette", 503
        except Exception as exc:
            log_error("Santé DB inaccessible", "FLASK", exception=exc)
            return "❌ DB inaccessible", 503
