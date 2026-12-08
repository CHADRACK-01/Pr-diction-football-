from types import SimpleNamespace

import core.catalog.runtime_700 as runtime
import core.distribution.outils_distribution as distribution
import core.experience.fonctionnalites_restantes as experiences
import core.experience.outils_experience as outils_experience


def test_notifications_silencieuses_persistent_et_lisent_la_preference(monkeypatch):
    stockage = {}
    monkeypatch.setattr("users.admin.set_parametre", lambda cle, valeur, description="": stockage.update({cle: valeur}) or True)
    monkeypatch.setattr("users.admin.get_parametre", lambda cle: stockage.get(cle))

    active = distribution.activer_notifications_silencieuses(42, True, heure_envoi=7, fuseau="Africa/Kinshasa")
    lue = distribution.lire_preference_notifications_silencieuses(42)

    assert active["succes"] is True
    assert active["statut"] == "preference_enregistree"
    assert lue == {"succes": True, "active": True, "heure_envoi": 7, "fuseau": "Africa/Kinshasa"}


def test_notifications_silencieuses_rejettent_les_heures_invalides():
    assert distribution.activer_notifications_silencieuses(42, True, heure_envoi=24)["statut"] == "parametres_invalides"
    assert distribution.activer_notifications_silencieuses(42, 1)["statut"] == "parametres_invalides"


def test_mode_swahili_persiste_le_code_de_langue(monkeypatch):
    appels = []
    monkeypatch.setattr("users.account_base.set_langue", lambda user_id, langue: appels.append((user_id, langue)) or True)

    resultat = outils_experience.activer_mode_swahili(9)

    assert resultat["succes"] is True
    assert appels == [(9, "sw")]


def test_mode_swahili_refuse_un_user_id_invalide():
    assert outils_experience.activer_mode_swahili(True)["succes"] is False


def test_transcription_stt_sans_configuration_ne_fait_pas_de_requete(monkeypatch):
    for nom in ("STT_API_URL", "STT_API_KEY", "STT_MODEL"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setattr(experiences.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("requête inattendue")))

    resultat = experiences.transcrire_et_executer_commande_vocale(b"audio", "vocal.ogg", "audio/ogg", 9)

    assert resultat["succes"] is False
    assert resultat["statut"] == "configuration_manquante"
    assert "secret-de-test" not in str(resultat)


def test_transcription_stt_envoie_les_entetes_et_ne_journalise_pas_la_voix(monkeypatch):
    monkeypatch.setenv("STT_API_URL", "https://stt.example.org/v1/audio/transcriptions")
    monkeypatch.setenv("STT_API_KEY", "secret-de-test")
    monkeypatch.setenv("STT_MODEL", "whisper-1")
    capture = {}

    def fake_post(url, **kwargs):
        capture.update(url=url, **kwargs)
        return SimpleNamespace(status_code=200, json=lambda: {"text": "Donne-moi le pronostic"})

    monkeypatch.setattr(experiences.requests, "post", fake_post)
    resultat = experiences.transcrire_et_executer_commande_vocale(b"audio", "vocal.ogg", "audio/ogg", 9)

    assert resultat["succes"] is True
    assert resultat["action"] == "demander_pronostic"
    assert resultat["statut"] == "intention_reconnue"
    assert capture["headers"]["Authorization"] == "Bearer secret-de-test"
    assert capture["timeout"] == 30
    assert capture["allow_redirects"] is False
    assert "secret-de-test" not in str(resultat)
    assert "Donne-moi" not in str(resultat)


def test_commande_vocale_refuse_une_intention_non_reconnue():
    resultat = experiences.executer_commande_vocale("hello", 9)
    assert resultat["succes"] is True
    assert resultat["action"] == "inconnu"
    assert resultat["statut"] == "commande_non_reconnue"


def test_recherche_emoji_ball_et_equipe_ignore_accents_et_casse():
    matchs = [
        {"home": "TP Mazembe", "away": "AS Vita Club", "id": 1},
        {"home": "Étoile du Sahel", "away": "Espérance", "id": 2},
    ]

    resultat = outils_experience.recherche_par_emoji("⚽ mazembé", matchs)

    assert resultat["succes"] is True
    assert resultat["total"] == 1
    assert resultat["resultats"][0]["id"] == 1


