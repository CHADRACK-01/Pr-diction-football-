import json
import sqlite3
from datetime import UTC, datetime
from types import SimpleNamespace

from core import acces_donnees
from core.privacy import operations
from core.utils import logs


def _connecteur_sqlite(tmp_path):
    path = tmp_path / "privacy-batch.sqlite"
    return lambda: sqlite3.connect(path)


def test_journalisation_minimale_omet_contexte_libre_trace_et_identifiant(monkeypatch, capsys):
    alertes = []
    monkeypatch.setattr(logs, "_doit_envoyer", lambda _hash: True)
    monkeypatch.setattr(logs, "_envoyer_async", alertes.append)

    try:
        raise ValueError("token-super-secret")
    except ValueError as exc:
        logs.log_error(
            "Échec pour user@example.org et compte 987654321",
            module="PRIVACY",
            user_context={"user_id": 987654321, "username": "mon_compte"},
            api_context={"url": "https://example.test?token=api-secret", "http_body": "body-secret"},
            db_context={"query": "SELECT *", "params": "param-secret"},
            extra={"message": "extra-secret"},
            exception=exc,
        )

    sortie = capsys.readouterr().out
    alerte = "\n".join(alertes)
    for secret in ("987654321", "user@example.org", "mon_compte", "token-super-secret", "api-secret", "body-secret", "param-secret", "extra-secret"):
        assert secret not in sortie
        assert secret not in alerte
    assert "PRIVACY" in sortie
    assert "ValueError" in alerte
    assert "Trace" not in alerte
    assert "Base de données" not in alerte


def test_log_info_ne_prefixe_plus_les_identifiants_utilisateur(capsys):
    logs.log_info("Action terminée", "TEST", user_context={"user_id": 135792468})
    sortie = capsys.readouterr().out
    assert "Action terminée" in sortie
    assert "135792468" not in sortie


def test_controle_acces_proprietaire_et_admin_fail_closed(monkeypatch):
    assert acces_donnees.verifier_acces_donnees(101, "donnees_utilisateur", "export", 101)["autorise"]
    assert not acces_donnees.verifier_acces_donnees(101, "donnees_utilisateur", "export", 202)["autorise"]
    assert not acces_donnees.verifier_acces_donnees(101, "inconnue", "read", 101)["autorise"]
    assert not acces_donnees.verifier_acces_donnees(True, "donnees_utilisateur", "read", 1)["autorise"]

    from users import admin as admin_module

    monkeypatch.setattr(admin_module, "est_administrateur", lambda _user_id: True)
    assert acces_donnees.verifier_acces_donnees(7, "donnees_utilisateur", "read", 202)["autorise"]
    assert acces_donnees.verifier_acces_donnees(7, "paiements", "review")["autorise"]
    assert not acces_donnees.verifier_acces_donnees(7, "ressource_inconnue", "delete", 202)["autorise"]


def test_export_limite_aux_lignes_et_colonnes_allowlistees(monkeypatch, tmp_path):
    connecter = _connecteur_sqlite(tmp_path)
    with connecter() as conn:
        conn.execute("CREATE TABLE utilisateurs (user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, status TEXT, date_inscription TEXT, date_expiration TEXT, notifications_actives INTEGER, langue TEXT, parrain_id INTEGER, methode_paiement TEXT, secret TEXT)")
        conn.execute("INSERT INTO utilisateurs VALUES (101, 'alice', 'Alice', 'free', '2026-01-01', NULL, 1, 'fr', 202, 'Airtel', 'password-101')")
        conn.execute("INSERT INTO utilisateurs VALUES (202, 'bob', 'Bob', 'premium', '2026-01-02', NULL, 1, 'fr', NULL, 'Orange', 'password-202')")
        conn.execute("CREATE TABLE consentements_utilisateur (user_id INTEGER, version TEXT, accepte INTEGER, modifie_le TEXT, internal_secret TEXT)")
        conn.execute("INSERT INTO consentements_utilisateur VALUES (101, 'v1', 1, '2026-01-01', 'consent-secret')")
        conn.execute("CREATE TABLE paiements_attente (user_id INTEGER, abonnement TEXT, montant INTEGER, preuve_photo_id TEXT, statut TEXT, date_demande TEXT, date_validation TEXT, admin_id INTEGER)")
        conn.execute("INSERT INTO paiements_attente VALUES (101, 'premium', 100, 'file-ref-secret', 'en_attente', '2026-01-03', NULL, 999)")
        conn.execute("CREATE TABLE tickets_support (user_id INTEGER, sujet TEXT, statut TEXT, assigne_a INTEGER, details TEXT, cree_le TEXT)")
        conn.execute("INSERT INTO tickets_support VALUES (101, 'subject-secret', 'nouveau', 999, 'private details', '2026-01-03')")

    monkeypatch.setattr(operations, "get_connection", connecter)
    resultat = operations.exporter_donnees_utilisateur(101, principal_id=101)
    assert resultat["succes"] is True
    donnees = resultat["data"]
    assert donnees["utilisateurs"][0]["username"] == "alice"
    assert donnees["utilisateurs"][0]["methode_paiement"] == "Airtel"
    assert "parrain_id" not in donnees["utilisateurs"][0]
    assert donnees["consentements_utilisateur"][0]["version"] == "v1"
    assert donnees["paiements_attente"][0]["montant"] == 100
    assert donnees["tickets_support"] == [{"statut": "nouveau", "cree_le": "2026-01-03"}]
    contenu = json.dumps(resultat, ensure_ascii=False)
    for secret in ("Bob", "password-101", "password-202", "consent-secret", "file-ref-secret", "subject-secret", "private details", "999"):
        assert secret not in contenu


