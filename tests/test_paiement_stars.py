"""Vérification d'un paiement Telegram Stars avant de débiter le client."""
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Dépendances lourdes remplacées : seule la fonction de vérification est testée.
for nom in ("users", "users.credits", "users.paiements", "core.payments", "core.devises",
            "core.translations", "core.utils.logs", "config"):
    sys.modules[nom] = types.ModuleType(nom)
sys.modules["users.credits"].crediter_premium = None
sys.modules["users.paiements"].reouvrir_demande = sys.modules["users.paiements"].liberer_code = None
for n in ("get_langue set_premium ajouter_jours_premium creer_demande_paiement utiliser_code "
          "est_administrateur get_user_info get_tous_admins valider_demande get_demande refuser_demande").split():
    setattr(sys.modules["users"], n, None)
sys.modules["core.payments"].ABONNEMENTS = {"mensuel": {"prix_stars": 500}, "journalier": {"prix_stars": 50}}
sys.modules["core.payments"].envoyer_facture = None
sys.modules["core.devises"].formater_prix = None
sys.modules["core.translations"].get_text = None
for n in ("log_info", "log_error", "log_warning"):
    setattr(sys.modules["core.utils.logs"], n, None)
sys.modules["config"].TAUX_CDF_PAR_STAR = 1
sys.modules["config"].ADMIN_ID = 1

from telegram_bot.payment_handlers import _verifier_paiement_stars as verifier


def test_paiement_conforme():
    assert verifier(42, "abo_mensuel_42", "XTR", 500) == ("mensuel", None)


def test_autre_utilisateur_refuse():
    assert verifier(4, "abo_mensuel_42", "XTR", 500)[1] == "payload"


def test_montant_incorrect_refuse():
    assert verifier(42, "abo_mensuel_42", "XTR", 50)[1] == "montant"


def test_devise_incorrecte_refusee():
    assert verifier(42, "abo_mensuel_42", "USD", 500)[1] == "devise"


def test_abonnement_inconnu_refuse():
    assert verifier(42, "abo_vip_42", "XTR", 500)[1] == "abonnement"