def test_recherche_emoji_non_ball_exige_une_association_declaree():
    matchs = [{"home": "A", "away": "B"}, {"home": "C", "away": "D", "emojis": ["🔥"]}]

    resultat = outils_experience.recherche_par_emoji("🔥", matchs)

    assert resultat["succes"] is True
    assert [match["home"] for match in resultat["resultats"]] == ["C"]


def test_alerte_favorite_exige_consentement_favori_et_id_match(monkeypatch):
    monkeypatch.setattr("core.engagement.equipes_favorites.lister_favoris", lambda user_id: ["TP Mazembe"])
    monkeypatch.setattr(distribution, "log_error", lambda *args, **kwargs: None)

    sans_consentement = distribution.alerte_equipe_favorite_ciblee(10, "TP Mazembe", "Joue dans 1 h")
    sans_match = distribution.alerte_equipe_favorite_ciblee(
        10, "TP Mazembe", "Joue dans 1 h", consentement=True, bot=SimpleNamespace(send_message=lambda *a, **k: None)
    )

    assert sans_consentement["statut"] == "consentement_requis"
    assert sans_match["statut"] == "match_id_requis"


def test_alerte_favorite_est_idempotente_et_envoie_une_seule_fois(monkeypatch):
    monkeypatch.setattr("core.engagement.equipes_favorites.lister_favoris", lambda user_id: ["TP Mazembe"])

    class FakeConnection:
        def __init__(self):
            self.keys = set()
            self.last_rowcount = 0

        def execute(self, sql, params=None):
            if sql.lstrip().startswith("INSERT OR IGNORE"):
                key = tuple(params[:3])
                self.last_rowcount = 0 if key in self.keys else 1
                self.keys.add(key)
                return SimpleNamespace(rowcount=self.last_rowcount)
            return SimpleNamespace(rowcount=0)

        def commit(self):
            pass

        def close(self):
            pass

    conn = FakeConnection()
    monkeypatch.setattr("users.database.connection.get_connection", lambda: conn)
    envoyes = []
    bot = SimpleNamespace(send_message=lambda *args, **kwargs: envoyes.append((args, kwargs)))

    premiere = distribution.alerte_equipe_favorite_ciblee(
        10, "TP Mazembe", "Coup d'envoi proche", consentement=True, match_id=123, bot=bot
    )
    seconde = distribution.alerte_equipe_favorite_ciblee(
        10, "TP Mazembe", "Coup d'envoi proche", consentement=True, match_id=123, bot=bot
    )

    assert premiere["succes"] is True
    assert seconde["statut"] == "doublon"
    assert len(envoyes) == 1


def test_runtime_exige_la_configuration_stt_complete(monkeypatch):
    monkeypatch.setenv("FEATURE_083_ENABLED", "true")
    for nom in ("STT_API_URL", "STT_API_KEY", "STT_MODEL"):
        monkeypatch.delenv(nom, raising=False)

    resultat = runtime.executer_fonctionnalite(83)

    assert resultat["etat"] == "dependances_manquantes"
    assert resultat["dependances"]["variables_manquantes"] == ["STT_API_URL", "STT_API_KEY", "STT_MODEL"]


def test_translations_exposent_le_kiswahili_pour_les_textes_clefs():
    from core.translations import LANGUES_DISPONIBLES, get_text

    assert LANGUES_DISPONIBLES["sw"] == "Kiswahili"
    assert "Karibu" in get_text("welcome", "sw", nom="A", statut="free", compteur=0, limite=2, nb_matchs=0, precision=0)


def test_registre_81_a_85_resout_les_callables_et_signale_les_partielles():
    from core.feature_registry import obtenir_statut_global

    statuts = obtenir_statut_global()
    for feature_id in ("81", "82", "83", "84", "85"):
        assert statuts[feature_id]["implementation_callable"] is True
        assert statuts[feature_id]["resolution_impl"] == "fonction_trouvee"
    assert statuts["81"]["statut_impl"] == "partielle"
    assert statuts["82"]["statut_impl"] == "partielle"
    assert statuts["83"]["statut_impl"] == "partielle"
    assert statuts["84"]["statut_impl"] == "complete"
    assert statuts["85"]["statut_impl"] == "partielle"
