from types import SimpleNamespace

from core.education import aide
from core.feature_registry import obtenir_fonctionnalite
from telegram_bot.handlers.aide import enregistrer_aide_handlers


def test_glossaire_et_recherche_exacte():
    resultat = aide.lister_termes_metier()
    assert resultat["succes"] is True
    assert "cote" in resultat["termes"]
    assert aide.lister_termes_metier("COTE")["succes"] is True
    assert aide.lister_termes_metier("inconnu")["succes"] is False


def test_aides_et_fiche_rejettent_entrees_invalides():
    assert aide.message_aide_contextuel("/pronostic")["succes"] is True
    assert aide.message_aide_contextuel("inconnu")["succes"] is False
    assert aide.rediger_fiche_fonctionnalite(0, "Nom")["succes"] is False
    fiche = aide.rediger_fiche_fonctionnalite(5, "Bankroll")
    assert fiche["succes"] is True
    assert "garantissent" in fiche["fiche"]["limites"]


def test_faq_et_tutoriel_sont_locaux_et_deterministes():
    assert len(aide.lister_faq()["faq"]) >= 3
    assert len(aide.rediger_tutoriel()["etapes"]) == 5
    assert "garanti" in " ".join(aide.rediger_tutoriel()["etapes"])


def test_registre_declare_les_six_fonctionnalites_locales():
    for feature_id in range(671, 677):
        fonctionnalite = obtenir_fonctionnalite(feature_id)
        assert fonctionnalite["statut_impl"] == "complete"
        assert fonctionnalite["dependances_externes"] == []


def test_handlers_aide_enregistrent_les_commandes_et_repondent():
    handlers = []

    class Bot:
        def message_handler(self, **kwargs):
            def decorator(function):
                handlers.append((kwargs["commands"][0], function))
                return function
            return decorator

        def reply_to(self, message, text):
            message.reponse = text

    enregistrer_aide_handlers(Bot())
    commandes = dict(handlers)
    assert set(commandes) == {"aide", "faq", "glossaire", "tutoriel", "exemples"}
    for _commande, handler in handlers:
        message = SimpleNamespace()
        handler(message)
        assert message.reponse


def test_faq_admin_crud_local_et_acces_refuse_sans_admin(monkeypatch, tmp_path):
    import users
    from core.administration import admin_outils

    monkeypatch.setattr(admin_outils, "_FAQ_PATH", tmp_path / "faq.json")
    monkeypatch.setattr(users, "est_administrateur", lambda user_id: user_id == 7)
    assert admin_outils.gerer_faq("ajouter", "Q?", "R?")["succes"] is False
    ajoute = admin_outils.gerer_faq("ajouter", "Q?", "R?", admin_id=7)
    assert ajoute["succes"] is True
    faq_id = ajoute["faq_id"]
    assert admin_outils.gerer_faq("lister", admin_id=7)["faq"][0]["question"] == "Q?"
    assert admin_outils.gerer_faq("modifier", "Q2?", "R2?", faq_id, 7)["succes"] is True
    assert admin_outils.gerer_faq("supprimer", faq_id=faq_id, admin_id=7)["succes"] is True
    assert admin_outils.gerer_faq("lister", admin_id=7)["faq"] == []


def test_faq_refuse_contenu_vide_et_action_inconnue(monkeypatch, tmp_path):
    import users
    from core.administration import admin_outils

    monkeypatch.setattr(admin_outils, "_FAQ_PATH", tmp_path / "faq.json")
    monkeypatch.setattr(users, "est_administrateur", lambda _user_id: True)
    assert admin_outils.gerer_faq("invalide", admin_id=7)["succes"] is False
    assert admin_outils.gerer_faq("ajouter", " ", "Réponse", admin_id=7)["succes"] is False
