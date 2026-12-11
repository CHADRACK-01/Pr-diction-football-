# core/adaptateurs/paiements.py
"""
Adaptateurs de paiement Mobile Money (Airtel, M-Pesa, Orange Money).

Configuration requise :
  - AIRTEL_API_KEY, AIRTEL_API_URL, AIRTEL_API_ALLOWED_HOSTS
  - MPESA_API_KEY, MPESA_API_URL, MPESA_API_ALLOWED_HOSTS
  - ORANGE_API_KEY, ORANGE_API_URL, ORANGE_API_ALLOWED_HOSTS

Aucun paiement n'est simulé comme réussi si le fournisseur n'est pas configuré.
"""

from __future__ import annotations

import os
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import requests

from core.adaptateurs.base import FournisseurPaiement, ResultatAdaptateur, _resultat
from core.utils.logs import log_error

TIMEOUT_SEC = 10


class ConfigurationPaiementInvalide(ValueError):
    """Configuration fournisseur dangereuse ou incohérente."""


def _url_fournisseur_securisee(url: str, allowed_hosts: str) -> str:
    """Valide l'URL avant tout envoi du Bearer; allowlist exacte, sans wildcard."""
    try:
        parsed = urlsplit(url.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        raise ConfigurationPaiementInvalide("URL fournisseur invalide") from None
    allowed = {h.strip().lower().rstrip(".") for h in allowed_hosts.split(",") if h.strip()}
    host = (hostname or "").lower().rstrip(".")
    if (parsed.scheme.lower() != "https" or not host or parsed.username is not None
            or parsed.password is not None or parsed.query or parsed.fragment
            or port not in (None, 443) or host not in allowed):
        raise ConfigurationPaiementInvalide("URL fournisseur non autorisée")
    return url.strip().rstrip("/")


class AdaptateurPaiementMobileMoney(FournisseurPaiement):
    """Adaptateur unifié pour les opérateurs Mobile Money RDC.

    Supporte : Airtel Money, M-Pesa, Orange Money.
    Chaque opérateur est configuré indépendamment via ses propres variables d'env.
    """

    def __init__(self):
        try:
            self._config = {
                "airtel": {
                    "cle": os.environ.get("AIRTEL_API_KEY", ""),
                    "url": os.environ.get("AIRTEL_API_URL", ""),
                    "hotes_autorises": os.environ.get("AIRTEL_API_ALLOWED_HOSTS", ""),
                },
                "m-pesa": {
                    "cle": os.environ.get("MPESA_API_KEY", ""),
                    "url": os.environ.get("MPESA_API_URL", ""),
                    "hotes_autorises": os.environ.get("MPESA_API_ALLOWED_HOSTS", ""),
                },
                "orange": {
                    "cle": os.environ.get("ORANGE_API_KEY", ""),
                    "url": os.environ.get("ORANGE_API_URL", ""),
                    "hotes_autorises": os.environ.get("ORANGE_API_ALLOWED_HOSTS", ""),
                },
            }
        except Exception as exc:
            log_error("Lecture de la configuration Mobile Money impossible", "ADAPTATEUR_PAIEMENT",
                      exception=exc)
            self._config = {nom: {"cle": "", "url": "", "hotes_autorises": ""}
                            for nom in ("airtel", "m-pesa", "orange")}

    def _config_operateur(self, operateur: str) -> dict[str, str] | None:
        cfg = self._config.get(operateur.lower())
        if not cfg or not cfg["cle"] or not cfg["url"]:
            return None
        return cfg

    def _url_validee(self, cfg: dict[str, str]) -> str:
        return _url_fournisseur_securisee(cfg["url"], cfg["hotes_autorises"])

    def verifier_reference(
        self,
        operateur: str,
        montant: int,
        reference: str,
        numero_expediteur: str,
    ) -> ResultatAdaptateur:
        """Vérifie qu'une référence de paiement a été validée par l'opérateur."""
        if (operateur not in {"airtel", "m-pesa", "orange"}
                or isinstance(montant, bool) or not isinstance(montant, int) or montant <= 0
                or not isinstance(reference, str) or not 1 <= len(reference.strip()) <= 128
                or not isinstance(numero_expediteur, str) or not 7 <= len(numero_expediteur.strip()) <= 32):
            return _resultat(False, None, "Paramètres de vérification invalides")
        cfg = self._config_operateur(operateur)
        if not cfg:
            return _resultat(False, None, f"Opérateur {operateur} non configuré (clé/URL manquante)")
        try:
            base_url = self._url_validee(cfg)
        except ConfigurationPaiementInvalide:
            return _resultat(False, None, f"Configuration URL invalide pour {operateur}; contacter l'administrateur")
        try:
            resp = requests.post(
                f"{base_url}/verify",
                json={"montant": montant, "reference": reference, "numero": numero_expediteur},
                headers={"Authorization": f"Bearer {cfg['cle']}"},
                timeout=TIMEOUT_SEC,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                return _resultat(False, None, f"Erreur HTTP {resp.status_code} lors de la vérification")
            donnees = resp.json()
            if not isinstance(donnees, dict):
                return _resultat(False, None, "Réponse fournisseur invalide")
            statut = donnees.get("statut", donnees.get("status"))
            statut_ok = str(statut).strip().lower() in {"succes", "success", "completed"} or donnees.get("success") is True
            ref_retournee = donnees.get("reference") or donnees.get("transaction_id")
            montant_retourne = donnees.get("montant", donnees.get("amount"))
            try:
                concordance_montant = Decimal(str(montant_retourne)) == Decimal(montant)
            except (InvalidOperation, TypeError, ValueError):
                concordance_montant = False
            if not statut_ok:
                return _resultat(False, donnees, "Paiement non confirmé")
            if not isinstance(ref_retournee, str) or ref_retournee.strip() != reference.strip():
                return _resultat(False, donnees, "Référence fournisseur absente ou différente")
            if not concordance_montant:
                return _resultat(False, donnees, "Montant fournisseur absent ou différent")
            operateur_retourne = donnees.get("operateur", donnees.get("operator"))
            if operateur_retourne is not None and str(operateur_retourne).strip().lower() != operateur:
                return _resultat(False, donnees, "Opérateur fournisseur différent")
            return _resultat(True, donnees, None)
        except requests.RequestException as e:
            return _resultat(False, None, f"Erreur réseau {operateur} : {type(e).__name__}")
        except (ValueError, KeyError) as e:
            return _resultat(False, None, f"Erreur de parsing {operateur} : {type(e).__name__}")

    def generer_code_paiement(
        self,
        operateur: str,
        montant: int,
        numero_client: str,
    ) -> ResultatAdaptateur:
        """Génère une demande de paiement (push USSD / API) vers le client."""
        cfg = self._config_operateur(operateur)
        if not cfg:
            return _resultat(False, None, f"Opérateur {operateur} non configuré (clé/URL manquante)")
        try:
            base_url = self._url_validee(cfg)
        except ConfigurationPaiementInvalide:
            return _resultat(False, None, f"Configuration URL invalide pour {operateur}; contacter l'administrateur")
        try:
            resp = requests.post(
                f"{base_url}/payment",
                json={"montant": montant, "numero": numero_client},
                headers={"Authorization": f"Bearer {cfg['cle']}"},
                timeout=TIMEOUT_SEC,
                allow_redirects=False,
            )
            if resp.status_code != 200:
                return _resultat(False, None, f"Erreur HTTP {resp.status_code} lors du paiement")
            donnees = resp.json()
            ref = donnees.get("reference") or donnees.get("transaction_id")
            if not ref:
                return _resultat(False, None, "Aucune référence de paiement retournée")
            return _resultat(True, {"reference": ref, "operateur": operateur, "montant": montant}, None)
        except requests.RequestException as e:
            return _resultat(False, None, f"Erreur réseau {operateur} : {type(e).__name__}")
        except (ValueError, KeyError) as e:
            return _resultat(False, None, f"Erreur de parsing {operateur} : {type(e).__name__}")
