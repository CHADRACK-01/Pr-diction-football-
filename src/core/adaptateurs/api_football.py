# core/adaptateurs/api_football.py
"""
Adaptateur API-Football pour les données sportives.

Fournit : matchs en direct, cotes, résultats, matchs du jour.
Configuration requise : API_FOOTBALL_KEY_1, API_FOOTBALL_KEY_2 dans l'environnement.

Si aucune clé n'est configurée, retourne ResultatAdaptateur(succes=False).
"""

from __future__ import annotations

import os
import threading
from typing import Any

import requests

from core.adaptateurs.base import (
    FournisseurDonneesSportives,
    ResultatAdaptateur,
    _resultat,
)

BASE_URL = "https://v3.football.api-sports.io"
TIMEOUT_SEC = 10


class AdaptateurApiFootball(FournisseurDonneesSportives):
    """Adaptateur vers l'API Football (api-football.com).

    Gère la rotation entre deux clés API et le contrôle de quota.
    """

    def __init__(self, cles: list[str] | None = None):
        self._cles = cles or [k for k in (os.environ.get("API_FOOTBALL_KEY_1", ""), os.environ.get("API_FOOTBALL_KEY_2", "")) if k]
        self._index_cle = 0
        self._verrou_cles = threading.Lock()

    def _headers(self, cle: str | None = None) -> dict[str, str]:
        if cle is None:
            with self._verrou_cles:
                cle = self._cles[self._index_cle] if self._cles else ""
        return {"x-rapidapi-key": cle, "x-rapidapi-host": "v3.football.api-sports.io"}

    def _rotater_cle(self) -> None:
        with self._verrou_cles:
            if len(self._cles) > 1:
                self._index_cle = (self._index_cle + 1) % len(self._cles)

    def _selectionner_cle(self) -> str:
        with self._verrou_cles:
            return self._cles[self._index_cle]

    def _get(self, endpoint: str, params: dict[str, Any] | None = None) -> ResultatAdaptateur:
        if not self._cles:
            return _resultat(False, None, "Aucune clé API-Football configurée (API_FOOTBALL_KEY_1 / API_FOOTBALL_KEY_2)")
        with self._verrou_cles:
            index_depart = self._index_cle
        for tentative in range(len(self._cles)):
            index_cle = (index_depart + tentative) % len(self._cles)
            cle = self._cles[index_cle]
            try:
                resp = requests.get(f"{BASE_URL}/{endpoint}", headers=self._headers(cle), params=params or {}, timeout=TIMEOUT_SEC)
                if resp.status_code in (401, 403, 429):
                    if tentative + 1 < len(self._cles):
                        with self._verrou_cles:
                            self._index_cle = (index_cle + 1) % len(self._cles)
                    continue
                if resp.status_code != 200:
                    return _resultat(False, None, f"API-Football erreur HTTP {resp.status_code}")
                donnees = resp.json()
                if not isinstance(donnees, dict):
                    return _resultat(False, None, "Erreur de parsing API-Football : racine JSON inattendue")
                if not donnees.get("success", True) and "errors" in donnees:
                    return _resultat(False, None, str(donnees["errors"]))
                reponse = donnees.get("response")
                if not isinstance(reponse, list):
                    return _resultat(False, None, "Erreur de parsing API-Football : champ response absent ou non-list")
                return _resultat(True, reponse, None)
            except requests.RequestException as e:
                return _resultat(False, None, f"Erreur réseau API-Football : {type(e).__name__}")
            except (ValueError, KeyError) as e:
                return _resultat(False, None, f"Erreur de parsing API-Football : {type(e).__name__}")
        return _resultat(False, None, f"API-Football accès refusé ou quota épuisé par toutes les clés configurées (HTTP 401/403/429, {len(self._cles)} clé(s) essayée(s))")

    def get_matchs_live(self, competition: str | None = None) -> ResultatAdaptateur:
        params: dict[str, Any] = {"live": "all"}
        if competition:
            params["league"] = competition
        return self._get("fixtures", params)

    def get_cotes(self, match_id: str) -> ResultatAdaptateur:
        return self._get("odds", {"fixture": match_id})

    def get_resultat(self, match_id: str) -> ResultatAdaptateur:
        return self._get("fixtures", {"id": match_id})

    def get_matchs_du_jour(self, date: str) -> ResultatAdaptateur:
        return self._get("fixtures", {"date": date})
