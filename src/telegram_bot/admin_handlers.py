# telegram_bot/admin_handlers.py
"""
Handlers pour le panneau d'administration.
- Vérification stricte des droits admin
- Bouton "💎 Gérer Premium" isolé du menu utilisateur
- Le menu admin ignore les photos (laisse passer les preuves de paiement)
- Gestion des Fonctionnalités (Feature Flags)
- Gestion des taux de change (Fonctionnalité 416)
"""

import telebot
import io
import csv
import threading

from users import est_administrateur, compter_codes_disponibles, get_liste_utilisateurs
from telegram_bot.admin.menus import (
    menu_principal_admin, menu_premium, menu_codes,
    menu_parametres, menu_bdd,
    menu_admin_bas, menu_premium_bas, menu_codes_bas,
    menu_parametres_bas, menu_bdd_bas
)
from telegram_bot.admin.revenus_admin import envoyer_revenus_mois
from telegram_bot.admin.actions import (
    executer_action, executer_action_bas, ADMIN_SESSIONS,
    cmd_features, cmd_activer, cmd_desactiver,
    cmd_taux  # NOUVEAU
)
from core.utils.logs import log_info, log_error, log_warning


def _contexte(message):
    user = message.from_user
    return {
        "user_id": user.id,
        "user_name": user.first_name or "",
        "username": user.username or "",
        "chat_id": message.chat.id,
        "message_text": (message.text or "")[:50],
    }


