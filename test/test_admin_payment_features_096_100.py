from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import pytest

from core.adaptateurs import paiements as adaptateurs_paiements
from core.administration import admin_outils
from users import admin as users_admin
from users import paiements as users_paiements


class ConnProxy:
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


@pytest.fixture

def db(monkeypatch):
    raw = sqlite3.connect(":memory:")
    raw.executescript("""
        CREATE TABLE utilisateurs (user_id INTEGER PRIMARY KEY, status TEXT,
          date_expiration TEXT, premium_depuis TEXT);
        CREATE TABLE logs_admin (id INTEGER PRIMARY KEY, admin_id INTEGER, action TEXT, details TEXT);
        CREATE TABLE paiements_attente (id INTEGER PRIMARY KEY, user_id INTEGER, abonnement TEXT,
          montant INTEGER, preuve_photo_id TEXT, statut TEXT, date_demande TEXT,
          date_validation TEXT, admin_id INTEGER, operateur TEXT, reference_externe TEXT,
          numero_expediteur TEXT);
        CREATE UNIQUE INDEX ux_test_paiement_reference ON paiements_attente(operateur, reference_externe)
          WHERE operateur IS NOT NULL AND operateur != '' AND reference_externe IS NOT NULL AND reference_externe != '';
        CREATE TABLE codes_premium (code TEXT PRIMARY KEY, jours INTEGER, utilise INTEGER DEFAULT 0,
          utilise_par INTEGER, date_creation TEXT DEFAULT CURRENT_TIMESTAMP, date_utilisation TEXT);
        CREATE TABLE codes_promo (code TEXT PRIMARY KEY, type_reduction TEXT, valeur REAL,
          limite_utilisation INTEGER DEFAULT 0, deja_utilise INTEGER DEFAULT 0,
          jours_premium INTEGER DEFAULT 1, date_creation TEXT DEFAULT CURRENT_TIMESTAMP,
          campaign_id INTEGER, date_expiration TEXT);
    """)
    proxy = ConnProxy(raw)
    monkeypatch.setattr(admin_outils, "get_connection", lambda: proxy)
    monkeypatch.setattr(users_paiements, "get_connection", lambda: proxy)
    monkeypatch.setattr(users_admin, "est_administrateur", lambda uid: uid == 1)
    raw.execute("INSERT INTO utilisateurs VALUES (2, 'premium', ?, '2020-01-01')",
                ((datetime.now() + timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S"),))
    raw.execute("INSERT INTO utilisateurs VALUES (3, 'free', NULL, NULL)")
    raw.commit()
    yield raw
    raw.close()


def test_modifier_abonnement_is_admin_only_atomic_and_audited(db):
    denied = admin_outils.modifier_abonnement(2, 7, "prolonger", 9)
    assert not denied["succes"]
    before = datetime.strptime(db.execute("SELECT date_expiration FROM utilisateurs WHERE user_id=2").fetchone()[0], "%Y-%m-%d %H:%M:%S")
    result = admin_outils.modifier_abonnement(2, 5, "prolonger", 1)
    assert result["succes"]
    after = datetime.strptime(result["date_expiration"], "%Y-%m-%d %H:%M:%S")
    assert after - before == timedelta(days=5)
    assert db.execute("SELECT COUNT(*) FROM logs_admin WHERE action='modifier_abonnement'").fetchone()[0] == 1
    shortened = admin_outils.modifier_abonnement(2, 40, "raccourcir", 1)
    assert shortened["succes"] and shortened["status"] == "free"
    assert admin_outils.modifier_abonnement(3, 1, "raccourcir", 1)["succes"] is False


def test_history_returns_only_available_fields_and_is_bounded(db):
    db.execute("INSERT INTO paiements_attente(user_id, abonnement, montant, statut, date_demande, operateur, reference_externe, preuve_photo_id) VALUES(2, 'mensuel', 100, 'valide', '2026-01-01', 'airtel', 'ref-1', 'file-1')")
    db.commit()
    assert admin_outils.historique_paiements_utilisateur(2, 99)["succes"] is False
    result = admin_outils.historique_paiements_utilisateur(2, 1, 1)
    assert result["succes"] and result["total"] == 1
    row = result["paiements"][0]
    assert row["operateur"] == "airtel" and row["reference_externe"] == "ref-1"
    assert users_paiements.lister_paiements_utilisateur(2, 101) == []


def test_mobile_money_request_persists_metadata_and_rejects_reference_reuse(db):
    first = users_paiements.creer_demande_paiement(
        2, "mensuel", 500, "photo-id", "airtel", "ref-unique", "+243812345678"
    )
    assert first is not None
    stored = db.execute(
        "SELECT operateur, reference_externe, numero_expediteur FROM paiements_attente WHERE id=?",
        (first,),
    ).fetchone()
    assert stored == ("airtel", "ref-unique", "+243812345678")
    duplicate = users_paiements.creer_demande_paiement(
        3, "mensuel", 500, "photo-id-2", "airtel", "ref-unique", "+243812345679"
    )
    assert duplicate is None
    assert db.execute("SELECT COUNT(*) FROM paiements_attente").fetchone()[0] == 1


def test_bulk_codes_are_securely_persisted_and_invalid_batch_rejected(db):
    assert admin_outils.generer_codes_masse(5, "TEST", 30, 1)["succes"] is False
    result = admin_outils.generer_codes_masse(100, "TEST", 30, 1)
    assert result["succes"] and result["total"] == 100
    assert len({item["code"] for item in result["codes"]}) == 100
    assert db.execute("SELECT COUNT(*) FROM codes_premium WHERE jours=30").fetchone()[0] == 100
    assert db.execute("SELECT COUNT(*) FROM logs_admin WHERE action='generer_codes_masse'").fetchone()[0] == 1
    assert admin_outils.generer_codes_masse(100, "TEST", 30, 9)["succes"] is False


def test_campaign_codes_persist_and_report_redemptions_not_sales(db):
    result = admin_outils.creer_campagne_codes("PROMO CAN", 3, 15, 1)
    assert result["succes"] and result["quantite"] == 3
    assert db.execute("SELECT COUNT(*) FROM codes_promo WHERE campaign_id=?", (result["campaign_id"],)).fetchone()[0] == 3
    db.execute("UPDATE codes_promo SET deja_utilise=1 WHERE code=?", (result["codes"][0]["code"],))
    db.commit()
    report = admin_outils.rapport_campagnes_codes(1)
    assert report["succes"] and report["campagnes"][0]["utilisations"] == 1
    assert "pas" in report["metrique"]
    assert admin_outils.rapport_campagnes_codes(99)["succes"] is False


def test_mobile_money_verification_requires_exact_reference_and_amount(monkeypatch):
    monkeypatch.setenv("AIRTEL_API_KEY", "test-only")
    monkeypatch.setenv("AIRTEL_API_URL", "https://payments.example.test")
    monkeypatch.setenv("AIRTEL_API_ALLOWED_HOSTS", "payments.example.test")

    class Response:
        status_code = 200

        def __init__(self, payload):
            self.payload = payload

        def json(self):
            return self.payload

    payload = {"success": True, "reference": "ref-001", "amount": 500}
    monkeypatch.setattr(adaptateurs_paiements.requests, "post", lambda *a, **kw: Response(payload))
    adapter = adaptateurs_paiements.AdaptateurPaiementMobileMoney()
    assert adapter.verifier_reference("airtel", 500, "ref-001", "0812345678").succes
    payload["amount"] = 501
    assert not adapter.verifier_reference("airtel", 500, "ref-001", "0812345678").succes
    payload.update(amount=500, reference="forged")
    assert not adapter.verifier_reference("airtel", 500, "ref-001", "0812345678").succes
