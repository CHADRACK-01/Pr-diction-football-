"""Tests du gestionnaire admin de fonctionnalités et de ses feature flags."""

from types import SimpleNamespace

from core.administration import feature_flags
from telegram_bot.admin import features as admin_features


def _feature(nom="Feature test", groupe="Paris", statut="complete"):
    return {"nom": nom, "groupe": groupe, "statut": statut}


def test_catalogue_complet_inclut_les_entrees_futures_et_les_flags(monkeypatch):
    monkeypatch.setattr(
        feature_flags,
        "obtenir_catalogue",
        lambda: {
            "1": _feature("Pronostic", "Prédiction", "complete"),
            "701": _feature("Nouvelle feature", "Extension", "a_implanter"),
        },
    )
    monkeypatch.setattr(
        feature_flags,
        "db_fetchall",
        lambda _query: [("1", 1, 123, "2026-12-01", None)],
    )

    catalogue = feature_flags.lister_catalogue_complet()

    assert set(catalogue) == {"1", "701"}
    assert catalogue["1"]["actif"] is True
    assert catalogue["1"]["flag_configure"] is True
    assert catalogue["1"]["proprietaire"] == 123
    assert catalogue["701"]["actif"] is False
    assert catalogue["701"]["flag_configure"] is False
    assert catalogue["701"]["statut_impl"] == "a_implanter"


def test_catalogue_charge_les_700_entrees_documentees(monkeypatch):
    monkeypatch.setattr(feature_flags, "db_fetchall", lambda _query: [])

    catalogue = feature_flags.lister_catalogue_complet()

    assert len(catalogue) == 700
    assert "1" in catalogue
    assert "700" in catalogue
    assert catalogue["700"]["statut_impl"] == "a_implanter"


def test_activation_met_a_jour_le_flag_et_historise_admin(monkeypatch):
    monkeypatch.setattr(
        feature_flags,
        "obtenir_catalogue",
        lambda: {"701": _feature("Nouvelle feature", "Extension", "a_implanter")},
    )
    writes = []
    monkeypatch.setattr(
        feature_flags,
        "db_execute",
        lambda query, params=None: writes.append((query, params)) or 1,
    )

    assert feature_flags.activer_feature("701", auteur_id=456) is True
    assert len(writes) == 2
    assert "INSERT INTO fonctionnalites_actives" in writes[0][0]
    assert writes[0][1][0:2] == ["701", 1]
    assert writes[0][1][2:4] == ["Nouvelle feature", "Extension"]
    assert "INSERT INTO historique_features" in writes[1][0]
    assert writes[1][1] == ["701", 1, 456]


def test_identifiant_inconnu_refuse_sans_ecriture(monkeypatch):
    monkeypatch.setattr(feature_flags, "obtenir_catalogue", lambda: {"1": _feature()})
    monkeypatch.setattr(feature_flags, "log_warning", lambda *_args, **_kwargs: None)
    writes = []
    monkeypatch.setattr(
        feature_flags,
        "db_execute",
        lambda *_args, **_kwargs: writes.append(True) or 1,
    )

    assert feature_flags.desactiver_feature("999", auteur_id=3) is False
    assert writes == []


def test_echec_persistance_ne_confirme_pas_l_activation(monkeypatch):
    monkeypatch.setattr(feature_flags, "obtenir_catalogue", lambda: {"1": _feature()})
    appels = []

    def ecriture(query, params=None):
        appels.append(query)
        return None

    monkeypatch.setattr(feature_flags, "db_execute", ecriture)

    assert feature_flags.activer_feature("1", auteur_id=3) is False
    assert len(appels) == 1
    assert "historique_features" not in appels[0]