def enregistrer_admin_handlers(bot):

    def _admin_requis(message):
        if est_administrateur(message.from_user.id):
            return True
        bot.reply_to(message, "Accès réservé aux administrateurs.")
        return False

    def _texte_telegram(texte, limite=3800):
        donnees = str(texte).encode("utf-8")
        if len(donnees) <= limite:
            return donnees.decode("utf-8")
        return donnees[:limite - 3].decode("utf-8", "ignore") + "…"

    def _envoyer_codes_csv(chat_id, codes, nom_fichier, caption):
        output = io.StringIO()
        champs = sorted({cle for ligne in codes for cle in ligne})
        writer = csv.DictWriter(output, fieldnames=champs)
        writer.writeheader()
        writer.writerows(codes)
        fichier = io.BytesIO(output.getvalue().encode("utf-8-sig"))
        fichier.name = nom_fichier
        bot.send_document(chat_id, fichier, caption=caption[:900])

    @bot.message_handler(commands=["modifier_abonnement"])
    def cmd_modifier_abonnement(message):
        if not _admin_requis(message):
            return
        args = (message.text or "").split()
        if len(args) != 4 or not args[1].isdecimal():
            bot.reply_to(message, "Usage : /modifier_abonnement ID prolonger|raccourcir JOURS")
            return
        try:
            jours = int(args[3])
        except ValueError:
            bot.reply_to(message, "Le nombre de jours doit être un entier.")
            return
        from core.administration.admin_outils import modifier_abonnement
        resultat = modifier_abonnement(int(args[1]), jours, args[2].lower(), message.from_user.id)
        bot.reply_to(message, resultat.get("message", "Modification impossible"))

    @bot.message_handler(commands=["historique_paiements"])
    def cmd_historique_paiements(message):
        if not _admin_requis(message):
            return
        args = (message.text or "").split()
        if len(args) != 2 or not args[1].isdecimal():
            bot.reply_to(message, "Usage : /historique_paiements ID_UTILISATEUR")
            return
        from core.administration.admin_outils import historique_paiements_utilisateur
        resultat = historique_paiements_utilisateur(int(args[1]), administrateur_id=message.from_user.id)
        if not resultat.get("succes"):
            bot.reply_to(message, resultat.get("message", "Historique indisponible"))
            return
        lignes = [f"Historique paiements utilisateur {args[1]} ({resultat['total']})"]
        for paiement in resultat["paiements"]:
            lignes.append(
                f"#{paiement.get('id')} | {paiement.get('date_demande') or 'date inconnue'} | "
                f"{paiement.get('montant')} | {paiement.get('statut')} | {paiement.get('abonnement')} | "
                f"opérateur={paiement.get('operateur') or 'non enregistré'} | "
                f"référence={paiement.get('reference_externe') or 'non enregistrée'} | "
                f"preuve={'présente' if paiement.get('preuve_photo_id') else 'absente'}"
            )
        bot.reply_to(message, _texte_telegram("\n".join(lignes)))

    @bot.message_handler(commands=["generer_codes_masse"])
    def cmd_generer_codes_masse(message):
        if not _admin_requis(message):
            return
        args = (message.text or "").split()
        if len(args) != 4:
            bot.reply_to(message, "Usage : /generer_codes_masse 100|500|1000 PREFIXE JOURS")
            return
        try:
            quantite, jours = int(args[1]), int(args[3])
        except ValueError:
            bot.reply_to(message, "Quantité et durée doivent être des entiers.")
            return
        from core.administration.admin_outils import generer_codes_masse
        resultat = generer_codes_masse(quantite, args[2], jours, message.from_user.id)
        if resultat.get("succes"):
            _envoyer_codes_csv(message.chat.id, resultat["codes"], "codes_premium.csv",
                               f"{resultat['total']} codes créés; conserve ce fichier en lieu sûr.")
        else:
            bot.reply_to(message, resultat.get("message", "Génération impossible"))

    @bot.message_handler(commands=["creer_campagne_codes"])
    def cmd_creer_campagne_codes(message):
        if not _admin_requis(message):
            return
        args = (message.text or "").split()
        if len(args) < 4:
            bot.reply_to(message, "Usage : /creer_campagne_codes NOM QUANTITE REMISE_PCT")
            return
        try:
            quantite, remise = int(args[-2]), int(args[-1])
        except ValueError:
            bot.reply_to(message, "Quantité et remise doivent être des entiers.")
            return
        from core.administration.admin_outils import creer_campagne_codes
        resultat = creer_campagne_codes(" ".join(args[1:-2]), quantite, remise, message.from_user.id)
        if resultat.get("succes"):
            _envoyer_codes_csv(message.chat.id, resultat["codes"], f"campagne_{resultat['campaign_id']}.csv",
                               f"Campagne {resultat['campagne']} : {resultat['quantite']} codes créés. Le rapport suit les utilisations, pas les ventes encaissées.")
        else:
            bot.reply_to(message, resultat.get("message", "Création de campagne impossible"))

    @bot.message_handler(commands=["rapport_campagnes_codes"])
    def cmd_rapport_campagnes_codes(message):
        if not _admin_requis(message):
            return
        from core.administration.admin_outils import rapport_campagnes_codes
        resultat = rapport_campagnes_codes(message.from_user.id)
        if not resultat.get("succes"):
            bot.reply_to(message, resultat.get("message", "Rapport indisponible"))
            return
        lignes = ["Campagnes — classement par codes utilisés (pas les ventes)"]
        lignes.extend(
            f"{c['nom']} | remise {c['reduction_pct']}% | utilisations {c['utilisations']}/{c['codes_crees']}"
            for c in resultat["campagnes"]
        )
        bot.reply_to(message, _texte_telegram("\n".join(lignes)))

    @bot.message_handler(commands=["dashboard_admin"])
    def cmd_dashboard_admin(message):
        if not _admin_requis(message):
            return
        from core.administration.dashboard_admin import dashboard_admin_temps_reel

        donnees = dashboard_admin_temps_reel(message.from_user.id)
        if donnees.get("succes") is not True:
            bot.reply_to(message, donnees.get("message", "Dashboard indisponible"))
            return
        utilisateurs = donnees["utilisateurs"]
        paiements = donnees["paiements_du_jour"]
        bot.reply_to(
            message,
            _texte_telegram(
                "📊 Dashboard admin\n"
                f"Utilisateurs actifs (5 min) : {utilisateurs['en_ligne']}\n"
                f"Utilisateurs : {utilisateurs['total']} (Premium actifs : {utilisateurs['premium']})\n"
                f"Pronostics envoyés aujourd'hui : {donnees['pronostics_du_jour']['envoyes']}\n"
                f"Paiements validés aujourd'hui : {paiements['total']}"
            ),
        )

    @bot.message_handler(commands=["utilisateurs_statut"])
    def cmd_utilisateurs_statut(message):
        if not _admin_requis(message):
            return
        parties = (message.text or "").split()
        if len(parties) not in {2, 3}:
            bot.reply_to(message, "Usage : /utilisateurs_statut gratuit|premium|expire|bloque|vip|revendeur [limite]")
            return
        limite = 20
        try:
            if len(parties) == 3:
                limite = int(parties[2])
        except ValueError:
            bot.reply_to(message, "La limite doit être un entier de 1 à 100.")
            return
        from core.administration.utilisateurs import gestion_utilisateurs_statut

        resultat = gestion_utilisateurs_statut(
            statut=parties[1], administrateur_id=message.from_user.id, limite=limite
        )
        if resultat.get("succes") is not True:
            bot.reply_to(message, resultat.get("message", "Filtre indisponible"))
            return
        lignes = [f"{u['user_id']} | @{u.get('username') or '—'} | {u.get('first_name') or '—'}" for u in resultat["utilisateurs"]]
        bot.reply_to(message, _texte_telegram(f"{resultat['message']}\n" + ("\n".join(lignes) or "Aucun résultat")))

    @bot.message_handler(commands=["rechercher_utilisateur"])
    def cmd_rechercher_utilisateur(message):
        if not _admin_requis(message):
            return
        parties = (message.text or "").split(maxsplit=1)
        if len(parties) != 2:
            bot.reply_to(message, "Usage : /rechercher_utilisateur ID|@username|nom|numéro")
            return
        from core.administration.admin_outils import rechercher_utilisateur

        resultat = rechercher_utilisateur(parties[1], administrateur_id=message.from_user.id)
        if resultat.get("succes") is not True:
            bot.reply_to(message, resultat.get("message", "Recherche indisponible"))
            return
        lignes = [f"Résultats : {resultat['total']}"]
        for utilisateur in resultat["utilisateurs"]:
            historique = utilisateur["historique"]
            lignes.append(
                f"ID {utilisateur['user_id']} | @{utilisateur.get('username') or '—'} | "
                f"{utilisateur.get('first_name') or '—'} | {utilisateur.get('status') or 'free'}\n"
                f"Paiements : {len(historique['paiements'])} | Pronostics liés : {len(historique['pronostics'])} | "
                f"Crédits Premium : {len(historique['credits_premium'])}"
            )
            for prono in historique["pronostics"][:10]:
                lignes.append(
                    f"  {prono.get('date_match')}: {prono.get('home_team')} - {prono.get('away_team')} "
                    f"({prono.get('pronostic_reco')})"
                )
        bot.reply_to(message, _texte_telegram("\n".join(lignes)))

    @bot.message_handler(commands=["bannir_utilisateur"])
    def cmd_bannir_utilisateur(message):
        if not _admin_requis(message):
            return
        parties = (message.text or "").split(maxsplit=3)
        if len(parties) != 4:
            bot.reply_to(message, "Usage : /bannir_utilisateur ID 1|7|permanent raison")
            return
        try:
            cible = int(parties[1])
            duree = None if parties[2].lower() == "permanent" else int(parties[2])
        except ValueError:
            bot.reply_to(message, "ID et durée invalides.")
            return
        from core.administration.admin_outils import bannir_utilisateur

        resultat = bannir_utilisateur(cible, parties[3], message.from_user.id, duree)
        bot.reply_to(message, resultat.get("message", "Bannissement impossible"))

    @bot.message_handler(commands=["debannir_utilisateur"])
    def cmd_debannir_utilisateur(message):
        if not _admin_requis(message):
            return
        parties = (message.text or "").split()
        if len(parties) != 2 or not parties[1].isdecimal():
            bot.reply_to(message, "Usage : /debannir_utilisateur ID")
            return
        from core.administration.admin_outils import debannir_utilisateur

        resultat = debannir_utilisateur(int(parties[1]), message.from_user.id)
        bot.reply_to(message, resultat.get("message", "Débannissement impossible"))

    @bot.message_handler(commands=["offrir_premium"])
    def cmd_offrir_premium(message):
        if not _admin_requis(message):
            return
        parties = (message.text or "").split()
        if len(parties) not in {2, 3}:
            bot.reply_to(message, "Usage : /offrir_premium ID|@username [jours, défaut 7]")
            return
        jours = 7
        try:
            if len(parties) == 3:
                jours = int(parties[2])
        except ValueError:
            bot.reply_to(message, "La durée doit être un entier.")
            return
        if parties[1].isdecimal():
            cible = int(parties[1])
        else:
            from core.administration.admin_outils import rechercher_utilisateur

            recherche = rechercher_utilisateur(parties[1], limite=20, administrateur_id=message.from_user.id)
            if recherche.get("succes") is not True:
                bot.reply_to(message, recherche.get("message", "Recherche impossible"))
                return
            terme = parties[1].lstrip("@").lower()
            exacts = [
                u for u in recherche["utilisateurs"]
                if str(u.get("username") or "").lower() == terme
            ]
            if len(exacts) != 1:
                bot.reply_to(message, "Username introuvable ou ambigu; utilise l’identifiant numérique.")
                return
            cible = exacts[0]["user_id"]
        from core.administration.admin_outils import offrir_premium_manuellement

        resultat = offrir_premium_manuellement(
            cible,
            jours=jours,
            administrateur_id=message.from_user.id,
            reference=f"telegram:{message.chat.id}:{message.message_id}",
        )
        bot.reply_to(message, resultat.get("message", "Attribution impossible"))

    # =========================================================
    # OUVERTURE DU PANNEAU (Bouton 👑 Panneau Admin et /admin)
    # =========================================================
    @bot.message_handler(commands=['admin'])
    @bot.message_handler(func=lambda m: m.text == "👑 Panneau Admin" and est_administrateur(m.from_user.id))
    def cmd_admin(message):
        ctx = _contexte(message)
        try:
            if not est_administrateur(message.from_user.id):
                log_warning(message="Tentative d'accès admin refusée", module="ADMIN", user_context=ctx)
                bot.reply_to(message, "Accès refusé.")
                return

            bot.send_message(
                message.chat.id,
                "🎛️ PANNEAU ADMIN\n\nChoisis une action :",
                reply_markup=menu_admin_bas()
            )
        except Exception as e:
            log_error(message="Erreur ouverture panneau admin", module="ADMIN", user_context=ctx, exception=e)

    # =========================================================
    # OUVERTURE DU PANNEAU (Bouton Inline)
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data == "open_admin_panel")
    def open_admin_panel_callback(call):
        ctx = {
            "user_id": call.from_user.id,
            "user_name": call.from_user.first_name or "",
            "username": call.from_user.username or "",
            "chat_id": call.message.chat.id,
        }
        try:
            if not est_administrateur(call.from_user.id):
                bot.answer_callback_query(call.id, "Accès refusé")
                return
            bot.answer_callback_query(call.id)
            bot.send_message(call.message.chat.id, "🎛️ PANNEAU ADMIN\n\nChoisis une action :", reply_markup=menu_principal_admin())
        except Exception as e:
            log_error(message="Erreur ouverture panneau inline", module="ADMIN", user_context=ctx, exception=e)

    # =========================================================
    # GESTIONNAIRE DES BOUTONS INLINE
    # =========================================================
    @bot.callback_query_handler(func=lambda call: call.data.startswith(("admin_", "param_", "bcast_")))
    def handle_admin_callbacks(call):
        ctx = {
            "user_id": call.from_user.id,
            "user_name": call.from_user.first_name or "",
            "username": call.from_user.username or "",
            "chat_id": call.message.chat.id,
        }
        try:
            if not est_administrateur(call.from_user.id):
                bot.answer_callback_query(call.id, "Accès refusé")
                return
        except Exception as e:
            log_error(message="Impossible de vérifier admin (callback)", module="ADMIN", user_context=ctx, exception=e)
            return

        data = call.data
        user_id = call.from_user.id

        try:
            bot.answer_callback_query(call.id)
        except Exception as e:
            log_warning(message="Impossible de répondre au callback", module="ADMIN", user_context=ctx, exception=e)

        try:
            if data == "admin_back":
                ADMIN_SESSIONS.pop(user_id, None)
                bot.edit_message_text("🎛️ PANNEAU ADMIN\n\nChoisis une action :", call.message.chat.id, call.message.message_id, reply_markup=menu_principal_admin())
            elif data == "admin_close":
                ADMIN_SESSIONS.pop(user_id, None)
                bot.delete_message(call.message.chat.id, call.message.message_id)
            elif data == "admin_premium":
                ADMIN_SESSIONS.pop(user_id, None)
                bot.edit_message_text("💎 GESTION PREMIUM", call.message.chat.id, call.message.message_id, reply_markup=menu_premium())
            elif data == "admin_codes":
                ADMIN_SESSIONS.pop(user_id, None)
                try:
                    dispo = compter_codes_disponibles()
                except Exception as e:
                    log_error(message="Impossible de compter les codes", module="ADMIN", user_context=ctx, exception=e)
                    dispo = "?"
                bot.edit_message_text(f"🎟️ CODES PREMIUM\n\nCodes disponibles : {dispo}", call.message.chat.id, call.message.message_id, reply_markup=menu_codes())
            elif data == "admin_bdd":
                ADMIN_SESSIONS.pop(user_id, None)
                bot.edit_message_text("🗄️ BASE DE DONNÉES", call.message.chat.id, call.message.message_id, reply_markup=menu_bdd())
            elif data == "admin_params":
                ADMIN_SESSIONS.pop(user_id, None)
                bot.edit_message_text("⚙️ PARAMÈTRES", call.message.chat.id, call.message.message_id, reply_markup=menu_parametres())
            else:
                executer_action(bot, call, data, user_id)
        except Exception as e:
            log_error(message=f"Erreur exécution action '{data}'", module="ADMIN", user_context=ctx, exception=e)

    # =========================================================
    # COMMANDES FEATURES (Feature Flags)
    # =========================================================
    @bot.message_handler(commands=['features'])
    def handle_features(message):
        cmd_features(bot, message)

    @bot.message_handler(commands=['activer'])
    def handle_activer(message):
        cmd_activer(bot, message)

    @bot.message_handler(commands=['desactiver'])
    def handle_desactiver(message):
        cmd_desactiver(bot, message)

    # =========================================================
    # COMMANDE TAUX (Fonctionnalité 416)
    # =========================================================
    @bot.message_handler(commands=['taux'])
    def handle_taux(message):
        cmd_taux(bot, message)

    # =========================================================
    # GOUVERNANCE MODELE & QA (432-439, 625-646)
    # =========================================================
    @bot.message_handler(commands=['modele'])
    def handle_modele(message):
        if not est_administrateur(message.from_user.id):
            bot.reply_to(message, "Accès refusé.")
            return
        from core.predictions.model_governance import lister_versions
        versions = lister_versions()
        if not versions:
            bot.reply_to(message, "⚙️ Aucun modèle enregistré.")
            return
        lignes = [f"• {v['version']} — {v['statut']}" for v in versions[:10]]
        bot.reply_to(message, "⚙️ <b>VERSIONS DE MODELE</b>\n" + "\n".join(lignes), parse_mode="HTML")

    @bot.message_handler(commands=['modele_promouvoir'])
    def handle_modele_promouvoir(message):
        if not est_administrateur(message.from_user.id):
            bot.reply_to(message, "Accès refusé.")
            return
        args = message.text.split()
        if len(args) != 2:
            bot.reply_to(message, "Usage : <code>/modele_promouvoir 1.2.0</code>", parse_mode="HTML")
            return
        from core.predictions.model_governance import promouvoir_modele
        resultat = promouvoir_modele(args[1])
        bot.reply_to(message, f"✅ Modèle promu : {resultat['version']}" if resultat else "❌ Promotion impossible")

    @bot.message_handler(commands=['modele_rollback'])
    def handle_modele_rollback(message):
        if not est_administrateur(message.from_user.id):
            bot.reply_to(message, "Accès refusé.")
            return
        args = message.text.split()
        if len(args) != 2:
            bot.reply_to(message, "Usage : <code>/modele_rollback 1.1.0</code>", parse_mode="HTML")
            return
        from core.predictions.model_governance import rollback_modele
        resultat = rollback_modele(args[1])
        bot.reply_to(message, f"↩️ Rollback effectué : {resultat['version']}" if resultat else "❌ Rollback impossible")

    @bot.message_handler(commands=['qa'])
    def handle_qa(message):
        if not est_administrateur(message.from_user.id):
            bot.reply_to(message, "Accès refusé.")
            return
        from core.catalog.qa_extension import executer_checks_qa
        resultat = executer_checks_qa()
        statut = "✅ QA valide" if resultat["valide"] else "⚠️ QA avec anomalies"
        bot.reply_to(message, statut)

    # =========================================================
    # GESTIONNAIRE DES BOUTONS DU CLAVIER ADMIN (Texte UNIQUEMENT)
    # =========================================================
    @bot.message_handler(func=lambda m: est_administrateur(m.from_user.id) and m.content_type == 'text' and m.text in [
        "📊 Stats", "👥 Utilisateurs", "💳 Paiements", "🎟️ Codes Premium",
        "🗄️ Base de données", "👑 Admins", "⚙️ Paramètres", "📝 Logs",
        "🚫 Bannis", "📢 Broadcast", "💎 Gérer Premium", "🔙 Quitter Admin",
        "🔍 Lancer l'Audit", "📋 Exporter la liste",
        "➕ Ajouter Premium", "➖ Retirer Premium", "🔙 Retour Admin",
        "Gen 10 jours", "Gen 30 jours", "Gen 90 jours", "Gen custom", "👁️ Voir codes dispo",
        "Heure notifs", "Limite Free", "Prix Stars", "Message accueil", "Mode maintenance", "👁️ Voir parametres",
        "Taille BDD", "Detail tables", "🧹 Nettoyer",
        "🧪 QA", "⚙️ Versions Modèle",
    ])
    def handle_admin_buttons_text(message):
        text = message.text
        user_id = message.from_user.id
        ctx = _contexte(message)

        try:
            if text == "🔙 Quitter Admin":
                from telegram_bot.handlers.start import envoyer_menu_principal
                envoyer_menu_principal(message.chat.id, user_id, bot)
                return

            if text == "🔙 Retour Admin":
                bot.send_message(message.chat.id, "🎛️ PANNEAU ADMIN", reply_markup=menu_admin_bas())
                return

            if text == "📋 Exporter la liste":
                try:
                    liste_complete = get_liste_utilisateurs(limite=100000)
                except Exception as e:
                    log_error(message="Impossible de récupérer la liste pour export", module="ADMIN", user_context=ctx, exception=e)
                    bot.send_message(message.chat.id, "❌ Impossible de générer le fichier.")
                    return

                try:
                    output = io.StringIO()
                    writer = csv.writer(output)
                    writer.writerow(["user_id", "first_name", "username", "status", "date_inscription"])
                    
                    for u in liste_complete:
                        first_name = str(u.get('first_name', '') or '').replace('"', "'")
                        username = str(u.get('username', '') or '').replace('"', "'")
                        writer.writerow([u.get('user_id', ''), first_name, username, u.get('status', ''), u.get('date_inscription', '')])
                    
                    fichier_bytes = io.BytesIO(output.getvalue().encode('utf-8'))
                    fichier_bytes.name = "utilisateurs.csv"
                    
                    bot.send_document(message.chat.id, fichier_bytes, caption="📋 Liste complète de tes utilisateurs.")
                except Exception as e:
                    log_error(message="Impossible de générer le CSV", module="ADMIN", user_context=ctx, exception=e)
                    bot.send_message(message.chat.id, "❌ Erreur lors de la génération.")
                return

            if text == "🔍 Lancer l'Audit":
                bot.send_message(message.chat.id, "⏳ Lancement de l'audit en arrière-plan... Regarde les logs Render.")
                
                def run_audit():
                    try:
                        from core.administration.audit import lancer_audit_complet
                        lancer_audit_complet()
                        bot.send_message(message.chat.id, "✅ Audit terminé ! Regarde les logs Render.")
                    except Exception as e:
                        log_error(message="Erreur pendant l'audit", module="ADMIN", user_context=ctx, exception=e)
                        try:
                            bot.send_message(message.chat.id, "❌ L'audit a échoué.")
                        except Exception:
                            pass
                        
                threading.Thread(target=run_audit, daemon=True).start()
                return

            # --- Navigation vers les sous-menus (Bascule de clavier) ---
            if text == "⚙️ Paramètres":
                bot.send_message(message.chat.id, "⚙️ PARAMÈTRES", reply_markup=menu_parametres_bas())
                return
            if text == "🎟️ Codes Premium":
                try:
                    dispo = compter_codes_disponibles()
                except Exception as e:
                    log_error(message="Impossible de compter les codes", module="ADMIN", user_context=ctx, exception=e)
                    dispo = "?"
                bot.send_message(message.chat.id, f"🎟️ CODES PREMIUM (Dispo : {dispo})", reply_markup=menu_codes_bas())
                return
            if text == "🗄️ Base de données":
                bot.send_message(message.chat.id, "🗄️ BASE DE DONNÉES", reply_markup=menu_bdd_bas())
                return
            if text == "💎 Gérer Premium":
                if est_administrateur(user_id):
                    bot.send_message(message.chat.id, "💎 GESTION PREMIUM", reply_markup=menu_premium_bas())
                return
            if text == "⚙️ Gérer les Fonctionnalités":
                cmd_features(bot, message)
                return
            if text == "🧪 QA":
                handle_qa(message)
                return
            if text == "⚙️ Versions Modèle":
                handle_modele(message)
                return
            if text == "💰 Revenus":
                envoyer_revenus_mois(bot, message.chat.id)
                return

            # --- Exécution des actions ---
            executer_action_bas(bot, message, text, user_id)
            
        except Exception as e:
            log_error(message=f"Erreur traitement bouton admin '{text}'", module="ADMIN", user_context=ctx, exception=e)

    # =========================================================
    # COMMANDE /annuler
    # =========================================================
    @bot.message_handler(commands=['annuler'])
    def cmd_annuler(message):
        ctx = _contexte(message)
        try:
            if not est_administrateur(message.from_user.id): 
                return
            ADMIN_SESSIONS.pop(message.from_user.id, None)
            bot.reply_to(message, "Action annulée.")
        except Exception as e:
            log_error(message="Erreur annulation admin", module="ADMIN", user_context=ctx, exception=e)
