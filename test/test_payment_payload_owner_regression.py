"""Régressions de validation stricte du propriétaire d'une facture Stars."""

from types import SimpleNamespace

import pytest

from telegram_bot.payments import PaiementInvalide, valider_paiement_stars


ABONNEMENTS = {"mensuel": {"prix_stars": 250, "duree_jours": 30}}


def _paiement(payload, *, currency="XTR", total_amount=250):
    return SimpleNamespace(
        invoice_payload=payload,
        currency=currency,
        total_amount=total_amount,
        telegram_payment_charge_id="charge-test",
    )


def test_identifiant_suffixe_ne_matche_pas_un_autre_utilisateur():
    # L'ancien test « _23 in payload » acceptait l'identifiant 123.
    with pytest.raises(PaiementInvalide, match="payload utilisateur"):
        valider_paiement_stars(_paiement("abo_mensuel_123"), ABONNEMENTS, 23)


def test_payload_historique_valide_pour_utilisateur_exact():
    resultat = valider_paiement_stars(
        _paiement("abo_mensuel_123"), ABONNEMENTS, 123
    )
    assert resultat.user_id == 123
    assert resultat.abo_key == "mensuel"
    assert resultat.montant_stars == 250


@pytest.mark.parametrize("payload", ["", "abo_mensuel", "abo_mensuel_123_extra", "xabo_mensuel_123", "abo_mensuel_12x"])
def test_payload_malforme_refuse(payload):
    with pytest.raises(PaiementInvalide):
        valider_paiement_stars(_paiement(payload), ABONNEMENTS, 123)


def test_devise_et_montant_restent_valides():
    with pytest.raises(PaiementInvalide, match="devise"):
        valider_paiement_stars(
            _paiement("abo_mensuel_123", currency="USD"), ABONNEMENTS, 123
        )
    with pytest.raises(PaiementInvalide, match="montant"):
        valider_paiement_stars(
            _paiement("abo_mensuel_123", total_amount=249), ABONNEMENTS, 123
        )
