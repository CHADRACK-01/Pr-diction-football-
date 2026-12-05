from __future__ import annotations

from pathlib import Path

from scripts.verifier_arborescence import verifier_arborescence


def test_document_arborescence_decrit_les_chemins_reels_du_depot():
    racine = Path(__file__).resolve().parents[1]
    resultat = verifier_arborescence(racine)
    assert resultat["succes"] is True
    assert resultat["manquants"] == []
    texte = (racine / "docs/arborescence.md").read_text(encoding="utf-8")
    for chemin in ("src/", "scripts/", "test/", "docs/"):
        assert chemin in texte
    assert "aucun dossier autonome `migrations/`" in texte.lower()
    assert (racine / "docs/ARCHITECTURE.md").is_file()
    assert (racine / "docs/specifications/cartographie_dependances_etape_D.md").is_file()


def test_verificateur_signale_les_dossiers_ou_documents_manquants(tmp_path):
    resultat = verifier_arborescence(tmp_path)
    assert resultat["succes"] is True
    assert resultat["conforme"] is False
    assert "src" in resultat["manquants"]
    assert "docs/arborescence.md" in resultat["manquants"]


def test_verificateur_accepte_la_structure_documentee_dans_une_fixture(tmp_path):
    for chemin in (
        "src/core", "src/telegram_bot", "src/users", "src/web",
        "scripts", "test", "docs/specifications",
    ):
        (tmp_path / chemin).mkdir(parents=True, exist_ok=True)
    for chemin in (
        "docs/ARCHITECTURE.md",
        "docs/specifications/cartographie_dependances_etape_D.md",
        "docs/arborescence.md",
    ):
        (tmp_path / chemin).write_text("", encoding="utf-8")
    resultat = verifier_arborescence(tmp_path)
    assert resultat["succes"] is True
    assert resultat["conforme"] is True
    assert resultat["manquants"] == []
