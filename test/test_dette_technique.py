from __future__ import annotations

from core.feature_registry import obtenir_fonctionnalite
from scripts import dette_technique
from scripts.audit_migrations import identifier_migrations_inutiles


def test_inventaire_migrations_signale_ddl_sans_declarer_de_migration_inutile(tmp_path):
    (tmp_path / "src").mkdir()
    fichier = tmp_path / "src" / "schema.py"
    contenu = 'REQUETE = "ALTER TABLE users ADD COLUMN flag INTEGER"\n'
    fichier.write_text(contenu, encoding="utf-8")

    resultat = identifier_migrations_inutiles(tmp_path)

    assert resultat["succes"] is True
    assert resultat["operations_schema_detectees"] == [
        {
            "fichier": "src/schema.py",
            "ligne": 1,
            "operation": "ADD COLUMN",
            "statut": "evolution_schema_a_revoir",
        },
        {
            "fichier": "src/schema.py",
            "ligne": 1,
            "operation": "ALTER TABLE",
            "statut": "evolution_schema_a_revoir",
        },
    ]
    assert resultat["candidats_inutiles_confirmes"] == []
    assert resultat["historique_deploiement_disponible"] is False
    assert fichier.read_text(encoding="utf-8") == contenu


def test_inventaire_migrations_lit_sql_et_signale_erreur_ast(tmp_path):
    (tmp_path / "migrations").mkdir()
    (tmp_path / "migrations" / "001.sql").write_text(
        "CREATE TABLE example (id INTEGER);\n", encoding="utf-8"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "bad.py").write_text("def cassée(:\n", encoding="utf-8")

    resultat = identifier_migrations_inutiles(tmp_path)

    assert resultat["succes"] is False
    assert resultat["dossiers_migrations"] == ["migrations"]
    assert resultat["operations_schema_detectees"][0]["operation"] == "CREATE TABLE"
    assert resultat["erreurs_analyse"] == [{"fichier": "src/bad.py", "erreur": "SyntaxError"}]


def _installer_collecteurs_simules(monkeypatch):
    monkeypatch.setattr(
        dette_technique, "verifier_arborescence",
        lambda _racine: {"succes": True, "conforme": True, "manquants": []},
    )
    monkeypatch.setattr(
        dette_technique, "verifier_fichiers_volumineux",
        lambda _racine, _seuil: {"succes": True, "fichiers": [{"fichier": "a"}, {"fichier": "b"}]},
    )
    monkeypatch.setattr(
        dette_technique, "verifier_docstrings",
        lambda _racine: {"succes": True, "manquants": [{"nom": "x"}]},
    )
    monkeypatch.setattr(
        dette_technique, "identifier_migrations_inutiles",
        lambda _racine: {"succes": True, "operations_schema_detectees": [{"operation": "ALTER TABLE"}]},
    )
    monkeypatch.setattr(
        dette_technique, "verifier_absence_imports_betting",
        lambda _racine: {"succes": True, "nombre_references": 3},
    )
    monkeypatch.setattr(
        dette_technique, "inventorier_modules_non_importes",
        lambda _racine: {"succes": True, "modules": [{"module": "unused"}]},
    )
    monkeypatch.setattr(
        dette_technique, "identifier_scripts_obsoletes",
        lambda _racine: {"succes": True, "scripts": [
            {"statut": "candidat_a_revue"}, {"statut": "reference_statique_detectee"}
        ]},
    )
    monkeypatch.setattr(
        dette_technique, "detecter_duplication",
        lambda _racine: {"succes": True, "blocs": [{"id": 1}, {"id": 2}]},
    )
    monkeypatch.setattr(
        dette_technique, "verifier_dependances_obsoletes",
        lambda _fichier, _versions: {"succes": True, "dependances": [
            {"nom": "old", "statut": "obsolette_selon_instantane"},
            {"nom": "new", "statut": "a_jour_selon_instantane"},
        ]},
    )


def test_tableau_agrege_compteurs_et_instantane_local_sans_ecriture(tmp_path, monkeypatch):
    _installer_collecteurs_simules(monkeypatch)
    versions = {"old": "2.0", "new": "1.0"}

    resultat = dette_technique.construire_tableau_dette(
        racine=tmp_path,
        versions_reference=versions,
        seuil_fichiers_octets=2048,
    )

    assert resultat["succes"] is True
    mesures = {item["feature_id"]: item for item in resultat["mesures"]}
    assert set(mesures) == set(range(691, 700))
    assert mesures[696]["valeur"] == 0
    assert mesures[696]["statut"] == "conforme"
    assert mesures[697]["valeur"] == 2
    assert mesures[698]["valeur"] == 1
    assert mesures[699]["valeur"] == 1
    assert mesures[691]["valeur"] == 3
    assert mesures[692]["valeur"] == 1
    assert mesures[693]["valeur"] == 1
    assert mesures[694]["valeur"] == 2
    assert mesures[695]["valeur"] == 1
    assert mesures[695]["statut"] == "a_revoir"
    assert resultat["type"] == "instantane_sans_historique"
    assert resultat["limites"]
    assert list(tmp_path.iterdir()) == []


def test_tableau_marque_dependances_non_mesurees_sans_instantane(tmp_path, monkeypatch):
    _installer_collecteurs_simules(monkeypatch)

    resultat = dette_technique.construire_tableau_dette(racine=tmp_path)
    dependances = next(item for item in resultat["mesures"] if item["feature_id"] == 695)

    assert dependances["valeur"] is None
    assert dependances["statut"] == "non_mesure_sans_instantane"
    assert resultat["succes"] is True


def test_tableau_preserve_compteur_si_une_collecte_est_partielle(tmp_path, monkeypatch):
    _installer_collecteurs_simules(monkeypatch)
    monkeypatch.setattr(
        dette_technique, "verifier_docstrings",
        lambda _racine: {
            "succes": True,
            "manquants": [{"nom": "x"}],
            "erreurs": [{"fichier": "broken.py", "erreur": "SyntaxError"}],
        },
    )

    resultat = dette_technique.construire_tableau_dette(racine=tmp_path)
    docstrings = next(item for item in resultat["mesures"] if item["feature_id"] == 698)

    assert resultat["succes"] is False
    assert docstrings["valeur"] == 1
    assert docstrings["statut"] == "a_revoir_collecte_partielle"
    assert resultat["erreurs_collecte"][0]["indicateur"] == "Modules/fonctions sans docstring"


def test_rendu_markdown_affiche_les_donnees_inconnues():
    rapport = {
        "genere_le_utc": "2026-01-02T03:04:05+00:00",
        "mesures": [{
            "feature_id": 695,
            "indicateur": "Dépendances",
            "valeur": None,
            "statut": "non_mesure_sans_instantane",
            "source": "test",
        }],
    }

    markdown = dette_technique.rendre_markdown(rapport)

    assert "non mesuré" in markdown
    assert "non_mesure_sans_instantane" in markdown
    assert "a_revoir" in markdown


def test_registre_declares_les_statuts_et_limites_du_lot():
    statuts = {
        feature_id: obtenir_fonctionnalite(feature_id)["statut_impl"]
        for feature_id in range(696, 701)
    }

    assert statuts == {
        696: "complete",
        697: "complete",
        698: "complete",
        699: "partielle",
        700: "partielle",
    }
    assert "historique" in obtenir_fonctionnalite(699)["note"]
    assert "temporel" in obtenir_fonctionnalite(700)["note"]
