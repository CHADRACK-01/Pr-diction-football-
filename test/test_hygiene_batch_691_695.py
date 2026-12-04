from __future__ import annotations

import json

from scripts.audit_betting_imports import verifier_absence_imports_betting
from scripts.audit_scripts import identifier_scripts_obsoletes
from scripts.detecter_duplication import detecter_duplication
from scripts.inventaire_modules import inventorier_modules_non_importes
from scripts.verifier_dependances import verifier_dependances_obsoletes


def test_audit_betting_detecte_imports_absolus_relatifs_et_litteraux(tmp_path):
    source = tmp_path / "src" / "core" / "services"
    source.mkdir(parents=True)
    (tmp_path / "src" / "core" / "services" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "core" / "services" / "usage.py").write_text(
        "import core.betting.bankroll\n"
        "from core import betting\n"
        "from .. import betting as pari\n"
        "import importlib\nimportlib.import_module('core.betting.cashout')\n"
        "# import core.betting.fictif\n",
        encoding="utf-8",
    )
    resultat = verifier_absence_imports_betting(tmp_path)
    assert resultat["suppression_autorisee_par_imports_statiques"] is False
    references = [item["reference"] for item in resultat["references"]]
    assert "core.betting.bankroll" in references
    assert "core.betting" in references
    assert "core.betting.cashout" in references
    assert len(resultat["references"]) == 4


def test_audit_betting_refuse_de_valider_si_un_fichier_est_illisible(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "inanalysable.py").write_text("def incomplet(:\n", encoding="utf-8")
    resultat = verifier_absence_imports_betting(tmp_path)
    assert resultat["suppression_autorisee_par_imports_statiques"] is False
    assert resultat["erreurs_analyse"][0]["erreur"] == "SyntaxError"


def test_inventaire_modules_resout_imports_relatifs_et_signale_orphelins(tmp_path):
    source = tmp_path / "src"
    paquet = source / "exemple"
    paquet.mkdir(parents=True)
    (source / "app.py").write_text("import exemple.utilise\n", encoding="utf-8")
    (paquet / "__init__.py").write_text("from . import relatif\n", encoding="utf-8")
    (paquet / "utilise.py").write_text("VALEUR = 1\n", encoding="utf-8")
    (paquet / "relatif.py").write_text("VALEUR = 2\n", encoding="utf-8")
    (paquet / "utilise_par_test.py").write_text("VALEUR = 5\n", encoding="utf-8")
    (paquet / "orphelin.py").write_text("VALEUR = 3\n", encoding="utf-8")
    (source / "feature_registry.py").write_text(
        "IMPLEMENTATION = 'exemple.referencee_par_registre'\n", encoding="utf-8"
    )
    (paquet / "referencee_par_registre.py").write_text("VALEUR = 6\n", encoding="utf-8")
    dossier_test = tmp_path / "test"
    dossier_test.mkdir()
    (dossier_test / "test_reference.py").write_text(
        "import exemple.utilise_par_test\n", encoding="utf-8"
    )
    resultat = inventorier_modules_non_importes(tmp_path)
    assert resultat["succes"] is True
    candidats = {item["module"] for item in resultat["modules"]}
    assert "exemple.orphelin" in candidats
    assert "exemple.utilise" not in candidats
    assert "exemple.relatif" not in candidats
    assert "exemple.utilise_par_test" not in candidats
    assert "exemple.referencee_par_registre" not in candidats
    assert "app" not in candidats


def test_inventaire_signale_une_erreur_syntaxique_sans_abandonner(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "cassé.py").write_text("def incomplet(:\n", encoding="utf-8")
    (source / "orphelin.py").write_text("VALEUR = 4\n", encoding="utf-8")
    resultat = inventorier_modules_non_importes(tmp_path)
    assert resultat["succes"] is True
    assert resultat["erreurs_analyse"][0]["erreur"] == "SyntaxError"
    assert "orphelin" in {item["module"] for item in resultat["modules"]}


