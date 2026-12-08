from core.education import editorial
from core.feature_registry import obtenir_fonctionnalite


def test_audit_libelles_retourne_diagnostic_structure():
    resultat = editorial.verifier_libelles()
    assert resultat["nombre_cles"] > 0
    assert set(resultat["langues"]) == {"fr", "en", "ln", "sw"}
    assert isinstance(resultat["cles_manquantes"], dict)
    assert isinstance(resultat["anomalies"], list)


def test_traduction_existante_inconnue_et_fallback():
    connue = editorial.traduire_message("aide", "fr")
    assert connue["succes"] is True
    assert "AIDE" in connue["texte"]
    inconnue = editorial.traduire_message("cle_absente_de_test", "fr")
    assert inconnue["succes"] is False
    assert inconnue["texte"] == "cle_absente_de_test"
    langue_inconnue = editorial.traduire_message("aide", "xx")
    assert langue_inconnue["langue"] == "fr"


def test_traduction_formate_les_variables_et_refuse_cle_vide():
    resultat = editorial.traduire_message("limite_atteinte", "fr", limite=3)
    assert resultat["succes"] is True
    assert "3" in resultat["texte"]
    assert editorial.traduire_message(" ")["succes"] is False


def test_notes_version_ne_fabriquent_aucun_changement():
    notes = editorial.rediger_notes_version("1.2.0", ["Aide mise à jour", "Correctif"])
    assert notes["succes"] is True
    assert "Aide mise à jour" in notes["notes"]
    assert editorial.rediger_notes_version("1.2.0", [""])["succes"] is False
    assert editorial.rediger_notes_version("", ["Modification"])["succes"] is False
    assert editorial.rediger_notes_version("1", "texte brut")["succes"] is False


def test_interpretation_statistiques_gere_fraction_pourcent_et_valeurs_invalides():
    resultat = editorial.expliquer_statistiques(
        {"accuracy": 0.8, "precision": 75, "echantillon": 42, "inconnu": 10, "recall": float("nan")}
    )
    assert resultat["succes"] is True
    assert len(resultat["explications"]) == 3
    assert "80.0 %" in resultat["explications"][0]["explication"]
    assert "ne garantissent" in resultat["avertissement"]
    assert editorial.expliquer_statistiques({"accuracy": True})["succes"] is False
    assert editorial.expliquer_statistiques([])["succes"] is False


def test_registre_documente_ids_677_a_680():
    for feature_id in range(677, 681):
        fonctionnalite = obtenir_fonctionnalite(feature_id)
        assert fonctionnalite["statut_impl"] == "complete"
        assert fonctionnalite["dependances_externes"] == []
