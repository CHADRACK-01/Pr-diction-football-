from types import SimpleNamespace

import core.betting.bookmakers as bookmakers
import core.betting.outils_paris as betting
import core.catalog.runtime_700 as runtime
import core.experience.outils_experience as experience


def test_graphique_cotes_trie_les_points_et_calcule_la_variation():
    resultat = betting.evaluer_graphique_evolution_cotes(
        23,
        [
            {"timestamp": "2026-12-09T12:00:00Z", "cote": 1.9},
            {"timestamp": "2026-12-08T12:00:00Z", "cote": 2.5},
        ],
        bookmaker="Book <A>",
    )

    assert resultat["succes"] is True
    assert resultat["cote_initiale"] == 2.5
    assert resultat["cote_finale"] == 1.9
    assert resultat["variation_pourcent"] == -24.0
    assert resultat["duree_heures"] == 24.0
    assert "Book &lt;A&gt;" in resultat["svg"]
    assert "Book <A>" not in resultat["svg"]


def test_graphique_refuse_les_cotes_non_finies_et_un_historique_insuffisant():
    assert betting.evaluer_graphique_evolution_cotes(1, [{"timestamp": "2026-01-01", "cote": 2.0}])["succes"] is False
    assert betting.evaluer_graphique_evolution_cotes(
        1,
        [
            {"timestamp": "2026-01-01", "cote": float("nan")},
            {"timestamp": "2026-01-02", "cote": 2.0},
        ],
    )["succes"] is False


def test_detecteur_signale_une_combinaison_de_signaux_sans_affirmer_un_trucage():
    resultat = betting.detecter_match_truque_suspect(
        7, cote_initiale=2.5, cote_actuelle=1.7, volume_actuel=4000, volume_reference=1000, petit_match=True
    )

    assert resultat["succes"] is True
    assert resultat["est_suspect"] is True
    assert resultat["niveau"] == "suspect"
    assert len(resultat["raisons"]) == 3
    assert "ne prouve pas un trucage" in resultat["message"]


def test_detecteur_n_emet_pas_de_signal_fort_sans_anomalie():
    resultat = betting.detecter_match_truque_suspect(
        7, cote_initiale=2.5, cote_actuelle=2.4, volume_actuel=1000, volume_reference=1000, petit_match=False
    )

    assert resultat["succes"] is True
    assert resultat["est_suspect"] is False
    assert resultat["niveau"] == "aucun_signal_fort"


def test_mode_nuit_persiste_les_options_par_utilisateur(monkeypatch):
    appels = []
    monkeypatch.setattr(
        "users.account_base.set_preference_mode_nuit",
        lambda user_id, mode_nuit, economie_data: appels.append((user_id, mode_nuit, economie_data)) or True,
    )

    resultat = experience.activer_mode_nuit(42, economie_data=True)

    assert resultat["succes"] is True
    assert appels == [(42, True, True)]


def test_activation_mode_nuit_peut_preparer_le_message_compact(monkeypatch):
    monkeypatch.setattr("users.account_base.set_preference_mode_nuit", lambda *_args: True)

    resultat = experience.activer_mode_nuit(42, message="⚽ " + "Résumé " * 600)

    assert resultat["succes"] is True
    assert resultat["octets_utf8"] <= 2048
    assert len(resultat["message_compact"].encode("utf-8")) <= 2048


def test_mode_nuit_formate_au_plus_2048_octets_utf8():
    resultat = experience.formater_message_mode_nuit("⚽ Résumé\n" * 600)

    assert resultat["succes"] is True
    assert resultat["tronque"] is True
    assert resultat["octets_utf8"] <= 2048
    assert len(resultat["texte"].encode("utf-8")) <= 2048


def test_mode_nuit_refuse_des_options_invalides():
    assert experience.activer_mode_nuit(True)["succes"] is False
    assert experience.formater_message_mode_nuit("texte", 2049)["succes"] is False


def test_runtime_exige_un_jeton_oauth_et_un_calendrier_google(monkeypatch):
    monkeypatch.setenv("FEATURE_086_ENABLED", "true")
    monkeypatch.delenv("GOOGLE_CALENDAR_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("GOOGLE_CALENDAR_ID", raising=False)

    resultat = runtime.executer_fonctionnalite(86)

    assert resultat["etat"] == "dependances_manquantes"
    assert resultat["dependances"]["variables_manquantes"] == [
        "GOOGLE_CALENDAR_ACCESS_TOKEN", "GOOGLE_CALENDAR_ID"
    ]


def test_odds_api_lit_la_cle_env_a_la_requete_et_valide_le_sport(monkeypatch):
    monkeypatch.setenv("ODDS_API_KEY", "odds-secret")
    appels = []

    def fake_get(url, **kwargs):
        appels.append((url, kwargs))
        return SimpleNamespace(status_code=200, json=lambda: [{"id": "event-1"}])

    monkeypatch.setattr(bookmakers.requests, "get", fake_get)
    assert bookmakers.rechercher_cotes(sport="../host") == []
    assert bookmakers.rechercher_cotes(region=[]) == []
    assert appels == []

    resultat = bookmakers.rechercher_cotes(sport="soccer_epl")

    assert resultat == [{"id": "event-1"}]
    assert appels[0][1]["params"]["apiKey"] == "odds-secret"
    assert appels[0][1]["timeout"] == 15


def test_odds_api_refuse_une_reponse_json_de_forme_inattendue(monkeypatch):
    monkeypatch.setenv("ODDS_API_KEY", "odds-secret")
    monkeypatch.setattr(
        bookmakers.requests,
        "get",
        lambda *_args, **_kwargs: SimpleNamespace(status_code=200, json=lambda: {"message": "invalid"}),
    )

    assert bookmakers.rechercher_cotes() == []


def test_google_calendar_refuse_configuration_absente_sans_appel(monkeypatch):
    monkeypatch.delenv("GOOGLE_CALENDAR_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("GOOGLE_CALENDAR_ID", raising=False)
    monkeypatch.setattr(
        "core.experience.fonctionnalites_restantes.requests.post",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("appel externe inattendu")),
    )

    resultat = __import__(
        "core.experience.fonctionnalites_restantes", fromlist=["sync_match_calendrier_google"]
    ).sync_match_calendrier_google(1, "Match", "2026-12-10")

    assert resultat["succes"] is False
    assert resultat["statut"] == "configuration_manquante"


def test_google_calendar_ne_masque_pas_une_reponse_invalide(monkeypatch):
    monkeypatch.setenv("GOOGLE_CALENDAR_ACCESS_TOKEN", "secret-test")
    monkeypatch.setenv("GOOGLE_CALENDAR_ID", "calendar@example.org")
    monkeypatch.setattr(
        "core.experience.fonctionnalites_restantes.requests.post",
        lambda *_args, **_kwargs: SimpleNamespace(status_code=200, json=lambda: {}),
    )
    from core.experience.fonctionnalites_restantes import sync_match_calendrier_google

    resultat = sync_match_calendrier_google(1, "Match", "2026-12-10")

    assert resultat["succes"] is False
    assert resultat["statut"] == "reponse_fournisseur_invalide"
    assert "secret-test" not in str(resultat)