class _FakeBot:
    def __init__(self):
        self.callback_handlers = []
        self.message_handlers = []
        self.answers = []
        self.edits = []

    def callback_query_handler(self, func):
        def decorator(handler):
            self.callback_handlers.append((func, handler))
            return handler
        return decorator

    def message_handler(self, commands=None):
        def decorator(handler):
            self.message_handlers.append((commands, handler))
            return handler
        return decorator

    def answer_callback_query(self, callback_id, text=None, **kwargs):
        self.answers.append((callback_id, text, kwargs))

    def edit_message_text(self, text, chat_id, message_id, **kwargs):
        self.edits.append((text, chat_id, message_id, kwargs))

    def delete_message(self, chat_id, message_id):
        self.edits.append(("deleted", chat_id, message_id, {}))


def test_callback_non_admin_refuse_avant_lecture_catalogue(monkeypatch):
    monkeypatch.setattr(admin_features, "est_administrateur", lambda _user_id: False)
    monkeypatch.setattr(
        admin_features,
        "lister_catalogue_complet",
        lambda: (_ for _ in ()).throw(AssertionError("aucune lecture attendue")),
    )
    bot = _FakeBot()
    admin_features.enregistrer_gestion_features_handlers(bot)
    filtre, handler = bot.callback_handlers[0]
    call = SimpleNamespace(
        data="fm|h",
        id="cb-1",
        from_user=SimpleNamespace(id=999),
        message=SimpleNamespace(chat=SimpleNamespace(id=888), message_id=7),
    )

    assert filtre(call) is True
    handler(call)

    assert bot.answers == [("cb-1", "Accès administrateur requis", {"show_alert": True})]


def test_callback_admin_peut_ouvrir_une_fiche(monkeypatch):
    monkeypatch.setattr(admin_features, "est_administrateur", lambda _user_id: True)
    monkeypatch.setattr(
        admin_features,
        "lister_catalogue_complet",
        lambda: {
            "1": {
                "feature_id": "1", "nom": "<Prono>", "groupe": "Paris",
                "statut_impl": "partielle", "actif": False,
                "flag_configure": False, "proprietaire": None,
                "date_creation": None, "date_expiration": None,
                "module_impl": "core.demo", "fonction_impl": "predire",
                "dependances": ["api_football"], "note_impl": "Détail <sécurisé>",
                "pret": False,
            }
        },
    )
    bot = _FakeBot()
    admin_features.enregistrer_gestion_features_handlers(bot)
    _, handler = bot.callback_handlers[0]
    call = SimpleNamespace(
        data="fm|d|1|a|0",
        id="cb-2",
        from_user=SimpleNamespace(id=123),
        message=SimpleNamespace(chat=SimpleNamespace(id=888), message_id=9),
    )

    handler(call)

    assert len(bot.edits) == 1
    texte = bot.edits[0][0]
    assert "FICHE FONCTIONNALITÉ #1" in texte
    assert "&lt;Prono&gt;" in texte
    assert "api_football" in texte
    assert "Détail &lt;sécurisé&gt;" in texte


def test_bascule_admin_persistante_transmet_auteur(monkeypatch):
    monkeypatch.setattr(admin_features, "est_administrateur", lambda _user_id: True)
    monkeypatch.setattr(
        admin_features,
        "activer_feature",
        lambda feature_id, auteur_id=None: feature_id == "1" and auteur_id == 123,
    )
    monkeypatch.setattr(
        admin_features,
        "lister_catalogue_complet",
        lambda: {
            "1": {
                "feature_id": "1", "nom": "Test", "groupe": "Paris",
                "statut_impl": "complete", "actif": True,
                "flag_configure": True, "proprietaire": None,
                "date_creation": "2026-12-04", "date_expiration": None,
                "module_impl": None, "fonction_impl": None,
                "dependances": [], "note_impl": None, "pret": True,
            }
        },
    )
    bot = _FakeBot()
    admin_features.enregistrer_gestion_features_handlers(bot)
    _, handler = bot.callback_handlers[0]
    call = SimpleNamespace(
        data="fm|t|1|1|a|0",
        id="cb-3",
        from_user=SimpleNamespace(id=123),
        message=SimpleNamespace(chat=SimpleNamespace(id=888), message_id=10),
    )

    handler(call)

    assert len(bot.edits) == 1
    assert "Activée par l’administration" in bot.edits[0][0]
