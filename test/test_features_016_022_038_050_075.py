from datetime import UTC, datetime

import pytest

import core.distribution.outils_distribution as distribution
from core.catalog.runtime_700 import obtenir_variables_provider
from core.data.outils_donnees import (
    detecter_momentum,
    generer_avertissement_jeu_responsable,
    gerer_avertissement_jeu_responsable_apres_3_pert,
    historique_face_a_face,
)
from core.feature_registry import obtenir_fonctionnalite


def test_jeu_responsable_propose_24h_apres_trois_pertes_consecutives():
    resultat = gerer_avertissement_jeu_responsable_apres_3_pert(["D", "D", "D", "V"])

    assert resultat["succes"] is True
    assert resultat["pause_proposee"] is True
    assert resultat["pertes_consecutives"] == 3
    assert resultat["duree_pause_heures"] == 24


def test_jeu_responsable_ne_compte_pas_des_pertes_non_consecutives():
    resultat = gerer_avertissement_jeu_responsable_apres_3_pert(["D", "V", "D", "D"])

    assert resultat["pause_proposee"] is False
    assert resultat["pertes_consecutives"] == 1


def test_avertissement_bankroll_integre_les_pertes_et_rejette_valeurs_invalides():
    resultat = generer_avertissement_jeu_responsable(5, 100, ["D", "D", "D"])

    assert resultat["succes"] is True
    assert resultat["pause_proposee"] is True
    assert generer_avertissement_jeu_responsable(1, 0)["succes"] is False


def test_momentum_mesure_la_serie_contigue_et_pas_le_total():
    resultat = detecter_momentum(["V", "V", "D", "V"])

    assert resultat["succes"] is True
    assert resultat["victoires"] == 3
    assert resultat["serie_courante"] == 2
    assert resultat["momentum"] == "neutre"


def test_momentum_identifie_les_sept_victoires_consecutives():
    resultat = detecter_momentum(["V"] * 7)

    assert resultat["serie_courante"] == 7
    assert resultat["momentum"] == "positif"


def test_momentum_refuse_les_resultats_non_normalises():
    assert detecter_momentum(["V", "W"])["succes"] is False


def test_h2h_compte_btts_et_produit_un_tableau():
    rencontres = [
        {"gagnant": "A", "score": "2-1"},
        {"gagnant": "B", "home_goals": 0, "away_goals": 2},
        {"gagnant": "Nul", "score": "1:1"},
        {"gagnant": "A", "score": "0-0"},
        {"gagnant": "A"},
    ]

    resultat = historique_face_a_face("A", "B", rencontres)

    assert resultat["succes"] is True
    assert resultat["total_rencontres"] == 5
    assert resultat["victoires_equipe1"] == 3
    assert resultat["victoires_equipe2"] == 1
    assert resultat["nuls"] == 1
    assert resultat["btts_oui"] == 2
    assert resultat["btts_analysables"] == 4
    assert resultat["taux_btts_pct"] == 50.0
    assert "1 | 2-1 | Oui" in resultat["tableau"]
    assert "BTTS Oui : 2/4" in resultat["tableau"]


def test_h2h_rejette_les_equipes_identiques_et_matchs_malformes():
    assert historique_face_a_face("A", "A", [])["succes"] is False
    assert historique_face_a_face("A", "B", [None])["succes"] is False
    tableau = historique_face_a_face("<A>", "B", [])["tableau"]
    assert "&lt;A&gt;" in tableau
    scores = historique_face_a_face("A", "B", [{"fthg": 3, "ftag": 1}, {"score": "2-2"}])
    assert scores["victoires_equipe1"] == 1
    assert scores["nuls"] == 1


def test_notification_kinshasa_est_due_a_9h_local_et_interprete_utc():
    avant = datetime(2026, 12, 6, 7, 59, tzinfo=UTC)
    a_heure = datetime(2026, 12, 6, 8, 0, tzinfo=UTC)

    assert distribution.heure_notification_kinshasa_atteinte(avant) is False
    assert distribution.heure_notification_kinshasa_atteinte(a_heure) is True
    assert distribution.TZ_KINSHASA.key == "Africa/Kinshasa"


def test_notification_kinshasa_rejette_une_heure_hors_plage():
    with pytest.raises(ValueError):
        distribution.heure_notification_kinshasa_atteinte(datetime.now(), 24)


def test_whatsapp_non_configure_ne_simule_pas_un_envoi(monkeypatch):
    monkeypatch.delenv("WHATSAPP_CLOUD_API_TOKEN", raising=False)
    monkeypatch.delenv("WHATSAPP_PHONE_NUMBER_ID", raising=False)
    monkeypatch.delenv("WHATSAPP_API_VERSION", raising=False)
    monkeypatch.setattr(distribution, "log_error", lambda *args, **kwargs: None)

    resultat = distribution.sync_canal_whatsapp("+243812345678", "Prono")

    assert resultat["succes"] is False
    assert resultat["statut"] == "configuration_manquante"


def test_whatsapp_envoie_via_api_sans_exposer_token_ou_numero(monkeypatch):
    monkeypatch.setenv("WHATSAPP_CLOUD_API_TOKEN", "secret-test-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456789")
    monkeypatch.setenv("WHATSAPP_API_VERSION", "v20.0")
    appels = []

    class Reponse:
        status_code = 200

    def post(url, **kwargs):
        appels.append((url, kwargs))
        return Reponse()

    monkeypatch.setattr(distribution.requests, "post", post)

    resultat = distribution.sync_canal_whatsapp("+243812345678", "Pronostic du jour")

    assert resultat["succes"] is True
    assert resultat["statut"] == "accepte_par_le_fournisseur"
    assert "secret-test-token" not in str(resultat)
    assert "+243812345678" not in str(resultat)
    assert appels[0][0] == "https://graph.facebook.com/v20.0/123456789/messages"
    assert appels[0][1]["headers"]["Authorization"] == "Bearer secret-test-token"
    assert appels[0][1]["json"]["to"] == "243812345678"
    assert appels[0][1]["timeout"] == 10
    assert appels[0][1]["allow_redirects"] is False


def test_whatsapp_refuse_un_numero_invalide_sans_appel_externe(monkeypatch):
    monkeypatch.setenv("WHATSAPP_CLOUD_API_TOKEN", "secret-test-token")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456789")
    monkeypatch.setenv("WHATSAPP_API_VERSION", "v20.0")
    monkeypatch.setattr(distribution.requests, "post", lambda *args, **kwargs: pytest.fail("appel non attendu"))

    resultat = distribution.sync_canal_whatsapp("12bad", "Prono")

    assert resultat["succes"] is False
    assert resultat["statut"] == "destinataire_invalide"


def test_registre_decrit_les_dependances_et_statuts_du_lot():
    assert obtenir_fonctionnalite(16)["statut_impl"] == "partielle"
    assert obtenir_fonctionnalite(22)["impl_function"] == "detecter_momentum"
    assert obtenir_fonctionnalite(38)["dependances_externes"] == ["api_football"]
    assert obtenir_fonctionnalite(50)["statut_impl"] == "complete"
    assert obtenir_fonctionnalite(75)["dependances_externes"] == ["whatsapp_cloud_api"]
    assert obtenir_variables_provider("whatsapp_cloud_api") == (
        "WHATSAPP_CLOUD_API_TOKEN",
        "WHATSAPP_PHONE_NUMBER_ID",
        "WHATSAPP_API_VERSION",
    )
