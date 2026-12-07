from __future__ import annotations

import base64
import io
from types import SimpleNamespace

from PIL import Image

import core.betting.outils_paris as outils_paris
import core.distribution.generateurs_visuels as visuels
import core.distribution.outils_distribution as distribution
import core.rapports as rapports
from core.catalog.runtime_700 import executer_fonctionnalite, obtenir_variables_provider
from core.feature_registry import obtenir_fonctionnalite


def _env_facebook(monkeypatch):
    monkeypatch.setenv("FACEBOOK_PAGE_ID", "123456789012345")
    monkeypatch.setenv("FACEBOOK_ACCESS_TOKEN", "fb-test-secret")
    monkeypatch.setenv("FACEBOOK_API_VERSION", "v99.0")


def _logo_png() -> bytes:
    sortie = io.BytesIO()
    Image.new("RGBA", (80, 50), "#ff6600").save(sortie, format="PNG")
    return sortie.getvalue()


def test_facebook_configuration_absente_ne_declenche_aucun_appel(monkeypatch):
    for nom in ("FACEBOOK_PAGE_ID", "FACEBOOK_ACCESS_TOKEN", "FACEBOOK_API_VERSION"):
        monkeypatch.delenv(nom, raising=False)
    appel = monkeypatch.setattr(distribution.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("HTTP inattendu")))
    monkeypatch.setattr(distribution, "log_error", lambda *args, **kwargs: None)

    resultat = distribution.publier_facebook(None, "Ticket de test")

    assert resultat["succes"] is False
    assert resultat["statut"] == "configuration_manquante"
    assert "fb-test-secret" not in str(resultat)
    assert appel is None


def test_facebook_publication_utilise_la_page_et_le_token_configures(monkeypatch):
    _env_facebook(monkeypatch)
    captures = {}

    def fake_post(url, **kwargs):
        captures.update(url=url, **kwargs)
        return SimpleNamespace(status_code=200, json=lambda: {"id": "123456789_987654321"})

    monkeypatch.setattr(distribution.requests, "post", fake_post)
    resultat = distribution.publier_facebook(None, "Un ticket prudent", "https://example.com/ticket")

    assert resultat["succes"] is True
    assert resultat["statut"] == "publiee"
    assert captures["url"] == "https://graph.facebook.com/v99.0/123456789012345/feed"
    assert captures["headers"]["Authorization"] == "Bearer fb-test-secret"
    assert captures["data"] == {"message": "Un ticket prudent", "link": "https://example.com/ticket"}
    assert captures["timeout"] == 10
    assert captures["allow_redirects"] is False
    assert "fb-test-secret" not in captures["url"]
    assert "fb-test-secret" not in str(resultat)
    assert "Un ticket prudent" not in str(resultat)


def test_facebook_rejette_page_differente_et_url_non_https(monkeypatch):
    _env_facebook(monkeypatch)
    monkeypatch.setattr(distribution.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("HTTP inattendu")))

    autre_page = distribution.publier_facebook("999999999999999", "Texte")
    lien_http = distribution.publier_facebook(None, "Texte", "http://example.com")

    assert autre_page["statut"] == "page_non_autorisee"
    assert lien_http["statut"] == "lien_invalide"


def test_facebook_erreur_fournisseur_est_generique(monkeypatch):
    _env_facebook(monkeypatch)
    monkeypatch.setattr(distribution, "log_error", lambda *args, **kwargs: None)
    monkeypatch.setattr(distribution.requests, "post", lambda *args, **kwargs: SimpleNamespace(status_code=403))

    resultat = distribution.publier_facebook(None, "Texte privé")

    assert resultat["succes"] is False
    assert resultat["statut"] == "echec_fournisseur"
    assert "Texte privé" not in str(resultat)
    assert "fb-test-secret" not in str(resultat)


