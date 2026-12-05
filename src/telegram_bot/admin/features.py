"""Interface admin de gestion du catalogue complet des fonctionnalités."""

from __future__ import annotations

from collections import Counter
from html import escape

import telebot

from core.administration.feature_flags import (
    activer_feature,
    desactiver_feature,
    lister_catalogue_complet,
)
from core.utils.logs import log_error, log_info
from users import est_administrateur

_PAGE_SIZE = 10


def _catalogue_ou_erreur():
    return lister_catalogue_complet()


def _clavier_accueil(catalogue):
    markup = telebot.types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        telebot.types.InlineKeyboardButton("📚 Toutes les fonctionnalités", callback_data="fm|a|0"),
    )
    groupes = sorted({item["groupe"] for item in catalogue.values()}, key=str.casefold)
    for index, groupe in enumerate(groupes):
        total = sum(1 for item in catalogue.values() if item["groupe"] == groupe)
        markup.add(
            telebot.types.InlineKeyboardButton(
                f"{groupe[:32]} ({total})", callback_data=f"fm|g|{index}|0"
            )
        )
    markup.add(telebot.types.InlineKeyboardButton("Fermer", callback_data="fm|x"))
    return markup


def afficher_gestionnaire_features(bot, chat_id, message_id=None):
    """Affiche l'accueil du gestionnaire; réservé aux admins par les appels."""
    catalogue = _catalogue_ou_erreur()
    statuts = Counter(item["statut_impl"] for item in catalogue.values())
    texte = (
        "<b>GESTION DES FONCTIONNALITÉS</b>\n\n"
        f"Catalogue chargé : <b>{len(catalogue)}</b> entrées\n"
        f"✅ Implémentées : {statuts.get('complete', 0)}  |  "
        f"🟡 Partielles : {statuts.get('partielle', 0)}  |  "
        f"🔴 À implanter : {statuts.get('a_implanter', 0)}\n\n"
        "Choisis une catégorie ou ouvre toute la liste. Le statut d’implémentation "
        "est distinct du flag d’activation admin. Activer un flag ne crée pas une "
        "fonctionnalité dont le code ou le fournisseur manque."
    )
    markup = _clavier_accueil(catalogue)
    if message_id is None:
        return bot.send_message(chat_id, texte, parse_mode="HTML", reply_markup=markup)
    return bot.edit_message_text(
        texte, chat_id, message_id, parse_mode="HTML", reply_markup=markup
    )


def _groupes(catalogue):
    return sorted({item["groupe"] for item in catalogue.values()}, key=str.casefold)


