# telegram_bot/payment_handlers.py
"""
Gestion des paiements (Stars + Mobile Money + Codes).
- Intégration des devises multiples (Fonctionnalité 416)
- Vérification manuelle simplifiée (Numéro + Référence + Preuve) (Fonctionnalité 31)
"""

import time
import os
import threading
import telebot
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from users.credits import crediter_premium
from users.paiements import reouvrir_demande, liberer_code
from users import (
    get_langue, set_premium, ajouter_jours_premium,
    creer_demande_paiement, utiliser_code,
    est_administrateur, get_user_info, get_tous_admins,
    valider_demande, get_demande, refuser_demande,
)
from core.payments import ABONNEMENTS, envoyer_facture
from core.devises import formater_prix
from core.translations import get_text
from core.utils.logs import log_info, log_error, log_warning
from config import TAUX_CDF_PAR_STAR, ADMIN_ID

OPERATEURS_MOBILE = {
    "airtel": ("Airtel Money", "AIRTEL_RECEIVER_NUMBER"),
    "m-pesa": ("M-Pesa", "MPESA_RECEIVER_NUMBER"),
    "orange": ("Orange Money", "ORANGE_RECEIVER_NUMBER"),
}


def _lire_destinations_mobile():
    """Lit les numéros de réception sans conserver de coordonnées dans le code."""
    try:
        destinations = {code: os.environ.get(env_name, "").strip() for code, (_, env_name) in OPERATEURS_MOBILE.items()}
        return {
            code: (value if len(value) <= 32 and all(c.isdigit() or c in "+ -()" for c in value) else "")
            for code, value in destinations.items()
        }
    except Exception as exc:
        log_error("Lecture des destinations Mobile Money impossible", "PAIEMENT", exception=exc)
        return {}

PAIEMENT_SESSIONS = {}
_PAIEMENT_LOCK = threading.Lock()
PAIEMENT_TTL_SEC = 1800


def _get_contexte_user(message_or_user, chat_id=None):
    user = getattr(message_or_user, "from_user", message_or_user)
    if chat_id:
        cid = chat_id
    elif hasattr(message_or_user, "chat"):
        cid = message_or_user.chat.id
    else:
        cid = user.id

    return {
        "user_id": user.id,
        "user_name": getattr(user, "first_name", "") or "",
        "username": getattr(user, "username", "") or "",
        "chat_id": cid,
    }


def _nettoyer_sessions_paiement():
    maintenant = time.time()
    with _PAIEMENT_LOCK:
        expires = [
            uid for uid, data in PAIEMENT_SESSIONS.items()
            if maintenant - data.get("ts", 0) > PAIEMENT_TTL_SEC
        ]
        for uid in expires:
            del PAIEMENT_SESSIONS[uid]


def _set_session_paiement(user_id, abo_key):
    with _PAIEMENT_LOCK:
        PAIEMENT_SESSIONS[user_id] = {"abo": abo_key, "ts": time.time()}


def _get_session_paiement(user_id):
    _nettoyer_sessions_paiement()
    with _PAIEMENT_LOCK:
        data = PAIEMENT_SESSIONS.get(user_id)
        return data if data else None


def _pop_session_paiement(user_id):
    with _PAIEMENT_LOCK:
        PAIEMENT_SESSIONS.pop(user_id, None)


def _jours_pour_abo(abo_key):
    from core.paiement_validation import valider_abonnement
    _, abo = valider_abonnement(abo_key)
    return abo["duree_jours"]


def _montant_cdf(abo_key):
    from core.paiement_validation import valider_abonnement
    _, abo = valider_abonnement(abo_key)
    return int(abo["prix_stars"]) * TAUX_CDF_PAR_STAR


