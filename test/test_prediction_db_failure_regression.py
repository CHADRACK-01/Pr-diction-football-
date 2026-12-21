"""Régressions : une panne DB doit dégrader la prédiction sans alerte par match.

Une panne DB sur les features s'échappait de predire_match_v2 et ressortait en
log_warning « Prédiction échouée pour X vs Y » (module MATCHS), une alerte par
match. Le H2H faisait tomber toute la prédiction en « Erreur de calcul ».
db_fetchall alerte déjà : la prédiction doit dégrader proprement, avec un
message constant (dédupliqué) et sans exposer le message d'exception.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from users.database.exceptions import DatabaseError


MESSAGE_DB_INDISPONIBLE = "Base de données indisponible. Réessaie dans un instant."

FEATURES = ["bm_h", "bm_a", "be_h", "be_a"]
FEATURES_VALEURS = {"bm_h": 1.5, "bm_a": 1.1, "be_h": 1.0, "be_a": 1.2}


def _charger_module(monkeypatch):
    """Importe le module et force un modèle prêt pour ne pas charger/trainer."""
    from core.predictions import nouveau_prediction as np_mod

    monkeypatch.setitem(
        np_mod.global_model_data,
        "models",
        {"1N2": object(), "Over25": object(), "BTTS": object()},
    )
    attribution = {"features": FEATURES}
    for cle, valeur in attribution.items():
        monkeypatch.setitem(np_mod.global_model_data, cle, valeur)
    return np_mod


def test_panne_db_sur_les_features_degrade_sans_exception(monkeypatch):
    """db_fetchall levant DatabaseError : pas d'exception, dict avec 'erreur'."""
    np_mod = _charger_module(monkeypatch)

    def db_en_panne(*_args, **_kwargs):
        raise DatabaseError("Échec de lecture SQL (fetchall)")

    # La résolution des features lit en base via db_fetchall : on la fait
    # échouer de façon déterministe (indépendante d'un éventuel cache d'état).
    monkeypatch.setattr(np_mod, "db_fetchall", db_en_panne)
    monkeypatch.setattr(np_mod, "_get_team_features", db_en_panne)

    resultat = np_mod.predire_match_v2("Equipe A", "Equipe B")

    assert "erreur" in resultat
    assert resultat["erreur"] == MESSAGE_DB_INDISPONIBLE


def test_panne_db_uniquement_sur_le_h2h_n_invalide_pas_la_prediction(monkeypatch):
    """Seule la requête H2H échoue : la prédiction aboutit, h2h is None."""
    np_mod = _charger_module(monkeypatch)

    monkeypatch.setattr(
        np_mod, "_get_team_features", lambda *_a, **_k: dict(FEATURES_VALEURS)
    )

    def db_fetchall_selectif(query, params=None, **_kwargs):
        if "fthg IS NOT NULL" in query:
            raise DatabaseError("Échec de lecture SQL (fetchall)")
        return []

    monkeypatch.setattr(np_mod, "db_fetchall", db_fetchall_selectif)
    monkeypatch.setattr(np_mod, "_probas_1n2", lambda _modele, _x: (0.5, 0.3, 0.2))
    monkeypatch.setattr(np_mod, "_proba_classe_positive", lambda _modele, _x: 0.5)
    monkeypatch.setattr(np_mod.poisson, "calculer_lambdas", lambda *_a, **_k: (1.4, 1.1))
    monkeypatch.setattr(np_mod.poisson, "top_scores", lambda *_a, **_k: [(1, 0, 0.2)])

    resultat = np_mod.predire_match_v2("Equipe A", "Equipe B")

    assert "erreur" not in resultat
    assert resultat["h2h"] is None


def test_alerte_db_non_dupliquee_par_match(monkeypatch):
    """Le message journalisé est constant : _doit_envoyer le déduplique."""
    np_mod = _charger_module(monkeypatch)

    def db_en_panne(*_args, **_kwargs):
        raise DatabaseError("Échec de lecture SQL (fetchall)")

    monkeypatch.setattr(np_mod, "db_fetchall", db_en_panne)
    monkeypatch.setattr(np_mod, "_get_team_features", db_en_panne)

    messages = []

    def log_error_capture(message, module="BOT", **_kwargs):
        messages.append(message)

    monkeypatch.setattr(np_mod, "log_error", log_error_capture)

    np_mod.predire_match_v2("Equipe A", "Equipe B")
    np_mod.predire_match_v2("Equipe C", "Equipe D")

    assert messages
    # Message identique d'un match à l'autre : pas d'alerte dupliquée.
    assert len(set(messages)) == 1
    assert "Equipe A" not in messages[0]
    assert "Equipe C" not in messages[0]
