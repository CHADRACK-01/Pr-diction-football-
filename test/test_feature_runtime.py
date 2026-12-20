from core import feature_registry
from core.catalog import runtime_700


def test_registry_resolves_source_symbols_instead_of_trusting_labels():
    assert feature_registry.inspecter_implementation("2") == {
        "resolution": "fonction_trouvee",
        "callable": True,
    }
    assert feature_registry.inspecter_implementation("21") == {
        "resolution": "fonction_trouvee",
        "callable": True,
    }
    assert feature_registry.inspecter_implementation("137") == {
        "resolution": "fonction_trouvee",
        "callable": True,
    }
    assert feature_registry.obtenir_fonctionnalite(137)["statut_impl"] == "partielle"


def test_feature_environment_variable_is_stable_and_range_checked():
    assert runtime_700.nom_variable_activation(1) == "FEATURE_001_ENABLED"
    assert runtime_700.nom_variable_activation("700") == "FEATURE_700_ENABLED"

    try:
        runtime_700.nom_variable_activation(701)
    except ValueError as exc:
        assert "1-700" in str(exc)
    else:
        raise AssertionError("Feature IDs outside the supported range must fail")


def test_runtime_requires_explicit_activation_before_execution(monkeypatch):
    monkeypatch.setenv("FEATURE_002_ENABLED", "true")
    result = runtime_700.executer_fonctionnalite(2)

    assert result["etat"] == "pret"
    assert result["activation"]["source"] == "environnement"


def test_runtime_executes_only_explicitly_requested_callable(monkeypatch):
    monkeypatch.setenv("FEATURE_002_ENABLED", "on")
    result = runtime_700.executer_fonctionnalite(
        2,
        {"executer": True, "arguments": {"proba": 0.6, "cote": 2.0}},
    )

    assert result["etat"] == "executee"
    assert result["resultat"] is True


def test_runtime_reports_missing_arguments_without_calling(monkeypatch):
    monkeypatch.setenv("FEATURE_002_ENABLED", "1")
    result = runtime_700.executer_fonctionnalite(
        2,
        {"executer": True, "arguments": {"proba": 0.6}},
    )

    assert result["etat"] == "arguments_invalides"


def test_runtime_rejects_invalid_environment_toggle(monkeypatch):
    monkeypatch.setenv("FEATURE_002_ENABLED", "enabled")
    result = runtime_700.executer_fonctionnalite(2)

    assert result["etat"] == "configuration_invalide"
    assert result["activation"]["variable"] == "FEATURE_002_ENABLED"


def test_runtime_does_not_report_partial_provider_adapter_as_complete(monkeypatch):
    monkeypatch.setenv("FEATURE_003_ENABLED", "true")
    monkeypatch.delenv("API_FOOTBALL_KEY_1", raising=False)
    monkeypatch.delenv("API_FOOTBALL_KEY_2", raising=False)
    result = runtime_700.executer_fonctionnalite(3)

    assert result["etat"] == "dependances_manquantes"
    assert result["dependances"]["variables_manquantes"] == [
        "API_FOOTBALL_KEY_1",
        "API_FOOTBALL_KEY_2",
    ]


def test_runtime_reports_partial_feature_implementation(monkeypatch):
    identifiant = sorted(feature_registry._IDS_REPLI, key=int)[0]
    assert identifiant in feature_registry._IDS_REPLI
    assert feature_registry.obtenir_fonctionnalite(identifiant)["statut_impl"] == "partielle"

    monkeypatch.setenv(runtime_700.nom_variable_activation(identifiant), "true")
    result = runtime_700.executer_fonctionnalite(identifiant)

    assert result["etat"] == "implementation_partielle"
    assert result["implementation_callable"] is True


def test_runtime_rejects_unknown_feature():
    assert runtime_700.executer_fonctionnalite(701)["etat"] == "invalide"


def test_catalogue_ui_source_status_overrides_stale_catalogue_status():
    from core.catalog.catalogue_fonctionnalites import obtenir_catalogue

    catalogue = obtenir_catalogue()["45"]
    source = feature_registry.obtenir_statut_global()["45"]

    assert catalogue["statut"] == "a_implanter"
    assert source["statut_impl"] == "complete"
    assert source["implementation_callable"] is True


def test_distribution_and_experience_mappings_resolve_to_real_functions():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "16", "22", "38", "50", "75", "76", "80", "81",
        "82", "85", "34", "36", "67", "68", "69", "93", "94", "96", "97",
    ):
        assert status[feature_id]["resolution_impl"] == "fonction_trouvee"
        assert status[feature_id]["implementation_callable"] is True


def test_extension_mappings_resolve_to_real_local_functions():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "138", "139", "145", "146", "149", "150", "163", "164",
        "165", "168", "179", "193", "202", "216", "219", "257", "265", "270",
    ):
        assert status[feature_id]["resolution_impl"] == "fonction_trouvee"
        assert status[feature_id]["implementation_callable"] is True