def enregistrer_payment_handlers(bot):

    # =========================================================
    # CHOIX DU MODE DE PAIEMENT
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data.startswith("pay|"))
    def traiter_choix_paiement(call):
        user_id = call.from_user.id
        langue = get_langue(user_id)
        ctx = _get_contexte_user(call.from_user, call.message.chat.id)
        action = call.data.split("|", 1)[1] if "|" in call.data else ""

        log_info(f"Choix paiement : {action}", "PAIEMENT", user_context=ctx)

        try:
            bot.answer_callback_query(call.id, "OK")
        except Exception as e:
            log_warning(f"Impossible de répondre au callback", "PAIEMENT", exception=e)

        try:
            if action == "stars":
                markup = telebot.types.InlineKeyboardMarkup(row_width=1)
                for key, abo in ABONNEMENTS.items():
                    markup.add(telebot.types.InlineKeyboardButton(
                        f"{abo['nom']} - {abo['prix_stars']} Stars",
                        callback_data=f"buy|{key}",
                    ))
                bot.send_message(call.message.chat.id, get_text("premium_titre", langue), reply_markup=markup)

            elif action == "mobile":
                markup = telebot.types.InlineKeyboardMarkup(row_width=1)
                for key, abo in ABONNEMENTS.items():
                    montant = _montant_cdf(key)
                    prix_str = f"{formater_prix(montant, 'CDF')} / {formater_prix(montant, 'USD')}"
                    markup.add(telebot.types.InlineKeyboardButton(
                        f"{abo['nom']} - {prix_str}",
                        callback_data=f"paym|{key}",
                    ))
                bot.send_message(
                    call.message.chat.id,
                    "📱 <b>MOBILE MONEY</b>\n\nChoisis ton abonnement :",
                    reply_markup=markup,
                    parse_mode="HTML",
                )

            elif action == "code":
                msg = bot.send_message(
                    call.message.chat.id,
                    get_text("pay_code_titre", langue) + "\n\nTape /annuler pour annuler.",
                )
                bot.register_next_step_handler(msg, _traiter_code)

        except Exception as e:
            log_error(f"Erreur lors du choix de paiement ({action})", "PAIEMENT", user_context=ctx, exception=e)
            try:
                bot.send_message(call.message.chat.id, "❌ Une erreur est survenue.")
            except Exception:
                pass

    # =========================================================
    # CHOIX ABONNEMENT MOBILE MONEY
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data.startswith("paym|"))
    def traiter_abo_mobile(call):
        user_id = call.from_user.id
        langue = get_langue(user_id)
        ctx = _get_contexte_user(call.from_user, call.message.chat.id)
        abo_key = call.data.split("|", 1)[1]

        if abo_key not in ABONNEMENTS:
            try:
                bot.answer_callback_query(call.id, "Inconnu")
            except Exception as e:
                log_warning("Impossible de répondre au callback paiement inconnu", "PAIEMENT", exception=e)
            return

        _set_session_paiement(user_id, abo_key)
        abo = ABONNEMENTS[abo_key]
        montant_cdf = _montant_cdf(abo_key)

        try:
            bot.answer_callback_query(call.id, "OK")
        except Exception:
            pass

        # Affichage multi-devises (Fonctionnalité 416)
        texte = f"📱 <b>PAIEMENT MOBILE MONEY</b>\n\n"
        texte += f"Abonnement : <b>{abo['nom']}</b>\n\n"
        texte += f"💰 <b>Montant à payer :</b>\n"
        texte += f"• En CDF : {formater_prix(montant_cdf, 'CDF')}\n"
        texte += f"• En USD : {formater_prix(montant_cdf, 'USD')}\n"
        texte += f"• En EUR : {formater_prix(montant_cdf, 'EUR')}\n\n"
        texte += "👇 <b>Destinataires configurés :</b>\n\n"
        destinations = _lire_destinations_mobile()
        for code, (nom, _) in OPERATEURS_MOBILE.items():
            numero = destinations.get(code, "")
            numero_sure = _echapper_champ_admin(numero, 32) if numero else "indisponible"
            texte += f"📱 {nom} : <code>{numero_sure}</code>\n"

        markup = telebot.types.InlineKeyboardMarkup()
        markup.add(telebot.types.InlineKeyboardButton(
            "📸 J'ai payé (Envoyer la preuve)", callback_data="preuve_ok",
        ))

        try:
            bot.send_message(call.message.chat.id, texte, reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            log_error(f"Impossible d'envoyer le menu Mobile Money", "PAIEMENT", user_context=ctx, exception=e)

    # =========================================================
    # ÉTAPE 1 : DEMANDER LE NUMÉRO
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data == "preuve_ok")
    def demander_preuve(call):
        try:
            bot.answer_callback_query(call.id, "OK")
        except Exception:
            pass

        try:
            session = _get_session_paiement(call.from_user.id)
            if not session or session.get("abo") not in ABONNEMENTS:
                bot.send_message(call.message.chat.id, "Cette session de paiement a expiré. Recommence le paiement.")
                return
            destinations = _lire_destinations_mobile()
            disponibles = [code for code in OPERATEURS_MOBILE if destinations.get(code)]
            if not disponibles:
                vars_manquantes = ", ".join(env for _, env in OPERATEURS_MOBILE.values())
                log_warning("Aucun destinataire Mobile Money configuré", "PAIEMENT", extra={"variables": vars_manquantes})
                for admin in get_tous_admins():
                    try:
                        bot.send_message(admin["user_id"], f"Configuration Mobile Money incomplète. Variables de réception absentes/invalides : {vars_manquantes}")
                    except Exception as notify_error:
                        log_warning("Impossible de notifier l'admin de la configuration Mobile Money", "PAIEMENT", exception=notify_error)
                bot.send_message(call.message.chat.id, "Le paiement Mobile Money n'est pas disponible actuellement. L'administration a été informée.")
                return
            markup = telebot.types.InlineKeyboardMarkup(row_width=1)
            for code in disponibles:
                label = OPERATEURS_MOBILE[code][0]
                markup.add(telebot.types.InlineKeyboardButton(label, callback_data=f"mmop|{code}"))
            bot.send_message(call.message.chat.id, "Choisis l'opérateur utilisé :", reply_markup=markup)
        except Exception as e:
            log_error(f"Impossible de demander le numéro", "PAIEMENT", exception=e)

    @bot.callback_query_handler(func=lambda call: call.data.startswith("mmop|"))
    def choisir_operateur_mobile(call):
        user_id = call.from_user.id
        operateur = call.data.split("|", 1)[1]
        if operateur not in {"airtel", "m-pesa", "orange"}:
            bot.answer_callback_query(call.id, "Opérateur invalide")
            return
        if not _lire_destinations_mobile().get(operateur):
            bot.answer_callback_query(call.id, "Opérateur non configuré")
            _, variable = OPERATEURS_MOBILE[operateur]
            for admin in get_tous_admins():
                try:
                    bot.send_message(admin["user_id"], f"Paiement Mobile Money bloqué : renseigne la variable {variable}.")
                except Exception as notify_error:
                    log_warning("Impossible de notifier l'admin de destination manquante", "PAIEMENT", exception=notify_error)
            return
        session = _get_session_paiement(user_id)
        if not session or session.get("abo") not in ABONNEMENTS:
            bot.answer_callback_query(call.id, "Session expirée")
            bot.send_message(call.message.chat.id, "Recommence le paiement.")
            return
        with _PAIEMENT_LOCK:
            PAIEMENT_SESSIONS[user_id]["operateur"] = operateur
        bot.answer_callback_query(call.id, "Opérateur enregistré")
        msg = bot.send_message(
            call.message.chat.id,
            "📱 Envoie le numéro de téléphone depuis lequel tu as payé (7 à 32 caractères).",
        )
        bot.register_next_step_handler(msg, _recevoir_numero)

    def _recevoir_numero(message):
        user_id = message.from_user.id
        numero = (message.text or "").strip()
        numero = numero.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")

        if (not numero or not 7 <= len(numero.removeprefix("+")) <= 15
                or not numero.removeprefix("+").isdigit()
                or numero.count("+") > 1 or ("+" in numero and not numero.startswith("+"))):
            bot.reply_to(message, "❌ Numéro invalide. Action annulée.")
            return
        
        # Stockage du numéro dans la session
        with _PAIEMENT_LOCK:
            if user_id in PAIEMENT_SESSIONS and PAIEMENT_SESSIONS[user_id].get("operateur"):
                PAIEMENT_SESSIONS[user_id]["numero"] = numero
            else:
                bot.reply_to(message, "❌ Session Mobile Money expirée. Recommence le paiement.")
                return
        
        msg = bot.send_message(
            message.chat.id,
            "🔢 <b>ÉTAPE 2/2</b>\n\n"
            "Envoie la <b>référence de la transaction</b> (ID de l'opération) :\n"
            "Exemple : MP240711.1234.A56789",
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, _recevoir_reference)

    def _recevoir_reference(message):
        user_id = message.from_user.id
        reference = (message.text or "").strip()
        
        if not reference or len(reference) > 128 or not all(c.isalnum() or c in "-_./" for c in reference):
            bot.reply_to(message, "❌ Référence invalide. Action annulée.")
            return
            
        with _PAIEMENT_LOCK:
            if user_id in PAIEMENT_SESSIONS:
                PAIEMENT_SESSIONS[user_id]["reference"] = reference
            else:
                bot.reply_to(message, "❌ Session Mobile Money expirée. Recommence le paiement.")
                return
        
        msg = bot.send_message(
            message.chat.id,
            "📸 Envoie la <b>capture d'écran</b> de ton paiement pour validation finale :",
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, recevoir_capture)

    # =========================================================
    # ÉTAPE 3 : RECEVOIR LA PREUVE
    # =========================================================
    def recevoir_capture(message):
        user_id = message.from_user.id
        langue = get_langue(user_id)
        ctx = _get_contexte_user(message)

        if not message.photo or len(message.photo) == 0:
            log_warning("Capture invalide (pas une photo)", "PAIEMENT", user_context=ctx)
            bot.reply_to(message, "❌ Ce n'est pas une photo valide. Action annulée.")
            return

        file_id = message.photo[-1].file_id
        
        session = _get_session_paiement(user_id) or {}
        abo_key = session.get("abo", "journalier")
        if abo_key not in ABONNEMENTS:
            abo_key = "journalier"
            
        # Saisie client : échappée et bornée avant insertion dans le HTML admin
        numero = _echapper_champ_admin(session.get("numero", "Non fourni"), 32)
        reference = _echapper_champ_admin(session.get("reference", "Non fournie"), 64)
        abo = ABONNEMENTS[abo_key]
        montant = _montant_cdf(abo_key)

        operateur = session.get("operateur")
        try:
            demande_id = creer_demande_paiement(
                user_id, abo_key, montant, file_id, operateur=operateur,
                reference_externe=session.get("reference"), numero_expediteur=session.get("numero"),
            )
        except Exception as e:
            log_error(f"Impossible de créer la demande", "PAIEMENT", user_context=ctx, exception=e)
            bot.reply_to(message, "❌ Erreur. L'admin a été prévenu.")
            return

        if not demande_id:
            bot.reply_to(message, "❌ Erreur lors de l'enregistrement.")
            return

        bot.reply_to(message, get_text("pay_attente_titre", langue))

        try:
            admins = get_tous_admins()
            user_info = get_user_info(user_id)
            nom_user = user_info["first_name"] if user_info else "Utilisateur"

            markup = telebot.types.InlineKeyboardMarkup(row_width=2)
            markup.add(
                telebot.types.InlineKeyboardButton("✅ Valider", callback_data=f"vpay|{demande_id}"),
                telebot.types.InlineKeyboardButton("❌ Refuser", callback_data=f"rpay|{demande_id}"),
            )
            markup.add(telebot.types.InlineKeyboardButton("🔎 Vérifier automatiquement", callback_data=f"avpay|{demande_id}"))

            caption = (
                f"📸 <b>NOUVELLE DEMANDE #{demande_id}</b>\n\n"
                f"User : {nom_user}\nID : {user_id}\n"
                f"Abo : {abo['nom']}\nMontant : {formater_prix(montant, 'CDF')}\n\n"
                f"📱 <b>Infos de paiement :</b>\nOpérateur : {operateur or '—'}\n"
                f"Numéro : <code>{numero}</code>\n"
                f"Référence : <code>{reference}</code>"
            )

            # Envoi à tous les admins
            for a in admins:
                try:
                    bot.send_photo(a["user_id"], file_id, caption=caption, reply_markup=markup, parse_mode="HTML")
                except Exception as e:
                    log_warning(f"Impossible d'envoyer à l'admin {a['user_id']}", "PAIEMENT", exception=e)
                    
        except Exception as e:
            log_error(f"Erreur notification admins", "PAIEMENT", user_context=ctx, exception=e)
        finally:
            _pop_session_paiement(user_id)

    # =========================================================
    # CODE PREMIUM
    # =========================================================
    def _traiter_code(message):
        user_id = message.from_user.id
        langue = get_langue(user_id)
        ctx = _get_contexte_user(message)

        code = (message.text or "").strip().upper()
        if code == "/ANNULER":
            bot.reply_to(message, "Annulé.")
            return

        try:
            resultat = utiliser_code(code, user_id)
        except Exception as e:
            log_error(f"Erreur lors de l'utilisation du code", "PAIEMENT", user_context=ctx, exception=e)
            bot.reply_to(message, "❌ Une erreur est survenue.")
            return

        if "erreur" in resultat:
            bot.reply_to(message, get_text("pay_code_erreur", langue, erreur=resultat["erreur"]))
            return

        jours = resultat["jours"]
        try:
            resultat_credit = crediter_premium(f"code:{code}", user_id, jours, "code")
        except Exception as e:
            log_error(f"Code validé mais ajout premium échoué", "PAIEMENT", user_context=ctx, extra={"jours": jours}, exception=e)
            resultat_credit = "echec"

        if resultat_credit == "echec":
            # Crédit non appliqué : le code n'est pas consommé, l'utilisateur peut réessayer
            liberer_code(code, user_id)
            bot.reply_to(message, "❌ Le code n'a pas pu être appliqué (erreur technique). Il n'a pas été consommé, réessaie plus tard.")
            return

        bot.reply_to(message, get_text("pay_code_ok", langue, jours=jours))
        log_info(f"Code utilisé : +{jours}j", "PAIEMENT", user_context=ctx)

    # =========================================================
    # VALIDATION / REFUS
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data.startswith("avpay|"))
    def verifier_paiement_mobile_auto(call):
        admin_id = call.from_user.id
        ctx = _get_contexte_user(call.from_user, call.message.chat.id)
        try:
            if not est_administrateur(admin_id):
                bot.answer_callback_query(call.id, "Accès refusé")
                return
            demande_id = int(call.data.split("|", 1)[1])
        except (ValueError, IndexError):
            bot.answer_callback_query(call.id, "Identifiant invalide")
            return
        except Exception as exc:
            log_error("Impossible de vérifier l'accès admin", "PAIEMENT", user_context=ctx, exception=exc)
            bot.answer_callback_query(call.id, "Vérification admin indisponible")
            return

        demande = get_demande(demande_id)
        if not demande or demande.get("statut") != "en_attente":
            bot.answer_callback_query(call.id, "Demande absente ou déjà traitée")
            return
        champs = (demande.get("operateur"), demande.get("reference_externe"), demande.get("numero_expediteur"))
        if not all(champs):
            bot.answer_callback_query(call.id, "Données Mobile Money manquantes")
            bot.send_message(call.message.chat.id, f"La demande #{demande_id} n'a pas les données requises; conserve la validation manuelle.")
            return
        demande_validee = False
        credit_confirme = False
        try:
            from core.services.paiement import ServicePaiement
            resultat = ServicePaiement().verifier_paiement(
                demande["operateur"], int(demande["montant"]),
                demande["reference_externe"], demande["numero_expediteur"],
            )
            payload = resultat.get("donnees") or {}
            reference_fournisseur = payload.get("reference") or payload.get("transaction_id")
            montant_fournisseur = payload.get("montant", payload.get("amount"))
            try:
                montant_concordant = Decimal(str(montant_fournisseur)) == Decimal(str(demande["montant"]))
            except (InvalidOperation, TypeError, ValueError):
                montant_concordant = False
            if (not resultat.get("valide") or reference_fournisseur != demande["reference_externe"]
                    or not montant_concordant):
                raison = resultat.get("erreur") or "La réponse ne correspond pas au montant/référence attendu"
                log_warning("Vérification Mobile Money échouée", "PAIEMENT", user_context=ctx,
                            extra={"demande_id": demande_id, "raison": raison})
                bot.answer_callback_query(call.id, "Paiement non confirmé")
                bot.send_message(call.message.chat.id, f"❌ Demande #{demande_id} non vérifiée : {raison[:250]}")
                return
            if not valider_demande(demande_id, admin_id):
                bot.answer_callback_query(call.id, "Déjà traité")
                return
            demande_validee = True
            jours = _jours_pour_abo(demande["abonnement"])
            statut_credit = crediter_premium(f"paiement:{demande_id}", demande["user_id"], jours, "mobile_money_auto")
            if statut_credit not in {"ok", "deja"}:
                if not reouvrir_demande(demande_id):
                    log_error("Impossible de réouvrir la demande après échec de crédit", "PAIEMENT",
                              extra={"demande_id": demande_id})
                bot.answer_callback_query(call.id, "Crédit impossible; demande réouverte")
                bot.send_message(call.message.chat.id, f"⚠️ Paiement vérifié mais crédit impossible pour #{demande_id}; demande remise en attente.")
                return
            credit_confirme = True
            bot.answer_callback_query(call.id, "Paiement confirmé et crédit appliqué")
            bot.send_message(call.message.chat.id, f"✅ Paiement Mobile Money #{demande_id} vérifié; +{jours} jours.")
            try:
                langue = get_langue(demande["user_id"])
                bot.send_message(demande["user_id"], get_text("pay_valide", langue, jours=jours))
            except Exception as exc:
                log_error("Paiement vérifié, notification client impossible", "PAIEMENT", exception=exc,
                          extra={"demande_id": demande_id})
        except Exception as exc:
            log_error("Erreur de vérification automatique Mobile Money", "PAIEMENT", user_context=ctx,
                      exception=exc, extra={"demande_id": demande_id})
            if demande_validee and not credit_confirme and not reouvrir_demande(demande_id):
                log_error("Échec de réouverture après exception de crédit", "PAIEMENT", user_context=ctx,
                          extra={"demande_id": demande_id})
            bot.answer_callback_query(call.id, "Erreur de vérification; aucun crédit effectué")
            bot.send_message(call.message.chat.id, f"❌ Erreur lors de la vérification de #{demande_id}. Aucun crédit automatique n'a été effectué.")

    @bot.callback_query_handler(func=lambda call: call.data.startswith("vpay|"))
    def valider_paiement(call):
        admin_id = call.from_user.id
        ctx = _get_contexte_user(call.from_user, call.message.chat.id)

        try:
            if not est_administrateur(admin_id):
                bot.answer_callback_query(call.id, "Accès refusé")
                return
        except Exception as e:
            log_error(f"Impossible de vérifier admin (validation)", "PAIEMENT", user_context=ctx, exception=e)
            return

        try:
            demande_id = int(call.data.split("|")[1])
        except (ValueError, IndexError) as e:
            log_error(f"Demande ID invalide", "PAIEMENT", user_context=ctx, exception=e)
            bot.answer_callback_query(call.id, "❌ ID invalide")
            return

        demande = get_demande(demande_id)
        if not demande:
            bot.answer_callback_query(call.id, "Demande introuvable")
            return

        if valider_demande(demande_id, admin_id):
            jours = _jours_pour_abo(demande["abonnement"])
            resultat_credit = crediter_premium(f"paiement:{demande_id}", demande["user_id"], jours, "paiement")
            if resultat_credit == "echec":
                # Le crédit n'a pas été appliqué : on NE notifie PAS l'utilisateur
                # et on remet la demande en attente pour pouvoir réessayer.
                log_error("Paiement validé mais crédit Premium échoué", "PAIEMENT", extra={"demande_id": demande_id})
                if reouvrir_demande(demande_id):
                    bot.answer_callback_query(call.id, "⚠️ Crédit impossible")
                    bot.send_message(
                        call.message.chat.id,
                        f"⚠️ Paiement #{demande_id} NON crédité (erreur technique). "
                        "La demande est remise en attente : réessaie la validation."
                    )
                else:
                    bot.answer_callback_query(call.id, "⚠️ Crédit impossible")
                    bot.send_message(
                        call.message.chat.id,
                        f"⚠️ Paiement #{demande_id} NON crédité ET statut non remis à zéro. "
                        "Correction manuelle nécessaire."
                    )
                return

            bot.answer_callback_query(call.id, "✅ Validé")
            bot.send_message(call.message.chat.id, f"✅ Paiement #{demande_id} validé. +{jours}j pour user {demande['user_id']}")

            try:
                langue = get_langue(demande["user_id"])
                bot.send_message(demande["user_id"], get_text("pay_valide", langue, jours=jours))
            except Exception as e:
                log_error(f"Impossible de notifier l'utilisateur (validation)", "PAIEMENT", exception=e)
        else:
            bot.answer_callback_query(call.id, "❌ Déjà traité ou échec")

    @bot.callback_query_handler(func=lambda call: call.data.startswith("rpay|"))
    def refuser_paiement(call):
        admin_id = call.from_user.id
        ctx = _get_contexte_user(call.from_user, call.message.chat.id)

        try:
            if not est_administrateur(admin_id):
                bot.answer_callback_query(call.id, "Accès refusé")
                return
        except Exception as e:
            log_error(f"Impossible de vérifier admin (refus)", "PAIEMENT", user_context=ctx, exception=e)
            return

        try:
            demande_id = int(call.data.split("|")[1])
        except (ValueError, IndexError) as e:
            bot.answer_callback_query(call.id, "❌ ID invalide")
            log_error(f"Demande ID invalide (refus)", "PAIEMENT", user_context=ctx, exception=e)
            return

        demande = get_demande(demande_id)
        if not demande:
            bot.answer_callback_query(call.id, "Demande introuvable")
            return

        if refuser_demande(demande_id, admin_id):
            bot.answer_callback_query(call.id, "❌ Refusé")
            bot.send_message(call.message.chat.id, f"❌ Paiement #{demande_id} refusé.")
            try:
                langue = get_langue(demande["user_id"])
                bot.send_message(demande["user_id"], get_text("pay_refuse", langue))
            except Exception as e:
                log_error(f"Impossible de notifier l'utilisateur (refus)", "PAIEMENT", exception=e)
        else:
            bot.answer_callback_query(call.id, "❌ Déjà traité ou échec")

    # =========================================================
    # ACHAT STARS
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data.startswith("buy|"))
    def traiter_achat(call):
        user_id = call.from_user.id
        ctx = _get_contexte_user(call.from_user, call.message.chat.id)

        try:
            abo_key = call.data.split("|")[1]
        except IndexError:
            bot.answer_callback_query(call.id, "Formule inconnue")
            return

        if abo_key not in ABONNEMENTS:
            log_warning(f"Formule inconnue demandée", "PAIEMENT", user_context=ctx, extra={"abo_key": abo_key})
            bot.answer_callback_query(call.id, "Formule inconnue.")
            return

        abo = ABONNEMENTS[abo_key]
        try:
            bot.answer_callback_query(call.id, f"{abo['nom']}")
            envoyer_facture(bot, call.message.chat.id, abo_key, user_id)
        except Exception as e:
            log_error(f"Impossible d'envoyer la facture", "PAIEMENT", user_context=ctx, extra={"abo_key": abo_key}, exception=e)
            bot.send_message(call.message.chat.id, "❌ Impossible d'envoyer la facture.")

    @bot.pre_checkout_query_handler(func=lambda query: True)
    def process_pre_checkout(pre_checkout_query):
        from telegram_bot.payments.validation import PaiementInvalide, valider_paiement_stars

        user_id = pre_checkout_query.from_user.id

        # Le contrôle Stars doit passer AVANT le débit : payload, devise XTR
        # et montant attendu sont validés ici, sinon le paiement est refusé.
        try:
            valider_paiement_stars(pre_checkout_query, ABONNEMENTS, user_id)
        except PaiementInvalide as e:
            log_warning(
                "Pre-checkout Stars refusé",
                "PAIEMENT",
                extra={"raison": str(e), "user_id": user_id},
            )
            try:
                bot.answer_pre_checkout_query(
                    pre_checkout_query.id,
                    ok=False,
                    error_message="Paiement refusé : informations invalides.",
                )
            except Exception as notify_error:
                log_error("Impossible de refuser le pre_checkout", "PAIEMENT", exception=notify_error)
            return
        except Exception as e:
            log_error("Erreur pre_checkout_query", "PAIEMENT", exception=e)
            try:
                bot.answer_pre_checkout_query(
                    pre_checkout_query.id,
                    ok=False,
                    error_message="Paiement indisponible, réessaie plus tard.",
                )
            except Exception as notify_error:
                log_error("Impossible de refuser le pre_checkout", "PAIEMENT", exception=notify_error)
            return

        try:
            bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)
        except Exception as e:
            log_error(f"Erreur pre_checkout_query", "PAIEMENT", exception=e)

    # =========================================================
    # PAIEMENT RÉUSSI (Stars)
    # =========================================================
    @bot.message_handler(content_types=["successful_payment"])
    def process_successful_payment(message):
        user_id = message.from_user.id
        ctx = _get_contexte_user(message)

        try:
            payment = message.successful_payment

            from telegram_bot.payments.validation import valider_paiement_stars
            paiement = valider_paiement_stars(payment, ABONNEMENTS, user_id)

            abo = ABONNEMENTS[paiement.abo_key]
            duree = paiement.duree_jours
            reference_paiement = paiement.reference
            resultat_credit = crediter_premium(reference_paiement, user_id, duree, "telegram_stars")
            if resultat_credit == "echec":
                log_error("Paiement Stars confirmé mais crédit Premium échoué", "PAIEMENT", user_context=ctx)
                bot.send_message(user_id, "⚠️ Paiement reçu, mais activation Premium temporairement impossible. Le paiement sera rejoué automatiquement à la prochaine vérification.")
                return

            if resultat_credit == "deja":
                bot.send_message(user_id, "ℹ️ Ce paiement a déjà été crédité.")
                return

            from users.account_base import get_user_status
            _, expiration = get_user_status(user_id)

            bot.send_message(
                user_id,
                f"✅ <b>PAIEMENT CONFIRMÉ</b>\n\n"
                f"Formule : {abo['nom']}\n"
                f"Durée : {duree} jour(s)\n"
                f"Expire : {expiration}",
                parse_mode="HTML",
            )
            log_info(f"Paiement Stars validé : {abo['nom']}", "PAIEMENT", user_context=ctx)
        except Exception as e:
            log_error("Erreur traitement paiement Stars", "PAIEMENT", user_context=ctx, exception=e)
            try:
                bot.send_message(user_id, "❌ Une erreur est survenue lors du paiement.")
            except Exception as notification_error:
                log_warning("Impossible d'envoyer l'erreur de paiement à l'utilisateur", "PAIEMENT", user_context=ctx, exception=notification_error)


def _echapper_champ_admin(valeur, max_len):
    """Échappe une saisie client destinée à un message HTML admin.

    Le texte est d'abord tronqué à ``max_len`` caractères puis échappé
    (``<``, ``>``, ``&``) pour qu'une saisie client ne puisse injecter de
    balises ni de lien trompeur dans la légende envoyée aux administrateurs.
    """
    from core.securite import nettoyer_html

    texte = "" if valeur is None else str(valeur)
    return nettoyer_html(texte[:max_len])
