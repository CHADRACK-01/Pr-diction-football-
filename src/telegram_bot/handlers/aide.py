"""Commandes de documentation et d'aide locales."""

from core.education.aide import (
    documenter_exemples_commandes,
    lister_faq,
    lister_termes_metier,
    rediger_tutoriel,
)


def enregistrer_aide_handlers(bot):
    """Enregistre uniquement des commandes de lecture accessibles aux usagers."""

    @bot.message_handler(commands=["aide"])
    def cmd_aide(message):
        bot.reply_to(
            message,
            "AIDE DU BOT\n\n/start : ouvrir le menu principal\n"
            "/faq : questions fréquentes\n/glossaire : termes métier\n"
            "/tutoriel : prise en main\n/exemples : exemples de commandes",
        )

    @bot.message_handler(commands=["faq"])
    def cmd_faq(message):
        faq = lister_faq()["faq"]
        contenu = "FAQ\n\n" + "\n\n".join(
            f"Q. {item['question']}\nR. {item['reponse']}" for item in faq
        )
        bot.reply_to(message, contenu[:4000])

    @bot.message_handler(commands=["glossaire"])
    def cmd_glossaire(message):
        termes = lister_termes_metier()["termes"]
        contenu = "GLOSSAIRE\n\n" + "\n\n".join(
            f"{terme.title()} : {definition}" for terme, definition in termes.items()
        )
        bot.reply_to(message, contenu[:4000])

    @bot.message_handler(commands=["tutoriel"])
    def cmd_tutoriel(message):
        etapes = rediger_tutoriel()["etapes"]
        bot.reply_to(message, "PRISE EN MAIN\n\n" + "\n".join(
            f"{index}. {etape}" for index, etape in enumerate(etapes, 1)
        ))

    @bot.message_handler(commands=["exemples"])
    def cmd_exemples(message):
        exemples = documenter_exemples_commandes()["exemples"]
        bot.reply_to(message, "EXEMPLES DE COMMANDES\n\n" + "\n".join(
            f"{commande} : {description}" for commande, description in exemples.items()
        ))