def test_administration_and_distribution_mappings_resolve_to_real_functions():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "99", "100", "101", "102", "103", "104", "105", "106",
        "107", "108", "109", "110", "111", "114", "115", "116",
        "117", "118", "119", "120", "121", "122", "123", "124",
        "125", "126", "127", "128", "129", "132", "136",
    ):
        assert status[feature_id]["resolution_impl"] == "fonction_trouvee"
        assert status[feature_id]["implementation_callable"] is True


def test_corrected_module_and_method_mappings_resolve():
    status = feature_registry.obtenir_statut_global()

    for feature_id in ("18", "33", "40", "55", "74", "77", "78", "87", "89", "137"):
        assert status[feature_id]["implementation_callable"] is True
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }


def test_extension_451_550_batch_resolves_real_local_sources():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "455", "456", "459", "460", "466", "467", "469", "470",
        "472", "473", "474", "475", "477", "479", "481", "482",
        "485", "488", "489", "490", "491", "492", "494", "495",
        "496", "497", "498", "499", "500", "501", "502", "503",
        "504", "505", "506", "507", "508", "512", "513", "514",
        "515", "516", "518", "521", "522", "527", "528", "529",
        "530", "531", "532", "533", "534", "535", "538", "539",
        "541", "543", "546", "547", "548", "549",
    ):
        assert status[feature_id]["implementation_callable"] is True
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }


def test_extension_275_350_batch_resolves_real_local_sources():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "275", "276", "277", "279", "280", "281", "283", "289",
        "295", "297", "298", "299", "300", "301", "303", "304",
        "305", "307", "311", "312", "313", "314", "315", "317",
        "318", "320", "326", "327", "330", "333", "335", "336",
        "337", "338", "340", "342", "343", "345", "346", "348",
        "350",
    ):
        assert status[feature_id]["implementation_callable"] is True
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }

    assert status["31"]["implementation_callable"] is True
    assert status["32"]["resolution_impl"] == "fonction_trouvee"


def test_early_extension_batch_resolves_real_local_sources():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "140", "141", "142", "143", "144", "147", "148",
        "152", "154", "155", "159", "161",
    ):
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }
        assert status[feature_id]["implementation_callable"] is True


def test_next_extension_batch_resolves_real_local_sources():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "166", "167", "169", "170", "171", "172", "173",
        "174", "175", "176", "178", "180", "181", "182",
        "185", "186", "188", "190", "192", "194", "196", "198",
    ):
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }
        assert status[feature_id]["implementation_callable"] is True


def test_extension_201_274_batch_resolves_real_local_sources():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "201", "205", "206", "207", "208", "209", "210", "211",
        "212", "217", "218", "220", "222", "227", "230", "231",
        "233", "234", "235", "236", "237", "238", "239", "240",
        "241", "242", "243", "244", "245", "246", "248", "249",
        "251", "255", "256", "260", "264", "267", "268", "269",
        "271", "272", "273", "274",
    ):
        assert status[feature_id]["implementation_callable"] is True
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }


def test_extension_351_450_batch_resolves_real_local_sources():
    status = feature_registry.obtenir_statut_global()

    for feature_id in (
        "351", "352", "353", "354", "355", "356", "358", "359",
        "360", "361", "362", "363", "364", "365", "366", "367",
        "368", "369", "371", "372", "373", "374", "376", "377",
        "378", "379", "383", "384", "385", "386", "388", "389",
        "390", "392", "393", "396", "398", "400", "401", "402",
        "404", "408", "409", "411", "412", "413", "414", "416",
        "417", "418", "421", "422", "423", "424", "426", "428",
        "431", "432", "433", "434", "435", "436", "437", "438",
        "439", "440", "442", "443", "444", "448", "449", "450",
    ):
        assert status[feature_id]["implementation_callable"] is True
        assert status[feature_id]["resolution_impl"] in {
            "fonction_trouvee",
            "classe_trouvee",
        }


def test_all_catalogue_entries_have_a_source_mapping():
    status = feature_registry.obtenir_statut_global()

    unresolved = [
        feature_id
        for feature_id, item in status.items()
        if item["resolution_impl"] == "mapping_absent"
    ]
    assert unresolved == []


def test_inventaire_repartit_chaque_fonctionnalite_dans_une_seule_categorie():
    inventaire = feature_registry.inventorier_fonctionnalites()
    statuts = feature_registry.obtenir_statut_global()

    categorisees = (
        inventaire["operationnelles"]
        + inventaire["sous_dependance"]
        + inventaire["partielles"]
        + inventaire["a_implanter"]
    )
    assert inventaire["total"] == len(statuts)
    assert sorted(categorisees, key=int) == sorted(statuts, key=int)


def test_inventaire_distingue_operationnelles_partielle_et_sous_dependance():
    inventaire = feature_registry.inventorier_fonctionnalites()
    statuts = feature_registry.obtenir_statut_global()

    for feature_id in inventaire["operationnelles"]:
        assert statuts[feature_id]["pret"] is True

    for feature_id in inventaire["sous_dependance"]:
        assert statuts[feature_id]["statut_impl"] == "complete"
        assert statuts[feature_id]["dependances_externes"]

    for feature_id in inventaire["partielles"]:
        assert statuts[feature_id]["statut_impl"] == "partielle"