def test_legende_tiktok_exige_trois_raisons_fournies_et_ne_promet_pas_un_gain(monkeypatch):
    monkeypatch.setattr(outils_paris, "log_error", lambda *args, **kwargs: None)
    resultat = outils_paris.generer_legende_tiktok(
        "Équipe A - Équipe B",
        "Moins de 2,5 buts",
        ["Deux dernières confrontations sous 2,5", "Absence de l'attaquant", "Forme défensive récente"],
        cote=1.85,
    )
    invalide = outils_paris.generer_legende_tiktok("Match", "Pronostic", ["Une raison"])

    assert resultat["succes"] is True
    assert resultat["nb_raisons"] == 3
    assert "#Kinshasa" in resultat["legende"]
    assert "aucun résultat n'est garanti" in resultat["legende"]
    assert "Deux dernières confrontations sous 2,5" in resultat["legende"]
    assert invalide["succes"] is False


def test_story_instagram_produit_un_png_1080x1920(monkeypatch):
    resultat = visuels.generer_template_story_instagram(
        {"match": "Équipe A - Équipe B", "pronostic": "Moins de 2,5 buts", "cote": 1.9},
        logo_bytes=_logo_png(),
    )

    assert resultat["succes"] is True
    png = base64.b64decode(resultat["image_base64"])
    with Image.open(io.BytesIO(png)) as image:
        assert image.format == "PNG"
        assert image.size == (1080, 1920)


def test_story_instagram_refuse_logo_absent_et_ticket_invalide(monkeypatch):
    monkeypatch.delenv("INSTAGRAM_STORY_LOGO_PATH", raising=False)
    monkeypatch.setattr(visuels, "log_error", lambda *args, **kwargs: None)

    sans_logo = visuels.generer_template_story_instagram({"match": "A-B", "pronostic": "1"})
    sans_match = visuels.generer_template_story_instagram({"match": "", "pronostic": "1"}, _logo_png())

    assert sans_logo["statut"] == "logo_manquant"
    assert sans_match["succes"] is False


def test_pdf_mensuel_contient_un_pdf_valide_et_des_agregats_calcules(monkeypatch):
    resultat = rapports.generer_rapport_mensuel_pdf(
        "2026-11",
        {"paris_resolus": 10, "paris_gagnes": 6, "mise_totale": 10000, "retour_total": 15000},
    )

    assert resultat["succes"] is True
    assert resultat["statistiques"]["taux_reussite_pourcent"] == 60.0
    assert resultat["statistiques"]["benefice_net"] == 5000.0
    assert resultat["statistiques"]["roi_pourcent"] == 50.0
    assert base64.b64decode(resultat["pdf_base64"]).startswith(b"%PDF-")


def test_pdf_mensuel_valide_periode_comptages_et_montants(monkeypatch):
    monkeypatch.setattr(rapports, "log_error", lambda *args, **kwargs: None)

    mauvais_mois = rapports.generer_rapport_mensuel_pdf(
        "2026-13", {"paris_resolus": 1, "paris_gagnes": 1, "mise_totale": 100, "retour_total": 150}
    )
    mauvais_comptage = rapports.generer_rapport_mensuel_pdf(
        "2026-11", {"paris_resolus": 1, "paris_gagnes": 2, "mise_totale": 100, "retour_total": 150}
    )

    assert mauvais_mois["succes"] is False
    assert mauvais_comptage["succes"] is False
    assert "rapport_" not in str(mauvais_comptage)


def test_resume_hebdomadaire_calcule_seulement_les_statuts_connus():
    resultat = distribution.generer_resume_email_hebdo(
        [
            {"match": "A-B", "prono": "1", "resultat": "Gagné"},
            {"match": "C-D", "prono": "N", "resultat": "perdu"},
            {"match": "E-F", "prono": "2"},
        ]
    )

    assert resultat["succes"] is True
    assert resultat["statistiques"] == {"gagnes": 1, "perdus": 1, "en_cours": 1}
    assert "aucun email n'a été envoyé" in resultat["message"]


