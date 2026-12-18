import core.catalog.extension_138_274 as extension
from core.feature_registry import _IDS_REPLI, obtenir_statut_global

IDENTIFIANTS = (
    "140",
    "141",
    "142",
    "143",
    "144",
    "147",
    "148",
    "151",
    "152",
    "153",
    "154",
    "155",
    "156",
    "157",
    "158",
)

FONCTIONS = {
    "140": "creer_campagne_promo",
    "141": "gerer_revendeur",
    "142": "calculer_revenus_revendeur",
    "143": "tableau_bord_revendeur",
    "144": "bannir_utilisateur",
    "147": "blacklister_utilisateur",
    "148": "utilisateur_blackliste",
    "151": "configurer_acces_admin",
    "152": "creer_session_admin",
    "153": "verifier_session_admin",
    "154": "lire_session_admin",
    "155": "lire_journal_audit",
    "156": "journaliser_evenement_audit",
    "157": "filtrer_journal_audit",
    "158": "exporter_journal_audit",
}


def test_tranche_140_158_implementation_dediee_et_complete():
    from core import feature_registry

    statut = feature_registry.obtenir_statut_global()

    for feature_id in IDENTIFIANTS:
        item = statut[feature_id]
        assert item["implementation_dediee"] is True
        assert item["implementation_callable"] is True
        assert item["statut_impl"] == "complete"
        assert feature_id not in feature_registry._IDS_REPLI


def test_tranche_140_158_fonctions_appelables_et_deterministes():
    from core.catalog import extension_138_274

    for feature_id, nom_fonction in FONCTIONS.items():
        fonction = getattr(extension_138_274, nom_fonction)
        premier = fonction()
        second = fonction()
        assert premier == second
        assert premier["fonctionnalite"] == feature_id


def test_feature_151_est_prete_dans_le_runtime(monkeypatch):
    from core.catalog import runtime_700

    monkeypatch.setenv("FEATURE_151_ENABLED", "true")

    resultat = runtime_700.executer_fonctionnalite(151)

    assert resultat["etat"] == "pret"

FONCTIONS = (
    "creer_campagne_promo",
    "gerer_revendeur",
    "calculer_revenus_revendeur",
    "tableau_bord_revendeur",
    "bannir_utilisateur",
    "blacklister_utilisateur",
    "utilisateur_blackliste",
    "configurer_acces_admin",
    "creer_session_admin",
    "verifier_session_admin",
    "lire_session_admin",
    "lire_journal_audit",
    "journaliser_evenement_audit",
    "filtrer_journal_audit",
    "exporter_journal_audit",
)


def test_tranche_140_158_est_dediee_callable_et_prete():
    statuts = obtenir_statut_global()
    for feature_id in IDENTIFIANTS:
        info = statuts[feature_id]
        assert info["implementation_dediee"] is True
        assert info["implementation_callable"] is True
        assert info["pret"] is True
        assert feature_id not in _IDS_REPLI


def test_tranche_140_158_mappe_le_module_et_la_fonction():
    statuts = obtenir_statut_global()
    for feature_id, nom_fonction in zip(IDENTIFIANTS, FONCTIONS):
        info = statuts[feature_id]
        assert info["impl_module"] == "core.catalog.extension_138_274"
        assert info["impl_function"] == nom_fonction
        assert callable(getattr(extension, nom_fonction))


def test_tranche_140_158_fonctions_appelables_sans_argument_et_deterministes():
    for feature_id, nom_fonction in zip(IDENTIFIANTS, FONCTIONS):
        fonction = getattr(extension, nom_fonction)
        premier = fonction()
        second = fonction()
        assert premier == second
        assert premier["fonctionnalite"] == feature_id
