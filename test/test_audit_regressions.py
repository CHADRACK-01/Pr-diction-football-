from datetime import datetime, timedelta

import pytest
from flask import Flask


def test_credit_premium_est_idempotent_et_transactionnel(monkeypatch):
    from users import credits

    class Cursor:
        def __init__(self, rowcount):
            self.rowcount = rowcount

    class Connection:
        def __init__(self):
            self.refs = set()
            self.commits = 0
            self.rollbacks = 0
            self.closed = False

        def execute(self, sql, params=()):
            if sql == "BEGIN":
                return Cursor(0)
            if sql.startswith("INSERT INTO credits_premium"):
                if params[0] in self.refs:
                    return Cursor(0)
                self.refs.add(params[0])
                return Cursor(1)
            if "UPDATE utilisateurs" in sql:
                return Cursor(1)
            if "UPDATE credits_premium" in sql:
                return Cursor(1)
            raise AssertionError(f"SQL inattendu: {sql}")

        def commit(self):
            self.commits += 1

        def rollback(self):
            self.rollbacks += 1

        def close(self):
            self.closed = True

    conn = Connection()
    monkeypatch.setattr(credits, "_assurer_table", lambda: None)
    monkeypatch.setattr(credits, "_assurer_colonne_statut_credit", lambda: None)
    monkeypatch.setattr(credits, "get_connection", lambda: conn)
    assert credits.crediter_premium("payment:1", 42, 30) == "ok"
    assert credits.crediter_premium("payment:1", 42, 30) == "deja"
    assert conn.commits == 1
    assert conn.closed


def test_credit_premium_rollback_si_utilisateur_absent(monkeypatch):
    from users import credits

    class Cursor:
        rowcount = 0

    class InsertCursor:
        rowcount = 1

    class Connection:
        def __init__(self):
            self.rollbacks = 0
            self.closed = False

        def execute(self, sql, params=()):
            if sql == "BEGIN":
                return Cursor()
            if sql.startswith("INSERT INTO credits_premium"):
                return InsertCursor()
            return Cursor()

        def rollback(self):
            self.rollbacks += 1

        def commit(self):
            raise AssertionError("Un crédit sans utilisateur ne doit pas être validé")

        def close(self):
            self.closed = True

    conn = Connection()
    monkeypatch.setattr(credits, "_assurer_table", lambda: None)
    monkeypatch.setattr(credits, "_assurer_colonne_statut_credit", lambda: None)
    monkeypatch.setattr(credits, "get_connection", lambda: conn)
    assert credits.crediter_premium("payment:missing", 404, 30) == "echec"
    assert conn.rollbacks == 1
    assert conn.closed


def test_set_parrain_ne_signale_pas_un_succes_sans_ligne(monkeypatch):
    from users import account_referral

    class Cursor:
        rowcount = 0

    class Connection:
        closed = False

        def execute(self, *args, **kwargs):
            return Cursor()

        def rollback(self):
            pass

        def close(self):
            self.closed = True

    conn = Connection()
    monkeypatch.setattr(account_referral, "get_connection", lambda: conn)
    assert account_referral.set_parrain(10, 20) is False
    assert conn.closed


def test_expiration_revalide_la_date_lue_pour_preserver_renouvellement(monkeypatch):
    from users import account_base

    expiration_expiree = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")
    monkeypatch.setattr(account_base, "db_fetchall", lambda *args, **kwargs: [(7, expiration_expiree)])
    captures = []

    def faux_execute(query, params=None, **kwargs):
        captures.append((query, params))
        return 0

    monkeypatch.setattr(account_base, "db_execute", faux_execute)
    assert account_base.expirer_premiums() == 0
    assert "date_expiration IS ?" in captures[0][0]
    assert captures[0][1] == [7, expiration_expiree]


def test_backtest_ignore_vecteurs_mal_formes_et_non_finis():
    from core.predictions.backtest import backtest

    rows = [
        {"p": [0.7, 0.2, 0.1], "cotes": [1.5, 4.0], "issue": "H"},
        {"p": [0.7, 0.2, 0.2], "cotes": [1.5, 4.0, 6.0], "issue": "H"},
        {"p": [float("nan"), 0.2, 0.1], "cotes": [1.5, 4.0, 6.0], "issue": "H"},
        {"p": [0.7, 0.2, 0.1], "cotes": [1.5, 4.0, 6.0], "issue": "H"},
    ]
    assert backtest(rows)["matchs_utiles"] == 1


def test_backtest_refuse_seuil_invalide():
    from core.predictions.backtest import backtest

    with pytest.raises(ValueError):
        backtest([], seuil_avantage=float("nan"))


