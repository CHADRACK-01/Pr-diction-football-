"""Vérification et exécution explicite des fonctionnalités déclarées."""

from __future__ import annotations

import importlib
import inspect
import os
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from core.feature_registry import (
    FEATURE_IMPL,
    obtenir_fonctionnalite,
    obtenir_statut_global,
)
from core.utils.logs import log_error, log_info, log_warning

# Chaque groupe interne peut avoir plusieurs façons valides d'être configuré.
# Une intégration inconnue reste bloquante : configurer une variable générique
# ne prouve pas qu'un fournisseur est réellement branché.
_DEPENDANCES_ENV: dict[str, tuple[tuple[str, ...], ...]] = {
    "api_football": (("API_FOOTBALL_KEY_1",), ("API_FOOTBALL_KEY_2",)),
    "whatsapp_cloud_api": (
        ("WHATSAPP_CLOUD_API_TOKEN", "WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_API_VERSION"),
    ),
    "facebook_graph_api": (
        ("FACEBOOK_PAGE_ID", "FACEBOOK_ACCESS_TOKEN", "FACEBOOK_API_VERSION"),
    ),
    "smtp_email": (
        (
            "EMAIL_SMTP_HOST",
            "EMAIL_SMTP_PORT",
            "EMAIL_SMTP_USERNAME",
            "EMAIL_SMTP_PASSWORD",
            "EMAIL_FROM",
        ),
    ),
    "paiement_airtel": (("AIRTEL_API_KEY", "AIRTEL_API_URL", "AIRTEL_API_ALLOWED_HOSTS"),),
    "paiement_m-pesa": (("MPESA_API_KEY", "MPESA_API_URL", "MPESA_API_ALLOWED_HOSTS"),),
    "paiement_orange": (("ORANGE_API_KEY", "ORANGE_API_URL", "ORANGE_API_ALLOWED_HOSTS"),),
    "cotes_bookmakers": (("ODDS_API_KEY",),),
    "meteo_openweather": (("OPENWEATHER_API_KEY",),),
    "tts": (("TTS_API_KEY",),),
    "stt": (("STT_API_URL", "STT_API_KEY", "STT_MODEL"),),
    "telegram": (("TELEGRAM_TOKEN",),),
    "google_calendar": (
        ("GOOGLE_CALENDAR_CREDENTIALS",),
        ("GOOGLE_CALENDAR_API_KEY",),
    ),
}

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})


def nom_variable_activation(feature_id: str | int) -> str:
    """Return the stable environment-variable name for a feature ID."""
    try:
        numeric_id = int(feature_id)
    except (TypeError, ValueError):
        raise ValueError("Identifiant de fonctionnalité invalide") from None
    if not 1 <= numeric_id <= 700:
        raise ValueError("Identifiant de fonctionnalité hors plage (1-700)")
    return f"FEATURE_{numeric_id:03d}_ENABLED"


def obtenir_variables_provider(groupe: str) -> tuple[str, ...]:
    """List provider variables for a dependency key (legacy name retained)."""
    alternatives = _DEPENDANCES_ENV.get(groupe, ())
    return tuple(dict.fromkeys(variable for option in alternatives for variable in option))


def _etat_activation(feature_id: str) -> tuple[bool, str, str | None]:
    env_name = nom_variable_activation(feature_id)
    raw_value = os.environ.get(env_name)
    if raw_value is not None and raw_value.strip():
        normalized = raw_value.strip().lower()
        if normalized in _TRUE_VALUES:
            return True, "environnement", None
        if normalized in _FALSE_VALUES:
            return False, "environnement", None
        return False, "invalide", env_name

    from core.administration.feature_flags import est_active

    return est_active(feature_id), "base", None


def _etat_dependances(dependencies: list[str]) -> tuple[bool, list[str], list[str]]:
    missing: list[str] = []
    unknown: list[str] = []
    for dependency in dependencies:
        alternatives = _DEPENDANCES_ENV.get(dependency)
        if alternatives is None:
            unknown.append(dependency)
            continue
        if any(all(os.environ.get(name, "").strip() for name in option) for option in alternatives):
            continue
        missing.extend(
            name for name in dict.fromkeys(
                name for option in alternatives for name in option
            )
        )
    return not missing and not unknown, list(dict.fromkeys(missing)), unknown


