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
