"""Parcours Telegram de consentement et demande d'effacement personnel."""

from core.acces_donnees import verifier_acces_donnees
from core.privacy.operations import (
    consentement_valide,
    effacer_donnees_utilisateur,
    exporter_donnees_utilisateur,
    recueillir_consentement,
)
from core.utils.logs import log_error

_COMMANDES_SANS_CONSENTEMENT = {
    "start", "help", "confidentialite", "consentement",
    "effacer_mes_donnees", "exporter_mes_donnees",
}


def creer_clavier_consentement():
    import telebot

    clavier = telebot.types.InlineKeyboardMarkup(row_width=1)
    clavier.add(
        telebot.types.InlineKeyboardButton("J'accepte le stockage décrit", callback_data="privacy:accept"),
        telebot.types.InlineKeyboardButton("Je refuse", callback_data="privacy:reject"),
    )
    return clavier


def enregistrer_confidentialite_handlers(bot):
    """Enregistre le garde-fou avant les handlers métier dans l'ordre global."""

    def consentement_requis(message):
        if not getattr(message, "from_user", None):
            return False
        texte = (getattr(message, "text", "") or "").strip()
        commande = texte.split(maxsplit=1)[0].split("@", 1)[0].lstrip("/").lower() if texte.startswith("/") else ""
        if commande in _COMMANDES_SANS_CONSENTEMENT:
            return False
        return not consentement_valide(message.from_user.id)

    @bot.message_handler(commands=["confidentialite", "consentement"])
    def afficher_consentement(message):
        bot.reply_to(
            message,
            "CONFIDENTIALITÉ ET CONSENTEMENT\n\n"
            "Le bot enregistre un identifiant Telegram et, selon les fonctions utilisées, un nom public, "
            "un nom d'affichage, la langue, les préférences, les demandes de paiement et des données de support. "
            "Ces informations servent au compte, aux fonctionnalités et à leur sécurité. Telegram et les "
            "fournisseurs de paiement/données concernés peuvent traiter leurs propres copies.\n\n"
            "Accepter autorise le stockage nécessaire au fonctionnement dans la base du bot. Refuser bloque "
            "les fonctions qui nécessitent ce stockage. /effacer_mes_donnees permet de demander l'effacement "
            "des entrées connues dans la base du bot. Journaux, sauvegardes et copies de tiers peuvent avoir "
            "des cycles distincts.",
            reply_markup=creer_clavier_consentement(),
        )

    @bot.callback_query_handler(func=lambda call: call.data in {"privacy:accept", "privacy:reject"})
    def traiter_choix_consentement(call):
        accepte = call.data == "privacy:accept"
        resultat = recueillir_consentement(call.from_user.id, accepte)
        bot.answer_callback_query(call.id, "Choix enregistré" if resultat["succes"] else "Enregistrement impossible")
        texte = (
            "Merci. Accord enregistré. Utilisez /start pour ouvrir le menu."
            if accepte
            else "Refus enregistré. Les fonctions avec stockage sont bloquées. Si vous aviez déjà un compte, "
            "utilisez /effacer_mes_donnees pour demander la suppression des entrées de la base du bot."
        )
        bot.send_message(call.message.chat.id, texte if resultat["succes"] else "Impossible d'enregistrer votre choix. Réessayez plus tard.")

    @bot.message_handler(commands=["effacer_mes_donnees"])
    def demander_effacement(message):
        import telebot

        clavier = telebot.types.InlineKeyboardMarkup(row_width=1)
        clavier.add(
            telebot.types.InlineKeyboardButton("Confirmer l'effacement", callback_data="privacy:erase"),
            telebot.types.InlineKeyboardButton("Annuler", callback_data="privacy:cancel"),
        )
        bot.reply_to(
            message,
            "Cette action supprimera les enregistrements associés à votre identifiant dans les tables connues "
            "de la base du bot. Elle est irréversible. Elle n'efface pas les journaux déjà écrits, sauvegardes "
            "ni copies de Telegram ou de fournisseurs externes. Confirmez-vous ?",
            reply_markup=clavier,
        )

    @bot.message_handler(commands=["exporter_mes_donnees"])
    def exporter_mes_donnees(message):
        import io
        import json

        if getattr(getattr(message, "chat", None), "type", None) != "private":
            bot.reply_to(message, "Pour protéger vos données, utilisez /exporter_mes_donnees dans une conversation privée avec le bot.")
            return
        user_id = message.from_user.id
        resultat = exporter_donnees_utilisateur(user_id, principal_id=user_id)
        if not resultat.get("succes"):
            log_error("Export personnel indisponible", "PRIVACY")
            bot.reply_to(message, "Impossible de préparer votre export pour le moment. Réessayez plus tard.")
            return
        contenu = json.dumps(resultat, ensure_ascii=False, indent=2, default=str).encode("utf-8")
        if len(contenu) > 1_000_000:
            bot.reply_to(message, "L’export dépasse la taille autorisée. Contactez l’administration pour obtenir de l’aide.")
            return
        document = io.BytesIO(contenu)
        document.name = "export_personnel.json"
        try:
            bot.send_document(
                message.chat.id,
                document,
                caption="Export des données connues dans la base du bot. Les limites sont détaillées dans le fichier.",
            )
        except Exception as exc:
            log_error("Envoi de l'export personnel impossible", "PRIVACY", exception=exc)
            bot.reply_to(message, "Impossible d’envoyer l’export pour le moment. Réessayez plus tard.")

    @bot.callback_query_handler(func=lambda call: call.data in {"privacy:erase", "privacy:cancel"})
    def confirmer_effacement(call):
        if call.data == "privacy:cancel":
            bot.answer_callback_query(call.id, "Effacement annulé")
            bot.send_message(call.message.chat.id, "Aucune suppression effectuée.")
            return
        user_id = call.from_user.id
        if not verifier_acces_donnees(
            user_id, "donnees_utilisateur", "delete", user_id
        ).get("autorise"):
            bot.answer_callback_query(call.id, "Accès refusé", show_alert=True)
            return
        resultat = effacer_donnees_utilisateur(user_id, confirmer=True)
        bot.answer_callback_query(call.id, "Effacement terminé" if resultat["succes"] else "Effacement impossible")
        if resultat["succes"]:
            bot.send_message(call.message.chat.id, "Les enregistrements DB connus ont été supprimés. " + resultat["avertissement"])
        else:
            bot.send_message(call.message.chat.id, "L'effacement n'a pas pu être confirmé; aucune réussite n'est annoncée. Réessayez plus tard.")

    @bot.callback_query_handler(
        func=lambda call: call.data not in {
            "privacy:accept", "privacy:reject", "privacy:erase", "privacy:cancel"
        } and not consentement_valide(call.from_user.id)
    )
    def bloquer_callback_sans_consentement(call):
        bot.answer_callback_query(call.id, "Consultez /confidentialite avant d'utiliser le bot.", show_alert=True)

    @bot.message_handler(func=consentement_requis)
    def bloquer_sans_consentement(message):
        bot.reply_to(message, "Pour utiliser les fonctions qui stockent des données, consultez /confidentialite et choisissez votre option.")