def test_email_sans_consentement_ou_configuration_ne_contacte_pas_smtp(monkeypatch):
    monkeypatch.delenv("EMAIL_SMTP_HOST", raising=False)
    monkeypatch.setattr(distribution, "log_error", lambda *args, **kwargs: None)
    monkeypatch.setattr(distribution.smtplib, "SMTP", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("SMTP inattendu")))

    sans_consentement = distribution.envoyer_resume_email_hebdo("client@example.org", [], False)
    sans_configuration = distribution.envoyer_resume_email_hebdo("client@example.org", [], True)

    assert sans_consentement["statut"] == "consentement_requis"
    assert sans_configuration["statut"] == "configuration_manquante"
    assert "client@example.org" not in str(sans_configuration)


def test_email_avec_consentement_utilise_smtp_starttls_sans_pii_en_retour(monkeypatch):
    for cle, valeur in {
        "EMAIL_SMTP_HOST": "smtp.example.org",
        "EMAIL_SMTP_PORT": "587",
        "EMAIL_SMTP_USERNAME": "bot@example.org",
        "EMAIL_SMTP_PASSWORD": "smtp-test-secret",
        "EMAIL_FROM": "bot@example.org",
    }.items():
        monkeypatch.setenv(cle, valeur)
    captures = {}

    class FauxSMTP:
        def __init__(self, host, port, timeout):
            captures.update(host=host, port=port, timeout=timeout)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            captures["ehlo"] = captures.get("ehlo", 0) + 1

        def starttls(self, context):
            captures["tls"] = context

        def login(self, username, password):
            captures["login"] = (username, password)

        def send_message(self, message):
            captures["message"] = message
            return {}

    monkeypatch.setattr(distribution.smtplib, "SMTP", FauxSMTP)
    resultat = distribution.envoyer_resume_email_hebdo(
        "client@example.org", [{"match": "A-B", "prono": "1", "resultat": "Gagné"}], True
    )

    assert resultat["succes"] is True
    assert captures["tls"] is not None
    assert captures["timeout"] == 10
    assert captures["login"] == ("bot@example.org", "smtp-test-secret")
    assert "client@example.org" not in str(resultat)
    assert "smtp-test-secret" not in str(resultat)


def test_runtime_documente_et_bloque_les_dependances_externes_non_configurees(monkeypatch):
    assert obtenir_variables_provider("facebook_graph_api") == (
        "FACEBOOK_PAGE_ID", "FACEBOOK_ACCESS_TOKEN", "FACEBOOK_API_VERSION"
    )
    assert obtenir_variables_provider("smtp_email") == (
        "EMAIL_SMTP_HOST", "EMAIL_SMTP_PORT", "EMAIL_SMTP_USERNAME", "EMAIL_SMTP_PASSWORD", "EMAIL_FROM"
    )
    for nom in (
        "FACEBOOK_PAGE_ID", "FACEBOOK_ACCESS_TOKEN", "FACEBOOK_API_VERSION",
        "EMAIL_SMTP_HOST", "EMAIL_SMTP_PORT", "EMAIL_SMTP_USERNAME", "EMAIL_SMTP_PASSWORD", "EMAIL_FROM",
    ):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("FEATURE_076_ENABLED", "true")
    monkeypatch.setenv("FEATURE_080_ENABLED", "true")

    facebook = executer_fonctionnalite(76)
    email = executer_fonctionnalite(80)

    assert facebook["etat"] == "dependances_manquantes"
    assert email["etat"] == "dependances_manquantes"
    assert "FACEBOOK_ACCESS_TOKEN" in facebook["dependances"]["variables_manquantes"]
    assert "EMAIL_SMTP_PASSWORD" in email["dependances"]["variables_manquantes"]


def test_registre_76_a_80_resout_les_bons_callables():
    attendus = {
        "76": "publier_facebook",
        "77": "generer_legende_tiktok",
        "78": "generer_template_story_instagram",
        "79": "generer_rapport_mensuel_pdf",
        "80": "envoyer_resume_email_hebdo",
    }
    for feature_id, nom_callable in attendus.items():
        entree = obtenir_fonctionnalite(feature_id)
        assert entree["impl_function"] == nom_callable
        assert entree["implementation_callable"] is True