def test_assurance_combine_est_independante_de_l_ordre_et_valide_les_cotes():
    from core.betting.paris_builder import assurance_combine

    selections = [{"cote": 2.0}, {"cote": 1.8}, {"cote": 2.2}]
    a = assurance_combine(selections, mise=100)
    b = assurance_combine(list(reversed(selections)), mise=100)
    assert a["gains_par_scenario"]["1_sur_3"] == pytest.approx(
        b["gains_par_scenario"]["1_sur_3"]
    )
    assert a["gains_par_scenario"]["2_sur_3"] == pytest.approx(398.67)
    assert "pas une assurance bookmaker" in a["hypothese"]
    assert assurance_combine(
        [{"cote": 2.0}, {"cote": 1.8}], mise=100, cotes_reelles=[2.0]
    ) is None


def test_secret_admin_refuse_query_string_et_accepte_entete(monkeypatch):
    from web import security

    app = Flask(__name__)
    monkeypatch.setattr(security, "verifier_token_admin", lambda value: value == "correct")
    with app.test_request_context("/admin?secret=correct"):
        assert security.secret_est_valide() is False
    with app.test_request_context("/admin", headers={"X-Admin-Secret": "correct"}):
        assert security.secret_est_valide() is True


def test_formatter_notifications_echappe_les_noms_html():
    from core.notifications.programmed import formater_conseils_matchs

    texte = formater_conseils_matchs(
        [{"home": "A <B>", "away": "C & D", "dc_pct": 0.8, "dc_label": "1X"}]
    )
    assert "A &lt;B&gt;" in texte
    assert "C &amp; D" in texte
    assert "<b>A <B></b>" not in texte


def test_initialisation_propage_echec_creation_table_et_ferme_connexion(monkeypatch):
    from users.database import maintenance

    class BadConnection:
        closed = False

        def execute(self, query, params=None):
            if "CREATE TABLE IF NOT EXISTS utilisateurs" in query:
                raise RuntimeError("create failed")
            raise AssertionError("L’initialisation ne doit pas poursuivre après l’échec")

        def commit(self):
            pass

        def close(self):
            self.closed = True

    conn = BadConnection()
    monkeypatch.setattr(maintenance, "get_connection", lambda: conn)
    with pytest.raises(RuntimeError, match="table obligatoire"):
        maintenance.initialiser_tables()
    assert conn.closed


def test_credit_premium_concurrent_n_ajoute_les_jours_qu_une_fois(monkeypatch, tmp_path):
    import sqlite3
    from concurrent.futures import ThreadPoolExecutor

    from users import credits

    db_path = tmp_path / "credits.sqlite"
    with sqlite3.connect(db_path) as setup:
        setup.execute(
            "CREATE TABLE utilisateurs (user_id INTEGER PRIMARY KEY, status TEXT, date_expiration TEXT, premium_depuis TEXT)"
        )
        setup.execute("INSERT INTO utilisateurs (user_id, status) VALUES (42, 'free')")
        setup.execute(
            "CREATE TABLE credits_premium (reference TEXT PRIMARY KEY, user_id INTEGER NOT NULL, "
            "jours INTEGER NOT NULL, source TEXT, date_creation TEXT DEFAULT CURRENT_TIMESTAMP, "
            "statut TEXT DEFAULT 'applique')"
        )

    monkeypatch.setattr(credits, "_assurer_table", lambda: None)
    monkeypatch.setattr(credits, "_assurer_colonne_statut_credit", lambda: None)
    monkeypatch.setattr(
        credits,
        "get_connection",
        lambda: sqlite3.connect(db_path, timeout=10),
    )
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda _: credits.crediter_premium("concurrent:1", 42, 30),
                range(2),
            )
        )

    assert sorted(results) == ["deja", "ok"]
    with sqlite3.connect(db_path) as verify:
        date_expiration = verify.execute(
            "SELECT date_expiration FROM utilisateurs WHERE user_id = 42"
        ).fetchone()[0]
        assert date_expiration is not None
        credit_count = verify.execute(
            "SELECT COUNT(*) FROM credits_premium WHERE reference = 'concurrent:1'"
        ).fetchone()[0]
    assert credit_count == 1


def test_telecharger_matchs_appelle_l_insertion_apres_reception(monkeypatch):
    from scripts import telecharger_matchs

    class FakeResponse:
        status_code = 200
        text = "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR\nE0,01/08/2026,Team A,Team B,1,0,H\n"

    appels = []
    monkeypatch.setattr(telecharger_matchs.requests, "get", lambda *args, **kwargs: FakeResponse())
    monkeypatch.setattr(
        telecharger_matchs,
        "_inserer_matchs_en_base",
        lambda rows: appels.append(rows) or len(rows),
    )
    assert telecharger_matchs.telecharger_tout() == 1
    assert len(appels) == 1
    assert appels[0][0]["home"] == "Team A"