def test_export_refuse_demandeur_distinct_et_echec_db(monkeypatch, tmp_path):
    connecter = _connecteur_sqlite(tmp_path)
    monkeypatch.setattr(operations, "get_connection", connecter)
    assert operations.exporter_donnees_utilisateur(202, principal_id=101)["succes"] is False
    monkeypatch.setattr(operations, "get_connection", lambda: (_ for _ in ()).throw(RuntimeError("db-secret")))
    resultat = operations.exporter_donnees_utilisateur(101, principal_id=101)
    assert resultat["succes"] is False
    assert "db-secret" not in str(resultat)


def test_export_echoue_ferme_si_schema_sans_projection_sure(monkeypatch, tmp_path):
    connecter = _connecteur_sqlite(tmp_path)
    with connecter() as conn:
        conn.execute("CREATE TABLE utilisateurs (user_id INTEGER, private_secret TEXT)")
        conn.execute("INSERT INTO utilisateurs VALUES (101, 'schema-secret')")

    monkeypatch.setattr(operations, "get_connection", connecter)
    resultat = operations.exporter_donnees_utilisateur(101, principal_id=101)
    assert resultat["succes"] is False
    assert "RuntimeError" in resultat["message"]
    assert "schema-secret" not in str(resultat)


def test_retention_reference_utc_fixe_et_dates_invalides_non_purgees(monkeypatch, tmp_path):
    connecter = _connecteur_sqlite(tmp_path)
    with connecter() as conn:
        conn.execute("CREATE TABLE compteurs_jour (user_id INTEGER, date TEXT, compteur INTEGER)")
        conn.execute("INSERT INTO compteurs_jour VALUES (1, '2025-01-01', 1)")
        conn.execute("INSERT INTO compteurs_jour VALUES (1, 'date-invalide', 2)")
    monkeypatch.setattr(operations, "get_connection", connecter)
    reference = datetime(2025, 3, 1, tzinfo=UTC)
    simulation = operations.appliquer_duree_conservation({"compteurs_jour": 30}, reference_utc=reference)
    assert simulation["succes"] is True
    assert simulation["resultats"][0]["lignes_concernees"] == 1
    assert simulation["resultats"][0]["dates_invalides_ignorees"] == 1
    execution = operations.appliquer_duree_conservation(
        {"compteurs_jour": 30}, executer=True, reference_utc="2025-03-01T00:00:00Z"
    )
    assert execution["resultats"][0]["lignes_supprimees"] == 1
    with connecter() as conn:
        assert conn.execute("SELECT date FROM compteurs_jour").fetchone()[0] == "date-invalide"
    assert operations.appliquer_duree_conservation({}, reference_utc="2025-03-01")["succes"] is False


def test_cli_purge_exige_politique_et_execute_est_opt_in(monkeypatch, capsys):
    from scripts import purge_donnees

    calls = []
    monkeypatch.setattr(
        purge_donnees,
        "appliquer_duree_conservation",
        lambda politiques, executer=False, reference_utc=None: calls.append((politiques, executer, reference_utc)) or {"succes": True},
    )
    assert purge_donnees.main([]) == 2
    assert calls == []
    assert purge_donnees.main(["--politique", "compteurs_jour:90"]) == 0
    assert calls[-1][1] is False
    assert calls[-1][0] == {"compteurs_jour": 90}
    assert purge_donnees.main(["--politique", "compteurs_jour:90", "--execute"]) == 0
    assert calls[-1][1] is True
    assert purge_donnees.main(["--politique", "utilisateurs:30"]) == 2


def test_registre_structural_documente_finalites_et_statuts_du_lot():
    from pathlib import Path

    from core.feature_registry import obtenir_fonctionnalite

    fiches = operations.documenter_traitement()
    assert {fiche["id"] for fiche in fiches} == {
        "compte", "pronostics", "paiements", "support_securite", "diagnostic"
    }
    assert Path("docs/registre_traitements.md").exists()
    for feature_id in range(686, 691):
        assert obtenir_fonctionnalite(feature_id)["statut_impl"] == "complete"


def test_commande_export_est_limitee_au_chat_prive(monkeypatch):
    from telegram_bot.handlers import confidentialite

    handlers = []
    documents = []

    class FakeBot:
        def message_handler(self, **kwargs):
            return lambda function: handlers.append((kwargs, function)) or function

        def callback_query_handler(self, **kwargs):
            return lambda function: function

        def reply_to(self, message, text, **kwargs):
            message.replies.append(text)

        def send_document(self, chat_id, document, **kwargs):
            documents.append((chat_id, document.read(), kwargs))

    bot = FakeBot()
    confidentialite.enregistrer_confidentialite_handlers(bot)
    export_handler = next(
        function for filters, function in handlers
        if filters.get("commands") == ["exporter_mes_donnees"]
    )
    monkeypatch.setattr(
        confidentialite,
        "exporter_donnees_utilisateur",
        lambda user_id, principal_id: {"succes": True, "subject": {"telegram_user_id": user_id}},
    )

    groupe = SimpleNamespace(
        from_user=SimpleNamespace(id=101), chat=SimpleNamespace(id=-1, type="group"), replies=[]
    )
    export_handler(groupe)
    assert documents == []
    assert "conversation privée" in groupe.replies[0]

    prive = SimpleNamespace(
        from_user=SimpleNamespace(id=101), chat=SimpleNamespace(id=101, type="private"), replies=[]
    )
    export_handler(prive)
    assert len(documents) == 1
    assert documents[0][0] == 101
    assert b'"telegram_user_id": 101' in documents[0][1]
    assert "exporter_mes_donnees" in confidentialite._COMMANDES_SANS_CONSENTEMENT