def test_audit_scripts_distingue_reference_et_candidat_sans_supprimer(tmp_path):
    dossier = tmp_path / "scripts"
    dossier.mkdir()
    utilise = dossier / "utilise.py"
    candidat = dossier / "candidat.sh"
    utilise.write_text("print('ok')\n", encoding="utf-8")
    candidat.write_text("echo ok\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("Lancer scripts/utilise.py\n", encoding="utf-8")
    resultat = identifier_scripts_obsoletes(tmp_path)
    fiches = {item["script"]: item for item in resultat["scripts"]}
    assert fiches["scripts/utilise.py"]["statut"] == "reference_statique_detectee"
    assert fiches["scripts/candidat.sh"]["statut"] == "candidat_a_revue"
    assert utilise.exists() and candidat.exists()


def test_detecteur_duplication_repere_bloc_exact_sans_modifier_sources(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    premier = source / "premier.py"
    second = source / "second.py"
    bloc = "    alpha = 1\n    beta = 2\n    gamma = 3\n    delta = 4\n    epsilon = 5\n"
    premier.write_text("def premier():\n" + bloc, encoding="utf-8")
    second.write_text("def second():\n" + bloc, encoding="utf-8")
    contenu_initial = premier.read_text(encoding="utf-8")
    resultat = detecter_duplication(tmp_path, nombre_enonces_min=5)
    assert resultat["succes"] is True
    assert any(
        {item["fichier"] for item in bloc["occurrences"]} == {"src/premier.py", "src/second.py"}
        for bloc in resultat["blocs"]
    )
    assert premier.read_text(encoding="utf-8") == contenu_initial
    assert detecter_duplication(tmp_path, nombre_enonces_min=1)["succes"] is False


def test_audit_dependances_compare_uniquement_a_un_instantane_local(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text(
        "# fichier local\nrequests==2.0.0  # pin ancien\n"
        "pandas>=2.0\nflask\n-r extra.txt\nrequests==9.9.9\n",
        encoding="utf-8",
    )
    resultat = verifier_dependances_obsoletes(
        requirements,
        {"requests": "2.31.0", "pandas": "2.2.0", "flask": "3.0.0"},
    )
    assert resultat["succes"] is True
    par_nom = {item["nom"].lower(): item for item in resultat["dependances"]}
    assert par_nom["requests"]["statut"] == "obsolette_selon_instantane"
    assert par_nom["pandas"]["statut"] == "version_exacte_non_epinglee"
    assert par_nom["flask"]["statut"] == "version_exacte_non_epinglee"
    assert any("dupliquée" in item["message"] for item in resultat["erreurs"])
    assert resultat["directives_ignorees"][0]["directive"] == "-r"
    assert requirements.read_text(encoding="utf-8").startswith("# fichier local")
    sans_reference = verifier_dependances_obsoletes(requirements)
    assert sans_reference["dependances"][0]["statut"] == "obsolescence_non_verifiable_sans_instantane"


def test_audit_dependances_rejette_un_instantane_invalide(tmp_path):
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("requests==2.0.0\n", encoding="utf-8")
    resultat = verifier_dependances_obsoletes(requirements, {"requests": 123})
    assert resultat["succes"] is False


def test_cli_dependances_lit_un_json_local_sans_modification(tmp_path):
    requirements = tmp_path / "requirements.txt"
    reference = tmp_path / "versions.json"
    requirements.write_text("requests==2.0.0\n", encoding="utf-8")
    reference.write_text(json.dumps({"requests": "2.1.0"}), encoding="utf-8")
    from scripts.verifier_dependances import main

    assert main(["--requirements", str(requirements), "--versions-json", str(reference)]) == 0
    assert requirements.read_text(encoding="utf-8") == "requests==2.0.0\n"


def test_statuts_registre_refletent_migrations_bloquees():
    from core.feature_registry import obtenir_fonctionnalite

    assert obtenir_fonctionnalite(691)["statut_impl"] == "partielle"
    assert obtenir_fonctionnalite(692)["statut_impl"] == "complete"
    assert obtenir_fonctionnalite(693)["statut_impl"] == "complete"
    assert obtenir_fonctionnalite(694)["statut_impl"] == "complete"
    assert obtenir_fonctionnalite(695)["statut_impl"] == "partielle"