def _afficher_liste(bot, call, filtre_groupe=None, page=0):
    catalogue = _catalogue_ou_erreur()
    groupes = _groupes(catalogue)
    if filtre_groupe is not None:
        if filtre_groupe < 0 or filtre_groupe >= len(groupes):
            bot.answer_callback_query(call.id, "Catégorie inconnue", show_alert=True)
            return
        groupe = groupes[filtre_groupe]
        entrees = [x for x in catalogue.values() if x["groupe"] == groupe]
        retour = "fm|h"
        prefix_page = f"fm|g|{filtre_groupe}|"
        titre = f"<b>{escape(groupe)}</b>"
    else:
        entrees = list(catalogue.values())
        retour = "fm|h"
        prefix_page = "fm|a|"
        titre = "<b>TOUTES LES FONCTIONNALITÉS</b>"

    total_pages = max(1, (len(entrees) + _PAGE_SIZE - 1) // _PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    debut = page * _PAGE_SIZE
    visibles = entrees[debut:debut + _PAGE_SIZE]
    markup = telebot.types.InlineKeyboardMarkup(row_width=1)

    for item in visibles:
        if item["flag_configure"]:
            activation = "🟢" if item["actif"] else "⏸"
        else:
            activation = "⚪"
        implem = {"complete": "✅", "partielle": "🟡", "a_implanter": "🔴"}.get(
            item["statut_impl"], "❔"
        )
        libelle = f"{activation}{implem} {item['feature_id']}. {item['nom']}"
        markup.add(
            telebot.types.InlineKeyboardButton(
                libelle[:60],
                callback_data=f"fm|d|{item['feature_id']}|{filtre_groupe if filtre_groupe is not None else 'a'}|{page}",
            )
        )

    navigation = []
    if page > 0:
        navigation.append(
            telebot.types.InlineKeyboardButton("⬅️ Précédent", callback_data=prefix_page + str(page - 1))
        )
    if page + 1 < total_pages:
        navigation.append(
            telebot.types.InlineKeyboardButton("Suivant ➡️", callback_data=prefix_page + str(page + 1))
        )
    if navigation:
        markup.row(*navigation)
    markup.add(telebot.types.InlineKeyboardButton("↩️ Catégories", callback_data=retour))

    bot.edit_message_text(
        f"{titre}\nPage {page + 1}/{total_pages} — {len(entrees)} entrée(s)\n\n"
        "🟢 activée explicitement · ⏸ désactivée explicitement · ⚪ aucun flag configuré\n"
        "✅ complète · 🟡 partielle · 🔴 à implanter",
        call.message.chat.id,
        call.message.message_id,
        parse_mode="HTML",
        reply_markup=markup,
    )


def _afficher_detail(bot, call, feature_id, groupe_ref, page):
    catalogue = _catalogue_ou_erreur()
    item = catalogue.get(feature_id)
    if item is None:
        bot.answer_callback_query(call.id, "Fonctionnalité absente du catalogue", show_alert=True)
        return

    statut_impl = {
        "complete": "✅ Complète (vérifiée dans le code)",
        "partielle": "🟡 Partielle (vérifiée dans le code)",
        "a_implanter": "🔴 À implanter",
    }.get(item["statut_impl"], "❔ Statut inconnu")
    statut_flag = (
        ("Activée par l’administration" if item["actif"] else "Désactivée par l’administration")
        if item["flag_configure"] else "Aucun flag admin enregistré"
    )
    nom = escape(str(item["nom"]))
    groupe = escape(str(item["groupe"]))
    texte = (
        f"<b>FICHE FONCTIONNALITÉ #{escape(feature_id)}</b>\n\n"
        f"<b>Nom :</b> {nom}\n"
        f"<b>Catégorie :</b> {groupe}\n"
        f"<b>État d’implémentation :</b> {statut_impl}\n"
        f"<b>Flag admin :</b> {statut_flag}\n"
    )
    if item.get("module_impl") or item.get("fonction_impl"):
        module = escape(str(item.get("module_impl") or "inconnu"))
        fonction = escape(str(item.get("fonction_impl") or "inconnue"))
        texte += f"<b>Code :</b> <code>{module}.{fonction}</code>\n"
    dependances = item.get("dependances") or []
    if dependances:
        texte += f"<b>Dépendances :</b> {escape(', '.join(map(str, dependances)))}\n"
    if item.get("note_impl"):
        texte += f"<b>Note technique :</b> {escape(str(item['note_impl']))}\n"
    texte += (
        "\nℹ️ Le flag est persisté par fonctionnalité. Son effet d’exécution "
        "s’applique aux parcours qui vérifient ce flag."
    )
    if item["proprietaire"]:
        texte += f"<b>Dernier auteur enregistré :</b> {escape(str(item['proprietaire']))}\n"
    if item["date_creation"]:
        texte += f"<b>Flag créé :</b> {escape(str(item['date_creation']))}\n"
    if item["statut_impl"] == "a_implanter":
        texte += (
            "\n⚠️ Le flag peut être activé, mais la fonctionnalité restera indisponible "
            "tant que son implémentation et ses dépendances ne seront pas prêtes."
        )

    markup = telebot.types.InlineKeyboardMarkup(row_width=2)
    if item["actif"]:
        markup.add(
            telebot.types.InlineKeyboardButton(
                "⏸ Désactiver", callback_data=f"fm|t|{feature_id}|0|{groupe_ref}|{page}"
            )
        )
    else:
        markup.add(
            telebot.types.InlineKeyboardButton(
                "🟢 Activer", callback_data=f"fm|t|{feature_id}|1|{groupe_ref}|{page}"
            )
        )
    markup.add(
        telebot.types.InlineKeyboardButton(
            "↩️ Retour à la liste",
            callback_data=(f"fm|a|{page}" if groupe_ref == "a" else f"fm|g|{groupe_ref}|{page}"),
        ),
        telebot.types.InlineKeyboardButton("Catégories", callback_data="fm|h"),
    )
    bot.edit_message_text(
        texte,
        call.message.chat.id,
        call.message.message_id,
        parse_mode="HTML",
        reply_markup=markup,
    )


def enregistrer_gestion_features_handlers(bot):
    """Enregistre les callbacks fm|*; chaque callback revérifie l'admin."""

    @bot.callback_query_handler(func=lambda call: bool(call.data and call.data.startswith("fm|")))
    def callback_gestion_features(call):
        try:
            if not est_administrateur(call.from_user.id):
                bot.answer_callback_query(call.id, "Accès administrateur requis", show_alert=True)
                return
        except Exception as exc:
            log_error("Vérification admin impossible pour le catalogue", "FEATURE_FLAGS", exception=exc)
            bot.answer_callback_query(call.id, "Vérification impossible", show_alert=True)
            return

        try:
            bot.answer_callback_query(call.id)
            parties = call.data.split("|")
            action = parties[1]
            if action == "x":
                bot.delete_message(call.message.chat.id, call.message.message_id)
            elif action == "h":
                afficher_gestionnaire_features(bot, call.message.chat.id, call.message.message_id)
            elif action == "a":
                _afficher_liste(bot, call, page=int(parties[2]))
            elif action == "g":
                _afficher_liste(bot, call, filtre_groupe=int(parties[2]), page=int(parties[3]))
            elif action == "d":
                _afficher_detail(bot, call, parties[2], parties[3], int(parties[4]))
            elif action == "t":
                feature_id, valeur = parties[2], parties[3]
                actif = valeur == "1"
                if valeur not in {"0", "1"}:
                    bot.answer_callback_query(call.id, "Action invalide", show_alert=True)
                    return
                succes = (
                    activer_feature(feature_id, auteur_id=call.from_user.id)
                    if actif else desactiver_feature(feature_id, auteur_id=call.from_user.id)
                )
                if not succes:
                    bot.answer_callback_query(
                        call.id, "Échec d’enregistrement; état inchangé", show_alert=True
                    )
                    return
                log_info(
                    "Flag de fonctionnalité modifié",
                    "FEATURE_FLAGS",
                    user_context={"user_id": call.from_user.id},
                    extra={"feature_id": feature_id, "actif": actif},
                )
                _afficher_detail(bot, call, feature_id, parties[4], int(parties[5]))
            else:
                bot.answer_callback_query(call.id, "Action inconnue", show_alert=True)
        except (ValueError, IndexError, KeyError):
            bot.answer_callback_query(call.id, "Commande de menu invalide", show_alert=True)
        except Exception as exc:
            log_error(
                "Erreur du gestionnaire des fonctionnalités",
                "FEATURE_FLAGS",
                user_context={"user_id": call.from_user.id},
                exception=exc,
            )
            try:
                bot.answer_callback_query(call.id, "Erreur de chargement", show_alert=True)
            except Exception:
                pass

    @bot.message_handler(commands=["features"])
    def commande_features(message):
        try:
            if not est_administrateur(message.from_user.id):
                bot.reply_to(message, "⛔ Accès administrateur requis.")
                return
            afficher_gestionnaire_features(bot, message.chat.id)
        except Exception as exc:
            log_error(
                "Impossible d'afficher le gestionnaire des fonctionnalités",
                "FEATURE_FLAGS",
                user_context={"user_id": message.from_user.id},
                exception=exc,
            )
            bot.reply_to(message, "❌ Catalogue indisponible. Réessaie plus tard.")


__all__ = ["afficher_gestionnaire_features", "enregistrer_gestion_features_handlers"]