def _charger_callable(module_name: str, symbol_path: str) -> Any:
    module = importlib.import_module(module_name)
    target: Any = module
    parts = symbol_path.split(".")
    for index, name in enumerate(parts):
        target = getattr(target, name)
        if index < len(parts) - 1 and inspect.isclass(target):
            target = target()
    if not callable(target):
        raise TypeError("Le symbole d'implémentation n'est pas appelable")
    return target


def executer_fonctionnalite(
    feature_id: str | int,
    payload: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Report readiness, and invoke a verified callable only on explicit request.

    The `executer=True` payload key is required to avoid accidental side effects
    when the Telegram status command merely inspects a feature.
    """
    try:
        if payload is not None and not isinstance(payload, Mapping):
            return {
                "feature_id": str(feature_id),
                "etat": "parametres_invalides",
                "message": "Le payload doit être un objet de paramètres.",
            }

        item = obtenir_fonctionnalite(feature_id)
        feature_id = str(feature_id)
        status = obtenir_statut_global()[feature_id]
        result: dict[str, Any] = {
            "feature_id": feature_id,
            "nom": item["nom"],
            "statut": status["statut_impl"],
            "resolution_impl": status["resolution_impl"],
            "implementation_callable": status["implementation_callable"],
            "horodatage": datetime.now().isoformat(timespec="seconds"),
        }

        if not status["implementation_callable"]:
            result.update(
                etat="implementation_absente",
                message="Aucune fonction source résolue pour cette fonctionnalité.",
            )
            return result

        enabled, activation_source, invalid_env = _etat_activation(feature_id)
        result["activation"] = {
            "active": enabled,
            "source": activation_source,
            "variable": nom_variable_activation(feature_id),
        }
        if invalid_env:
            result.update(
                etat="configuration_invalide",
                message=f"La variable {invalid_env} doit être true/false, 1/0, yes/no ou on/off.",
            )
            return result
        if not enabled:
            result.update(
                etat="desactivee",
                message="Fonctionnalité désactivée; activez son interrupteur explicitement.",
            )
            return result

        dependencies = status["dependances_externes"]
        providers_ready, missing_variables, unknown_dependencies = _etat_dependances(dependencies)
        result["dependances"] = {
            "requises": dependencies,
            "variables_manquantes": missing_variables,
            "integrations_non_cartographiees": unknown_dependencies,
            "configurees": providers_ready,
        }
        if not providers_ready:
            result.update(
                etat="dependances_manquantes",
                message="Les intégrations externes requises ne sont pas toutes configurées.",
            )
            return result

        if status["statut_impl"] != "complete":
            result.update(
                etat="implementation_partielle",
                message="Le code source identifie cette fonction comme partielle; exécution refusée.",
            )
            return result

        if not (payload or {}).get("executer", False):
            result.update(
                etat="pret",
                message="Fonction résolue et activée. Fournissez executer=true et arguments pour l'appeler.",
            )
            return result

        arguments = (payload or {}).get("arguments", {})
        if not isinstance(arguments, Mapping) or any(not isinstance(key, str) for key in arguments):
            result.update(
                etat="parametres_invalides",
                message="arguments doit être un objet dont les clés sont des chaînes.",
            )
            return result

        implementation = FEATURE_IMPL[feature_id]
        function = _charger_callable(
            implementation["impl_module"],
            implementation["impl_function"],
        )
        try:
            inspect.signature(function).bind(**arguments)
        except (TypeError, ValueError) as exc:
            result.update(
                etat="arguments_invalides",
                message=f"Arguments incompatibles avec la fonction : {exc}",
            )
            return result

        value = function(**arguments)
        log_info(
            f"Fonction {feature_id} exécutée",
            "RUNTIME_700",
            extra={"nom": item["nom"]},
        )
        result.update(etat="executee", resultat=value)
        return result
    except KeyError:
        log_warning(
            "Identifiant de fonctionnalité inconnu",
            "RUNTIME_700",
            extra={"feature_id": str(feature_id)},
        )
        return {
            "feature_id": str(feature_id),
            "etat": "invalide",
            "message": "Fonctionnalité inconnue.",
        }
    except (ImportError, AttributeError, TypeError, ValueError, RuntimeError, OSError) as exc:
        log_error(
            "Erreur pendant la résolution ou l'exécution d'une fonctionnalité",
            "RUNTIME_700",
            extra={"feature_id": str(feature_id)},
            exception=exc,
        )
        return {
            "feature_id": str(feature_id),
            "etat": "erreur",
            "message": f"Exécution impossible ({type(exc).__name__}).",
        }
