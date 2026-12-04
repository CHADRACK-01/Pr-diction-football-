import sqlite3

from core.feature_registry import obtenir_fonctionnalite
from core.privacy import operations


def _connexion_fichier(tmp_path):
    chemin = tmp_path / "privacy-test.sqlite"

    def connecter():
        return sqlite3.connect(chemin)

    return connecter


def test_inventaire_identifie_les_categories_et_limites():
    resultat = operations.inventorier_donnees_personnelles()
    tables = {item["table"] for item in resultat["donnees"]}
    assert resultat["succes"] is True
    assert "utilisateurs" in tables
    assert "paiements_attente" in tables
    assert "consentements_utilisateur" in tables
    assert resultat["limites"]


def test_consentement_versionne_accepte_refuse_et_echec_ferme(monkeypatch, tmp_path):
    connecter = _connexion_fichier(tmp_path)
    with connecter() as conn:
        conn.execute(
            "CREATE TABLE consentements_utilisateur (user_id INTEGER PRIMARY KEY, version TEXT NOT NULL, accepte INTEGER NOT NULL, modifie_le TEXT DEFAULT CURRENT_TIMESTAMP)"
        )
    monkeypatch.setattr(operations, "get_connection", connecter)
    assert operations.consentement_valide(12345) is False
    assert operations.recueillir_consentement(12345, True)["succes"] is True
    assert operations.consentement_valide(12345) is True
    assert operations.consentement_valide(12345, "v2") is False
    assert operations.recueillir_consentement(12345, False)["succes"] is True
    assert operations.consentement_valide(12345) is False
    assert operations.recueillir_consentement(True, True)["succes"] is False
    monkeypatch.setattr(operations, "get_connection", lambda: (_ for _ in ()).throw(RuntimeError()))
    assert operations.consentement_valide(12345) is False


def test_retention_est_simulation_par_defaut_puis_purge_expresse(monkeypatch, tmp_path):
    connecter = _connexion_fichier(tmp_path)
    with connecter() as conn:
        conn.execute("CREATE TABLE compteurs_jour (user_id INTEGER, date TEXT, compteur INTEGER)")
        conn.execute("INSERT INTO compteurs_jour VALUES (1, datetime('now', '-100 days'), 2)")
        conn.execute("INSERT INTO compteurs_jour VALUES (1, datetime('now', '-2 days'), 1)")
    monkeypatch.setattr(operations, "get_connection", connecter)
    simulation = operations.appliquer_duree_conservation({"compteurs_jour": 30})
    assert simulation["succes"] is True
    assert simulation["mode"] == "simulation"
    assert simulation["resultats"][0]["lignes_concernees"] == 1
    with connecter() as conn:
        assert conn.execute("SELECT COUNT(*) FROM compteurs_jour").fetchone()[0] == 2
    purge = operations.appliquer_duree_conservation({"compteurs_jour": 30}, executer=True)
    assert purge["resultats"][0]["lignes_supprimees"] == 1
    with connecter() as conn:
        assert conn.execute("SELECT COUNT(*) FROM compteurs_jour").fetchone()[0] == 1


def test_retention_refuse_tables_non_allowlistees_et_delais_invalides():
    assert operations.appliquer_duree_conservation({"utilisateurs": 30})["succes"] is False
    assert operations.appliquer_duree_conservation({"compteurs_jour": 0})["succes"] is False
    assert operations.appliquer_duree_conservation({"sessions_pronostic": True})["succes"] is False


def test_effacement_demande_confirmation_et_supprime_dans_une_transaction(monkeypatch, tmp_path):
    connecter = _connexion_fichier(tmp_path)
    with connecter() as conn:
        conn.executescript(
            """
            CREATE TABLE utilisateurs (user_id INTEGER PRIMARY KEY, parrain_id INTEGER);
            CREATE TABLE compteurs_jour (user_id INTEGER, date TEXT, compteur INTEGER);
            CREATE TABLE codes_premium (code TEXT PRIMARY KEY, utilise_par INTEGER);
            CREATE TABLE paiements_attente (user_id INTEGER, preuve_photo_id TEXT);
            CREATE TABLE consentements_utilisateur (user_id INTEGER PRIMARY KEY, version TEXT, accepte INTEGER);
            INSERT INTO utilisateurs VALUES (10001, NULL);
            INSERT INTO utilisateurs VALUES (10002, 10001);
            INSERT INTO compteurs_jour VALUES (10001, '2026-01-01', 4);
            INSERT INTO codes_premium VALUES ('USED', 10001);
            INSERT INTO paiements_attente VALUES (10001, 'photo-secret');
            INSERT INTO consentements_utilisateur VALUES (10001, 'v1', 1);
            """
        )
    monkeypatch.setattr(operations, "get_connection", connecter)
    assert operations.effacer_donnees_utilisateur(10001)["confirmation_requise"] is True
    with connecter() as conn:
        assert conn.execute("SELECT COUNT(*) FROM utilisateurs WHERE user_id=10001").fetchone()[0] == 1
    resultat = operations.effacer_donnees_utilisateur(10001, confirmer=True)
    assert resultat["succes"] is True
    with connecter() as conn:
        assert conn.execute("SELECT COUNT(*) FROM utilisateurs WHERE user_id=10001").fetchone()[0] == 0
        assert conn.execute("SELECT parrain_id FROM utilisateurs WHERE user_id=10002").fetchone()[0] is None
        assert conn.execute("SELECT utilise_par FROM codes_premium WHERE code='USED'").fetchone()[0] is None
        assert conn.execute("SELECT COUNT(*) FROM paiements_attente WHERE user_id=10001").fetchone()[0] == 0


def test_effacement_sur_erreur_n_annonce_pas_de_succes(monkeypatch):
    monkeypatch.setattr(operations, "get_connection", lambda: (_ for _ in ()).throw(RuntimeError()))
    resultat = operations.effacer_donnees_utilisateur(10001, confirmer=True)
    assert resultat["succes"] is False
    assert resultat["supprimees"] == {}


def test_anonymisation_masque_identifiants_et_preserve_date():
    texte = "user_id=123456 username=@joueur_test email=contact@example.org tel=+243812345678 date=2026-12-04"
    resultat = operations.anonymiser_journal(texte)
    assert resultat["succes"] is True
    assert "123456" not in resultat["texte"]
    assert "joueur_test" not in resultat["texte"]
    assert "contact@example.org" not in resultat["texte"]
    assert "+243812345678" not in resultat["texte"]
    assert "2026-12-04" in resultat["texte"]
    assert operations.anonymiser_journal("ID=123456", ["123456"])["texte"] == "ID=[IDENTIFIANT_MASQUÉ]"
    assert operations.anonymiser_journal(None)["succes"] is False


def test_logger_anonymise_avant_impression_et_envoi(monkeypatch, capsys):
    from core.utils import logs

    alertes = []
    monkeypatch.setattr(logs, "_envoyer_async", alertes.append)
    logs.log_error(
        "Échec pour user 123456, contacte contact@example.org",
        module="TEST_PRIVACY",
        user_context={"user_id": 123456, "username": "joueur_test"},
    )
    sortie = capsys.readouterr().out
    assert "123456" not in sortie
    assert "contact@example.org" not in sortie
    assert "123456" not in alertes[0]
    assert "joueur_test" not in alertes[0]
    assert "contact@example.org" not in alertes[0]


def test_registre_ids_681_a_685():
    for feature_id in range(681, 686):
        feature = obtenir_fonctionnalite(feature_id)
        assert feature["statut_impl"] == "complete"
        assert feature["dependances_externes"] == []
