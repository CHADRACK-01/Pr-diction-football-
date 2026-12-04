import math

from core.betting.outils_paris import comparer_bookmakers_rdc
from core.data.outils_donnees import (
    comparer_compo_predite_officielle,
    stats_arbitre,
)
from core.feature_registry import obtenir_fonctionnalite
from core.predictions.outils_prediction import pronostic_corners_cartons


def test_stats_arbitre_ne_fabrique_pas_de_donnees():
    resultat = stats_arbitre(17)

    assert resultat["succes"] is False
    assert resultat["disponible"] is False
    assert resultat["stats"] is None
    assert resultat["cartons_moyen"] is None


def test_comparaison_compositions_identifie_predictions_manquees_et_omissions():
    resultat = comparer_compo_predite_officielle(
        ["Gardien", "Ailier prédit"], ["Gardien", "Défenseur officiel"]
    )

    assert resultat["succes"] is True
    assert resultat["correspondances"] == ["Gardien"]
    assert resultat["absents"] == ["Ailier prédit"]
    assert resultat["omissions"] == ["Défenseur officiel"]
    assert resultat["taux_precision"] == 50.0


def test_pronostic_corners_cartons_refuse_les_moyennes_absentes():
    resultat = pronostic_corners_cartons({"match_id": 42})

    assert resultat["succes"] is False
    assert resultat["prono_corners"] is None
    assert resultat["prono_cartons"] is None
    assert resultat["cote_estimee"] is None


def test_pronostic_corners_cartons_utilise_les_moyennes_fournies_sans_cote_fictive():
    resultat = pronostic_corners_cartons(
        {"corners_moyen": 10.2, "cartons_moyen": 2.1}
    )

    assert resultat["succes"] is True
    assert resultat["prono_corners"] == "Over 9.5"
    assert resultat["prono_cartons"] == "Under 3.5"
    assert resultat["cote_estimee"] is None


def test_comparateur_bookmakers_signale_absence_de_donnees():
    resultat = comparer_bookmakers_rdc(42)

    assert resultat["succes"] is False
    assert resultat["disponible"] is False
    assert resultat["meilleure_cote"] is None
    assert resultat["bookmakers"] == []


def test_comparateur_bookmakers_calcule_depuis_cotes_fournies():
    resultat = comparer_bookmakers_rdc(
        42,
        [
            {"nom": "A", "cote_1": 2.1, "cote_nul": 3.0, "cote_2": 3.4},
            {"nom": "B", "cote_1": 2.3, "cote_nul": 3.2, "cote_2": 3.1},
        ],
    )

    assert resultat["succes"] is True
    assert resultat["disponible"] is True
    assert resultat["meilleure_cote"] == {"1": 2.3, "N": 3.2, "2": 3.4}


def test_comparateur_bookmakers_rejette_les_cotes_invalides():
    resultat = comparer_bookmakers_rdc(
        42, [{"nom": "A", "cote_1": 1, "cote_nul": 3, "cote_2": 4}]
    )

    assert resultat["succes"] is False
    assert resultat["disponible"] is False


def test_comparateur_bookmakers_rejette_les_cotes_non_finies():
    resultat = comparer_bookmakers_rdc(
        42,
        [{"nom": "A", "cote_1": math.inf, "cote_nul": 3, "cote_2": 4}],
    )

    assert resultat["succes"] is False
    assert resultat["disponible"] is False


def test_pronostic_corners_cartons_rejette_nan():
    resultat = pronostic_corners_cartons(
        {"corners_moyen": math.nan, "cartons_moyen": 3.0}
    )

    assert resultat["succes"] is False
    assert resultat["prono_corners"] is None


def test_registre_pointe_vers_les_implementations_reelles_et_sources_manquantes():
    corners = obtenir_fonctionnalite(9)
    bookmakers = obtenir_fonctionnalite(14)
    arbitre = obtenir_fonctionnalite(25)

    assert corners["impl_module"] == "core.predictions.outils_prediction"
    assert bookmakers["impl_module"] == "core.betting.outils_paris"
    assert bookmakers["statut_impl"] == "partielle"
    assert bookmakers["dependances_externes"] == ["cotes_bookmakers"]
    assert arbitre["impl_module"] == "core.data.outils_donnees"
    assert arbitre["statut_impl"] == "partielle"
