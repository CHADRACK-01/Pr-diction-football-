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

    # 1re tentative : réservation (1) puis marquage « applique » (1)
    # 2e tentative : conflit (0) -> déjà crédité, aucun jour ajouté
    reponses = iter([1, 1, 0])
    monkeypatch.setattr(credits, "db_execute", lambda *args, **kwargs: next(reponses))

    jours_ajoutes = []

    def _faux_ajouter(user_id, jours):
        jours_ajoutes.append(jours)
        return True

    monkeypatch.setattr("users.account_base.ajouter_jours_premium", _faux_ajouter)

    assert credits.crediter_premium("ref-rejouee", 42, 30, "test") == "ok"
    assert credits.crediter_premium("ref-rejouee", 42, 30, "test") == "deja"
    assert jours_ajoutes == [30]


def test_saisie_client_echappee_dans_legende_admin():
    """Une saisie client HTML ressort échappée et bornée dans la légende admin."""
    from telegram_bot.payments.handlers import _echapper_champ_admin

    valeur = "<b>123</b><a href='http://exemple'>clic</a>"
    resultat = _echapper_champ_admin(valeur, 64)

    assert "<b>" not in resultat
    assert "<a " not in resultat
    assert "&lt;b&gt;" in resultat
    assert len(_echapper_champ_admin("a" * 200, 32)) == 32
