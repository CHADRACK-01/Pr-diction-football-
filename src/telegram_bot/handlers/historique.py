from users import get_langue
from core.utils.logs import log_error, log_warning


def enregistrer_historique_handlers(bot):

    @bot.message_handler(func=lambda m: m.text == "📜 Historique")
    def handle_historique(message):
        user_id = message.from_user.id

        try:
            get_langue(user_id)
        except Exception as e:
            log_error(f"Impossible de récupérer la langue de {user_id}", "HISTORIQUE", exception=e)

        # resultats_pronostics ne conserve pas l'identifiant Telegram du
        # créateur d'une ligne. N'interroger ni afficher cette table sans
        # clé propriétaire : un historique global ne peut pas être présenté
        # comme personnel.
        log_warning(
            f"Historique personnel indisponible pour {user_id}: schéma sans user_id",
            "HISTORIQUE",
        )
        bot.reply_to(
            message,
            "📜 L'historique personnel est temporairement indisponible. "
            "Aucune donnée n'a été affichée.",
        )

    return handle_historique
