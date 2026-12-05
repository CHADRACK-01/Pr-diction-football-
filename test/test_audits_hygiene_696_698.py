from __future__ import annotations

import subprocess

from scripts.verifier_docstrings import verifier_docstrings
from scripts.verifier_fichiers_volumineux import verifier_fichiers_volumineux


def _initialiser_git(racine):
    subprocess.run(["git", "init", "-q"], cwd=racine, check=True)
    subprocess.run(
        ["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.invalid", "add", "--all"],
        cwd=racine,
        check=True,
    )


def test_audit_fichiers_git_seuil_inclusif_binaire_et_non_suivi(tmp_path):
    (tmp_path / "taille_exacte.txt").write_bytes(b"x" * 10)
    (tmp_path / "image.bin").write_bytes(b"\x00" + b"x" * 2)
    (tmp_path / "petit.txt").write_bytes(b"ok")
    _initialiser_git(tmp_path)
    (tmp_path / "non_suivi.bin").write_bytes(b"\x00" * 50)

    resultat = verifier_fichiers_volumineux(tmp_path, seuil_octets=10)

    assert resultat["succes"] is True
    par_nom = {item["fichier"]: item for item in resultat["fichiers"]}
    assert set(par_nom) == {"taille_exacte.txt", "image.bin"}
    assert "taille_superieure_ou_egale_au_seuil" in par_nom["taille_exacte.txt"]["motifs"]
    assert par_nom["image.bin"]["binaire_probable"] is True
    assert "non_suivi.bin" not in par_nom


def test_audit_fichiers_git_refuse_seuil_invalide_et_hors_depot(tmp_path):
    assert verifier_fichiers_volumineux(tmp_path, seuil_octets=0)["succes"] is False
    hors_depot = tmp_path / "absent"
    hors_depot.mkdir()
    resultat = verifier_fichiers_volumineux(hors_depot)
    assert resultat["succes"] is False
    assert resultat["fichiers"] == []


def test_audit_docstrings_ast_nom_module_fonction_et_aucune_execution(tmp_path):
    source = tmp_path / "src" / "core"
    source.mkdir(parents=True)
    (source / "bon.py").write_text(
        '"""Module documenté."""\n\ndef ok():\n    """Fonction documentée."""\n    return 1\n',
        encoding="utf-8",
    )
    (source / "manquant.py").write_text(
        "x = 1\nclass C:\n    def sans_doc(self):\n        return x\n",
        encoding="utf-8",
    )
    (source / "non_execute.py").write_text(
        '"""Le code est seulement analysé."""\nraise RuntimeError("ne pas exécuter")\n',
        encoding="utf-8",
    )

    resultat = verifier_docstrings(tmp_path)

    assert resultat["succes"] is True
    assert resultat["modules_analyses"] == 3
    assert {(item["nom"], item["type"]) for item in resultat["manquants"]} == {
        ("core.manquant", "module"),
        ("core.manquant.C.sans_doc", "fonction"),
    }


def test_audit_docstrings_signale_les_fichiers_invalides_sans_abandonner(tmp_path):
    source = tmp_path / "src" / "core"
    source.mkdir(parents=True)
    (source / "ok.py").write_text('"""Valide."""\n', encoding="utf-8")
    (source / "bad.py").write_text("def invalide(:\n", encoding="utf-8")

    resultat = verifier_docstrings(tmp_path)

    assert resultat["succes"] is False
    assert resultat["modules_analyses"] == 1
    assert resultat["erreurs"] == [{"fichier": "src/core/bad.py", "erreur": "SyntaxError"}]
