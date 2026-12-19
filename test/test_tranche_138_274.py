"""Tests de la tranche 3 du groupe « Extension 138-274 »."""

import importlib

from core import feature_registry

IDENTIFIANTS = (
    "160",
    "162",
    "177",
    "183",
    "184",
    "187",
    "189",
    "191",
    "195",
    "197",
    "199",
    "200",
    "203",
    "204",
    "213",
)


def test_identifiants_ont_une_implementation_dediee() -> None:
    statut = feature_registry.obtenir_statut_global()
    for identifiant in IDENTIFIANTS:
        info = statut[identifiant]
        assert info["implementation_dediee"] is True
        assert info["implementation_callable"] is True
        assert info["statut_impl"] == "complete"
        assert identifiant not in feature_registry._IDS_REPLI


def test_fonctions_appelables_et_deterministes() -> None:
    for identifiant in IDENTIFIANTS:
        info = feature_registry.FEATURE_IMPL[identifiant]
        assert info["impl_module"] == "core.catalog.extension_138_274"
        module = importlib.import_module(info["impl_module"])
        fonction = getattr(module, info["impl_function"])
        assert fonction() == fonction()
