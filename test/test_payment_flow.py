"""Tests unitaires du flux métier Telegram Stars."""

from types import SimpleNamespace

import pytest

from telegram_bot.payments import PaiementInvalide, valider_paiement_stars


ABONNEMENTS = {
    "mensuel": {"nom": "Mensuel", "prix_stars": 250, "duree_jours": 30}
}


def test_paiement_stars_valide():
    payment = SimpleNamespace(
        invoice_payload="abo_mensuel_123",
        currency="XTR",
        total_amount=250,
        telegram_payment_charge_id="charge-1",
    )
    resultat = valider_paiement_stars(payment, ABONNEMENTS, 123)
    assert resultat.user_id == 123
    assert resultat.abo_key == "mensuel"
    assert resultat.reference == "stars:charge-1"


def test_paiement_rejete_si_mauvais_utilisateur():
    payment = SimpleNamespace(invoice_payload="abo_mensuel_999", currency="XTR", total_amount=250)
    with pytest.raises(PaiementInvalide):
        valider_paiement_stars(payment, ABONNEMENTS, 123)


def test_paiement_rejete_si_mauvaise_devise():
    payment = SimpleNamespace(invoice_payload="abo_mensuel_123", currency="USD", total_amount=250)
    with pytest.raises(PaiementInvalide):
        valider_paiement_stars(payment, ABONNEMENTS, 123)


def test_paiement_rejete_si_mauvais_montant():
    payment = SimpleNamespace(invoice_payload="abo_mensuel_123", currency="XTR", total_amount=1)
    with pytest.raises(PaiementInvalide):
        valider_paiement_stars(payment, ABONNEMENTS, 123)


def test_pre_checkout_refuse_si_mauvais_montant():
    """Un pre_checkout (sans charge_id) est refusé pour un montant invalide."""
    query = SimpleNamespace(
        invoice_payload="abo_mensuel_123",
        currency="XTR",
        total_amount=1,
        from_user=SimpleNamespace(id=123),
    )
    with pytest.raises(PaiementInvalide):
        valider_paiement_stars(query, ABONNEMENTS, query.from_user.id)


def test_pre_checkout_refuse_si_payload_invalide():
    """Un pre_checkout est refusé quand le payload ne correspond pas à l'utilisateur."""
    query = SimpleNamespace(
        invoice_payload="abo_mensuel_999",
        currency="XTR",
        total_amount=250,
        from_user=SimpleNamespace(id=123),
    )
    with pytest.raises(PaiementInvalide):
        valider_paiement_stars(query, ABONNEMENTS, query.from_user.id)


def test_credit_rejoue_ne_double_pas_les_jours(monkeypatch):
    """Une même référence rejouée n'ajoute pas les jours une deuxième fois."""
    from users import credits

    monkeypatch.setattr(credits, "_assurer_table", lambda: None)
    monkeypatch.setattr(credits, "_assurer_colonne_statut_credit", lambda: None)

    class Cursor:
        def __init__(self, rowcount):
            self.rowcount = rowcount

    class Connection:
        def __init__(self):
            self.references = set()
            self.ajouts = 0

        def execute(self, query, params=()):
            if query == "BEGIN":
                return Cursor(0)
            if query.startswith("INSERT INTO credits_premium"):
                if params[0] in self.references:
                    return Cursor(0)
                self.references.add(params[0])
                return Cursor(1)
            if "UPDATE utilisateurs" in query:
                self.ajouts += 1
                return Cursor(1)
            if "UPDATE credits_premium" in query:
                return Cursor(1)
            raise AssertionError(f"SQL inattendu : {query}")

        def commit(self):
            pass

        def rollback(self):
            pass

        def close(self):
            pass

    conn = Connection()
    monkeypatch.setattr(credits, "get_connection", lambda: conn)

    assert credits.crediter_premium("ref-rejouee", 42, 30, "test") == "ok"
    assert credits.crediter_premium("ref-rejouee", 42, 30, "test") == "deja"
    assert conn.ajouts == 1


def test_saisie_client_echappee_dans_legende_admin():
    """Une saisie client HTML ressort échappée et bornée dans la légende admin."""
    from telegram_bot.payments.handlers import _echapper_champ_admin

    valeur = "<b>123</b><a href='http://exemple'>clic</a>"
    resultat = _echapper_champ_admin(valeur, 64)

    assert "<b>" not in resultat
    assert "<a " not in resultat
    assert "&lt;b&gt;" in resultat
    assert len(_echapper_champ_admin("a" * 200, 32)) == 32
