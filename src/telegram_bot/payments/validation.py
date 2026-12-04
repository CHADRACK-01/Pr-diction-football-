"""Validation pure des paiements Telegram.

Ce module ne dépend pas de pyTelegramBotAPI ni du stockage. Les handlers
ne conservent que l'envoi/réception et délèguent les règles à ce service.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PaiementStarsValide:
    user_id: int
    abo_key: str
    duree_jours: int
    montant_stars: int
    reference: str


class PaiementInvalide(ValueError):
    pass


def valider_paiement_stars(payment, abonnements, user_id):
    """Valide le payload, la devise, la formule et le montant d'un paiement."""
    try:
        payload = str(payment.invoice_payload or "")
        # Format historique émis par envoyer_facture : abo_{abo_key}_{user_id}.
        # Les séparateurs exacts empêchent notamment qu'un suffixe d'ID
        # différent soit accepté par une recherche de sous-chaîne.
        parts = payload.split("_")
        if (
            len(parts) != 3
            or parts[0] != "abo"
            or not parts[1]
            or not parts[2].isascii()
            or not parts[2].isdigit()
        ):
            raise PaiementInvalide("payload format")
        abo_key = parts[1]
        if int(parts[2]) != int(user_id):
            raise PaiementInvalide("payload utilisateur")

        if str(payment.currency) != "XTR":
            raise PaiementInvalide("devise")

        abonnement = abonnements.get(abo_key)
        if abonnement is None:
            raise PaiementInvalide("formule")

        montant = int(payment.total_amount)
        montant_attendu = int(abonnement["prix_stars"])
        if montant != montant_attendu:
            raise PaiementInvalide("montant")

        charge_id = str(getattr(payment, "telegram_payment_charge_id", "") or "")
        reference = f"stars:{charge_id}" if charge_id else (
            f"stars_payload:{payload}:{user_id}:{montant}"
        )

        return PaiementStarsValide(
            user_id=user_id,
            abo_key=abo_key,
            duree_jours=int(abonnement["duree_jours"]),
            montant_stars=montant,
            reference=reference,
        )
    except PaiementInvalide:
        raise
    except (AttributeError, TypeError, ValueError) as exc:
        raise PaiementInvalide("structure") from exc
